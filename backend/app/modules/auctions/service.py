import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import status
from pymongo import ASCENDING, DESCENDING
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.errors import AppError
from app.db import collections
from app.db.document import atomic_update_with_version
from app.db.mongo import run_in_transaction
from app.modules.auctions.models import Auction, AuctionStatus, BidRevision
from app.modules.auctions.schemas import (
    AuctionDetailResponse,
    BidRevisionPublicResponse,
    BuyerBidSummaryResponse,
    PlaceBidRequest,
)
from app.modules.auth.service import record_audit_event
from app.modules.listings.models import CropCatalog, ProduceListing
from app.modules.listings.service import load_crops_by_ids
from app.modules.system.models import IdempotencyRecord, TransactionalOutboxEvent
from app.modules.users.models import BuyerProfile, User, UserRole
from app.shared.time import utc_now
from app.workers.jobs import reschedule_auction_close_job


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _buyer_alias(buyer_id: uuid.UUID) -> str:
    return f"Buyer #{str(buyer_id)[:6].upper()}"


def _to_public_bid(
    bid: BidRevision, *, current_user_id: uuid.UUID | None
) -> BidRevisionPublicResponse:
    return BidRevisionPublicResponse(
        id=bid.id,
        auction_id=bid.auction_id,
        buyer_alias=_buyer_alias(bid.buyer_id),
        is_own_bid=current_user_id == bid.buyer_id,
        revision_number=bid.revision_number,
        bid_price_paise_per_kg=bid.bid_price_paise_per_kg,
        requested_quantity_grams=bid.requested_quantity_grams,
        min_acceptable_grams=bid.min_acceptable_grams,
        estimated_collection_at=_ensure_utc(bid.estimated_collection_at),
        transport_responsibility=bid.transport_responsibility,
        estimated_transport_cost_paise=bid.estimated_transport_cost_paise,
        standby_until=_ensure_utc(bid.standby_until),
        is_active=bid.is_active,
        created_at=_ensure_utc(bid.created_at),
    )


async def _build_auction_detail(
    db: AsyncDatabase[dict[str, Any]],
    *,
    auction: Auction,
    listing: ProduceListing,
    current_user_id: uuid.UUID | None,
    soft_closed_triggered: bool = False,
    session: AsyncClientSession | None = None,
    crop: CropCatalog | None = None,
) -> AuctionDetailResponse:
    now = utc_now()
    active_docs = await (
        db[collections.BID_REVISIONS]
        .find({"auction_id": str(auction.id), "is_active": True}, session=session)
        .sort([("bid_price_paise_per_kg", DESCENDING), ("created_at", ASCENDING)])
        .to_list(length=500)
    )
    active_bids = [
        b
        for doc in active_docs
        if (b := BidRevision.from_mongo(doc)) is not None
        and b.bid_price_paise_per_kg >= listing.floor_price_paise_per_kg
    ]

    my_revisions: list[BidRevision] = []
    if current_user_id is not None:
        my_docs = await (
            db[collections.BID_REVISIONS]
            .find(
                {"auction_id": str(auction.id), "buyer_id": str(current_user_id)},
                session=session,
            )
            .sort("revision_number", DESCENDING)
            .to_list(length=200)
        )
        my_revisions = [
            b for doc in my_docs if (b := BidRevision.from_mongo(doc)) is not None
        ]

    highest_price = active_bids[0].bid_price_paise_per_kg if active_bids else None
    resolved_crop = crop
    if resolved_crop is None:
        crops = await load_crops_by_ids(db, [listing.crop_id], session=session)
        resolved_crop = crops.get(str(listing.crop_id))

    return AuctionDetailResponse(
        id=auction.id,
        listing_id=auction.listing_id,
        crop_id=listing.crop_id,
        crop_code=resolved_crop.code if resolved_crop else None,
        crop_name_en=resolved_crop.name_en if resolved_crop else None,
        crop_name_te=resolved_crop.name_te if resolved_crop else None,
        crop_name_hi=resolved_crop.name_hi if resolved_crop else None,
        crop_name_ta=resolved_crop.name_ta if resolved_crop else None,
        status=auction.status,
        min_bid_paise_per_kg=auction.min_bid_paise_per_kg,
        min_increment_paise_per_kg=auction.min_increment_paise_per_kg,
        starts_at=_ensure_utc(auction.starts_at),
        ends_at=_ensure_utc(auction.ends_at),
        hard_close_at=_ensure_utc(auction.hard_close_at),
        soft_close_trigger_seconds=auction.soft_close_trigger_seconds,
        soft_close_extension_seconds=auction.soft_close_extension_seconds,
        soft_close_max_extension_seconds=auction.soft_close_max_extension_seconds,
        soft_close_extended_seconds=auction.soft_close_extended_seconds,
        version=auction.version,
        server_time_utc=now,
        available_quantity_grams=listing.available_quantity_grams,
        spoilage_deadline_at=_ensure_utc(listing.spoilage_deadline_at),
        approx_location_label=listing.approx_location_label,
        is_direct_offer_mode=listing.is_direct_offer_mode,
        highest_unit_price_paise_per_kg=highest_price,
        soft_closed_triggered=soft_closed_triggered,
        active_offers=[_to_public_bid(b, current_user_id=current_user_id) for b in active_bids],
        my_bid_revisions=[
            _to_public_bid(b, current_user_id=current_user_id) for b in my_revisions
        ],
    )


