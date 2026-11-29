import logging
import os
import socket
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from pymongo import ASCENDING, ReturnDocument
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.db import collections
from app.db.document import atomic_release_inventory, atomic_update_with_version
from app.db.mongo import run_in_transaction
from app.modules.allocation.models import AllocationRun
from app.modules.allocation.schemas import RunAllocationRequest
from app.modules.allocation.service import approve_allocation_run, run_allocation_for_auction
from app.modules.allocation.solver import AllocationStrategy
from app.modules.auctions.models import Auction, AuctionStatus
from app.modules.listings.models import ListingStatus, ProduceListing
from app.modules.notifications.service import emit_notification_outbox, process_notification_outbox
from app.modules.orders.models import Order, OrderStatus
from app.modules.orders.recovery import recover_released_inventory
from app.modules.reliability.models import BuyerReliabilityEvent
from app.modules.system.models import ScheduledJob, TransactionalOutboxEvent
from app.modules.users.models import BuyerProfile, User
from app.shared.time import utc_now

logger = logging.getLogger(__name__)

MAX_JOB_ATTEMPTS = 5
JOB_LEASE_SECONDS = 60


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


async def enqueue_job(
    db: AsyncDatabase[dict[str, Any]],
    *,
    job_type: str,
    payload: dict[str, Any],
    run_at: datetime,
    idempotency_key: str | None = None,
    session: AsyncClientSession | None = None,
) -> ScheduledJob:
    """Persist a scheduled job in MongoDB, idempotently when idempotency_key is provided."""
    if idempotency_key:
        existing_doc = await db[collections.SCHEDULED_JOBS].find_one(
            {"idempotency_key": idempotency_key}, session=session
        )
        existing = ScheduledJob.from_mongo(existing_doc)
        if existing is not None:
            return existing

    job = ScheduledJob(
        job_type=job_type,
        payload_json=payload,
        run_at=_ensure_utc(run_at),
        status="PENDING",
        attempts=0,
        idempotency_key=idempotency_key,
    )
    try:
        await db[collections.SCHEDULED_JOBS].insert_one(job.to_mongo(), session=session)
    except DuplicateKeyError:
        if idempotency_key:
            existing_doc = await db[collections.SCHEDULED_JOBS].find_one(
                {"idempotency_key": idempotency_key}, session=session
            )
            existing = ScheduledJob.from_mongo(existing_doc)
            if existing is not None:
                return existing
        raise
    return job


async def reschedule_auction_close_job(
    db: AsyncDatabase[dict[str, Any]],
    *,
    auction_id: uuid.UUID,
    new_run_at: datetime,
    session: AsyncClientSession | None = None,
) -> None:
    """Update pending AUCTION_CLOSE job run_at after a soft-close extension."""
    target_id = str(auction_id)
    now = utc_now()
    updated = await db[collections.SCHEDULED_JOBS].find_one_and_update(
        {
            "job_type": "AUCTION_CLOSE",
            "status": "PENDING",
            "payload_json.auction_id": target_id,
        },
        {"$set": {"run_at": _ensure_utc(new_run_at), "updated_at": now}},
        return_document=ReturnDocument.AFTER,
        session=session,
    )
    if updated is None:
        await enqueue_job(
            db,
            job_type="AUCTION_CLOSE",
            payload={"auction_id": target_id},
            run_at=new_run_at,
            idempotency_key=f"auction_close:{target_id}:{int(new_run_at.timestamp())}",
            session=session,
        )


async def close_auction_idempotent(
    db: AsyncDatabase[dict[str, Any]],
    *,
    auction_id: uuid.UUID,
    now: datetime,
) -> bool:
    """Idempotently close an auction if still open and past ends_at inside a transaction."""

    async def _txn(session: AsyncClientSession) -> bool:
        auction_doc = await db[collections.AUCTIONS].find_one(
            {"_id": str(auction_id)}, session=session
        )
        auction = Auction.from_mongo(auction_doc)
        if auction is None:
            return False

        if auction.status not in {AuctionStatus.OPEN, AuctionStatus.CLOSING}:
            return False

        ends_at = _ensure_utc(auction.ends_at)
        if _ensure_utc(now) < ends_at:
            return False

        updated_doc = await atomic_update_with_version(
            db[collections.AUCTIONS],
            doc_id=auction.id,
            expected_version=auction.version,
            set_fields={"status": AuctionStatus.CLOSED.value, "closed_at": _ensure_utc(now)},
            session=session,
        )
        new_version = int(updated_doc["version"])

        outbox = TransactionalOutboxEvent(
            aggregate_type="auction",
            aggregate_id=auction.id,
            event_type="AUCTION_CLOSED",
            payload_json={
                "auction_id": str(auction.id),
                "entity_version": new_version,
                "status": AuctionStatus.CLOSED.value,
                "closed_at": _ensure_utc(now).isoformat(),
            },
        )
        await db[collections.TRANSACTIONAL_OUTBOX_EVENTS].insert_one(
            outbox.to_mongo(), session=session
        )
        await enqueue_job(
            db,
            job_type="APPROVAL_DEADLINE",
            payload={"auction_id": str(auction.id)},
            run_at=_ensure_utc(now) + timedelta(minutes=30),
            idempotency_key=f"approval_deadline:{auction.id}",
            session=session,
        )
        return True

    return await run_in_transaction(db, _txn)


