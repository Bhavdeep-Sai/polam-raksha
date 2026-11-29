"""Explicitly enabled demo data seeding script for PolamRaksha (MongoDB).

Refuses to execute in production. Requires `--confirm-demo` CLI flag
or `ENABLE_DEMO_SEED=true` environment variable.
"""

import argparse
import asyncio
import os
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.core.security import hash_secret
from app.db import collections
from app.db.migrations import apply_migrations
from app.db.mongo import close_mongo_clients, get_database
from app.modules.allocation.models import Allocation, AllocationRun, AllocationRunStatus
from app.modules.auctions.models import Auction, AuctionStatus, BidRevision
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.logistics.models import RoadDistanceCache
from app.modules.market_prices.models import MarketReferencePrice
from app.modules.orders.models import Order, OrderStatus
from app.modules.users.models import (
    AssistedAccessRelationship,
    BuyerProfile,
    FarmerProfile,
    User,
    UserRole,
)
from app.shared.time import utc_now

CROPS = [
    ("TOMATO", "Tomato", "టమాటా", 48),
    ("ONION", "Onion", "ఉల్లిపాయ", 168),
    ("BRINJAL", "Brinjal", "వంకాయ", 72),
    ("OKRA", "Okra", "బెండకాయ", 36),
    ("MANGO", "Mango", "మామిడి", 96),
]


