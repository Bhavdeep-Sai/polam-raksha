import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import status
from pymongo import DESCENDING
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import AppError
from app.db import collections
from app.db.document import atomic_reserve_inventory, atomic_update_with_version
from app.db.mongo import run_in_transaction
from app.modules.allocation.models import Allocation, AllocationRun, AllocationRunStatus
from app.modules.allocation.schemas import (
    AllocationItemResponse,
    AllocationRunResponse,
    RunAllocationRequest,
)
from app.modules.allocation.solver import (
    AllocationInput,
    BuyerOfferInput,
    SolverStatus,
    solve_allocation,
)
from app.modules.auctions.models import Auction, AuctionStatus, BidRevision
from app.modules.auth.dependencies import authorize_farmer_access
from app.modules.auth.service import record_audit_event
from app.modules.listings.models import ListingStatus, ProduceListing
from app.modules.orders.models import Order, OrderStatus
from app.modules.system.models import TransactionalOutboxEvent
from app.modules.users.models import BuyerProfile, User, UserRole
from app.shared.time import utc_now


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _to_run_response(
    run: AllocationRun, allocations: list[Allocation]
) -> AllocationRunResponse:
    return AllocationRunResponse(
        id=run.id,
        auction_id=run.auction_id,
        status=run.status,
        solver_status=run.solver_status,
        algorithm_version=run.algorithm_version,
        strategy=run.strategy,
        gross_revenue_paise=run.gross_revenue_paise,
        transportation_cost_paise=run.transportation_cost_paise,
        estimated_net_revenue_paise=run.estimated_net_revenue_paise,
        unallocated_quantity_grams=run.unallocated_quantity_grams,
        execution_time_ms=run.execution_time_ms,
        is_approved=run.is_approved,
        approved_at=run.approved_at,
        is_rejected=run.is_rejected,
        rejected_at=run.rejected_at,
        rejection_reason=run.rejection_reason,
        explanations=list(run.explanations_json),
        allocations=[
            AllocationItemResponse(
                id=a.id,
                buyer_id=a.buyer_id,
                allocated_quantity_grams=a.allocated_quantity_grams,
                unit_price_paise_per_kg=a.unit_price_paise_per_kg,
                transport_cost_paise=a.transport_cost_paise,
            )
            for a in allocations
        ],
        created_at=run.created_at,
    )


