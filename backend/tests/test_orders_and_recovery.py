"""Integration tests for strict farm-gate pricing, order lifecycle, recovery, and workers."""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.security import create_access_token, hash_secret
from app.db import collections
from app.modules.allocation.schemas import RunAllocationRequest
from app.modules.allocation.service import approve_allocation_run, run_allocation_for_auction
from app.modules.allocation.solver import AllocationStrategy
from app.modules.auctions.models import Auction, AuctionStatus
from app.modules.auctions.schemas import PlaceBidRequest
from app.modules.auctions.service import place_or_revise_bid
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.orders.models import Order, OrderStatus
from app.modules.orders.recovery import recover_released_inventory
from app.modules.orders.schemas import CancelOrderRequest, CollectOrderRequest, ConfirmOrderRequest
from app.modules.orders.service import cancel_order, collect_order, confirm_order
from app.modules.users.models import BuyerProfile, FarmerProfile, User, UserRole
from app.shared.time import utc_now
from app.workers.jobs import close_auction_idempotent, enqueue_job, process_due_jobs


async def _seed_auction_with_bids(
    db: AsyncDatabase[dict[str, Any]],
    *,
    auto_approve: bool = False,
    standby_hours_buyer2: int = 8,
    deadline_hours: int = 12,
) -> tuple[User, list[User], ProduceListing, Auction]:
    now = utc_now()
    crop = CropCatalog(
        code=f"TOMATO_{uuid.uuid4().hex[:6]}",
        name_en="Tomato",
        name_te="టమాటా",
        default_shelf_life_hours=48,
    )
    await db[collections.CROP_CATALOG].insert_one(crop.to_mongo())

    farmer = User(
        phone_number=f"+9198{uuid.uuid4().int % 100000000:08d}",
        full_name="Test Farmer",
        preferred_language="te",
        role=UserRole.FARMER,
        password_hash=hash_secret("Pass#1234"),
        pin_hash=hash_secret("1234"),
        is_phone_verified=True,
    )
    await db[collections.USERS].insert_one(farmer.to_mongo())
    await db[collections.FARMER_PROFILES].insert_one(
        FarmerProfile(
            user_id=farmer.id,
            village="Tadikonda",
            mandal="Tadikonda",
            district="Guntur",
            exact_pickup_address="Plot 10, Tadikonda",
            approx_latitude=16.42,
            approx_longitude=80.45,
        ).to_mongo()
    )

    buyers: list[User] = []
    for idx in range(3):
        buyer = User(
            phone_number=f"+9197{uuid.uuid4().int % 100000000:08d}",
            full_name=f"Buyer {idx + 1}",
            preferred_language="en",
            role=UserRole.BUYER,
            password_hash=hash_secret("Pass#1234"),
            pin_hash=hash_secret("1234"),
            is_phone_verified=True,
        )
        await db[collections.USERS].insert_one(buyer.to_mongo())
        await db[collections.BUYER_PROFILES].insert_one(
            BuyerProfile(
                user_id=buyer.id,
                business_name=f"Buyer Biz {idx + 1}",
                district="Guntur",
                verification_status="VERIFIED",
                reliability_score=95 - idx * 5,
            ).to_mongo()
        )
        buyers.append(buyer)

    listing = ProduceListing(
        farmer_id=farmer.id,
        created_by_user_id=farmer.id,
        crop_id=crop.id,
        status=ListingStatus.ACTIVE,
        total_quantity_grams=200_000,
        available_quantity_grams=200_000,
        reserved_quantity_grams=0,
        collected_quantity_grams=0,
        floor_price_paise_per_kg=2000,
        harvested_at=now - timedelta(hours=1),
        spoilage_deadline_at=now + timedelta(hours=deadline_hours),
        approx_location_label="Tadikonda, Guntur",
        approx_latitude=16.42,
        approx_longitude=80.45,
        exact_pickup_address="Plot 10, Tadikonda",
        auto_allocate_approved=auto_approve,
        transport_responsibility="BUYER_PICKUP",
    )
    await db[collections.PRODUCE_LISTINGS].insert_one(listing.to_mongo())

    auction = Auction(
        listing_id=listing.id,
        status=AuctionStatus.OPEN,
        min_bid_paise_per_kg=2000,
        min_increment_paise_per_kg=50,
        starts_at=now - timedelta(minutes=10),
        ends_at=now + timedelta(minutes=10),
        hard_close_at=now + timedelta(minutes=20),
    )
    await db[collections.AUCTIONS].insert_one(auction.to_mongo())

    # Buyer 3 bids 2100, Buyer 2 bids 2300, Buyer 1 bids 2500 (ascending full-lot / partial)
    await place_or_revise_bid(
        db,
        auction_id=auction.id,
        buyer=buyers[2],
        payload=PlaceBidRequest(
            bid_price_paise_per_kg=2100,
            requested_quantity_grams=200_000,
            min_acceptable_grams=50_000,
            estimated_collection_at=now + timedelta(hours=4),
            transport_responsibility="BUYER_PICKUP",
            estimated_transport_cost_paise=25000,
            standby_until=now + timedelta(hours=8),
            idempotency_key=f"bid-3-{auction.id}",
        ),
    )
    await place_or_revise_bid(
        db,
        auction_id=auction.id,
        buyer=buyers[1],
        payload=PlaceBidRequest(
            bid_price_paise_per_kg=2300,
            requested_quantity_grams=200_000,
            min_acceptable_grams=50_000,
            estimated_collection_at=now + timedelta(hours=3),
            transport_responsibility="BUYER_PICKUP",
            estimated_transport_cost_paise=30000,
            standby_until=now + timedelta(hours=max(1, standby_hours_buyer2)),
            idempotency_key=f"bid-2-{auction.id}",
        ),
    )
    await place_or_revise_bid(
        db,
        auction_id=auction.id,
        buyer=buyers[0],
        payload=PlaceBidRequest(
            bid_price_paise_per_kg=2500,
            requested_quantity_grams=200_000,
            min_acceptable_grams=100_000,
            estimated_collection_at=now + timedelta(hours=2),
            transport_responsibility="BUYER_PICKUP",
            estimated_transport_cost_paise=45000,
            standby_until=now + timedelta(hours=8),
            idempotency_key=f"bid-1-{auction.id}",
        ),
    )

    return farmer, buyers, listing, auction


