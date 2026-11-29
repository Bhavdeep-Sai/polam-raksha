import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.security import hash_secret
from app.db import collections
from app.db.mongo import get_database, reset_mongo_clients
from app.modules.allocation.models import Allocation, AllocationRun, AllocationRunStatus
from app.modules.auctions.models import Auction, AuctionStatus
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.notifications.models import Notification
from app.modules.notifications.service import emit_notification_outbox, process_notification_outbox
from app.modules.orders.models import CollectionRecord, DisputeCase, Order, OrderStatus
from app.modules.users.models import BuyerProfile, User, UserRole


def _login(client: TestClient, phone_number: str) -> str:
    resp = client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": phone_number, "pin": "1234"},
    )
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


def test_admin_only_actions_protected_and_audit_logged(client: TestClient) -> None:
    admin = User(
        email="adm_test@example.com",
        phone_number="+919400000001",
        full_name="Admin User",
        role=UserRole.ADMIN,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )
    farmer = User(
        email="frm_test@example.com",
        phone_number="+919400000002",
        full_name="Farmer User",
        role=UserRole.FARMER,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )
    buyer = User(
        email="buy_test@example.com",
        phone_number="+919400000003",
        full_name="Buyer User",
        role=UserRole.BUYER,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )
    bp = BuyerProfile(
        user_id=buyer.id,
        business_name="Guntur Fresh Traders",
        district="Guntur",
        state="Andhra Pradesh",
    )

    async def _seed() -> None:
        db = get_database()
        await db[collections.USERS].insert_many(
            [admin.to_mongo(), farmer.to_mongo(), buyer.to_mongo()]
        )
        await db[collections.BUYER_PROFILES].insert_one(bp.to_mongo())
        await reset_mongo_clients()

    asyncio.run(_seed())

    farmer_token = _login(client, "+919400000002")
    admin_token = _login(client, "+919400000001")

    forbidden_resp = client.post(
        f"/api/v1/admin/buyers/{buyer.id}/verify",
        json={"verification_status": "VERIFIED", "is_restricted": False},
        headers={"Authorization": f"Bearer {farmer_token}"},
    )
    assert forbidden_resp.status_code == 403

    ok_resp = client.post(
        f"/api/v1/admin/buyers/{buyer.id}/verify",
        json={"verification_status": "VERIFIED", "is_restricted": False, "notes": "KYC checked"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["verification_status"] == "VERIFIED"

    async def _check_audit() -> list[dict[str, object]]:
        db = get_database()
        rows = await db[collections.AUDIT_EVENTS].find(
            {"action": "ADMIN_BUYER_VERIFIED"}
        ).to_list(length=10)
        await reset_mongo_clients()
        return rows

    audit_rows = asyncio.run(_check_audit())
    assert len(audit_rows) == 1
    assert audit_rows[0]["actor_user_id"] == str(admin.id)


@pytest.mark.asyncio
async def test_duplicate_notifications_prevented_and_telephone_not_falsely_claimed(
    mongo_db: AsyncDatabase[dict[str, Any]],
) -> None:
    user = User(
        email="notif_u@example.com",
        phone_number="+919400000010",
        full_name="Notif Farmer",
        role=UserRole.FARMER,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )
    await mongo_db[collections.USERS].insert_one(user.to_mongo())

    await emit_notification_outbox(
        mongo_db,
        event_id="auction-closed-evt-1",
        event_type="AUCTION_CLOSED",
        recipient_user_ids=[user.id],
        title="Auction Closed",
        body="Your tomato auction closed.",
        channels=["in_app", "telephone"],
    )
    await emit_notification_outbox(
        mongo_db,
        event_id="auction-closed-evt-1",
        event_type="AUCTION_CLOSED",
        recipient_user_ids=[user.id],
        title="Auction Closed",
        body="Your tomato auction closed.",
        channels=["in_app", "telephone"],
    )

    created = await process_notification_outbox(mongo_db)
    assert created == 2

    docs = await mongo_db[collections.NOTIFICATIONS].find(
        {"user_id": str(user.id)}
    ).to_list(length=20)
    rows = [n for d in docs if (n := Notification.from_mongo(d)) is not None]
    assert len(rows) == 2
    by_channel = {r.channel: r for r in rows}
    assert by_channel["in_app"].status == "DELIVERED"
    assert by_channel["telephone"].status == "FAILED"
    assert "not configured" in (by_channel["telephone"].provider_message or "").lower()


def test_impact_analytics_distinguishes_allocated_collected_cancelled_demo_and_ist_dates(
    client: TestClient,
) -> None:
    admin = User(
        email="an_adm@example.com",
        phone_number="+919400000020",
        full_name="Analytics Admin",
        role=UserRole.ADMIN,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )
    farmer = User(
        email="an_frm@example.com",
        phone_number="+919400000021",
        full_name="Analytics Farmer",
        role=UserRole.FARMER,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )
    buyer = User(
        email="an_buy@example.com",
        phone_number="+919400000022",
        full_name="Analytics Buyer",
        role=UserRole.BUYER,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )
    crop = CropCatalog(
        code="TOMATO", name_en="Tomato", name_te="టమాటా", default_shelf_life_hours=48
    )

    in_ist_day = datetime(2026, 11, 25, 19, 0, 0, tzinfo=UTC)
    prev_ist_day = datetime(2026, 11, 25, 17, 0, 0, tzinfo=UTC)

    prod_listing = ProduceListing(
        farmer_id=farmer.id,
        created_by_user_id=farmer.id,
        crop_id=crop.id,
        status=ListingStatus.PARTIALLY_ALLOCATED,
        total_quantity_grams=100_000,
        available_quantity_grams=20_000,
        reserved_quantity_grams=40_000,
        collected_quantity_grams=40_000,
        floor_price_paise_per_kg=2000,
        harvested_at=in_ist_day - timedelta(hours=2),
        spoilage_deadline_at=in_ist_day + timedelta(hours=24),
        approx_location_label="Tenali, Guntur",
        exact_pickup_address="Plot 1",
        urgency_option="WITHIN_24H",
        is_simulated=False,
        created_at=in_ist_day,
    )
    prev_listing = ProduceListing(
        farmer_id=farmer.id,
        created_by_user_id=farmer.id,
        crop_id=crop.id,
        status=ListingStatus.ACTIVE,
        total_quantity_grams=50_000,
        available_quantity_grams=50_000,
        reserved_quantity_grams=0,
        collected_quantity_grams=0,
        floor_price_paise_per_kg=2000,
        harvested_at=prev_ist_day - timedelta(hours=2),
        spoilage_deadline_at=prev_ist_day + timedelta(hours=24),
        approx_location_label="Tenali, Guntur",
        exact_pickup_address="Plot 2",
        is_simulated=False,
        created_at=prev_ist_day,
    )
    demo_listing = ProduceListing(
        farmer_id=farmer.id,
        created_by_user_id=farmer.id,
        crop_id=crop.id,
        status=ListingStatus.ACTIVE,
        total_quantity_grams=999_000,
        available_quantity_grams=999_000,
        reserved_quantity_grams=0,
        collected_quantity_grams=0,
        floor_price_paise_per_kg=2000,
        harvested_at=in_ist_day - timedelta(hours=1),
        spoilage_deadline_at=in_ist_day + timedelta(hours=12),
        approx_location_label="Demo Village",
        exact_pickup_address="Demo Plot",
        is_simulated=True,
        created_at=in_ist_day,
    )
    auction = Auction(
        listing_id=prod_listing.id,
        status=AuctionStatus.CLOSED,
        min_bid_paise_per_kg=2000,
        starts_at=in_ist_day,
        ends_at=in_ist_day + timedelta(hours=1),
        hard_close_at=in_ist_day + timedelta(hours=2),
    )
    run = AllocationRun(
        auction_id=auction.id,
        status=AllocationRunStatus.SOLVED,
        solver_status="OPTIMAL",
        is_approved=True,
        approved_at=in_ist_day,
    )
    alloc_collected = Allocation(
        allocation_run_id=run.id,
        auction_id=auction.id,
        buyer_id=buyer.id,
        allocated_quantity_grams=40_000,
        unit_price_paise_per_kg=2500,
        transport_cost_paise=0,
    )
    alloc_cancelled = Allocation(
        allocation_run_id=run.id,
        auction_id=auction.id,
        buyer_id=buyer.id,
        allocated_quantity_grams=40_000,
        unit_price_paise_per_kg=2500,
        transport_cost_paise=0,
    )
    order_collected = Order(
        allocation_id=alloc_collected.id,
        listing_id=prod_listing.id,
        farmer_id=farmer.id,
        buyer_id=buyer.id,
        status=OrderStatus.COLLECTED,
        quantity_grams=40_000,
        total_amount_paise=100_000,
        transport_cost_paise=0,
        pickup_deadline_at=in_ist_day + timedelta(hours=6),
        is_simulated=False,
        created_at=in_ist_day,
    )
    order_cancelled = Order(
        allocation_id=alloc_cancelled.id,
        listing_id=prod_listing.id,
        farmer_id=farmer.id,
        buyer_id=buyer.id,
        status=OrderStatus.CANCELLED_BY_BUYER,
        quantity_grams=40_000,
        total_amount_paise=100_000,
        transport_cost_paise=0,
        pickup_deadline_at=in_ist_day + timedelta(hours=6),
        is_simulated=False,
        created_at=in_ist_day,
    )
    col_rec = CollectionRecord(
        order_id=order_collected.id,
        collected_quantity_grams=40_000,
        collected_at=in_ist_day + timedelta(hours=2),
        recorded_by_user_id=farmer.id,
    )
    dispute = DisputeCase(
        order_id=order_cancelled.id,
        raised_by_user_id=farmer.id,
        reason="Buyer cancelled last minute",
    )

    async def _seed() -> None:
        db = get_database()
        await db[collections.USERS].insert_many(
            [admin.to_mongo(), farmer.to_mongo(), buyer.to_mongo()]
        )
        await db[collections.CROP_CATALOG].insert_one(crop.to_mongo())
        await db[collections.PRODUCE_LISTINGS].insert_many(
            [prod_listing.to_mongo(), prev_listing.to_mongo(), demo_listing.to_mongo()]
        )
        await db[collections.AUCTIONS].insert_one(auction.to_mongo())
        await db[collections.ALLOCATION_RUNS].insert_one(run.to_mongo())
        await db[collections.ALLOCATIONS].insert_many(
            [alloc_collected.to_mongo(), alloc_cancelled.to_mongo()]
        )
        await db[collections.ORDERS].insert_many(
            [order_collected.to_mongo(), order_cancelled.to_mongo()]
        )
        await db[collections.COLLECTION_RECORDS].insert_one(col_rec.to_mongo())
        await db[collections.DISPUTE_CASES].insert_one(dispute.to_mongo())
        await reset_mongo_clients()

    asyncio.run(_seed())

    admin_token = _login(client, "+919400000020")
    resp = client.get(
        "/api/v1/analytics/impact?start_date=2026-11-26&end_date=2026-11-26&include_simulated=true",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    prod = body["production"]

    assert prod["produce_listed_grams"] == 100_000
    assert prod["produce_allocated_grams"] == 80_000
    assert prod["produce_collected_grams"] == 40_000
    assert prod["cancelled_quantity_grams"] == 40_000
    assert prod["surplus_produce_collected_grams"] == 40_000
    assert prod["rescued_from_waste_grams"] == 0
    assert prod["gross_transaction_value_paise"] == 100_000
    assert prod["estimated_net_sales_revenue_paise"] == 100_000
    assert prod["buyer_completion_rate_percent"] == 50.0

    demo = body["demo_simulated"]
    assert demo["is_simulated"] is True
    assert demo["produce_listed_grams"] == 999_000
    assert "Simulated" in demo["dataset_label"]

    ov = client.get(
        "/api/v1/admin/overview",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert ov.status_code == 200
    assert ov.json()["open_disputes_count"] == 1