async def _handle_auction_close(
    db: AsyncDatabase[dict[str, Any]], *, auction_id: uuid.UUID, now: datetime
) -> None:
    closed = await close_auction_idempotent(db, auction_id=auction_id, now=now)
    if not closed:
        return

    existing_run = await db[collections.ALLOCATION_RUNS].find_one(
        {"auction_id": str(auction_id)}, {"_id": 1}
    )
    if existing_run is not None:
        return

    auction_doc = await db[collections.AUCTIONS].find_one({"_id": str(auction_id)})
    auction = Auction.from_mongo(auction_doc)
    if auction is None:
        return
    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one(
        {"_id": str(auction.listing_id)}
    )
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None:
        return
    farmer_doc = await db[collections.USERS].find_one({"_id": str(listing.farmer_id)})
    farmer = User.from_mongo(farmer_doc)
    if farmer is None:
        return

    run_resp = await run_allocation_for_auction(
        db,
        auction_id=auction.id,
        payload=RunAllocationRequest(strategy=AllocationStrategy.REVENUE_FIRST),
        current_user=farmer,
    )
    if not run_resp.allocations:
        await emit_notification_outbox(
            db,
            event_id=f"auction-no-bids-{auction.id}",
            event_type="AUCTION_CLOSED_NO_ALLOCATION",
            recipient_user_ids=[listing.farmer_id],
            title="Auction Closed With No Matching Bids",
            body="No eligible buyer offers matched your minimum price and quantity.",
            metadata={"auction_id": str(auction.id), "listing_id": str(listing.id)},
        )
        return

    if listing.auto_allocate_approved:
        if not run_resp.is_approved:
            await approve_allocation_run(db, run_id=run_resp.id, current_user=farmer)
        order_docs = await db[collections.ORDERS].find(
            {"listing_id": str(listing.id), "status": OrderStatus.PENDING_CONFIRMATION.value}
        ).to_list(length=50)
        buyer_ids: list[uuid.UUID] = []
        confirm_deadline = min(
            _ensure_utc(now) + timedelta(minutes=30),
            _ensure_utc(listing.spoilage_deadline_at),
        )
        for od in order_docs:
            buyer_ids.append(uuid.UUID(od["buyer_id"]))
            await enqueue_job(
                db,
                job_type="BUYER_CONFIRMATION_TIMEOUT",
                payload={"order_id": od["_id"]},
                run_at=confirm_deadline,
                idempotency_key=f"buyer_confirm_timeout:{od['_id']}",
            )
        await emit_notification_outbox(
            db,
            event_id=f"auction-auto-allocated-{auction.id}",
            event_type="ALLOCATION_COMMITTED",
            recipient_user_ids=[listing.farmer_id, *buyer_ids],
            title="Auction Closed & Auto-Allocated",
            body="Winning buyer orders created and awaiting buyer pickup confirmation.",
            metadata={"auction_id": str(auction.id), "allocation_run_id": str(run_resp.id)},
        )
    else:
        await emit_notification_outbox(
            db,
            event_id=f"auction-approval-needed-{auction.id}",
            event_type="APPROVAL_REQUIRED",
            recipient_user_ids=[listing.farmer_id],
            title="Auction Closed — Approve Buyer Offers",
            body=(
                f"Found {len(run_resp.allocations)} buyer match(es) worth "
                f"INR {run_resp.gross_revenue_paise / 100:.2f}. Please review and approve."
            ),
            metadata={"auction_id": str(auction.id), "allocation_run_id": str(run_resp.id)},
        )


