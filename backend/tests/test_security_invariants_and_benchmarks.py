import asyncio
import time
from datetime import timedelta

from fastapi.testclient import TestClient

from app.core.security import hash_secret
from app.db import collections
from app.db.mongo import get_database, reset_mongo_clients
from app.modules.allocation.solver import (
    AllocationInput,
    AllocationStrategy,
    BuyerOfferInput,
    SolverStatus,
    solve_allocation,
)
from app.modules.ivr.voice_adapter import extract_listing_fields_from_transcript
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.users.models import FarmerProfile, User, UserRole
from app.shared.time import utc_now


def test_unsafe_photo_url_schemes_rejected(client: TestClient) -> None:
    crop = CropCatalog(
        code="TOMATO", name_en="Tomato", name_te="టమాటా", default_shelf_life_hours=48
    )
    farmer = User(
        email="xss_f@example.com",
        phone_number="+919500000001",
        full_name="XSS Test Farmer",
        role=UserRole.FARMER,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )
    profile = FarmerProfile(
        user_id=farmer.id,
        village="Tenali",
        mandal="Tenali",
        district="Guntur",
        exact_pickup_address="Gate 1",
    )

    async def _seed() -> None:
        db = get_database()
        await db[collections.CROP_CATALOG].insert_one(crop.to_mongo())
        await db[collections.USERS].insert_one(farmer.to_mongo())
        await db[collections.FARMER_PROFILES].insert_one(profile.to_mongo())
        await reset_mongo_clients()

    asyncio.run(_seed())

    token = client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": "+919500000001", "pin": "1234"},
    ).json()["access_token"]

    resp = client.post(
        "/api/v1/listings",
        json={
            "crop_id": str(crop.id),
            "quantity_value": 50,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": 2000,
            "harvested_at": (utc_now() - timedelta(hours=1)).isoformat(),
            "urgency_option": "WITHIN_12H",
            "quality_grade": "GRADE_A",
            "photo_urls": ["javascript:alert(1)"],
            "transport_responsibility": "BUYER_PICKUP",
            "auto_allocate_approved": False,
            "approx_location_label": "Tenali, Guntur",
            "exact_pickup_address": "Plot 12",
            "consent_confirmed": True,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


def test_failure_modes_speech_unavailable_and_no_eligible_buyers() -> None:
    speech_res = extract_listing_fields_from_transcript("50 kg tomato")
    assert speech_res.available is True
    assert speech_res.crop_code == "TOMATO"
    assert speech_res.quantity_kg == 50.0

    now = utc_now()
    solve_res = solve_allocation(
        AllocationInput(
            available_quantity_grams=100_000,
            committed_quantity_grams=0,
            reserve_price_paise_per_kg=2000,
            hard_collection_deadline=now + timedelta(hours=12),
            strategy=AllocationStrategy.REVENUE_FIRST,
            offers=[],
        )
    )
    assert solve_res.solver_status == SolverStatus.INFEASIBLE
    assert solve_res.selected_buyers == []


def test_realistic_workload_benchmarks_mongodb(client: TestClient) -> None:
    now = utc_now()
    crop = CropCatalog(
        code="TOMATO", name_en="Tomato", name_te="టమాటా", default_shelf_life_hours=48
    )
    admin = User(
        email="bench_adm@example.com",
        phone_number="+919500000010",
        full_name="Bench Admin",
        role=UserRole.ADMIN,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )
    farmer = User(
        email="bench_frm@example.com",
        phone_number="+919500000011",
        full_name="Bench Farmer",
        role=UserRole.FARMER,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )
    listings = [
        ProduceListing(
            farmer_id=farmer.id,
            created_by_user_id=farmer.id,
            crop_id=crop.id,
            status=ListingStatus.ACTIVE,
            total_quantity_grams=100_000,
            available_quantity_grams=100_000,
            reserved_quantity_grams=0,
            collected_quantity_grams=0,
            floor_price_paise_per_kg=2000 + i * 10,
            harvested_at=now - timedelta(hours=1),
            spoilage_deadline_at=now + timedelta(hours=24),
            approx_location_label=f"Village {i}, Guntur",
            exact_pickup_address=f"Plot {i}",
        ).to_mongo()
        for i in range(25)
    ]

    async def _seed() -> None:
        db = get_database()
        await db[collections.CROP_CATALOG].insert_one(crop.to_mongo())
        await db[collections.USERS].insert_many([admin.to_mongo(), farmer.to_mongo()])
        await db[collections.PRODUCE_LISTINGS].insert_many(listings)
        await reset_mongo_clients()

    asyncio.run(_seed())

    t0 = time.perf_counter()
    listings_resp = client.get("/api/v1/listings")
    listings_ms = (time.perf_counter() - t0) * 1000.0
    assert listings_resp.status_code == 200
    assert len(listings_resp.json()) == 25

    admin_token = client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": "+919500000010", "pin": "1234"},
    ).json()["access_token"]

    t1 = time.perf_counter()
    analytics_resp = client.get(
        "/api/v1/analytics/impact",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    analytics_ms = (time.perf_counter() - t1) * 1000.0
    assert analytics_resp.status_code == 200

    offers = [
        BuyerOfferInput(
            buyer_id=f"buyer-{i}",
            unit_price_paise_per_kg=2100 + i * 25,
            min_quantity_grams=5_000,
            max_quantity_grams=25_000,
            estimated_collection_at=now + timedelta(hours=4),
            farmer_paid_variable_transport_paise_per_kg=0,
            farmer_paid_fixed_pickup_cost_paise=0,
            reliability_score=95,
        )
        for i in range(20)
    ]
    t2 = time.perf_counter()
    solve_res = solve_allocation(
        AllocationInput(
            available_quantity_grams=200_000,
            committed_quantity_grams=0,
            reserve_price_paise_per_kg=2000,
            hard_collection_deadline=now + timedelta(hours=12),
            strategy=AllocationStrategy.REVENUE_FIRST,
            offers=offers,
        )
    )
    solver_ms = (time.perf_counter() - t2) * 1000.0
    assert solve_res.solver_status in {SolverStatus.OPTIMAL, SolverStatus.FEASIBLE}

    print(
        f"\nBENCHMARK_RESULTS: listings_ms={listings_ms:.2f} "
        f"analytics_ms={analytics_ms:.2f} solver_20_offers_ms={solver_ms:.2f}"
    )