async def get_auction_detail(
    db: AsyncDatabase[dict[str, Any]],
    *,
    auction_id: uuid.UUID,
    current_user: User | None = None,
) -> AuctionDetailResponse:
    auction_doc = await db[collections.AUCTIONS].find_one({"_id": str(auction_id)})
    auction = Auction.from_mongo(auction_doc)
    if auction is None:
        raise AppError(
            code="auction_not_found",
            message="Auction not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one(
        {"_id": str(auction.listing_id)}
    )
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None:
        raise AppError(
            code="listing_not_found",
            message="Produce listing not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return await _build_auction_detail(
        db,
        auction=auction,
        listing=listing,
        current_user_id=current_user.id if current_user else None,
    )


async def list_open_auctions(
    db: AsyncDatabase[dict[str, Any]],
    *,
    current_user: User | None = None,
    crop_code: str | None = None,
    q: str | None = None,
    max_price_paise: int | None = None,
    min_qty_grams: int | None = None,
    status_filter: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[AuctionDetailResponse]:
    allowed_statuses = [AuctionStatus.OPEN.value, AuctionStatus.CLOSING.value]
    if status_filter and status_filter.upper() in {s.value for s in AuctionStatus}:
        allowed_statuses = [status_filter.upper()]

    auction_docs = await (
        db[collections.AUCTIONS]
        .find({"status": {"$in": allowed_statuses}})
        .sort("ends_at", ASCENDING)
        .to_list(length=500)
    )
    auctions = [a for doc in auction_docs if (a := Auction.from_mongo(doc)) is not None]
    if not auctions:
        return []
    listing_ids = list({str(a.listing_id) for a in auctions})
    listing_docs = await db[collections.PRODUCE_LISTINGS].find(
        {"_id": {"$in": listing_ids}}
    ).to_list(length=len(listing_ids))
    listings_by_id = {
        str(item.id): item
        for d in listing_docs
        if (item := ProduceListing.from_mongo(d)) is not None
    }
    crops_by_id = await load_crops_by_ids(
        db, [item.crop_id for item in listings_by_id.values()]
    )

    q_norm = q.strip().lower() if q else ""
    crop_norm = crop_code.strip().upper() if crop_code else ""
    matched: list[tuple[Auction, ProduceListing, CropCatalog | None]] = []
    for auction in auctions:
        listing = listings_by_id.get(str(auction.listing_id))
        if listing is None:
            continue
        crop = crops_by_id.get(str(listing.crop_id))
        if crop_norm and (crop is None or crop.code.upper() != crop_norm):
            continue
        if max_price_paise is not None and auction.min_bid_paise_per_kg > max_price_paise:
            continue
        if min_qty_grams is not None and listing.available_quantity_grams < min_qty_grams:
            continue
        if q_norm:
            haystack = " ".join(
                filter(
                    None,
                    [
                        listing.approx_location_label,
                        crop.code if crop else None,
                        crop.name_en if crop else None,
                        crop.name_te if crop else None,
                        crop.name_hi if crop else None,
                        crop.name_ta if crop else None,
                    ],
                )
            ).lower()
            if q_norm not in haystack:
                continue
        matched.append((auction, listing, crop))

    sliced = matched[offset : offset + limit]
    results: list[AuctionDetailResponse] = []
    for auction, listing, crop in sliced:
        results.append(
            await _build_auction_detail(
                db,
                auction=auction,
                listing=listing,
                current_user_id=current_user.id if current_user else None,
                crop=crop,
            )
        )
    return results


async def list_buyer_bids(
    db: AsyncDatabase[dict[str, Any]], *, buyer: User
) -> list[BuyerBidSummaryResponse]:
    """Return authenticated buyer's own bid revisions, eligibility, and allocation outcomes."""
    bid_docs = await (
        db[collections.BID_REVISIONS]
        .find({"buyer_id": str(buyer.id)})
        .sort([("created_at", DESCENDING), ("revision_number", DESCENDING)])
        .to_list(length=500)
    )
    bids = [b for d in bid_docs if (b := BidRevision.from_mongo(d)) is not None]
    if not bids:
        return []

    by_auction: dict[uuid.UUID, list[BidRevision]] = {}
    for b in bids:
        by_auction.setdefault(b.auction_id, []).append(b)

    auction_ids = [str(aid) for aid in by_auction]
    auction_docs = await db[collections.AUCTIONS].find(
        {"_id": {"$in": auction_ids}}
    ).to_list(length=len(auction_ids))
    auctions_by_id = {
        a.id: a for d in auction_docs if (a := Auction.from_mongo(d)) is not None
    }

    listing_ids = [str(a.listing_id) for a in auctions_by_id.values()]
    listing_docs = await db[collections.PRODUCE_LISTINGS].find(
        {"_id": {"$in": listing_ids}}
    ).to_list(length=len(listing_ids))
    listings_by_id = {
        item.id: item
        for d in listing_docs
        if (item := ProduceListing.from_mongo(d)) is not None
    }
    crops_by_id = await load_crops_by_ids(
        db, [item.crop_id for item in listings_by_id.values()]
    )

    run_docs = await (
        db[collections.ALLOCATION_RUNS]
        .find({"auction_id": {"$in": auction_ids}})
        .sort("created_at", DESCENDING)
        .to_list(length=500)
    )
    latest_run_by_auction: dict[str, dict[str, Any]] = {}
    for rd in run_docs:
        run_aid = str(rd.get("auction_id"))
        if run_aid not in latest_run_by_auction:
            latest_run_by_auction[run_aid] = rd

    run_ids = [str(rd["_id"]) for rd in latest_run_by_auction.values()]
    alloc_docs = (
        await db[collections.ALLOCATIONS]
        .find({"allocation_run_id": {"$in": run_ids}, "buyer_id": str(buyer.id)})
        .to_list(length=200)
        if run_ids
        else []
    )
    alloc_by_run = {str(a["allocation_run_id"]): a for a in alloc_docs}

    order_docs = await db[collections.ORDERS].find(
        {"buyer_id": str(buyer.id), "listing_id": {"$in": listing_ids}}
    ).sort("created_at", DESCENDING).to_list(length=200)
    order_by_listing: dict[str, dict[str, Any]] = {}
    for od in order_docs:
        lid = str(od.get("listing_id"))
        if lid not in order_by_listing:
            order_by_listing[lid] = od

    summaries: list[BuyerBidSummaryResponse] = []
    for aid, revs in by_auction.items():
        auction = auctions_by_id.get(aid)
        if auction is None:
            continue
        listing = listings_by_id.get(auction.listing_id)
        if listing is None:
            continue
        crop = crops_by_id.get(str(listing.crop_id))
        revs_sorted = sorted(revs, key=lambda r: r.revision_number, reverse=True)
        latest = revs_sorted[0]
        is_eligible = (
            latest.bid_price_paise_per_kg >= listing.floor_price_paise_per_kg
            and _ensure_utc(latest.estimated_collection_at)
            <= _ensure_utc(listing.spoilage_deadline_at)
        )
        run_doc = latest_run_by_auction.get(str(aid))
        alloc_doc = alloc_by_run.get(str(run_doc["_id"])) if run_doc else None
        order_doc = order_by_listing.get(str(listing.id))

        outcome = "PENDING_AUCTION"
        if order_doc is not None:
            outcome = str(order_doc.get("status", "APPROVED"))
        elif run_doc is not None:
            if run_doc.get("is_rejected"):
                outcome = "REJECTED"
            elif run_doc.get("is_approved"):
                outcome = "APPROVED" if alloc_doc else "NOT_SELECTED"
            elif alloc_doc is not None:
                outcome = "ALLOCATED_PENDING_APPROVAL"
            else:
                outcome = "NOT_SELECTED"

        summaries.append(
            BuyerBidSummaryResponse(
                auction_id=auction.id,
                listing_id=listing.id,
                crop_code=crop.code if crop else None,
                crop_name_en=crop.name_en if crop else None,
                crop_name_te=crop.name_te if crop else None,
                crop_name_hi=crop.name_hi if crop else None,
                crop_name_ta=crop.name_ta if crop else None,
                approx_location_label=listing.approx_location_label,
                auction_status=auction.status,
                auction_ends_at=_ensure_utc(auction.ends_at),
                spoilage_deadline_at=_ensure_utc(listing.spoilage_deadline_at),
                available_quantity_grams=listing.available_quantity_grams,
                current_reserve_paise_per_kg=listing.floor_price_paise_per_kg,
                latest_bid=_to_public_bid(latest, current_user_id=buyer.id),
                revisions=[_to_public_bid(r, current_user_id=buyer.id) for r in revs_sorted],
                is_eligible_for_reserve=is_eligible,
                allocation_outcome=outcome,
                order_id=uuid.UUID(str(order_doc["_id"])) if order_doc else None,
                order_status=str(order_doc["status"]) if order_doc else None,
                allocated_quantity_grams=(
                    int(alloc_doc["allocated_quantity_grams"]) if alloc_doc else None
                ),
            )
        )
    return summaries


async def place_or_revise_bid(
    db: AsyncDatabase[dict[str, Any]],
    *,
    auction_id: uuid.UUID,
    buyer: User,
    payload: PlaceBidRequest,
    ip_address: str | None = None,
) -> AuctionDetailResponse:
    """Validate and record an immutable bid revision inside a MongoDB ACID transaction."""
    if buyer.role != UserRole.BUYER or not buyer.is_active:
        raise AppError(
            code="buyer_not_eligible",
            message="Only active buyers can place bids",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    endpoint_key = f"/auctions/{auction_id}/bids"
    request_hash = hashlib.sha256(
        json.dumps(payload.model_dump(mode="json"), sort_keys=True).encode("utf-8")
    ).hexdigest()

    buyer_profile_doc = await db[collections.BUYER_PROFILES].find_one({"user_id": str(buyer.id)})
    buyer_profile = BuyerProfile.from_mongo(buyer_profile_doc)
    if buyer_profile is not None and buyer_profile.reliability_score < 20:
        raise AppError(
            code="buyer_restricted",
            message="Buyer account is temporarily restricted due to low reliability score",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    async def _txn(session: AsyncClientSession) -> AuctionDetailResponse:
        existing_idem_doc = await db[collections.IDEMPOTENCY_RECORDS].find_one(
            {
                "idempotency_key": payload.idempotency_key,
                "actor_user_id": str(buyer.id),
                "endpoint": endpoint_key,
            },
            session=session,
        )
        existing_idem = IdempotencyRecord.from_mongo(existing_idem_doc)
        if existing_idem is not None:
            if existing_idem.request_hash != request_hash:
                raise AppError(
                    code="idempotency_key_conflict",
                    message="Idempotency key was already used with a different bid payload",
                    status_code=status.HTTP_409_CONFLICT,
                )
            return AuctionDetailResponse.model_validate(existing_idem.response_body_json)

        auction_doc = await db[collections.AUCTIONS].find_one(
            {"_id": str(auction_id)}, session=session
        )
        auction = Auction.from_mongo(auction_doc)
        if auction is None:
            raise AppError(
                code="auction_not_found",
                message="Auction not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        listing_doc = await db[collections.PRODUCE_LISTINGS].find_one(
            {"_id": str(auction.listing_id)}, session=session
        )
        listing = ProduceListing.from_mongo(listing_doc)
        if listing is None:
            raise AppError(
                code="listing_not_found",
                message="Produce listing not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        now = utc_now()
        ends_at = _ensure_utc(auction.ends_at)
        hard_close_at = _ensure_utc(auction.hard_close_at)
        spoilage_deadline = _ensure_utc(listing.spoilage_deadline_at)

        if auction.status not in {AuctionStatus.OPEN, AuctionStatus.CLOSING} or now >= ends_at:
            raise AppError(
                code="auction_closed",
                message="Auction is closed or past its bidding deadline",
                status_code=status.HTTP_409_CONFLICT,
            )

        if payload.bid_price_paise_per_kg < auction.min_bid_paise_per_kg:
            raise AppError(
                code="bid_below_reserve",
                message="Bid price must meet or exceed the farmer's reserve price",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        if payload.requested_quantity_grams > listing.available_quantity_grams:
            raise AppError(
                code="quantity_exceeds_available",
                message="Requested quantity exceeds available listing inventory",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        est_collection = _ensure_utc(payload.estimated_collection_at)
        standby_until = _ensure_utc(payload.standby_until)
        if est_collection <= now or est_collection > spoilage_deadline:
            raise AppError(
                code="infeasible_collection_time",
                message="Estimated collection time must be before the listing spoilage deadline",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        if standby_until <= now or standby_until > spoilage_deadline:
            raise AppError(
                code="invalid_standby_deadline",
                message="Standby availability deadline must be before the spoilage deadline",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        active_docs = await db[collections.BID_REVISIONS].find(
            {"auction_id": str(auction.id), "is_active": True},
            session=session,
        ).to_list(length=500)
        active_bids = [
            b for doc in active_docs if (b := BidRevision.from_mongo(doc)) is not None
        ]

        previous_own = next((b for b in active_bids if b.buyer_id == buyer.id), None)
        previous_highest_price = max(
            (b.bid_price_paise_per_kg for b in active_bids),
            default=None,
        )
        competing_full_lot_max = max(
            (
                b.bid_price_paise_per_kg
                for b in active_bids
                if b.buyer_id != buyer.id
                and b.requested_quantity_grams == listing.available_quantity_grams
            ),
            default=None,
        )

        is_full_lot = payload.requested_quantity_grams == listing.available_quantity_grams
        if is_full_lot and competing_full_lot_max is not None:
            required_min = competing_full_lot_max + auction.min_increment_paise_per_kg
            if payload.bid_price_paise_per_kg < required_min:
                raise AppError(
                    code="bid_below_minimum_increment",
                    message=(
                        f"Full-lot bids must exceed the current competing full-lot offer by at "
                        f"least {auction.min_increment_paise_per_kg} paise/kg"
                    ),
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                )

        if previous_own is not None:
            price_improved = (
                payload.bid_price_paise_per_kg
                >= previous_own.bid_price_paise_per_kg + auction.min_increment_paise_per_kg
            )
            partial_qty_improved = (
                not is_full_lot
                and payload.bid_price_paise_per_kg >= previous_own.bid_price_paise_per_kg
                and (
                    payload.requested_quantity_grams > previous_own.requested_quantity_grams
                    or payload.min_acceptable_grams < previous_own.min_acceptable_grams
                )
            )
            if not (price_improved or partial_qty_improved):
                raise AppError(
                    code="bid_must_improve",
                    message="Revised offer must improve price or partial-quantity feasibility",
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                )
            await db[collections.BID_REVISIONS].update_one(
                {"_id": str(previous_own.id)},
                {"$set": {"is_active": False}},
                session=session,
            )

        next_revision = (previous_own.revision_number + 1) if previous_own is not None else 1
        new_bid = BidRevision(
            auction_id=auction.id,
            buyer_id=buyer.id,
            revision_number=next_revision,
            bid_price_paise_per_kg=payload.bid_price_paise_per_kg,
            requested_quantity_grams=payload.requested_quantity_grams,
            min_acceptable_grams=payload.min_acceptable_grams,
            estimated_collection_at=est_collection,
            transport_responsibility=payload.transport_responsibility,
            estimated_transport_cost_paise=payload.estimated_transport_cost_paise,
            standby_until=standby_until,
            idempotency_key=payload.idempotency_key,
            is_active=True,
        )
        await db[collections.BID_REVISIONS].insert_one(new_bid.to_mongo(), session=session)

        qualifying_improvement = (
            previous_highest_price is None
            or payload.bid_price_paise_per_kg
            >= previous_highest_price + auction.min_increment_paise_per_kg
        )
        soft_closed_triggered = False
        in_trigger_window = (ends_at - now) <= timedelta(
            seconds=auction.soft_close_trigger_seconds
        )
        auction_set_fields: dict[str, Any] = {}

        if qualifying_improvement and in_trigger_window:
            remaining_cap = (
                auction.soft_close_max_extension_seconds - auction.soft_close_extended_seconds
            )
            if remaining_cap > 0 and ends_at < hard_close_at:
                max_allowed_end = min(hard_close_at, ends_at + timedelta(seconds=remaining_cap))
                proposed_end = min(
                    ends_at + timedelta(seconds=auction.soft_close_extension_seconds),
                    max_allowed_end,
                )
                if proposed_end > ends_at:
                    added_seconds = int((proposed_end - ends_at).total_seconds())
                    auction_set_fields["ends_at"] = proposed_end
                    auction_set_fields["soft_close_extended_seconds"] = (
                        auction.soft_close_extended_seconds + added_seconds
                    )
                    auction_set_fields["status"] = AuctionStatus.CLOSING.value
                    await reschedule_auction_close_job(
                        db,
                        auction_id=auction.id,
                        new_run_at=proposed_end,
                        session=session,
                    )
                    soft_closed_triggered = True

        updated_auction_doc = await atomic_update_with_version(
            db[collections.AUCTIONS],
            doc_id=auction.id,
            expected_version=auction.version,
            set_fields=auction_set_fields,
            session=session,
        )
        updated_auction = Auction.from_mongo(updated_auction_doc)
        assert updated_auction is not None

        bid_outbox = TransactionalOutboxEvent(
            aggregate_type="auction",
            aggregate_id=updated_auction.id,
            event_type="BID_PLACED",
            payload_json={
                "auction_id": str(updated_auction.id),
                "entity_version": updated_auction.version,
                "buyer_alias": _buyer_alias(buyer.id),
                "bid_price_paise_per_kg": new_bid.bid_price_paise_per_kg,
                "requested_quantity_grams": new_bid.requested_quantity_grams,
                "ends_at": _ensure_utc(updated_auction.ends_at).isoformat(),
                "status": updated_auction.status.value,
            },
        )
        await db[collections.TRANSACTIONAL_OUTBOX_EVENTS].insert_one(
            bid_outbox.to_mongo(), session=session
        )
        if soft_closed_triggered:
            soft_outbox = TransactionalOutboxEvent(
                aggregate_type="auction",
                aggregate_id=updated_auction.id,
                event_type="AUCTION_SOFT_CLOSED",
                payload_json={
                    "auction_id": str(updated_auction.id),
                    "entity_version": updated_auction.version,
                    "ends_at": _ensure_utc(updated_auction.ends_at).isoformat(),
                    "soft_close_extended_seconds": updated_auction.soft_close_extended_seconds,
                },
            )
            await db[collections.TRANSACTIONAL_OUTBOX_EVENTS].insert_one(
                soft_outbox.to_mongo(), session=session
            )

        await record_audit_event(
            db,
            actor_user_id=buyer.id,
            action="BID_REVISION_PLACED",
            resource_type="bid_revision",
            resource_id=str(new_bid.id),
            metadata={
                "auction_id": str(updated_auction.id),
                "revision_number": next_revision,
                "bid_price_paise_per_kg": new_bid.bid_price_paise_per_kg,
                "soft_closed_triggered": soft_closed_triggered,
            },
            ip_address=ip_address,
            session=session,
        )

        detail = await _build_auction_detail(
            db,
            auction=updated_auction,
            listing=listing,
            current_user_id=buyer.id,
            soft_closed_triggered=soft_closed_triggered,
            session=session,
        )

        idem_record = IdempotencyRecord(
            idempotency_key=payload.idempotency_key,
            actor_user_id=buyer.id,
            endpoint=endpoint_key,
            request_hash=request_hash,
            response_status=status.HTTP_201_CREATED,
            response_body_json=detail.model_dump(mode="json"),
        )
        await db[collections.IDEMPOTENCY_RECORDS].insert_one(
            idem_record.to_mongo(), session=session
        )
        return detail

    try:
        return await run_in_transaction(db, _txn)
    except DuplicateKeyError as exc:
        existing_idem_doc = await db[collections.IDEMPOTENCY_RECORDS].find_one(
            {
                "idempotency_key": payload.idempotency_key,
                "actor_user_id": str(buyer.id),
                "endpoint": endpoint_key,
            }
        )
        existing_idem = IdempotencyRecord.from_mongo(existing_idem_doc)
        if existing_idem is not None and existing_idem.request_hash == request_hash:
            return AuctionDetailResponse.model_validate(existing_idem.response_body_json)
        raise AppError(
            code="bid_conflict",
            message="Concurrent bid conflict; please retry",
            status_code=status.HTTP_409_CONFLICT,
        ) from exc