async def _handle_approval_deadline(
    db: AsyncDatabase[dict[str, Any]], *, auction_id: uuid.UUID, now: datetime
) -> None:
    approved = await db[collections.ALLOCATION_RUNS].find_one(
        {"auction_id": str(auction_id), "is_approved": True}, {"_id": 1}
    )
    if approved is not None:
        return
    latest_doc = await db[collections.ALLOCATION_RUNS].find_one(
        {"auction_id": str(auction_id)}, sort=[("created_at", -1)]
    )
    run = AllocationRun.from_mongo(latest_doc)
    if run is None:
        return
    auction_doc = await db[collections.AUCTIONS].find_one({"_id": str(auction_id)})
    auction = Auction.from_mongo(auction_doc)
    if auction is None:
        return
    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one(
        {"_id": str(auction.listing_id)}
    )
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None or _ensure_utc(listing.spoilage_deadline_at) <= now:
        return
    await emit_notification_outbox(
        db,
        event_id=f"approval-reminder-{auction.id}",
        event_type="APPROVAL_DEADLINE_REMINDER",
        recipient_user_ids=[listing.farmer_id],
        title="Action Needed: Approve Produce Offers",
        body="Your harvest offers are still awaiting approval before the pickup window closes.",
        metadata={"auction_id": str(auction.id), "allocation_run_id": str(run.id)},
    )