async def _commit_allocation_in_tx(
    db: AsyncDatabase[dict[str, Any]],
    *,
    session: AsyncClientSession,
    run: AllocationRun,
    allocations: list[Allocation],
    listing: ProduceListing,
    auction: Auction,
    actor_user_id: uuid.UUID,
    now: datetime,
    ip_address: str | None = None,
) -> AllocationRun:
    """Revalidate listing inventory and atomically reserve allocated quantities + create Orders."""
    if run.is_rejected:
        raise AppError(
            code="allocation_already_rejected",
            message="Rejected allocation run cannot be approved",
            status_code=status.HTTP_409_CONFLICT,
        )
    if run.is_approved:
        raise AppError(
            code="allocation_already_approved",
            message="Allocation run has already been approved and committed",
            status_code=status.HTTP_409_CONFLICT,
        )

    if not allocations:
        raise AppError(
            code="empty_allocation",
            message="Cannot approve an allocation run with no selected buyers",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    spoilage_deadline = _ensure_utc(listing.spoilage_deadline_at)
    if spoilage_deadline <= now:
        raise AppError(
            code="listing_expired",
            message="Cannot commit allocation after the listing collection deadline",
            status_code=status.HTTP_409_CONFLICT,
        )

    total_allocated = sum(a.allocated_quantity_grams for a in allocations)
    if total_allocated > listing.available_quantity_grams:
        raise AppError(
            code="stale_allocation_inventory",
            message="Available inventory has changed and is insufficient for this allocation run",
            status_code=status.HTTP_409_CONFLICT,
        )

    updated_listing_doc = await atomic_reserve_inventory(
        db,
        listing_id=listing.id,
        reserve_grams=total_allocated,
        session=session,
    )
    new_available = int(updated_listing_doc["available_quantity_grams"])
    new_listing_status = (
        ListingStatus.FULLY_ALLOCATED
        if new_available == 0
        else ListingStatus.PARTIALLY_ALLOCATED
    )
    await db[collections.PRODUCE_LISTINGS].update_one(
        {"_id": str(listing.id)},
        {"$set": {"status": new_listing_status.value, "updated_at": now}},
        session=session,
    )

    new_auction_version = auction.version
    if auction.status in {AuctionStatus.OPEN, AuctionStatus.CLOSING}:
        updated_auction_doc = await atomic_update_with_version(
            db[collections.AUCTIONS],
            doc_id=auction.id,
            expected_version=auction.version,
            set_fields={"status": AuctionStatus.CLOSED.value, "closed_at": now},
            session=session,
        )
        new_auction_version = int(updated_auction_doc["version"])

    orders_to_insert = []
    for alloc in allocations:
        total_amount = round(
            (alloc.allocated_quantity_grams / 1000) * alloc.unit_price_paise_per_kg
        )
        orders_to_insert.append(
            Order(
                allocation_id=alloc.id,
                listing_id=listing.id,
                farmer_id=listing.farmer_id,
                buyer_id=alloc.buyer_id,
                status=OrderStatus.PENDING_CONFIRMATION,
                quantity_grams=alloc.allocated_quantity_grams,
                unit_price_paise_per_kg=alloc.unit_price_paise_per_kg,
                total_amount_paise=total_amount,
                transport_cost_paise=alloc.transport_cost_paise,
                pickup_deadline_at=listing.spoilage_deadline_at,
                is_simulated=listing.is_simulated,
            ).to_mongo()
        )
    if orders_to_insert:
        await db[collections.ORDERS].insert_many(orders_to_insert, session=session)

    await db[collections.ALLOCATION_RUNS].update_one(
        {"_id": str(run.id), "is_approved": False},
        {"$set": {"is_approved": True, "approved_at": now}},
        session=session,
    )
    run.is_approved = True
    run.approved_at = now

    outbox = TransactionalOutboxEvent(
        aggregate_type="auction",
        aggregate_id=auction.id,
        event_type="ALLOCATION_COMMITTED",
        payload_json={
            "auction_id": str(auction.id),
            "allocation_run_id": str(run.id),
            "total_allocated_grams": total_allocated,
            "entity_version": new_auction_version,
        },
    )
    await db[collections.TRANSACTIONAL_OUTBOX_EVENTS].insert_one(
        outbox.to_mongo(), session=session
    )
    await record_audit_event(
        db,
        actor_user_id=actor_user_id,
        acting_as_farmer_id=listing.farmer_id if actor_user_id != listing.farmer_id else None,
        action="ALLOCATION_APPROVED_AND_COMMITTED",
        resource_type="allocation_run",
        resource_id=str(run.id),
        metadata={"total_allocated_grams": total_allocated},
        ip_address=ip_address,
        session=session,
    )
    return run


async def run_allocation_for_auction(
    db: AsyncDatabase[dict[str, Any]],
    *,
    auction_id: uuid.UUID,
    payload: RunAllocationRequest,
    current_user: User,
    ip_address: str | None = None,
) -> AllocationRunResponse:
    """Execute OR-Tools CP-SAT allocation on latest eligible offers and persist snapshot."""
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

    if current_user.role != UserRole.ADMIN:
        await authorize_farmer_access(
            farmer_id=listing.farmer_id, current_user=current_user, db=db
        )

    active_bid_docs = await db[collections.BID_REVISIONS].find(
        {"auction_id": str(auction.id), "is_active": True}
    ).to_list(length=500)
    active_bids = [
        b
        for doc in active_bid_docs
        if (b := BidRevision.from_mongo(doc)) is not None
        and b.bid_price_paise_per_kg >= listing.floor_price_paise_per_kg
    ]

    buyer_ids = [str(b.buyer_id) for b in active_bids]
    profiles_by_buyer: dict[uuid.UUID, BuyerProfile] = {}
    if buyer_ids:
        profile_docs = await db[collections.BUYER_PROFILES].find(
            {"user_id": {"$in": buyer_ids}}
        ).to_list(length=len(buyer_ids))
        for doc in profile_docs:
            p = BuyerProfile.from_mongo(doc)
            if p is not None:
                profiles_by_buyer[p.user_id] = p

    offers: list[BuyerOfferInput] = []
    for bid in active_bids:
        profile = profiles_by_buyer.get(bid.buyer_id)
        reliability = profile.reliability_score if profile else 100
        # Strict farm-gate pricing: buyer transport costs are never deducted from farmer revenue.
        offers.append(
            BuyerOfferInput(
                buyer_id=str(bid.buyer_id),
                unit_price_paise_per_kg=bid.bid_price_paise_per_kg,
                min_quantity_grams=bid.min_acceptable_grams,
                max_quantity_grams=bid.requested_quantity_grams,
                estimated_collection_at=bid.estimated_collection_at,
                farmer_paid_variable_transport_paise_per_kg=0,
                farmer_paid_fixed_pickup_cost_paise=0,
                reliability_score=reliability,
                is_eligible=True,
            )
        )

    committed_grams = listing.reserved_quantity_grams + listing.collected_quantity_grams
    solver_input = AllocationInput(
        available_quantity_grams=listing.available_quantity_grams,
        committed_quantity_grams=committed_grams,
        reserve_price_paise_per_kg=listing.floor_price_paise_per_kg,
        hard_collection_deadline=listing.spoilage_deadline_at,
        strategy=payload.strategy,
        min_net_revenue_paise=payload.min_net_revenue_paise,
        time_limit_seconds=payload.time_limit_seconds,
        offers=offers,
    )

    output = solve_allocation(solver_input)
    now = utc_now()

    run_status = (
        AllocationRunStatus.SOLVED
        if output.solver_status in {SolverStatus.OPTIMAL, SolverStatus.FEASIBLE}
        else AllocationRunStatus.INFEASIBLE
        if output.solver_status == SolverStatus.INFEASIBLE
        else AllocationRunStatus.FAILED
    )

    snapshot: dict[str, Any] = {
        "available_quantity_grams": solver_input.available_quantity_grams,
        "committed_quantity_grams": solver_input.committed_quantity_grams,
        "reserve_price_paise_per_kg": solver_input.reserve_price_paise_per_kg,
        "hard_collection_deadline": _ensure_utc(solver_input.hard_collection_deadline).isoformat(),
        "strategy": solver_input.strategy.value,
        "offer_count": len(offers),
    }

    async def _txn(session: AsyncClientSession) -> tuple[AllocationRun, list[Allocation]]:
        fresh_auction_doc = await db[collections.AUCTIONS].find_one(
            {"_id": str(auction_id)}, session=session
        )
        fresh_auction = Auction.from_mongo(fresh_auction_doc)
        fresh_listing_doc = await db[collections.PRODUCE_LISTINGS].find_one(
            {"_id": str(auction.listing_id)}, session=session
        )
        fresh_listing = ProduceListing.from_mongo(fresh_listing_doc)
        assert fresh_auction is not None and fresh_listing is not None

        run = AllocationRun(
            auction_id=fresh_auction.id,
            status=run_status,
            solver_status=output.solver_status.value,
            algorithm_version=output.algorithm_version,
            strategy=payload.strategy.value,
            input_snapshot_json=snapshot,
            explanations_json=output.explanations,
            gross_revenue_paise=output.gross_revenue_paise,
            transportation_cost_paise=output.transportation_cost_paise,
            estimated_net_revenue_paise=output.estimated_net_revenue_paise,
            unallocated_quantity_grams=output.unallocated_quantity_grams,
            execution_time_ms=output.execution_time_ms,
            objective_value_paise=output.estimated_net_revenue_paise,
            completed_at=now,
        )
        await db[collections.ALLOCATION_RUNS].insert_one(run.to_mongo(), session=session)

        alloc_rows: list[Allocation] = []
        for item in output.selected_buyers:
            alloc = Allocation(
                allocation_run_id=run.id,
                auction_id=fresh_auction.id,
                buyer_id=uuid.UUID(item.buyer_id),
                allocated_quantity_grams=item.allocated_quantity_grams,
                unit_price_paise_per_kg=item.unit_price_paise_per_kg,
                transport_cost_paise=item.transportation_cost_paise,
            )
            alloc_rows.append(alloc)
        if alloc_rows:
            await db[collections.ALLOCATIONS].insert_many(
                [a.to_mongo() for a in alloc_rows], session=session
            )

        if fresh_listing.auto_allocate_approved and alloc_rows:
            await _commit_allocation_in_tx(
                db,
                session=session,
                run=run,
                allocations=alloc_rows,
                listing=fresh_listing,
                auction=fresh_auction,
                actor_user_id=current_user.id,
                now=now,
                ip_address=ip_address,
            )

        return run, alloc_rows

    run, alloc_rows = await run_in_transaction(db, _txn)
    return _to_run_response(run, alloc_rows)


async def reject_allocation_run(
    db: AsyncDatabase[dict[str, Any]],
    *,
    run_id: uuid.UUID,
    current_user: User,
    reason: str | None = None,
    consent_confirmed: bool | None = None,
    ip_address: str | None = None,
) -> AllocationRunResponse:
    """Reject a pending SOLVED allocation proposal while preserving inventory and history."""
    if current_user.role == UserRole.OPERATOR and not consent_confirmed:
        raise AppError(
            code="farmer_consent_required",
            message="Explicit farmer consent is required before operator proposal rejection",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    async def _txn(session: AsyncClientSession) -> tuple[AllocationRun, list[Allocation]]:
        run_doc = await db[collections.ALLOCATION_RUNS].find_one(
            {"_id": str(run_id)}, session=session
        )
        run = AllocationRun.from_mongo(run_doc)
        if run is None:
            raise AppError(
                code="allocation_run_not_found",
                message="Allocation run not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        auction_doc = await db[collections.AUCTIONS].find_one(
            {"_id": str(run.auction_id)}, session=session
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

        await authorize_farmer_access(
            farmer_id=listing.farmer_id, current_user=current_user, db=db
        )

        alloc_docs = await db[collections.ALLOCATIONS].find(
            {"allocation_run_id": str(run.id)}, session=session
        ).to_list(length=500)
        alloc_rows = [
            a for doc in alloc_docs if (a := Allocation.from_mongo(doc)) is not None
        ]

        if run.is_rejected:
            return run, alloc_rows

        if run.is_approved:
            raise AppError(
                code="allocation_already_approved",
                message="Approved allocation run cannot be rejected",
                status_code=status.HTTP_409_CONFLICT,
            )
        if run.status != AllocationRunStatus.SOLVED:
            raise AppError(
                code="invalid_allocation_state",
                message="Only solved pending allocation proposals can be rejected",
                status_code=status.HTTP_409_CONFLICT,
            )

        newer_run = await db[collections.ALLOCATION_RUNS].find_one(
            {"auction_id": str(run.auction_id), "created_at": {"$gt": run.created_at}},
            {"_id": 1},
            session=session,
        )
        if newer_run is not None:
            raise AppError(
                code="stale_allocation_run",
                message="Cannot reject a stale allocation revision; review the latest proposal",
                status_code=status.HTTP_409_CONFLICT,
            )

        now = utc_now()
        if (
            _ensure_utc(listing.spoilage_deadline_at) <= now
            and listing.reserved_quantity_grams == 0
            and listing.collected_quantity_grams == 0
            and listing.status == ListingStatus.ACTIVE
        ):
            await atomic_update_with_version(
                db[collections.PRODUCE_LISTINGS],
                doc_id=listing.id,
                expected_version=listing.version,
                set_fields={"status": ListingStatus.EXPIRED.value},
                session=session,
            )

        clean_reason = reason.strip() if reason else None
        await db[collections.ALLOCATION_RUNS].update_one(
            {"_id": str(run.id), "is_approved": False, "is_rejected": {"$ne": True}},
            {
                "$set": {
                    "is_rejected": True,
                    "rejected_at": now,
                    "rejection_reason": clean_reason,
                }
            },
            session=session,
        )
        run.is_rejected = True
        run.rejected_at = now
        run.rejection_reason = clean_reason

        outbox = TransactionalOutboxEvent(
            aggregate_type="auction",
            aggregate_id=auction.id,
            event_type="ALLOCATION_REJECTED",
            payload_json={
                "auction_id": str(auction.id),
                "allocation_run_id": str(run.id),
                "entity_version": auction.version,
            },
        )
        await db[collections.TRANSACTIONAL_OUTBOX_EVENTS].insert_one(
            outbox.to_mongo(), session=session
        )
        await record_audit_event(
            db,
            actor_user_id=current_user.id,
            acting_as_farmer_id=(
                listing.farmer_id if current_user.role == UserRole.OPERATOR else None
            ),
            action="ALLOCATION_REJECTED",
            resource_type="allocation_run",
            resource_id=str(run.id),
            metadata={
                "reason": clean_reason,
                "consent_confirmed": bool(consent_confirmed)
                if current_user.role == UserRole.OPERATOR
                else True,
            },
            ip_address=ip_address,
            session=session,
        )
        return run, alloc_rows

    run, alloc_rows = await run_in_transaction(db, _txn)
    return _to_run_response(run, alloc_rows)


async def approve_allocation_run(
    db: AsyncDatabase[dict[str, Any]],
    *,
    run_id: uuid.UUID,
    current_user: User,
    consent_confirmed: bool | None = None,
    ip_address: str | None = None,
) -> AllocationRunResponse:
    if current_user.role == UserRole.OPERATOR and consent_confirmed is False:
        raise AppError(
            code="farmer_consent_required",
            message="Explicit farmer consent is required before operator approval",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    async def _txn(session: AsyncClientSession) -> tuple[AllocationRun, list[Allocation]]:
        run_doc = await db[collections.ALLOCATION_RUNS].find_one(
            {"_id": str(run_id)}, session=session
        )
        run = AllocationRun.from_mongo(run_doc)
        if run is None:
            raise AppError(
                code="allocation_run_not_found",
                message="Allocation run not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        auction_doc = await db[collections.AUCTIONS].find_one(
            {"_id": str(run.auction_id)}, session=session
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

        await authorize_farmer_access(
            farmer_id=listing.farmer_id, current_user=current_user, db=db
        )

        alloc_docs = await db[collections.ALLOCATIONS].find(
            {"allocation_run_id": str(run.id)}, session=session
        ).to_list(length=500)
        alloc_rows = [
            a for doc in alloc_docs if (a := Allocation.from_mongo(doc)) is not None
        ]
        await _commit_allocation_in_tx(
            db,
            session=session,
            run=run,
            allocations=alloc_rows,
            listing=listing,
            auction=auction,
            actor_user_id=current_user.id,
            now=utc_now(),
            ip_address=ip_address,
        )
        return run, alloc_rows

    run, alloc_rows = await run_in_transaction(db, _txn)
    return _to_run_response(run, alloc_rows)


async def _hydrate_allocation_runs(
    db: AsyncDatabase[dict[str, Any]], runs: list[AllocationRun]
) -> list[AllocationRunResponse]:
    if not runs:
        return []
    run_ids = [str(r.id) for r in runs]
    alloc_docs = await db[collections.ALLOCATIONS].find(
        {"allocation_run_id": {"$in": run_ids}}
    ).to_list(length=1000)
    by_run: dict[uuid.UUID, list[Allocation]] = {r.id: [] for r in runs}
    for doc in alloc_docs:
        alloc = Allocation.from_mongo(doc)
        if alloc is not None and alloc.allocation_run_id in by_run:
            by_run[alloc.allocation_run_id].append(alloc)
    return [_to_run_response(run, by_run[run.id]) for run in runs]


async def list_runs_for_auction(
    db: AsyncDatabase[dict[str, Any]],
    *,
    auction_id: uuid.UUID,
) -> list[AllocationRunResponse]:
    docs = await (
        db[collections.ALLOCATION_RUNS]
        .find({"auction_id": str(auction_id)})
        .sort("created_at", DESCENDING)
        .to_list(length=100)
    )
    runs = [r for doc in docs if (r := AllocationRun.from_mongo(doc)) is not None]
    return await _hydrate_allocation_runs(db, runs)


async def list_all_allocation_runs(
    db: AsyncDatabase[dict[str, Any]], *, limit: int = 30
) -> list[AllocationRunResponse]:
    docs = await (
        db[collections.ALLOCATION_RUNS]
        .find({})
        .sort("created_at", DESCENDING)
        .limit(limit)
        .to_list(length=limit)
    )
    runs = [r for doc in docs if (r := AllocationRun.from_mongo(doc)) is not None]
    return await _hydrate_allocation_runs(db, runs)