@pytest.mark.asyncio
async def test_production_order_lifecycle_and_partial_collection(
    mongo_db: AsyncDatabase[dict[str, Any]],
) -> None:
    farmer, buyers, listing, auction = await _seed_auction_with_bids(mongo_db)
    await close_auction_idempotent(
        mongo_db, auction_id=auction.id, now=utc_now() + timedelta(minutes=15)
    )
    run = await run_allocation_for_auction(
        mongo_db,
        auction_id=auction.id,
        payload=RunAllocationRequest(strategy=AllocationStrategy.REVENUE_FIRST),
        current_user=farmer,
    )
    assert run.gross_revenue_paise == 500_000
    # Farm-gate pricing: farmer net revenue equals gross revenue (transport never deducted)
    assert run.estimated_net_revenue_paise == 500_000

    await approve_allocation_run(mongo_db, run_id=run.id, current_user=farmer)
    order_docs = await mongo_db[collections.ORDERS].find({"listing_id": str(listing.id)}).to_list(10)
    assert len(order_docs) == 1
    order = Order.from_mongo(order_docs[0])
    assert order is not None
    assert order.status == OrderStatus.PENDING_CONFIRMATION

    confirmed = await confirm_order(
        mongo_db, order_id=order.id, payload=ConfirmOrderRequest(), current_user=buyers[0]
    )
    assert confirmed.status == OrderStatus.CONFIRMED

    # Partial collection: 150 kg out of 200 kg -> 50 kg returned to available_quantity_grams
    collected = await collect_order(
        mongo_db,
        order_id=order.id,
        payload=CollectOrderRequest(collected_quantity_grams=150_000, notes="Partial pickup"),
        current_user=farmer,
    )
    assert collected.status == OrderStatus.COLLECTED
    assert collected.collected_quantity_grams == 150_000
    assert collected.total_amount_paise == 375_000  # 150 kg * 2500 paise/kg

    updated_listing_doc = await mongo_db[collections.PRODUCE_LISTINGS].find_one(
        {"_id": str(listing.id)}
    )
    assert updated_listing_doc is not None
    assert updated_listing_doc["collected_quantity_grams"] == 150_000
    assert updated_listing_doc["reserved_quantity_grams"] == 0
    assert updated_listing_doc["available_quantity_grams"] == 50_000


