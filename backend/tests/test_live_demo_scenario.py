import asyncio
from collections.abc import Generator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.security import hash_secret
from app.db import collections
from app.db.mongo import get_database, reset_mongo_clients
from app.main import app
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.users.models import User, UserRole
from app.shared.time import utc_now


@pytest.fixture
def demo_client(clean_mongo_sync: None) -> Generator[TestClient, None, None]:
    _ = clean_mongo_sync

    def _override_settings() -> Settings:
        return Settings(
            app_env="test",
            demo_mode_enabled=True,
            demo_auction_duration_seconds=60,
            mongodb_db="polamraksha_test",
            mongodb_uri="mongodb://localhost:27018/polamraksha_test?directConnection=true",
        )

    app.dependency_overrides[get_settings] = _override_settings
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    asyncio.run(reset_mongo_clients())


def test_complete_live_demo_scenario_and_production_isolation(
    demo_client: TestClient,
) -> None:
    now = utc_now()
    crop = CropCatalog(
        code="TOMATO", name_en="Tomato", name_te="టమాటా", default_shelf_life_hours=48
    )
    admin = User(
        email="demo.admin@polamraksha.local",
        phone_number="+919000000099",
        full_name="Demo Admin",
        role=UserRole.ADMIN,
        password_hash=hash_secret("DemoAdmin#2026"),
        pin_hash=hash_secret("1234"),
    )
    prod_farmer = User(
        email="real.farmer@example.com",
        phone_number="+919600000001",
        full_name="Real Farmer",
        role=UserRole.FARMER,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )
    real_listing = ProduceListing(
        farmer_id=prod_farmer.id,
        created_by_user_id=prod_farmer.id,
        crop_id=crop.id,
        status=ListingStatus.ACTIVE,
        total_quantity_grams=50_000,
        available_quantity_grams=50_000,
        reserved_quantity_grams=0,
        collected_quantity_grams=0,
        floor_price_paise_per_kg=2500,
        harvested_at=now - timedelta(hours=1),
        spoilage_deadline_at=now + timedelta(hours=24),
        approx_location_label="Real Village",
        exact_pickup_address="Real Gate",
        is_simulated=False,
    )

    async def _seed() -> None:
        db = get_database()
        await db[collections.CROP_CATALOG].insert_one(crop.to_mongo())
        await db[collections.USERS].insert_many([admin.to_mongo(), prod_farmer.to_mongo()])
        await db[collections.PRODUCE_LISTINGS].insert_one(real_listing.to_mongo())
        await reset_mongo_clients()

    asyncio.run(_seed())

    admin_token = demo_client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": "+919000000099", "pin": "1234"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Start 300 kg Tomato scenario
    start_resp = demo_client.post("/api/v1/admin/demo/scenario/start", headers=headers)
    assert start_resp.status_code == 200
    auction_id = start_resp.json()["auction_id"]
    assert start_resp.json()["quantity_grams"] == 300_000

    # 2. Simulate 3+ competitive buyer bids & increase
    bids_resp = demo_client.post(
        "/api/v1/admin/demo/scenario/simulate-bids",
        json={"auction_id": auction_id},
        headers=headers,
    )
    assert bids_resp.status_code == 200
    assert bids_resp.json()["bids_placed"] == 4

    # 3. Close auction & run CP-SAT allocation
    alloc_resp = demo_client.post(
        "/api/v1/admin/demo/scenario/advance-allocate",
        json={"auction_id": auction_id},
        headers=headers,
    )
    assert alloc_resp.status_code == 200
    assert alloc_resp.json()["solver_status"] in {"OPTIMAL", "FEASIBLE"}
    assert alloc_resp.json()["orders_created"] >= 1

    # 4. Simulate buyer cancellation & standby recovery
    cancel_resp = demo_client.post(
        "/api/v1/admin/demo/scenario/simulate-cancellation",
        json={"auction_id": auction_id},
        headers=headers,
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["released_grams"] > 0
    assert cancel_resp.json()["recovered_orders"] >= 1

    # 5. Record simulated collection
    collect_resp = demo_client.post(
        "/api/v1/admin/demo/scenario/record-collection",
        json={"auction_id": auction_id},
        headers=headers,
    )
    assert collect_resp.status_code == 200
    assert collect_resp.json()["collected_grams"] > 0

    # 6. Verify analytics updated for demo, production untouched
    analytics = demo_client.get(
        "/api/v1/analytics/impact?include_simulated=true",
        headers=headers,
    ).json()
    assert analytics["production"]["produce_listed_grams"] == 50_000
    assert analytics["production"]["produce_collected_grams"] == 0
    assert analytics["demo_simulated"]["produce_listed_grams"] == 300_000
    assert analytics["demo_simulated"]["produce_collected_grams"] > 0

    # 7. Reset demo data only -> real listing preserved
    reset_resp = demo_client.post("/api/v1/admin/demo/scenario/reset", headers=headers)
    assert reset_resp.status_code == 200
    assert reset_resp.json()["cleared_simulated_listings"] == 1

    async def _check_real() -> dict[str, object] | None:
        db = get_database()
        doc = await db[collections.PRODUCE_LISTINGS].find_one({"_id": str(real_listing.id)})
        await reset_mongo_clients()
        return doc

    assert asyncio.run(_check_real()) is not None
