import uuid
from datetime import UTC, timedelta
from typing import Any

from fastapi import status
from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import hash_secret
from app.db import collections
from app.modules.allocation.schemas import RunAllocationRequest
from app.modules.allocation.service import approve_allocation_run, run_allocation_for_auction
from app.modules.allocation.solver import AllocationStrategy
from app.modules.auctions.models import Auction, AuctionStatus
from app.modules.auctions.schemas import PlaceBidRequest
from app.modules.auctions.service import place_or_revise_bid
from app.modules.auth.service import record_audit_event
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.notifications.service import process_notification_outbox
from app.modules.orders.models import Order, OrderStatus
from app.modules.orders.recovery import recover_released_inventory
from app.modules.orders.schemas import CancelOrderRequest, CollectOrderRequest
from app.modules.orders.service import cancel_order, collect_order
from app.modules.users.models import BuyerProfile, FarmerProfile, User, UserRole
from app.shared.time import utc_now
from app.workers.jobs import close_auction_idempotent


def ensure_demo_mode(settings: Settings) -> None:
    if settings.app_env == "production" or not settings.demo_mode_enabled:
        raise AppError(
            code="demo_mode_disabled",
            message=(
                "Demo controls are only available when DEMO_MODE_ENABLED=true outside production"
            ),
            status_code=status.HTTP_403_FORBIDDEN,
        )


async def _record_demo_audit(
    db: AsyncDatabase[dict[str, Any]],
    *,
    admin: User,
    action: str,
    resource_id: str,
    detail: str,
) -> None:
    await record_audit_event(
        db,
        actor_user_id=admin.id,
        action=action,
        resource_type="demo_scenario",
        resource_id=resource_id,
        metadata={"detail": detail, "demo_mode": True},
    )


async def _ensure_demo_actors(
    db: AsyncDatabase[dict[str, Any]],
) -> tuple[User, list[User], CropCatalog]:
    crop_doc = await db[collections.CROP_CATALOG].find_one({"code": "TOMATO"})
    crop = CropCatalog.from_mongo(crop_doc)
    if crop is None:
        crop = CropCatalog(
            code="TOMATO",
            name_en="Tomato",
            name_te="టమాటా",
            default_shelf_life_hours=48,
        )
        await db[collections.CROP_CATALOG].insert_one(crop.to_mongo())

    farmer_doc = await db[collections.USERS].find_one(
        {"email": "demo.farmer1@polamraksha.local"}
    )
    farmer = User.from_mongo(farmer_doc)
    if farmer is None:
        farmer = User(
            email="demo.farmer1@polamraksha.local",
            phone_number="+919000000001",
            full_name="రామయ్య (Demo Farmer 1)",
            preferred_language="te",
            role=UserRole.FARMER,
            password_hash=hash_secret("DemoFarmer#2026"),
            pin_hash=hash_secret("1234"),
            is_phone_verified=True,
        )
        await db[collections.USERS].insert_one(farmer.to_mongo())
        profile = FarmerProfile(
            user_id=farmer.id,
            village="Tadikonda",
            mandal="Tadikonda",
            district="Guntur",
            exact_pickup_address="[SIMULATED] Plot 14, Tadikonda Road, Guntur",
            approx_latitude=16.42,
            approx_longitude=80.45,
        )
        await db[collections.FARMER_PROFILES].insert_one(profile.to_mongo())

    buyers: list[User] = []
    for idx, (email, phone, name, bname) in enumerate(
        [
            ("demo.buyer1@polamraksha.local", "+919000000011", "Demo Buyer 1", "Guntur Fresh"),
            ("demo.buyer2@polamraksha.local", "+919000000012", "Demo Buyer 2", "Vijayawada Mart"),
            ("demo.buyer3@polamraksha.local", "+919000000013", "Demo Buyer 3", "Tenali Traders"),
        ],
        start=1,
    ):
        buyer_doc = await db[collections.USERS].find_one({"email": email})
        buyer = User.from_mongo(buyer_doc)
        if buyer is None:
            buyer = User(
                email=email,
                phone_number=phone,
                full_name=name,
                preferred_language="en",
                role=UserRole.BUYER,
                password_hash=hash_secret("DemoBuyer#2026"),
                is_phone_verified=True,
            )
            await db[collections.USERS].insert_one(buyer.to_mongo())
            bp = BuyerProfile(
                user_id=buyer.id,
                business_name=bname,
                district="Guntur",
                verification_status="VERIFIED",
                reliability_score=95 - idx * 3,
            )
            await db[collections.BUYER_PROFILES].insert_one(bp.to_mongo())
        buyers.append(buyer)

    return farmer, buyers, crop