@pytest.mark.asyncio
async def test_real_cancellation_recovery_and_consecutive_cancellations(
    mongo_db: AsyncDatabase[dict[str, Any]],
) -> None:
    farmer, buyers, listing, auction = await _seed_auction_with_bids(
        mongo_db, auto_approve=True
    )
    await close_auction_idempotent(
        mongo_db, auction_id=auction.id, now=utc_now() + timedelta(minutes=15)
    )
    run = await run_allocation_for_auction(
        mongo_db,
        auction_id=auction.id,
        payload=RunAllocationRequest(strategy=AllocationStrategy.REVENUE_FIRST),
        current_user=farmer,
    )
    if not run.is_approved:
        await approve_allocation_run(mongo_db, run_id=run.id, current_user=farmer)
    order1_doc = await mongo_db[collections.ORDERS].find_one({"buyer_id": str(buyers[0].id)})
    assert order1_doc is not None
    order1 = Order.from_mongo(order1_doc)
    assert order1 is not None

    # Buyer 1 cancels -> Buyer 2 should be matched into a new PENDING_CONFIRMATION order
    _, recovery1 = await cancel_order(
        mongo_db,
        order_id=order1.id,
        payload=CancelOrderRequest(reason="Truck breakdown"),
        current_user=buyers[0],
    )
    assert recovery1 is not None
    assert recovery1.status == "RECOVERED_AND_APPROVED"
    assert len(recovery1.recovered_order_ids) == 1

    order2_doc = await mongo_db[collections.ORDERS].find_one(
        {"_id": str(recovery1.recovered_order_ids[0])}
    )
    assert order2_doc is not None
    order2 = Order.from_mongo(order2_doc)
    assert order2 is not None
    assert order2.buyer_id == buyers[1].id
    assert order2.status == OrderStatus.PENDING_CONFIRMATION
    assert order2.recovered_from_order_id == order1.id

    # Buyer 2 also cancels -> Buyer 3 should be matched!
    _, recovery2 = await cancel_order(
        mongo_db,
        order_id=order2.id,
        payload=CancelOrderRequest(reason="Cannot make pickup"),
        current_user=buyers[1],
    )
    assert recovery2 is not None
    assert recovery2.status == "RECOVERED_AND_APPROVED"
    order3_doc = await mongo_db[collections.ORDERS].find_one(
        {"_id": str(recovery2.recovered_order_ids[0])}
    )
    assert order3_doc is not None
    assert order3_doc["buyer_id"] == str(buyers[2].id)

    # Buyer 3 also cancels -> no standby buyers left -> honest UNMATCHED
    _, recovery3 = await cancel_order(
        mongo_db,
        order_id=uuid.UUID(order3_doc["_id"]),
        payload=CancelOrderRequest(reason="Third cancellation"),
        current_user=buyers[2],
    )
    assert recovery3 is not None
    assert recovery3.status == "UNMATCHED"


@pytest.mark.asyncio
async def test_standby_expiry_and_worker_confirmation_timeout(
    mongo_db: AsyncDatabase[dict[str, Any]],
) -> None:
    # Buyer 2 has already-expired standby_until (-1h)
    farmer, buyers, listing, auction = await _seed_auction_with_bids(
        mongo_db, auto_approve=True, standby_hours_buyer2=-1
    )
    now = utc_now()
    await enqueue_job(
        mongo_db,
        job_type="AUCTION_CLOSE",
        payload={"auction_id": str(auction.id)},
        run_at=now - timedelta(seconds=5),
        idempotency_key=f"close-{auction.id}",
    )
    # Worker closes auction, runs allocation, auto-approves, and schedules BUYER_CONFIRMATION_TIMEOUT
    processed = await process_due_jobs(mongo_db, now=now + timedelta(minutes=15))
    assert processed >= 1

    order1_doc = await mongo_db[collections.ORDERS].find_one({"buyer_id": str(buyers[0].id)})
    assert order1_doc is not None
    order1_id = order1_doc["_id"]

    # Expire Buyer 2's standby_until before confirmation timeout triggers recovery
    await mongo_db[collections.BID_REVISIONS].update_many(
        {"auction_id": str(auction.id), "buyer_id": str(buyers[1].id)},
        {"$set": {"standby_until": now - timedelta(minutes=1)}},
    )

    # Fast-forward past confirmation timeout (35 mins later)
    await process_due_jobs(mongo_db, now=now + timedelta(minutes=50))

    expired_doc = await mongo_db[collections.ORDERS].find_one({"_id": order1_id})
    assert expired_doc is not None
    assert expired_doc["status"] == OrderStatus.EXPIRED.value

    # Buyer 2 had expired standby_until so Buyer 3 (valid standby) must be selected!
    recovered_docs = await mongo_db[collections.ORDERS].find(
        {"recovered_from_order_id": order1_id}
    ).to_list(10)
    assert len(recovered_docs) == 1
    assert recovered_docs[0]["buyer_id"] == str(buyers[2].id)

    # Verify expired deadline rejects recovery cleanly
    await mongo_db[collections.PRODUCE_LISTINGS].update_one(
        {"_id": str(listing.id)},
        {"$set": {"spoilage_deadline_at": now - timedelta(minutes=1), "available_quantity_grams": 50_000}},
    )
    expired_outcome = await recover_released_inventory(
        mongo_db,
        listing_id=listing.id,
        cancelled_order_id=uuid.uuid4(),
        cancelling_buyer_id=buyers[2].id,
        released_grams=50_000,
        actor_user_id=farmer.id,
        now=now,
    )
    assert expired_outcome.status == "EXPIRED_DEADLINE"


