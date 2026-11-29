"""Regression tests for multilingual crop resolution across listings, auctions, and orders."""

import asyncio
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import create_access_token, hash_secret
from app.db import collections
from app.db.migrations import ensure_default_crop_catalog
from app.db.mongo import get_database
from app.modules.listings.models import ListingStatus, ProduceListing
from app.modules.users.models import FarmerProfile, User, UserRole
from app.shared.time import utc_now


def test_crop_names_resolved_across_ivr_web_auctions_and_missing_ref(client: TestClient) -> None:
    settings = get_settings()
    phone = f"+9193{uuid.uuid4().int % 100000000:08d}"
    farmer_holder: list[User] = []

    async def _seed() -> None:
        db = get_database()
        await ensure_default_crop_catalog(db)
        farmer = User(
            phone_number=phone,
            full_name="Crop Name Farmer",
            preferred_language="te",
            role=UserRole.FARMER,
            password_hash=hash_secret("Pass#1234"),
            pin_hash=hash_secret("2468"),
            is_phone_verified=True,
        )
        farmer_holder.append(farmer)
        await db[collections.USERS].insert_one(farmer.to_mongo())
        await db[collections.FARMER_PROFILES].insert_one(
            FarmerProfile(
                user_id=farmer.id,
                village="Tenali",
                mandal="Tenali",
                district="Guntur",
                exact_pickup_address="Plot 3, Tenali",
                approx_latitude=16.24,
                approx_longitude=80.64,
            ).to_mongo()
        )

    asyncio.run(_seed())
    farmer = farmer_holder[0]
    farmer_token, _ = create_access_token(user_id=farmer.id, role=farmer.role, settings=settings)

    # Create Brinjal listing via Exotel IVR Passthru (crop option 3)
    csid = f"exo-brinjal-{uuid.uuid4().hex[:6]}"
    token = settings.ivr_webhook_secret
    for d, ts in [('"2468#"', "t0"), ("1", "t1"), ("3", "t2"), ("60#", "t3"), ("35#", "t4"), ("3", "t5"), ("1", "t6")]:
        res = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={"CallSid": csid, "From": phone, "Digits": d, "CurrentTime": ts, "token": token},
        )
        assert res.status_code == 200

    # Verify farmer /listings/mine returns resolved multilingual Brinjal names
    mine = client.get("/api/v1/listings/mine", headers={"Authorization": f"Bearer {farmer_token}"})
    assert mine.status_code == 200
    items = mine.json()
    assert len(items) == 1
    assert items[0]["crop_code"] == "BRINJAL"
    assert items[0]["crop_name_en"] == "Brinjal"
    assert items[0]["crop_name_te"] == "వంకాయ"
    assert items[0]["crop_name_hi"] == "बैंगन"
    assert items[0]["crop_name_ta"] == "கத்தரிக்காய்"

    # Verify public /listings and /auctions also return resolved crop names
    pub = client.get("/api/v1/listings")
    assert pub.status_code == 200
    assert pub.json()[0]["crop_name_en"] == "Brinjal"

    aucs = client.get("/api/v1/auctions")
    assert aucs.status_code == 200
    assert aucs.json()[0]["crop_name_en"] == "Brinjal"
    assert aucs.json()[0]["crop_name_te"] == "వంకాయ"

    # Verify missing/outdated crop reference degrades gracefully without crashing or substituting wrong crop
    async def _insert_orphan_listing() -> None:
        db = get_database()
        now = utc_now()
        orphan = ProduceListing(
            farmer_id=farmer.id,
            created_by_user_id=farmer.id,
            crop_id=uuid.uuid4(),
            status=ListingStatus.ACTIVE,
            total_quantity_grams=10_000,
            available_quantity_grams=10_000,
            floor_price_paise_per_kg=1500,
            harvested_at=now - timedelta(hours=1),
            spoilage_deadline_at=now + timedelta(hours=12),
            approx_location_label="Tenali",
            exact_pickup_address="Plot 3, Tenali",
        )
        await db[collections.PRODUCE_LISTINGS].insert_one(orphan.to_mongo())

    asyncio.run(_insert_orphan_listing())
    mine2 = client.get("/api/v1/listings/mine", headers={"Authorization": f"Bearer {farmer_token}"})
    assert mine2.status_code == 200
    orphan_row = next(r for r in mine2.json() if r["crop_code"] is None)
    assert orphan_row["crop_name_en"] is None