async def start_demo_scenario(
    db: AsyncDatabase[dict[str, Any]], *, admin: User, settings: Settings
) -> dict[str, object]:
    """Create a 300 kg Tomato demo listing with accelerated auction duration."""
    now = utc_now()
    farmer, _buyers, crop = await _ensure_demo_actors(db)
    duration_sec = settings.demo_auction_duration_seconds

    listing = ProduceListing(
        farmer_id=farmer.id,
        created_by_user_id=farmer.id,
        crop_id=crop.id,
        status=ListingStatus.ACTIVE,
        total_quantity_grams=300_000,
        available_quantity_grams=300_000,
        reserved_quantity_grams=0,
        collected_quantity_grams=0,
        floor_price_paise_per_kg=2000,
        harvested_at=now - timedelta(hours=1),
        spoilage_deadline_at=now + timedelta(hours=12),
        approx_location_label="[DEMO] Tadikonda Mandal, Guntur",
        approx_latitude=16.42,
        approx_longitude=80.45,
        exact_pickup_address="[SIMULATED] Plot 14, Tadikonda Road, Guntur",
        exact_latitude=16.4167,
        exact_longitude=80.4512,
        urgency_option="WITHIN_12H",
        is_simulated=True,
    )
    await db[collections.PRODUCE_LISTINGS].insert_one(listing.to_mongo())

    auction = Auction(
        listing_id=listing.id,
        status=AuctionStatus.OPEN,
        min_bid_paise_per_kg=2000,
        min_increment_paise_per_kg=50,
        starts_at=now,
        ends_at=now + timedelta(seconds=duration_sec),
        hard_close_at=now + timedelta(seconds=duration_sec + 60),
    )
    await db[collections.AUCTIONS].insert_one(auction.to_mongo())

    await _record_demo_audit(
        db,
        admin=admin,
        action="DEMO_SCENARIO_STARTED",
        resource_id=str(listing.id),
        detail=f"Started 300 kg Tomato demo listing with {duration_sec}s auction",
    )
    return {
        "listing_id": str(listing.id),
        "auction_id": str(auction.id),
        "quantity_grams": listing.total_quantity_grams,
        "ends_at": auction.ends_at.isoformat(),
    }


async def simulate_demo_bids(
    db: AsyncDatabase[dict[str, Any]], *, admin: User, auction_id: uuid.UUID
) -> dict[str, object]:
    """Submit competitive offers from 3 demo buyers + 1 bid increase via domain service."""
    now = utc_now()
    _farmer, buyers, _crop = await _ensure_demo_actors(db)

    specs = [
        (buyers[0], 2200, 150_000, 50_000, f"demo-b1-r1-{auction_id}"),
        (buyers[1], 2400, 150_000, 50_000, f"demo-b2-r1-{auction_id}"),
        (buyers[2], 2150, 120_000, 40_000, f"demo-b3-r1-{auction_id}"),
        (buyers[0], 2500, 180_000, 50_000, f"demo-b1-r2-{auction_id}"),
    ]
    for buyer, price, max_g, min_g, idem in specs:
        await place_or_revise_bid(
            db,
            auction_id=auction_id,
            buyer=buyer,
            payload=PlaceBidRequest(
                bid_price_paise_per_kg=price,
                requested_quantity_grams=max_g,
                min_acceptable_grams=min_g,
                estimated_collection_at=now + timedelta(hours=3),
                transport_responsibility="BUYER_PICKUP",
                estimated_transport_cost_paise=0,
                standby_until=now + timedelta(hours=8),
                idempotency_key=idem,
            ),
        )

    await _record_demo_audit(
        db,
        admin=admin,
        action="DEMO_BIDS_SIMULATED",
        resource_id=str(auction_id),
        detail="Simulated 3 buyers + 1 competitive bid increase",
    )
    return {"auction_id": str(auction_id), "bids_placed": len(specs)}