def test_orders_api_endpoints_and_authorization(client: TestClient) -> None:
    import asyncio

    from app.core.config import get_settings
    from app.db.mongo import get_database

    settings = get_settings()

    async def _setup() -> tuple[str, str, str, str]:
        db = get_database()
        farmer, buyers, listing, auction = await _seed_auction_with_bids(db)
        await close_auction_idempotent(db, auction_id=auction.id, now=utc_now() + timedelta(minutes=15))
        run = await run_allocation_for_auction(
            db,
            auction_id=auction.id,
            payload=RunAllocationRequest(strategy=AllocationStrategy.REVENUE_FIRST),
            current_user=farmer,
        )
        await approve_allocation_run(db, run_id=run.id, current_user=farmer)
        order_doc = await db[collections.ORDERS].find_one({"listing_id": str(listing.id)})
        assert order_doc is not None
        farmer_token, _ = create_access_token(
            user_id=farmer.id, role=farmer.role, settings=settings
        )
        buyer1_token, _ = create_access_token(
            user_id=buyers[0].id, role=buyers[0].role, settings=settings
        )
        buyer2_token, _ = create_access_token(
            user_id=buyers[1].id, role=buyers[1].role, settings=settings
        )
        return str(order_doc["_id"]), farmer_token, buyer1_token, buyer2_token

    order_id, farmer_token, buyer1_token, buyer2_token = asyncio.run(_setup())

    # Other buyer cannot confirm
    res_forbidden = client.post(
        f"/api/v1/orders/{order_id}/confirm",
        json={},
        headers={"Authorization": f"Bearer {buyer2_token}"},
    )
    assert res_forbidden.status_code == 403

    # Assigned buyer confirms
    res_confirm = client.post(
        f"/api/v1/orders/{order_id}/confirm",
        json={},
        headers={"Authorization": f"Bearer {buyer1_token}"},
    )
    assert res_confirm.status_code == 200
    assert res_confirm.json()["status"] == "CONFIRMED"

    # Buyer cannot record collection
    res_buyer_collect = client.post(
        f"/api/v1/orders/{order_id}/collect",
        json={"collected_quantity_grams": 200_000},
        headers={"Authorization": f"Bearer {buyer1_token}"},
    )
    assert res_buyer_collect.status_code == 403

    # Farmer records collection
    res_collect = client.post(
        f"/api/v1/orders/{order_id}/collect",
        json={"collected_quantity_grams": 200_000, "notes": "Full pickup"},
        headers={"Authorization": f"Bearer {farmer_token}"},
    )
    assert res_collect.status_code == 200
    assert res_collect.json()["status"] == "COLLECTED"

    # Double collection prevented
    res_double = client.post(
        f"/api/v1/orders/{order_id}/collect",
        json={"collected_quantity_grams": 200_000},
        headers={"Authorization": f"Bearer {farmer_token}"},
    )
    assert res_double.status_code == 409

    # Payment acknowledgement (cash/UPI)
    res_pay = client.post(
        f"/api/v1/orders/{order_id}/payment-ack",
        json={"payment_method": "UPI", "amount_paise": 500_000, "reference": "UPI123456"},
        headers={"Authorization": f"Bearer {farmer_token}"},
    )
    assert res_pay.status_code == 200
    assert res_pay.json()["payment_status"] == "FARMER_ACKNOWLEDGED"
    assert res_pay.json()["payment_method"] == "UPI"

    # Reliability endpoint works
    res_rel = client.get(
        "/api/v1/orders/reliability/me",
        headers={"Authorization": f"Bearer {buyer1_token}"},
    )
    assert res_rel.status_code == 200
    assert res_rel.json()["completed_orders"] == 1
    assert res_rel.json()["has_sufficient_history"] is False