async def seed_demo_data(db: AsyncDatabase[dict[str, Any]]) -> None:
    """Insert fictional, clearly labelled simulated demo records into MongoDB."""
    await apply_migrations(db)
    now = utc_now()

    crop_map: dict[str, CropCatalog] = {}
    for code, name_en, name_te, shelf_hours in CROPS:
        crop_doc = await db[collections.CROP_CATALOG].find_one({"code": code})
        crop = CropCatalog.from_mongo(crop_doc)
        if crop is None:
            crop = CropCatalog(
                code=code,
                name_en=name_en,
                name_te=name_te,
                default_shelf_life_hours=shelf_hours,
            )
            await db[collections.CROP_CATALOG].insert_one(crop.to_mongo())
        crop_map[code] = crop

    async def _get_or_create_user(
        *,
        email: str,
        phone: str,
        full_name: str,
        role: UserRole,
        secret: str,
        pin: str = "1234",
    ) -> User:
        user_doc = await db[collections.USERS].find_one({"phone_number": phone})
        user = User.from_mongo(user_doc)
        if user is None:
            user = User(
                email=email,
                phone_number=phone,
                full_name=full_name,
                preferred_language="te" if role in {UserRole.FARMER, UserRole.OPERATOR} else "en",
                role=role,
                password_hash=hash_secret(secret),
                pin_hash=hash_secret(pin),
                is_phone_verified=True,
            )
            await db[collections.USERS].insert_one(user.to_mongo())
        else:
            updates: dict[str, Any] = {"is_phone_verified": True}
            if not user.pin_hash:
                updates["pin_hash"] = hash_secret(pin)
                user.pin_hash = updates["pin_hash"]
            await db[collections.USERS].update_one({"_id": str(user.id)}, {"$set": updates})
        return user

    farmer_1 = await _get_or_create_user(
        email="demo.farmer1@polamraksha.local",
        phone="+919000000001",
        full_name="రామయ్య (Demo Farmer 1)",
        role=UserRole.FARMER,
        secret="DemoFarmer#2026",
        pin="1234",
    )
    if await db[collections.FARMER_PROFILES].find_one({"user_id": str(farmer_1.id)}) is None:
        fp = FarmerProfile(
            user_id=farmer_1.id,
            village="Tadikonda",
            mandal="Tadikonda",
            district="Guntur",
            exact_pickup_address="[SIMULATED] Plot 14, Tadikonda Road, Guntur",
            latitude=16.4167,
            longitude=80.4500,
            approx_latitude=16.42,
            approx_longitude=80.45,
        )
        await db[collections.FARMER_PROFILES].insert_one(fp.to_mongo())

    operator_1 = await _get_or_create_user(
        email="demo.operator1@polamraksha.local",
        phone="+919000000002",
        full_name="లక్ష్మి (Demo Operator)",
        role=UserRole.OPERATOR,
        secret="DemoOperator#2026",
    )
    if (
        await db[collections.ASSISTED_ACCESS_RELATIONSHIPS].find_one(
            {"operator_id": str(operator_1.id), "farmer_id": str(farmer_1.id)}
        )
        is None
    ):
        rel = AssistedAccessRelationship(
            operator_id=operator_1.id,
            farmer_id=farmer_1.id,
            is_active=True,
            notes="[SIMULATED] Demo assisted access",
        )
        await db[collections.ASSISTED_ACCESS_RELATIONSHIPS].insert_one(rel.to_mongo())

    buyer_1 = await _get_or_create_user(
        email="demo.buyer1@polamraksha.local",
        phone="+919000000003",
        full_name="Sri Venkateswara Traders (Demo Buyer)",
        role=UserRole.BUYER,
        secret="DemoBuyer#2026",
    )
    if await db[collections.BUYER_PROFILES].find_one({"user_id": str(buyer_1.id)}) is None:
        bp = BuyerProfile(
            user_id=buyer_1.id,
            business_name="Sri Venkateswara Traders (Simulated)",
            buyer_type="wholesaler",
            district="Guntur",
        )
        await db[collections.BUYER_PROFILES].insert_one(bp.to_mongo())

    existing_listing = await db[collections.PRODUCE_LISTINGS].find_one(
        {"farmer_id": str(farmer_1.id), "is_simulated": True}
    )
    if existing_listing is None:
        listing = ProduceListing(
            farmer_id=farmer_1.id,
            created_by_user_id=farmer_1.id,
            crop_id=crop_map["TOMATO"].id,
            status=ListingStatus.ACTIVE,
            total_quantity_grams=500_000,
            available_quantity_grams=400_000,
            reserved_quantity_grams=100_000,
            collected_quantity_grams=0,
            floor_price_paise_per_kg=1800,
            harvested_at=now - timedelta(hours=4),
            spoilage_deadline_at=now + timedelta(hours=40),
            approx_location_label="Tadikonda Mandal, Guntur",
            approx_latitude=16.42,
            approx_longitude=80.45,
            exact_pickup_address="[SIMULATED] Plot 14, Tadikonda Road, Guntur",
            is_simulated=True,
        )
        await db[collections.PRODUCE_LISTINGS].insert_one(listing.to_mongo())

        auction = Auction(
            listing_id=listing.id,
            status=AuctionStatus.OPEN,
            min_bid_paise_per_kg=1800,
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=6),
            hard_close_at=now + timedelta(hours=6),
        )
        await db[collections.AUCTIONS].insert_one(auction.to_mongo())

        bid = BidRevision(
            auction_id=auction.id,
            buyer_id=buyer_1.id,
            revision_number=1,
            bid_price_paise_per_kg=2100,
            requested_quantity_grams=100_000,
            min_acceptable_grams=50_000,
            estimated_collection_at=now + timedelta(hours=8),
            standby_until=now + timedelta(hours=10),
            idempotency_key="demo-seed-bid-1",
            is_active=True,
        )
        await db[collections.BID_REVISIONS].insert_one(bid.to_mongo())

        run = AllocationRun(
            auction_id=auction.id,
            status=AllocationRunStatus.SOLVED,
            solver_status="SIMULATED_DEMO",
            objective_value_paise=210_000,
            completed_at=now,
        )
        await db[collections.ALLOCATION_RUNS].insert_one(run.to_mongo())

        alloc = Allocation(
            allocation_run_id=run.id,
            auction_id=auction.id,
            buyer_id=buyer_1.id,
            allocated_quantity_grams=100_000,
            unit_price_paise_per_kg=2100,
            transport_cost_paise=15_000,
        )
        await db[collections.ALLOCATIONS].insert_one(alloc.to_mongo())

        order = Order(
            allocation_id=alloc.id,
            listing_id=listing.id,
            farmer_id=farmer_1.id,
            buyer_id=buyer_1.id,
            status=OrderStatus.CONFIRMED,
            quantity_grams=100_000,
            total_amount_paise=210_000,
            transport_cost_paise=15_000,
            pickup_deadline_at=now + timedelta(hours=12),
            is_simulated=True,
        )
        await db[collections.ORDERS].insert_one(order.to_mongo())

    await _get_or_create_user(
        email="demo.admin@polamraksha.local",
        phone="+919000000099",
        full_name="PolamRaksha Demo Admin",
        role=UserRole.ADMIN,
        secret="DemoAdmin#2026",
        pin="9999",
    )

    routes = [
        ("16.4200,80.4500", "16.3100,80.4400", 15200, 1620, "CACHED_MATRIX"),
        ("16.4200,80.4500", "16.5100,80.6500", 29400, 2700, "CACHED_MATRIX"),
        ("16.4200,80.4500", "16.2400,80.6400", 31800, 2940, "CACHED_MATRIX"),
    ]
    for o_key, d_key, dist_m, dur_s, provider in routes:
        if (
            await db[collections.ROAD_DISTANCE_CACHE].find_one(
                {"origin_key": o_key, "dest_key": d_key}
            )
            is None
        ):
            cache = RoadDistanceCache(
                origin_key=o_key,
                dest_key=d_key,
                distance_meters=dist_m,
                duration_seconds=dur_s,
                provider_name=provider,
            )
            await db[collections.ROAD_DISTANCE_CACHE].insert_one(cache.to_mongo())

    has_sim_prices = await db[collections.MARKET_REFERENCE_PRICES].find_one(
        {"is_simulated": True}
    )
    if has_sim_prices is None:
        docs = [
            MarketReferencePrice(
                commodity_code=code,
                commodity_name_en=name_en,
                commodity_name_te=name_te,
                market_name=mandi,
                district="Guntur",
                state="Andhra Pradesh",
                source_name="Simulated Demo Mandi Reference",
                observed_at=now - timedelta(hours=2),
                original_unit="KG",
                original_price_paise=modal_p,
                normalized_price_paise_per_kg=modal_p,
                is_simulated=True,
            ).to_mongo()
            for code, name_en, name_te, mandi, modal_p in [
                ("TOMATO", "Tomato", "టమాటా", "Guntur Rythu Bazaar", 2400),
                ("ONION", "Onion", "ఉల్లిపాయ", "Tadepalligudem Mandi", 2800),
                ("BRINJAL", "Brinjal", "వంకాయ", "Vijayawada Mandi", 2100),
                ("OKRA", "Okra", "బెండకాయ", "Tenali Mandi", 2600),
                ("MANGO", "Mango", "మామిడి", "Nuzvid Mandi", 4500),
            ]
        ]
        await db[collections.MARKET_REFERENCE_PRICES].insert_many(docs)


async def _run_seed() -> None:
    db = get_database()
    try:
        await seed_demo_data(db)
    finally:
        await close_mongo_clients()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed explicitly enabled demo data.")
    parser.add_argument(
        "--confirm-demo",
        action="store_true",
        help="Confirm seeding simulated demo records into non-production database.",
    )
    args = parser.parse_args()

    settings = get_settings()
    if settings.app_env == "production":
        raise SystemExit("Refusing to seed demo data when APP_ENV=production.")

    env_enabled = os.getenv("ENABLE_DEMO_SEED", "").lower() == "true"
    if not args.confirm_demo and not env_enabled:
        raise SystemExit(
            "Demo seeding is disabled. Pass --confirm-demo or set ENABLE_DEMO_SEED=true."
        )

    asyncio.run(_run_seed())
    print("Seeded simulated demo data successfully.")


if __name__ == "__main__":
    main()