async def advance_demo_auction_and_allocate(
    db: AsyncDatabase[dict[str, Any]], *, admin: User, auction_id: uuid.UUID
) -> dict[str, object]:
    """Close demo auction at accelerated deadline, run CP-SAT allocation, and approve."""
    auction_doc = await db[collections.AUCTIONS].find_one({"_id": str(auction_id)})
    auction = Auction.from_mongo(auction_doc)
    if auction is None:
        raise AppError(
            code="auction_not_found",
            message="Demo auction not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    now = utc_now()
    if auction.status in {AuctionStatus.OPEN, AuctionStatus.CLOSING}:
        ends_at = (
            auction.ends_at.replace(tzinfo=UTC)
            if auction.ends_at.tzinfo is None
            else auction.ends_at
        )
        close_time = max(now, ends_at + timedelta(seconds=1))
        await close_auction_idempotent(db, auction_id=auction.id, now=close_time)

    farmer_doc = await db[collections.USERS].find_one(
        {"email": "demo.farmer1@polamraksha.local"}
    )
    farmer = User.from_mongo(farmer_doc)
    if farmer is None:
        raise AppError(code="demo_farmer_missing", message="Demo farmer missing", status_code=404)

    run_resp = await run_allocation_for_auction(
        db,
        auction_id=auction.id,
        payload=RunAllocationRequest(strategy=AllocationStrategy.REVENUE_FIRST),
        current_user=farmer,
    )
    approved_resp = await approve_allocation_run(db, run_id=run_resp.id, current_user=farmer)

    res = await db[collections.ORDERS].update_many(
        {"listing_id": str(auction.listing_id)},
        {"$set": {"is_simulated": True, "status": OrderStatus.CONFIRMED.value, "updated_at": now}},
    )

    await _record_demo_audit(
        db,
        admin=admin,
        action="DEMO_AUCTION_ALLOCATED",
        resource_id=str(auction.id),
        detail=(
            f"Closed auction, ran CP-SAT ({approved_resp.solver_status}), "
            f"confirmed {res.modified_count} orders"
        ),
    )
    return {
        "auction_id": str(auction.id),
        "allocation_run_id": str(approved_resp.id),
        "solver_status": approved_resp.solver_status,
        "orders_created": res.modified_count,
    }


async def simulate_demo_cancellation_and_recovery(
    db: AsyncDatabase[dict[str, Any]], *, admin: User, auction_id: uuid.UUID
) -> dict[str, object]:
    """Cancel one confirmed demo order, release only its qty, and re-allocate standby buyer."""
    auction_doc = await db[collections.AUCTIONS].find_one({"_id": str(auction_id)})
    auction = Auction.from_mongo(auction_doc)
    if auction is None:
        raise AppError(code="auction_not_found", message="Auction not found", status_code=404)
    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one(
        {"_id": str(auction.listing_id)}
    )
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None:
        raise AppError(code="listing_not_found", message="Listing not found", status_code=404)

    order_docs = await (
        db[collections.ORDERS]
        .find({"listing_id": str(listing.id), "status": OrderStatus.CONFIRMED.value})
        .sort("quantity_grams", ASCENDING)
        .to_list(length=50)
    )
    orders = [o for d in order_docs if (o := Order.from_mongo(d)) is not None]
    if not orders:
        raise AppError(
            code="no_confirmed_demo_orders",
            message="No confirmed demo orders to cancel",
            status_code=400,
        )

    cancelled_order = orders[0]
    cancelled_qty = cancelled_order.quantity_grams

    await cancel_order(
        db,
        order_id=cancelled_order.id,
        payload=CancelOrderRequest(
            reason="Simulated buyer cancellation for recovery demonstration"
        ),
        current_user=admin,
        trigger_recovery=False,
    )

    outcome = await recover_released_inventory(
        db,
        listing_id=listing.id,
        auction_id=auction.id,
        cancelled_order_id=cancelled_order.id,
        cancelling_buyer_id=cancelled_order.buyer_id,
        released_grams=cancelled_qty,
        actor_user_id=admin.id,
        now=utc_now(),
        auto_approve=True,
        is_simulated=True,
    )
    await process_notification_outbox(db)
    recovered_orders = len(outcome.recovered_order_ids)

    await _record_demo_audit(
        db,
        admin=admin,
        action="DEMO_RECOVERY_EXECUTED",
        resource_id=str(cancelled_order.id),
        detail=f"Released {cancelled_qty}g and created {recovered_orders} recovery order(s)",
    )
    return {
        "cancelled_order_id": str(cancelled_order.id),
        "released_grams": cancelled_qty,
        "recovered_orders": recovered_orders,
    }


async def record_demo_collection(
    db: AsyncDatabase[dict[str, Any]], *, admin: User, auction_id: uuid.UUID
) -> dict[str, object]:
    """Record collection on confirmed/recovered demo orders so analytics update."""
    auction_doc = await db[collections.AUCTIONS].find_one({"_id": str(auction_id)})
    auction = Auction.from_mongo(auction_doc)
    if auction is None:
        raise AppError(code="auction_not_found", message="Auction not found", status_code=404)
    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one(
        {"_id": str(auction.listing_id)}
    )
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None:
        raise AppError(code="listing_not_found", message="Listing not found", status_code=404)

    order_docs = await db[collections.ORDERS].find(
        {
            "listing_id": str(listing.id),
            "status": {"$in": [OrderStatus.CONFIRMED.value, OrderStatus.RECOVERED.value]},
        }
    ).to_list(length=100)
    orders = [o for d in order_docs if (o := Order.from_mongo(d)) is not None]

    collected_total = 0
    for o in orders:
        await collect_order(
            db,
            order_id=o.id,
            payload=CollectOrderRequest(
                collected_quantity_grams=o.quantity_grams,
                notes="[SIMULATED] Demo collection recorded",
            ),
            current_user=admin,
        )
        collected_total += o.quantity_grams

    await _record_demo_audit(
        db,
        admin=admin,
        action="DEMO_COLLECTION_RECORDED",
        resource_id=str(listing.id),
        detail=f"Recorded {collected_total}g collected across {len(orders)} orders",
    )
    return {"listing_id": str(listing.id), "collected_grams": collected_total}


async def reset_demo_only_data(
    db: AsyncDatabase[dict[str, Any]], *, admin: User
) -> dict[str, object]:
    """Safely delete ONLY is_simulated=True demo records; never touch production data."""
    sim_listing_docs = await db[collections.PRODUCE_LISTINGS].find(
        {"is_simulated": True}, {"_id": 1}
    ).to_list(length=5000)
    sim_listing_ids = [d["_id"] for d in sim_listing_docs]

    if sim_listing_ids:
        sim_order_docs = await db[collections.ORDERS].find(
            {"listing_id": {"$in": sim_listing_ids}}, {"_id": 1}
        ).to_list(length=10000)
        sim_order_ids = [d["_id"] for d in sim_order_docs]
        if sim_order_ids:
            await db[collections.COLLECTION_RECORDS].delete_many(
                {"order_id": {"$in": sim_order_ids}}
            )
            await db[collections.DISPUTE_CASES].delete_many(
                {"order_id": {"$in": sim_order_ids}}
            )
            await db[collections.BUYER_RELIABILITY_EVENTS].delete_many(
                {"order_id": {"$in": sim_order_ids}}
            )
            await db[collections.ORDERS].delete_many({"_id": {"$in": sim_order_ids}})

        sim_auction_docs = await db[collections.AUCTIONS].find(
            {"listing_id": {"$in": sim_listing_ids}}, {"_id": 1}
        ).to_list(length=5000)
        sim_auction_ids = [d["_id"] for d in sim_auction_docs]
        if sim_auction_ids:
            await db[collections.ALLOCATIONS].delete_many(
                {"auction_id": {"$in": sim_auction_ids}}
            )
            await db[collections.ALLOCATION_RUNS].delete_many(
                {"auction_id": {"$in": sim_auction_ids}}
            )
            await db[collections.BID_REVISIONS].delete_many(
                {"auction_id": {"$in": sim_auction_ids}}
            )
            await db[collections.AUCTIONS].delete_many({"_id": {"$in": sim_auction_ids}})

        await db[collections.PRODUCE_LISTINGS].delete_many({"_id": {"$in": sim_listing_ids}})

    await _record_demo_audit(
        db,
        admin=admin,
        action="DEMO_DATA_RESET",
        resource_id="simulated_only",
        detail=f"Cleared {len(sim_listing_ids)} simulated listings (production untouched)",
    )
    return {"cleared_simulated_listings": len(sim_listing_ids)}
