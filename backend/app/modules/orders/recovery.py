"""Authoritative production cancellation recovery service."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase

from app.db import collections
from app.modules.allocation.schemas import RunAllocationRequest
from app.modules.allocation.service import approve_allocation_run, run_allocation_for_auction
from app.modules.allocation.solver import AllocationStrategy
from app.modules.auctions.models import Auction, BidRevision
from app.modules.auth.service import record_audit_event
from app.modules.listings.models import ProduceListing
from app.modules.notifications.service import emit_notification_outbox
from app.modules.orders.models import OrderStatus
from app.modules.users.models import User
from app.shared.time import utc_now


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


@dataclass
class RecoveryOutcome:
    status: str
    released_grams: int
    allocation_run_id: uuid.UUID | None = None
    recovered_order_ids: list[uuid.UUID] = field(default_factory=list)
    message: str = ""


async def recover_released_inventory(
    db: AsyncDatabase[dict[str, Any]],
    *,
    listing_id: uuid.UUID,
    auction_id: uuid.UUID | None = None,
    cancelled_order_id: uuid.UUID,
    cancelling_buyer_id: uuid.UUID,
    released_grams: int,
    actor_user_id: uuid.UUID,
    now: datetime | None = None,
    auto_approve: bool = False,
    is_simulated: bool = False,
    ip_address: str | None = None,
) -> RecoveryOutcome:
    """Re-allocate released produce to eligible standby buyers within remaining deadlines."""
    current_time = now or utc_now()

    lock_key = f"recovery:{cancelled_order_id}"
    existing_lock = await db[collections.IDEMPOTENCY_RECORDS].find_one(
        {"idempotency_key": lock_key, "endpoint": "order_recovery"}, {"_id": 1}
    )
    if existing_lock is not None:
        return RecoveryOutcome(
            status="ALREADY_PROCESSED",
            released_grams=released_grams,
            message="Recovery already executed for this cancelled order.",
        )

    await db[collections.IDEMPOTENCY_RECORDS].insert_one(
        {
            "_id": str(uuid.uuid4()),
            "idempotency_key": lock_key,
            "actor_user_id": str(actor_user_id),
            "endpoint": "order_recovery",
            "request_hash": str(cancelled_order_id),
            "response_body_json": {},
            "created_at": current_time,
        }
    )

    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one({"_id": str(listing_id)})
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None:
        return RecoveryOutcome(
            status="LISTING_NOT_FOUND",
            released_grams=released_grams,
            message="Produce listing not found for recovery.",
        )

    if listing.available_quantity_grams <= 0:
        return RecoveryOutcome(
            status="NO_AVAILABLE_INVENTORY",
            released_grams=released_grams,
            message="No available inventory remains to recover.",
        )

    if _ensure_utc(listing.spoilage_deadline_at) <= current_time:
        await emit_notification_outbox(
            db,
            event_id=f"recovery-expired-{cancelled_order_id}",
            event_type="RECOVERY_EXPIRED",
            recipient_user_ids=[listing.farmer_id],
            title="Recovery Window Expired",
            body=(
                f"{released_grams / 1000:.1f} kg could not be reallocated because the "
                "collection deadline has passed."
            ),
            metadata={"listing_id": str(listing.id), "cancelled_order_id": str(cancelled_order_id)},
        )
        return RecoveryOutcome(
            status="EXPIRED_DEADLINE",
            released_grams=released_grams,
            message="Collection deadline has already passed; recovery cannot proceed.",
        )

    if auction_id is None:
        auction_doc = await db[collections.AUCTIONS].find_one({"listing_id": str(listing.id)})
    else:
        auction_doc = await db[collections.AUCTIONS].find_one({"_id": str(auction_id)})
    auction = Auction.from_mongo(auction_doc)
    if auction is None:
        return RecoveryOutcome(
            status="UNMATCHED",
            released_grams=released_grams,
            message="No auction found for listing recovery.",
        )

    # Ensure cancelling buyer's bids cannot be re-selected
    await db[collections.BID_REVISIONS].update_many(
        {"auction_id": str(auction.id), "buyer_id": str(cancelling_buyer_id)},
        {"$set": {"is_active": False}},
    )

    # Deactivate expired standby bids and bids below reserve price
    active_bid_docs = await db[collections.BID_REVISIONS].find(
        {"auction_id": str(auction.id), "is_active": True}
    ).to_list(length=500)
    eligible_bids: list[BidRevision] = []
    expired_ids: list[str] = []
    for doc in active_bid_docs:
        bid = BidRevision.from_mongo(doc)
        if bid is None:
            continue
        if (
            _ensure_utc(bid.standby_until) <= current_time
            or bid.bid_price_paise_per_kg < listing.floor_price_paise_per_kg
            or _ensure_utc(bid.estimated_collection_at) > _ensure_utc(listing.spoilage_deadline_at)
        ):
            expired_ids.append(str(bid.id))
        else:
            eligible_bids.append(bid)

    if expired_ids:
        await db[collections.BID_REVISIONS].update_many(
            {"_id": {"$in": expired_ids}},
            {"$set": {"is_active": False}},
        )

    if not eligible_bids:
        await emit_notification_outbox(
            db,
            event_id=f"recovery-unmatched-{cancelled_order_id}",
            event_type="RECOVERY_UNMATCHED",
            recipient_user_ids=[listing.farmer_id],
            title="No Standby Buyers Available",
            body=(
                f"{released_grams / 1000:.1f} kg released from cancelled order has no "
                "eligible standby buyers at or above your minimum price."
            ),
            metadata={"listing_id": str(listing.id), "cancelled_order_id": str(cancelled_order_id)},
        )
        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            acting_as_farmer_id=listing.farmer_id if actor_user_id != listing.farmer_id else None,
            action="RECOVERY_UNMATCHED",
            resource_type="produce_listing",
            resource_id=str(listing.id),
            metadata={
                "cancelled_order_id": str(cancelled_order_id),
                "released_grams": released_grams,
            },
            ip_address=ip_address,
        )
        return RecoveryOutcome(
            status="UNMATCHED",
            released_grams=released_grams,
            message="No eligible standby buyers available within remaining deadline.",
        )

    farmer_doc = await db[collections.USERS].find_one({"_id": str(listing.farmer_id)})
    farmer = User.from_mongo(farmer_doc)
    if farmer is None:
        return RecoveryOutcome(
            status="UNMATCHED",
            released_grams=released_grams,
            message="Farmer account not found for allocation.",
        )

    rec_run = await run_allocation_for_auction(
        db,
        auction_id=auction.id,
        payload=RunAllocationRequest(strategy=AllocationStrategy.RESCUE_FIRST),
        current_user=farmer,
        ip_address=ip_address,
    )

    if not rec_run.allocations:
        await emit_notification_outbox(
            db,
            event_id=f"recovery-unmatched-{cancelled_order_id}",
            event_type="RECOVERY_UNMATCHED",
            recipient_user_ids=[listing.farmer_id],
            title="Recovery Allocation Unmatched",
            body=(
                f"Standby offers could not satisfy minimum quantity or deadline for "
                f"{released_grams / 1000:.1f} kg."
            ),
            metadata={
                "listing_id": str(listing.id),
                "cancelled_order_id": str(cancelled_order_id),
                "allocation_run_id": str(rec_run.id),
            },
        )
        return RecoveryOutcome(
            status="UNMATCHED",
            released_grams=released_grams,
            allocation_run_id=rec_run.id,
            message="Standby offers did not produce a feasible recovery allocation.",
        )

    recovered_order_ids: list[uuid.UUID] = []
    if auto_approve or is_simulated:
        if not rec_run.is_approved:
            await approve_allocation_run(
                db, run_id=rec_run.id, current_user=farmer, ip_address=ip_address
            )
        alloc_ids = [str(a.id) for a in rec_run.allocations]
        update_fields: dict[str, Any] = {
            "recovered_from_order_id": str(cancelled_order_id),
            "updated_at": current_time,
        }
        if is_simulated:
            update_fields["is_simulated"] = True
            update_fields["status"] = OrderStatus.RECOVERED.value

        await db[collections.ORDERS].update_many(
            {"allocation_id": {"$in": alloc_ids}},
            {"$set": update_fields},
        )
        created_docs = await db[collections.ORDERS].find(
            {"allocation_id": {"$in": alloc_ids}}
        ).to_list(length=50)
        recovered_order_ids = [uuid.UUID(d["_id"]) for d in created_docs]
        buyer_recipients = [a.buyer_id for a in rec_run.allocations]

        await emit_notification_outbox(
            db,
            event_id=f"recovery-matched-{cancelled_order_id}",
            event_type="RECOVERY_OFFER_CREATED",
            recipient_user_ids=[listing.farmer_id, *buyer_recipients],
            title="Cancellation Recovery Allocated",
            body=(
                f"{released_grams / 1000:.1f} kg reallocated to standby buyer(s). "
                "Buyer confirmation is required."
            ),
            metadata={
                "listing_id": str(listing.id),
                "cancelled_order_id": str(cancelled_order_id),
                "allocation_run_id": str(rec_run.id),
                "recovered_order_ids": [str(oid) for oid in recovered_order_ids],
            },
        )
        return RecoveryOutcome(
            status="RECOVERED_AND_APPROVED",
            released_grams=released_grams,
            allocation_run_id=rec_run.id,
            recovered_order_ids=recovered_order_ids,
            message="Released produce reallocated to standby buyer(s) awaiting confirmation.",
        )

    await emit_notification_outbox(
        db,
        event_id=f"recovery-approval-needed-{cancelled_order_id}",
        event_type="RECOVERY_APPROVAL_REQUIRED",
        recipient_user_ids=[listing.farmer_id],
        title="Standby Recovery Ready for Approval",
        body=(
            f"Standby buyer(s) matched for {released_grams / 1000:.1f} kg. "
            "Please review and approve the recovery allocation."
        ),
        metadata={
            "listing_id": str(listing.id),
            "cancelled_order_id": str(cancelled_order_id),
            "allocation_run_id": str(rec_run.id),
        },
    )
    return RecoveryOutcome(
        status="PENDING_FARMER_APPROVAL",
        released_grams=released_grams,
        allocation_run_id=rec_run.id,
        message="Recovery allocation generated and awaiting farmer approval.",
    )