async def _handle_buyer_confirmation_timeout(
    db: AsyncDatabase[dict[str, Any]], *, order_id: uuid.UUID, now: datetime
) -> None:
    order_doc = await db[collections.ORDERS].find_one({"_id": str(order_id)})
    order = Order.from_mongo(order_doc)
    if order is None or order.status != OrderStatus.PENDING_CONFIRMATION:
        return

    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one({"_id": str(order.listing_id)})
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None:
        return

    async def _expire_tx(session: AsyncClientSession) -> None:
        await atomic_update_with_version(
            db[collections.ORDERS],
            doc_id=order.id,
            expected_version=order.version,
            set_fields={
                "status": OrderStatus.EXPIRED.value,
                "cancellation_reason": "Buyer confirmation timeout",
                "updated_at": now,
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
            reason="Buyer failed to confirm order before confirmation deadline",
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
            title="Order Confirmation Timed Out",
            body=(
                f"{order.quantity_grams / 1000:.1f} kg order expired due to no buyer confirmation "
                "and was released for standby recovery."
            ),
            metadata={"order_id": str(order.id), "listing_id": str(listing.id)},
            session=session,
        )

    await run_in_transaction(db, _expire_tx)

    await recover_released_inventory(
        db,
        listing_id=listing.id,
        cancelled_order_id=order.id,
        cancelling_buyer_id=order.buyer_id,
        released_grams=order.quantity_grams,
        actor_user_id=listing.farmer_id,
        now=now,
        auto_approve=listing.auto_allocate_approved,
        is_simulated=order.is_simulated,
    )


async def _handle_collection_deadline(
    db: AsyncDatabase[dict[str, Any]], *, listing_id: uuid.UUID, now: datetime
) -> None:
    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one({"_id": str(listing_id)})
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None or _ensure_utc(listing.spoilage_deadline_at) > now:
        return

    open_orders = await db[collections.ORDERS].find(
        {
            "listing_id": str(listing.id),
            "status": {
                "$in": [
                    OrderStatus.PENDING_CONFIRMATION.value,
                    OrderStatus.CONFIRMED.value,
                    OrderStatus.RECOVERED.value,
                ]
            },
        }
    ).to_list(length=100)

    for od in open_orders:
        order = Order.from_mongo(od)
        if order is None:
            continue
        await atomic_update_with_version(
            db[collections.ORDERS],
            doc_id=order.id,
            expected_version=order.version,
            set_fields={
                "status": OrderStatus.EXPIRED.value,
                "cancellation_reason": "Collection deadline passed",
                "updated_at": now,
            },
        )
        await atomic_release_inventory(
            db, listing_id=listing.id, release_grams=order.quantity_grams
        )

    if listing.status not in {
        ListingStatus.COMPLETED,
        ListingStatus.CANCELLED,
        ListingStatus.EXPIRED,
    }:
        await db[collections.PRODUCE_LISTINGS].update_one(
            {"_id": str(listing.id)},
            {"$set": {"status": ListingStatus.EXPIRED.value, "updated_at": now}},
        )
        await emit_notification_outbox(
            db,
            event_id=f"collection-deadline-{listing.id}",
            event_type="COLLECTION_DEADLINE_REACHED",
            recipient_user_ids=[listing.farmer_id],
            title="Produce Collection Window Closed",
            body="The collection deadline for your produce listing has been reached.",
            metadata={"listing_id": str(listing.id)},
        )


async def _handle_job(
    db: AsyncDatabase[dict[str, Any]], job: ScheduledJob, now: datetime
) -> None:
    if job.job_type == "AUCTION_CLOSE":
        raw_id = job.payload_json.get("auction_id")
        if raw_id:
            await _handle_auction_close(db, auction_id=uuid.UUID(str(raw_id)), now=now)
        return

    if job.job_type == "APPROVAL_DEADLINE":
        raw_id = job.payload_json.get("auction_id")
        if raw_id:
            await _handle_approval_deadline(db, auction_id=uuid.UUID(str(raw_id)), now=now)
        return

    if job.job_type == "BUYER_CONFIRMATION_TIMEOUT":
        raw_order_id = job.payload_json.get("order_id")
        if raw_order_id:
            await _handle_buyer_confirmation_timeout(
                db, order_id=uuid.UUID(str(raw_order_id)), now=now
            )
        return

    if job.job_type == "COLLECTION_DEADLINE":
        raw_listing_id = job.payload_json.get("listing_id")
        if raw_listing_id:
            await _handle_collection_deadline(
                db, listing_id=uuid.UUID(str(raw_listing_id)), now=now
            )
        return

    if job.job_type == "RECOVERY_PROCESS":
        await recover_released_inventory(
            db,
            listing_id=uuid.UUID(str(job.payload_json["listing_id"])),
            auction_id=(
                uuid.UUID(str(job.payload_json["auction_id"]))
                if job.payload_json.get("auction_id")
                else None
            ),
            cancelled_order_id=uuid.UUID(str(job.payload_json["cancelled_order_id"])),
            cancelling_buyer_id=uuid.UUID(str(job.payload_json["cancelling_buyer_id"])),
            released_grams=int(job.payload_json["released_grams"]),
            actor_user_id=uuid.UUID(str(job.payload_json["actor_user_id"])),
            now=now,
            auto_approve=bool(job.payload_json.get("auto_approve", False)),
            is_simulated=bool(job.payload_json.get("is_simulated", False)),
        )
        return

    logger.warning("Unknown scheduled job type: %s", job.job_type)


async def _claim_next_due_job(
    db: AsyncDatabase[dict[str, Any]],
    *,
    current_time: datetime,
    lease_owner: str,
) -> ScheduledJob | None:
    """Atomically claim a due PENDING job or an expired RUNNING lease."""
    lease_until = current_time + timedelta(seconds=JOB_LEASE_SECONDS)
    doc = await db[collections.SCHEDULED_JOBS].find_one_and_update(
        {
            "$or": [
                {"status": "PENDING", "run_at": {"$lte": current_time}},
                {"status": "RUNNING", "lease_expires_at": {"$lte": current_time}},
            ]
        },
        {
            "$set": {
                "status": "RUNNING",
                "lease_owner": lease_owner,
                "lease_expires_at": lease_until,
                "updated_at": current_time,
            },
            "$inc": {"attempts": 1, "version": 1},
        },
        sort=[("run_at", ASCENDING)],
        return_document=ReturnDocument.AFTER,
    )
    return ScheduledJob.from_mongo(doc)


async def process_due_jobs(
    db: AsyncDatabase[dict[str, Any]],
    *,
    now: datetime | None = None,
    batch_size: int = 20,
    worker_id: str | None = None,
) -> int:
    """Claim and execute due scheduled jobs safely with atomic leasing and retries."""
    current_time = _ensure_utc(now or utc_now())
    lease_owner = worker_id or f"{socket.gethostname()}-{os.getpid()}"
    processed = 0

    for _ in range(batch_size):
        job = await _claim_next_due_job(
            db, current_time=current_time, lease_owner=lease_owner
        )
        if job is None:
            break

        try:
            await _handle_job(db, job, current_time)
            await db[collections.SCHEDULED_JOBS].update_one(
                {"_id": str(job.id), "lease_owner": lease_owner},
                {
                    "$set": {
                        "status": "COMPLETED",
                        "lease_owner": None,
                        "lease_expires_at": None,
                        "updated_at": utc_now(),
                    }
                },
            )
            processed += 1
        except Exception as exc:
            logger.exception("Scheduled job %s failed: %s", job.id, exc)
            next_status = "FAILED" if job.attempts >= MAX_JOB_ATTEMPTS else "PENDING"
            next_run_at = (
                job.run_at
                if next_status == "FAILED"
                else current_time + timedelta(seconds=30 * job.attempts)
            )
            await db[collections.SCHEDULED_JOBS].update_one(
                {"_id": str(job.id)},
                {
                    "$set": {
                        "status": next_status,
                        "last_error": str(exc),
                        "run_at": next_run_at,
                        "lease_owner": None,
                        "lease_expires_at": None,
                        "updated_at": utc_now(),
                    }
                },
            )

    await process_notification_outbox(db, now=current_time)
    return processed
