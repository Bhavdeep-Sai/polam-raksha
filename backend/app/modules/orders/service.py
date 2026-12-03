"""Production order lifecycle, collection, payment acknowledgement, disputes, and reliability."""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import status
from pymongo import DESCENDING
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import AppError
from app.db import collections
from app.db.document import atomic_release_inventory, atomic_update_with_version
from app.db.mongo import run_in_transaction
from app.modules.auth.dependencies import authorize_farmer_access
from app.modules.auth.service import record_audit_event
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.listings.service import load_crops_by_ids
from app.modules.notifications.service import emit_notification_outbox
from app.modules.orders.models import CollectionRecord, DisputeCase, Order, OrderStatus
from app.modules.orders.recovery import RecoveryOutcome, recover_released_inventory
from app.modules.orders.schemas import (
    BuyerReliabilitySummaryResponse,
    CancelOrderRequest,
    CollectOrderRequest,
    ConfirmOrderRequest,
    DisputeOrderRequest,
    OrderSummaryResponse,
    PaymentAckRequest,
    ReliabilityEventItem,
)
from app.modules.reliability.models import BuyerReliabilityEvent
from app.modules.users.models import BuyerProfile, User, UserRole
from app.shared.time import utc_now


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


async def _load_order_or_404(db: AsyncDatabase[dict[str, Any]], order_id: uuid.UUID) -> Order:
    doc = await db[collections.ORDERS].find_one({"_id": str(order_id)})
    order = Order.from_mongo(doc)
    if order is None:
        raise AppError(
            code="order_not_found",
            message="Order not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return order


async def _authorize_order_view(
    db: AsyncDatabase[dict[str, Any]], *, order: Order, current_user: User
) -> None:
    if current_user.role == UserRole.ADMIN:
        return
    if current_user.role == UserRole.BUYER and order.buyer_id == current_user.id:
        return
    if current_user.role in {UserRole.FARMER, UserRole.OPERATOR}:
        await authorize_farmer_access(
            farmer_id=order.farmer_id, current_user=current_user, db=db
        )
        return
    raise AppError(
        code="forbidden_order_access",
        message="You are not authorized to access this order",
        status_code=status.HTTP_403_FORBIDDEN,
    )


async def _to_order_response(
    db: AsyncDatabase[dict[str, Any]],
    order: Order,
    *,
    crop: CropCatalog | None = None,
) -> OrderSummaryResponse:
    col_doc = await db[collections.COLLECTION_RECORDS].find_one(
        {"order_id": str(order.id)}, {"collected_quantity_grams": 1}
    )
    collected_g = int(col_doc["collected_quantity_grams"]) if col_doc else None
    resolved_crop = crop
    if resolved_crop is None:
        listing_doc = await db[collections.PRODUCE_LISTINGS].find_one(
            {"_id": str(order.listing_id)}, {"crop_id": 1}
        )
        if listing_doc and listing_doc.get("crop_id"):
            crops = await load_crops_by_ids(db, [listing_doc["crop_id"]])
            resolved_crop = crops.get(str(listing_doc["crop_id"]))
    return OrderSummaryResponse(
        id=order.id,
        allocation_id=order.allocation_id,
        listing_id=order.listing_id,
        crop_code=resolved_crop.code if resolved_crop else None,
        crop_name_en=resolved_crop.name_en if resolved_crop else None,
        crop_name_te=resolved_crop.name_te if resolved_crop else None,
        crop_name_hi=resolved_crop.name_hi if resolved_crop else None,
        crop_name_ta=resolved_crop.name_ta if resolved_crop else None,
        farmer_id=order.farmer_id,
        buyer_id=order.buyer_id,
        status=order.status,
        quantity_grams=order.quantity_grams,
        unit_price_paise_per_kg=order.unit_price_paise_per_kg,
        total_amount_paise=order.total_amount_paise,
        transport_cost_paise=order.transport_cost_paise,
        pickup_deadline_at=order.pickup_deadline_at,
        collected_quantity_grams=collected_g,
        payment_method=order.payment_method,
        payment_status=order.payment_status,
        payment_reported_paise=order.payment_reported_paise,
        payment_reference=order.payment_reference,
        payment_acknowledged_at=order.payment_acknowledged_at,
        confirmed_at=order.confirmed_at,
        cancelled_at=order.cancelled_at,
        cancellation_reason=order.cancellation_reason,
        recovered_from_order_id=order.recovered_from_order_id,
        is_simulated=order.is_simulated,
        version=order.version,
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


async def _adjust_buyer_reliability(
    db: AsyncDatabase[dict[str, Any]],
    *,
    buyer_id: uuid.UUID,
    order_id: uuid.UUID,
    event_type: str,
    score_delta: int,
    reason: str,
    session: AsyncClientSession | None = None,
) -> None:
    rel_event = BuyerReliabilityEvent(
        buyer_id=buyer_id,
        order_id=order_id,
        event_type=event_type,
        score_delta=score_delta,
        reason=reason,
    )
    await db[collections.BUYER_RELIABILITY_EVENTS].insert_one(
        rel_event.to_mongo(), session=session
    )
    profile_doc = await db[collections.BUYER_PROFILES].find_one(
        {"user_id": str(buyer_id)}, session=session
    )
    profile = BuyerProfile.from_mongo(profile_doc)
    if profile is not None:
        new_score = max(0, min(100, profile.reliability_score + score_delta))
        await db[collections.BUYER_PROFILES].update_one(
            {"_id": str(profile.id)},
            {"$set": {"reliability_score": new_score}},
            session=session,
        )


async def expire_overdue_pending_order(
    db: AsyncDatabase[dict[str, Any]],
    *,
    order: Order,
    now: datetime | None = None,
    reason: str = "Pickup deadline passed without buyer confirmation",
) -> Order:
    """Auto-decline an unconfirmed order past its deadline, release inventory, and recover."""
    current_time = _ensure_utc(now or utc_now())
    if order.status != OrderStatus.PENDING_CONFIRMATION:
        return order

    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one({"_id": str(order.listing_id)})
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None:
        return order

    async def _expire_tx(session: AsyncClientSession) -> None:
        await atomic_update_with_version(
            db[collections.ORDERS],
            doc_id=order.id,
            expected_version=order.version,
            set_fields={
                "status": OrderStatus.EXPIRED.value,
                "cancellation_reason": reason,
                "updated_at": current_time,
            },
            session=session,
        )
        await atomic_release_inventory(
            db, listing_id=listing.id, release_grams=order.quantity_grams, session=session
        )
        rel_event = BuyerReliabilityEvent(
            buyer_id=order.buyer_id,
            order_id=order.id,
            event_type="CONFIRMATION_TIMEOUT",
            score_delta=-5,
            reason=reason,
        )
        await db[collections.BUYER_RELIABILITY_EVENTS].insert_one(
            rel_event.to_mongo(), session=session
        )
        profile_doc = await db[collections.BUYER_PROFILES].find_one(
            {"user_id": str(order.buyer_id)}, session=session
        )
        profile = BuyerProfile.from_mongo(profile_doc)
        if profile is not None:
            await db[collections.BUYER_PROFILES].update_one(
                {"_id": str(profile.id)},
                {"$set": {"reliability_score": max(0, profile.reliability_score - 5)}},
                session=session,
            )
        await emit_notification_outbox(
            db,
            event_id=f"confirm-timeout-{order.id}",
            event_type="BUYER_CONFIRMATION_TIMEOUT",
            recipient_user_ids=[order.farmer_id, order.buyer_id],
            title="Order Auto-Declined (Deadline Passed)",
            body=(
                f"{order.quantity_grams / 1000:.1f} kg order was automatically declined "
                "because pickup confirmation deadline passed; inventory released for recovery."
            ),
            metadata={"order_id": str(order.id), "listing_id": str(listing.id)},
            session=session,
        )
        await record_audit_event(
            db,
            actor_user_id=None,
            acting_as_farmer_id=order.farmer_id,
            action="ORDER_AUTO_EXPIRED",
            resource_type="order",
            resource_id=str(order.id),
            metadata={"reason": reason, "released_grams": order.quantity_grams},
            session=session,
        )

    try:
        await run_in_transaction(db, _expire_tx)
    except AppError:
        refreshed = await db[collections.ORDERS].find_one({"_id": str(order.id)})
        return Order.from_mongo(refreshed) or order

    await recover_released_inventory(
        db,
        listing_id=listing.id,
        cancelled_order_id=order.id,
        cancelling_buyer_id=order.buyer_id,
        released_grams=order.quantity_grams,
        actor_user_id=listing.farmer_id,
        now=current_time,
        auto_approve=listing.auto_allocate_approved,
        is_simulated=order.is_simulated,
    )
    refreshed = await db[collections.ORDERS].find_one({"_id": str(order.id)})
    return Order.from_mongo(refreshed) or order


async def list_my_orders(
    db: AsyncDatabase[dict[str, Any]], *, current_user: User
) -> list[OrderSummaryResponse]:
    if current_user.role == UserRole.ADMIN:
        query: dict[str, Any] = {}
    elif current_user.role == UserRole.BUYER:
        query = {"buyer_id": str(current_user.id)}
    elif current_user.role == UserRole.OPERATOR:
        rel_docs = await db[collections.ASSISTED_ACCESS_RELATIONSHIPS].find(
            {"operator_id": str(current_user.id), "is_active": True},
            {"farmer_id": 1},
        ).to_list(length=500)
        assigned_ids = [str(r["farmer_id"]) for r in rel_docs if r.get("farmer_id")]
        if not assigned_ids:
            return []
        query = {"farmer_id": {"$in": assigned_ids}}
    else:
        query = {"farmer_id": str(current_user.id)}

    docs = await (
        db[collections.ORDERS].find(query).sort("created_at", DESCENDING).to_list(length=200)
    )
    orders = [o for d in docs if (o := Order.from_mongo(d)) is not None]
    if not orders:
        return []

    now = utc_now()
    resolved_orders: list[Order] = []
    for o in orders:
        if (
            o.status == OrderStatus.PENDING_CONFIRMATION
            and _ensure_utc(o.pickup_deadline_at) <= now
        ):
            resolved_orders.append(await expire_overdue_pending_order(db, order=o, now=now))
        else:
            resolved_orders.append(o)
    orders = resolved_orders

    order_ids = [str(o.id) for o in orders]
    col_docs = await db[collections.COLLECTION_RECORDS].find(
        {"order_id": {"$in": order_ids}}, {"order_id": 1, "collected_quantity_grams": 1}
    ).to_list(length=200)
    collected_map = {d["order_id"]: int(d["collected_quantity_grams"]) for d in col_docs}

    listing_ids = list({str(o.listing_id) for o in orders})
    listing_docs = await db[collections.PRODUCE_LISTINGS].find(
        {"_id": {"$in": listing_ids}}, {"_id": 1, "crop_id": 1}
    ).to_list(length=len(listing_ids))
    crop_id_by_listing = {
        str(d["_id"]): str(d["crop_id"]) for d in listing_docs if d.get("crop_id")
    }
    crops_by_id = await load_crops_by_ids(db, list(set(crop_id_by_listing.values())))
    crop_by_listing = {
        lid: crops_by_id.get(cid) for lid, cid in crop_id_by_listing.items()
    }

    return [
        OrderSummaryResponse(
            id=o.id,
            allocation_id=o.allocation_id,
            listing_id=o.listing_id,
            crop_code=c.code if (c := crop_by_listing.get(str(o.listing_id))) else None,
            crop_name_en=c.name_en if c else None,
            crop_name_te=c.name_te if c else None,
            crop_name_hi=c.name_hi if c else None,
            crop_name_ta=c.name_ta if c else None,
            farmer_id=o.farmer_id,
            buyer_id=o.buyer_id,
            status=o.status,
            quantity_grams=o.quantity_grams,
            unit_price_paise_per_kg=o.unit_price_paise_per_kg,
            total_amount_paise=o.total_amount_paise,
            transport_cost_paise=o.transport_cost_paise,
            pickup_deadline_at=o.pickup_deadline_at,
            collected_quantity_grams=collected_map.get(str(o.id)),
            payment_method=o.payment_method,
            payment_status=o.payment_status,
            payment_reported_paise=o.payment_reported_paise,
            payment_reference=o.payment_reference,
            payment_acknowledged_at=o.payment_acknowledged_at,
            confirmed_at=o.confirmed_at,
            cancelled_at=o.cancelled_at,
            cancellation_reason=o.cancellation_reason,
            recovered_from_order_id=o.recovered_from_order_id,
            is_simulated=o.is_simulated,
            version=o.version,
            created_at=o.created_at,
            updated_at=o.updated_at,
        )
        for o in orders
    ]


async def get_order_detail(
    db: AsyncDatabase[dict[str, Any]], *, order_id: uuid.UUID, current_user: User
) -> OrderSummaryResponse:
    order = await _load_order_or_404(db, order_id)
    await _authorize_order_view(db, order=order, current_user=current_user)
    now = utc_now()
    if (
        order.status == OrderStatus.PENDING_CONFIRMATION
        and _ensure_utc(order.pickup_deadline_at) <= now
    ):
        order = await expire_overdue_pending_order(db, order=order, now=now)
    return await _to_order_response(db, order)


async def confirm_order(
    db: AsyncDatabase[dict[str, Any]],
    *,
    order_id: uuid.UUID,
    payload: ConfirmOrderRequest,
    current_user: User,
    ip_address: str | None = None,
) -> OrderSummaryResponse:
    order = await _load_order_or_404(db, order_id)
    if current_user.role != UserRole.ADMIN and order.buyer_id != current_user.id:
        raise AppError(
            code="forbidden_order_confirm",
            message="Only the assigned buyer can confirm this order",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if order.status in {OrderStatus.CONFIRMED, OrderStatus.RECOVERED}:
        return await _to_order_response(db, order)
    if order.status != OrderStatus.PENDING_CONFIRMATION:
        raise AppError(
            code="invalid_order_transition",
            message=f"Cannot confirm order in status {order.status.value}",
            status_code=status.HTTP_409_CONFLICT,
        )

    now = utc_now()
    if _ensure_utc(order.pickup_deadline_at) <= now:
        await expire_overdue_pending_order(db, order=order, now=now)
        raise AppError(
            code="pickup_deadline_passed",
            message=(
                "Pickup deadline has passed; this unconfirmed order has been "
                "automatically declined and released."
            ),
            status_code=status.HTTP_409_CONFLICT,
        )

    async def _tx(session: AsyncClientSession) -> None:
        await atomic_update_with_version(
            db[collections.ORDERS],
            doc_id=order.id,
            expected_version=order.version,
            set_fields={
                "status": OrderStatus.CONFIRMED.value,
                "confirmed_at": now,
                "updated_at": now,
            },
            session=session,
        )
        await emit_notification_outbox(
            db,
            event_id=f"order-confirmed-{order.id}",
            event_type="ORDER_CONFIRMED",
            recipient_user_ids=[order.farmer_id],
            title="Buyer Confirmed Pickup Order",
            body=(
                f"Buyer confirmed pickup for {order.quantity_grams / 1000:.1f} kg "
                f"(INR {order.total_amount_paise / 100:.2f})."
            ),
            metadata={"order_id": str(order.id), "listing_id": str(order.listing_id)},
            session=session,
        )
        await record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="ORDER_CONFIRMED",
            resource_type="order",
            resource_id=str(order.id),
            metadata={"idempotency_key": payload.idempotency_key},
            ip_address=ip_address,
            session=session,
        )

    await run_in_transaction(db, _tx)
    updated = await _load_order_or_404(db, order.id)
    return await _to_order_response(db, updated)


async def cancel_order(
    db: AsyncDatabase[dict[str, Any]],
    *,
    order_id: uuid.UUID,
    payload: CancelOrderRequest,
    current_user: User,
    ip_address: str | None = None,
    trigger_recovery: bool = True,
) -> tuple[OrderSummaryResponse, RecoveryOutcome | None]:
    order = await _load_order_or_404(db, order_id)
    if current_user.role != UserRole.ADMIN and order.buyer_id != current_user.id:
        raise AppError(
            code="forbidden_order_cancel",
            message="Only the assigned buyer or an administrator can cancel this order",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if order.status == OrderStatus.CANCELLED_BY_BUYER:
        raise AppError(
            code="order_already_cancelled",
            message="Order has already been cancelled",
            status_code=status.HTTP_409_CONFLICT,
        )
    if order.status not in {
        OrderStatus.PENDING_CONFIRMATION,
        OrderStatus.CONFIRMED,
        OrderStatus.RECOVERED,
    }:
        raise AppError(
            code="invalid_order_transition",
            message=f"Cannot cancel order in status {order.status.value}",
            status_code=status.HTTP_409_CONFLICT,
        )

    now = utc_now()
    was_confirmed = order.status in {OrderStatus.CONFIRMED, OrderStatus.RECOVERED}
    score_delta = -10 if was_confirmed else -5

    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one({"_id": str(order.listing_id)})
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None:
        raise AppError(
            code="listing_not_found",
            message="Associated listing not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    async def _tx(session: AsyncClientSession) -> None:
        await atomic_update_with_version(
            db[collections.ORDERS],
            doc_id=order.id,
            expected_version=order.version,
            set_fields={
                "status": OrderStatus.CANCELLED_BY_BUYER.value,
                "cancelled_at": now,
                "cancellation_reason": payload.reason,
                "updated_at": now,
            },
            session=session,
        )
        updated_listing = await atomic_release_inventory(
            db,
            listing_id=listing.id,
            release_grams=order.quantity_grams,
            session=session,
        )
        new_listing_status = (
            ListingStatus.ACTIVE.value
            if int(updated_listing.get("reserved_quantity_grams", 0)) == 0
            and int(updated_listing.get("collected_quantity_grams", 0)) == 0
            else ListingStatus.PARTIALLY_ALLOCATED.value
        )
        await db[collections.PRODUCE_LISTINGS].update_one(
            {"_id": str(listing.id)},
            {"$set": {"status": new_listing_status, "updated_at": now}},
            session=session,
        )
        await _adjust_buyer_reliability(
            db,
            buyer_id=order.buyer_id,
            order_id=order.id,
            event_type="BUYER_CANCELLATION",
            score_delta=score_delta,
            reason=f"Order cancelled by buyer: {payload.reason}",
            session=session,
        )
        await emit_notification_outbox(
            db,
            event_id=f"order-cancelled-{order.id}",
            event_type="BUYER_CANCELLATION",
            recipient_user_ids=[order.farmer_id],
            title="Buyer Cancelled Order",
            body=(
                f"{order.quantity_grams / 1000:.1f} kg released back to available produce "
                "for standby recovery."
            ),
            metadata={"order_id": str(order.id), "listing_id": str(order.listing_id)},
            session=session,
        )
        await record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="ORDER_CANCELLED_BY_BUYER",
            resource_type="order",
            resource_id=str(order.id),
            metadata={
                "released_grams": order.quantity_grams,
                "reason": payload.reason,
                "score_delta": score_delta,
            },
            ip_address=ip_address,
            session=session,
        )

    await run_in_transaction(db, _tx)

    recovery_outcome: RecoveryOutcome | None = None
    if trigger_recovery:
        recovery_outcome = await recover_released_inventory(
            db,
            listing_id=listing.id,
            cancelled_order_id=order.id,
            cancelling_buyer_id=order.buyer_id,
            released_grams=order.quantity_grams,
            actor_user_id=current_user.id,
            now=now,
            auto_approve=listing.auto_allocate_approved,
            is_simulated=order.is_simulated,
            ip_address=ip_address,
        )

    updated = await _load_order_or_404(db, order.id)
    return await _to_order_response(db, updated), recovery_outcome


async def collect_order(
    db: AsyncDatabase[dict[str, Any]],
    *,
    order_id: uuid.UUID,
    payload: CollectOrderRequest,
    current_user: User,
    ip_address: str | None = None,
) -> OrderSummaryResponse:
    order = await _load_order_or_404(db, order_id)
    if current_user.role != UserRole.ADMIN:
        await authorize_farmer_access(
            farmer_id=order.farmer_id, current_user=current_user, db=db
        )

    if order.status == OrderStatus.COLLECTED:
        raise AppError(
            code="order_already_collected",
            message="Collection has already been recorded for this order",
            status_code=status.HTTP_409_CONFLICT,
        )
    if order.status not in {OrderStatus.CONFIRMED, OrderStatus.IN_TRANSIT, OrderStatus.RECOVERED}:
        raise AppError(
            code="invalid_order_transition",
            message=f"Cannot record collection for order in status {order.status.value}",
            status_code=status.HTTP_409_CONFLICT,
        )
    if payload.collected_quantity_grams > order.quantity_grams:
        raise AppError(
            code="collected_exceeds_order",
            message="Collected quantity cannot exceed allocated order quantity",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    existing_col = await db[collections.COLLECTION_RECORDS].find_one(
        {"order_id": str(order.id)}, {"_id": 1}
    )
    if existing_col is not None:
        raise AppError(
            code="order_already_collected",
            message="Collection record already exists for this order",
            status_code=status.HTTP_409_CONFLICT,
        )

    now = utc_now()
    unit_price = order.unit_price_paise_per_kg
    if unit_price <= 0:
        unit_price = (order.total_amount_paise * 1000) // order.quantity_grams
    actual_total_paise = (payload.collected_quantity_grams * unit_price + 500) // 1000
    uncollected_grams = order.quantity_grams - payload.collected_quantity_grams

    async def _tx(session: AsyncClientSession) -> None:
        listing_doc = await db[collections.PRODUCE_LISTINGS].find_one(
            {"_id": str(order.listing_id)}, session=session
        )
        listing = ProduceListing.from_mongo(listing_doc)
        if listing is None:
            raise AppError(
                code="listing_not_found",
                message="Associated listing not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        col_rec = CollectionRecord(
            order_id=order.id,
            collected_quantity_grams=payload.collected_quantity_grams,
            collected_at=now,
            recorded_by_user_id=current_user.id,
            notes=payload.notes,
        )
        await db[collections.COLLECTION_RECORDS].insert_one(
            col_rec.to_mongo(), session=session
        )
        await atomic_update_with_version(
            db[collections.ORDERS],
            doc_id=order.id,
            expected_version=order.version,
            set_fields={
                "status": OrderStatus.COLLECTED.value,
                "total_amount_paise": actual_total_paise,
                "updated_at": now,
            },
            session=session,
        )

        new_reserved = max(0, listing.reserved_quantity_grams - order.quantity_grams)
        new_available = listing.available_quantity_grams + uncollected_grams
        new_collected = listing.collected_quantity_grams + payload.collected_quantity_grams
        new_status = (
            ListingStatus.COMPLETED.value
            if new_available == 0 and new_reserved == 0
            else ListingStatus.PARTIALLY_ALLOCATED.value
        )
        await atomic_update_with_version(
            db[collections.PRODUCE_LISTINGS],
            doc_id=listing.id,
            expected_version=listing.version,
            set_fields={
                "reserved_quantity_grams": new_reserved,
                "available_quantity_grams": new_available,
                "collected_quantity_grams": new_collected,
                "status": new_status,
                "updated_at": now,
            },
            session=session,
        )

        await _adjust_buyer_reliability(
            db,
            buyer_id=order.buyer_id,
            order_id=order.id,
            event_type="ORDER_COMPLETED",
            score_delta=2,
            reason=f"Collected {payload.collected_quantity_grams / 1000:.1f} kg on time",
            session=session,
        )
        await emit_notification_outbox(
            db,
            event_id=f"order-collected-{order.id}",
            event_type="ORDER_COLLECTED",
            recipient_user_ids=[order.buyer_id],
            title="Produce Collection Recorded",
            body=(
                f"Collected {payload.collected_quantity_grams / 1000:.1f} kg. "
                f"Payable farm-gate amount: INR {actual_total_paise / 100:.2f}."
            ),
            metadata={"order_id": str(order.id), "listing_id": str(order.listing_id)},
            session=session,
        )
        await record_audit_event(
            db,
            actor_user_id=current_user.id,
            acting_as_farmer_id=(
                order.farmer_id if current_user.id != order.farmer_id else None
            ),
            action="ORDER_COLLECTION_RECORDED",
            resource_type="order",
            resource_id=str(order.id),
            metadata={
                "collected_quantity_grams": payload.collected_quantity_grams,
                "uncollected_grams": uncollected_grams,
                "actual_total_paise": actual_total_paise,
            },
            ip_address=ip_address,
            session=session,
        )

    await run_in_transaction(db, _tx)
    updated = await _load_order_or_404(db, order.id)
    return await _to_order_response(db, updated)


async def acknowledge_order_payment(
    db: AsyncDatabase[dict[str, Any]],
    *,
    order_id: uuid.UUID,
    payload: PaymentAckRequest,
    current_user: User,
    ip_address: str | None = None,
) -> OrderSummaryResponse:
    order = await _load_order_or_404(db, order_id)
    await _authorize_order_view(db, order=order, current_user=current_user)

    if order.status not in {
        OrderStatus.CONFIRMED,
        OrderStatus.RECOVERED,
        OrderStatus.IN_TRANSIT,
        OrderStatus.COLLECTED,
    }:
        raise AppError(
            code="invalid_order_state_for_payment",
            message="Payment acknowledgement is only allowed on confirmed or collected orders",
            status_code=status.HTTP_409_CONFLICT,
        )

    now = utc_now()
    is_farmer_side = current_user.role in {UserRole.FARMER, UserRole.OPERATOR, UserRole.ADMIN}
    payment_status = "FARMER_ACKNOWLEDGED" if is_farmer_side else "BUYER_REPORTED"
    counterparty_id = order.buyer_id if is_farmer_side else order.farmer_id

    await atomic_update_with_version(
        db[collections.ORDERS],
        doc_id=order.id,
        expected_version=order.version,
        set_fields={
            "payment_method": payload.payment_method,
            "payment_status": payment_status,
            "payment_reported_paise": payload.amount_paise,
            "payment_reference": payload.reference,
            "payment_acknowledged_at": now,
            "updated_at": now,
        },
    )

    await emit_notification_outbox(
        db,
        event_id=f"payment-ack-{order.id}-{now.timestamp():.0f}",
        event_type="PAYMENT_ACKNOWLEDGED",
        recipient_user_ids=[counterparty_id],
        title="Payment Acknowledgement Recorded",
        body=(
            f"Self-reported {payload.payment_method} payment of "
            f"INR {payload.amount_paise / 100:.2f} recorded ({payment_status})."
        ),
        metadata={"order_id": str(order.id), "payment_status": payment_status},
    )
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        acting_as_farmer_id=(
            order.farmer_id if is_farmer_side and current_user.id != order.farmer_id else None
        ),
        action="ORDER_PAYMENT_ACKNOWLEDGED",
        resource_type="order",
        resource_id=str(order.id),
        metadata={
            "payment_method": payload.payment_method,
            "amount_paise": payload.amount_paise,
            "payment_status": payment_status,
            "reference": payload.reference,
        },
        ip_address=ip_address,
    )

    updated = await _load_order_or_404(db, order.id)
    return await _to_order_response(db, updated)


async def dispute_order(
    db: AsyncDatabase[dict[str, Any]],
    *,
    order_id: uuid.UUID,
    payload: DisputeOrderRequest,
    current_user: User,
    ip_address: str | None = None,
) -> DisputeCase:
    order = await _load_order_or_404(db, order_id)
    await _authorize_order_view(db, order=order, current_user=current_user)

    dispute = DisputeCase(
        order_id=order.id,
        raised_by_user_id=current_user.id,
        reason=payload.reason,
        status="OPEN",
    )
    await db[collections.DISPUTE_CASES].insert_one(dispute.to_mongo())

    counterparty_id = order.buyer_id if current_user.id == order.farmer_id else order.farmer_id
    await emit_notification_outbox(
        db,
        event_id=f"dispute-opened-{dispute.id}",
        event_type="ORDER_DISPUTED",
        recipient_user_ids=[counterparty_id],
        title="Order Dispute Raised",
        body=f"A dispute was opened for order {str(order.id)[:8]}: {payload.reason[:120]}",
        metadata={"order_id": str(order.id), "dispute_id": str(dispute.id)},
    )
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="ORDER_DISPUTED",
        resource_type="dispute_case",
        resource_id=str(dispute.id),
        metadata={"order_id": str(order.id), "reason": payload.reason},
        ip_address=ip_address,
    )
    return dispute


async def get_buyer_reliability_summary(
    db: AsyncDatabase[dict[str, Any]], *, buyer_id: uuid.UUID
) -> BuyerReliabilitySummaryResponse:
    profile_doc = await db[collections.BUYER_PROFILES].find_one({"user_id": str(buyer_id)})
    profile = BuyerProfile.from_mongo(profile_doc)
    score = profile.reliability_score if profile is not None else 100

    completed_orders = await db[collections.ORDERS].count_documents(
        {"buyer_id": str(buyer_id), "status": OrderStatus.COLLECTED.value}
    )
    cancelled_orders = await db[collections.ORDERS].count_documents(
        {"buyer_id": str(buyer_id), "status": OrderStatus.CANCELLED_BY_BUYER.value}
    )
    has_sufficient_history = (completed_orders + cancelled_orders) >= 3

    event_docs = await (
        db[collections.BUYER_RELIABILITY_EVENTS]
        .find({"buyer_id": str(buyer_id)})
        .sort("created_at", DESCENDING)
        .to_list(length=30)
    )
    events = [
        ReliabilityEventItem(
            id=e.id,
            order_id=e.order_id,
            event_type=e.event_type,
            score_delta=e.score_delta,
            reason=e.reason,
            created_at=e.created_at,
        )
        for d in event_docs
        if (e := BuyerReliabilityEvent.from_mongo(d)) is not None
    ]

    return BuyerReliabilitySummaryResponse(
        buyer_id=buyer_id,
        reliability_score=score,
        completed_orders=completed_orders,
        cancelled_orders=cancelled_orders,
        has_sufficient_history=has_sufficient_history,
        events=events,
    )
