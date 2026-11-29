import asyncio
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient

from app.core.security import hash_secret
from app.db import collections
from app.db.mongo import get_database, reset_mongo_clients
from app.modules.auctions.models import AuctionStatus
from app.modules.listings.models import CropCatalog, ListingStatus
from app.modules.users.models import User, UserRole
from app.shared.time import utc_now


def _seed_crop() -> CropCatalog:
    async def _run() -> CropCatalog:
        db = get_database()
        crop = CropCatalog(
            code="TOMATO",
            name_en="Tomato",
            name_te="టమాటా",
            default_shelf_life_hours=48,
        )
        await db[collections.CROP_CATALOG].insert_one(crop.to_mongo())
        await reset_mongo_clients()
        return crop

    return asyncio.run(_run())


def _login_user(
    client: TestClient,
    *,
    email: str,
    phone: str,
    role: UserRole,
) -> tuple[User, dict[str, str]]:
    user = User(
        email=email,
        phone_number=phone,
        full_name=f"User {role.value}",
        preferred_language="te",
        role=role,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )

    async def _insert() -> None:
        db = get_database()
        await db[collections.USERS].insert_one(user.to_mongo())
        await reset_mongo_clients()

    asyncio.run(_insert())

    res = client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": phone, "pin": "1234"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    return user, {"Authorization": f"Bearer {token}"}


def test_valid_listings_create_auctions_with_feasible_deadlines(
    client: TestClient,
) -> None:
    crop = _seed_crop()
    _, farmer_hdr = _login_user(
        client,
        email="f_sched@example.com",
        phone="+919700000001",
        role=UserRole.FARMER,
    )

    res_12h = client.post(
        "/api/v1/listings",
        json={
            "crop_id": str(crop.id),
            "quantity_value": 2,
            "quantity_unit": "QUINTAL",
            "floor_price_paise_per_kg": 2200,
            "harvested_at": (utc_now() - timedelta(hours=1)).isoformat(),
            "urgency_option": "WITHIN_12H",
            "quality_grade": "GRADE_A",
            "transport_responsibility": "BUYER_PICKUP",
            "approx_location_label": "Tadikonda, Guntur",
            "exact_pickup_address": "Plot 7, Tadikonda",
        },
        headers=farmer_hdr,
    )
    assert res_12h.status_code == 201, res_12h.text
    data = res_12h.json()
    assert data["total_quantity_grams"] == 200_000
    assert data["is_direct_offer_mode"] is False
    assert data["auction_status"] == AuctionStatus.OPEN.value
    assert data["bidding_hard_close_at"] < data["spoilage_deadline_at"]

    async def _check_auction() -> dict[str, object] | None:
        db = get_database()
        doc = await db[collections.AUCTIONS].find_one({"listing_id": data["id"]})
        await reset_mongo_clients()
        return doc

    assert asyncio.run(_check_auction()) is not None

    res_2h = client.post(
        "/api/v1/listings",
        json={
            "crop_id": str(crop.id),
            "quantity_value": 50,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": 1800,
            "harvested_at": (utc_now() - timedelta(hours=1)).isoformat(),
            "urgency_option": "WITHIN_2H",
            "approx_location_label": "Tenali, Guntur",
            "exact_pickup_address": "Plot 9, Tenali",
        },
        headers=farmer_hdr,
    )
    assert res_2h.status_code == 201
    assert res_2h.json()["is_direct_offer_mode"] is True


def test_invalid_quantities_prices_and_expired_deadlines_rejected(
    client: TestClient,
) -> None:
    crop = _seed_crop()
    _, farmer_hdr = _login_user(
        client,
        email="f_invalid@example.com",
        phone="+919700000002",
        role=UserRole.FARMER,
    )

    now = utc_now()

    bad_qty = client.post(
        "/api/v1/listings",
        json={
            "crop_id": str(crop.id),
            "quantity_value": 0,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": 2000,
            "harvested_at": now.isoformat(),
            "urgency_option": "WITHIN_12H",
            "approx_location_label": "Guntur",
            "exact_pickup_address": "Plot 1",
        },
        headers=farmer_hdr,
    )
    assert bad_qty.status_code == 422

    bad_price = client.post(
        "/api/v1/listings",
        json={
            "crop_id": str(crop.id),
            "quantity_value": 50,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": -100,
            "harvested_at": now.isoformat(),
            "urgency_option": "WITHIN_12H",
            "approx_location_label": "Guntur",
            "exact_pickup_address": "Plot 1",
        },
        headers=farmer_hdr,
    )
    assert bad_price.status_code == 422

    expired_deadline = client.post(
        "/api/v1/listings",
        json={
            "crop_id": str(crop.id),
            "quantity_value": 50,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": 2000,
            "harvested_at": (now - timedelta(hours=3)).isoformat(),
            "urgency_option": "CUSTOM",
            "spoilage_deadline_at": (now - timedelta(minutes=10)).isoformat(),
            "approx_location_label": "Guntur",
            "exact_pickup_address": "Plot 1",
        },
        headers=farmer_hdr,
    )
    assert expired_deadline.status_code == 422
    assert expired_deadline.json()["error"]["code"] == "expired_collection_deadline"

    infeasible = client.post(
        "/api/v1/listings",
        json={
            "crop_id": str(crop.id),
            "quantity_value": 50,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": 2000,
            "harvested_at": (now - timedelta(hours=1)).isoformat(),
            "urgency_option": "CUSTOM",
            "spoilage_deadline_at": (now + timedelta(minutes=20)).isoformat(),
            "approx_location_label": "Guntur",
            "exact_pickup_address": "Plot 1",
        },
        headers=farmer_hdr,
    )
    assert infeasible.status_code == 422
    assert infeasible.json()["error"]["code"] == "infeasible_deadline_schedule"


def test_assisted_registration_records_consent_and_rejects_unauthorized_operator(
    client: TestClient,
) -> None:
    crop = _seed_crop()
    operator_1, op1_hdr = _login_user(
        client,
        email="op_a@example.com",
        phone="+919700000003",
        role=UserRole.OPERATOR,
    )
    _, op2_hdr = _login_user(
        client,
        email="op_b@example.com",
        phone="+919700000004",
        role=UserRole.OPERATOR,
    )

    no_consent = client.post(
        "/api/v1/farmers/assisted",
        json={
            "full_name": "సుబ్బారావు",
            "preferred_language": "te",
            "village": "Pedakakani",
            "district": "Guntur",
            "consent_method": "IN_PERSON_VERBAL",
            "consent_confirmed": False,
        },
        headers=op1_hdr,
    )
    assert no_consent.status_code == 422
    assert no_consent.json()["error"]["code"] == "farmer_consent_required"

    onboard_res = client.post(
        "/api/v1/farmers/assisted",
        json={
            "full_name": "సుబ్బారావు",
            "preferred_language": "te",
            "village": "Pedakakani",
            "district": "Guntur",
            "consent_method": "IN_PERSON_VERBAL",
            "consent_confirmed": True,
        },
        headers=op1_hdr,
    )
    assert onboard_res.status_code == 201, onboard_res.text
    farmer_id = onboard_res.json()["farmer_id"]

    unauth_list = client.post(
        "/api/v1/listings",
        json={
            "farmer_id": farmer_id,
            "crop_id": str(crop.id),
            "quantity_value": 40,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": 1900,
            "harvested_at": (utc_now() - timedelta(hours=1)).isoformat(),
            "urgency_option": "WITHIN_6H",
            "approx_location_label": "Pedakakani, Guntur",
            "exact_pickup_address": "Pedakakani Center",
            "consent_confirmed": True,
        },
        headers=op2_hdr,
    )
    assert unauth_list.status_code == 403
    assert unauth_list.json()["error"]["code"] == "operator_not_assigned"

    auth_list = client.post(
        "/api/v1/listings",
        json={
            "farmer_id": farmer_id,
            "crop_id": str(crop.id),
            "quantity_value": 40,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": 1900,
            "harvested_at": (utc_now() - timedelta(hours=1)).isoformat(),
            "urgency_option": "WITHIN_6H",
            "approx_location_label": "Pedakakani, Guntur",
            "exact_pickup_address": "Pedakakani Center",
            "consent_confirmed": True,
        },
        headers=op1_hdr,
    )
    assert auth_list.status_code == 201

    async def _check_audit() -> dict[str, object] | None:
        db = get_database()
        doc = await db[collections.AUDIT_EVENTS].find_one(
            {"actor_user_id": str(operator_1.id), "action": "LISTING_CREATED"}
        )
        await reset_mongo_clients()
        return doc

    audit = asyncio.run(_check_audit())
    assert audit is not None
    assert str(audit["acting_as_farmer_id"]) == farmer_id


def test_committed_inventory_cannot_be_silently_changed(
    client: TestClient,
) -> None:
    crop = _seed_crop()
    _, farmer_hdr = _login_user(
        client,
        email="f_commit@example.com",
        phone="+919700000005",
        role=UserRole.FARMER,
    )

    create_res = client.post(
        "/api/v1/listings",
        json={
            "crop_id": str(crop.id),
            "quantity_value": 100,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": 2000,
            "harvested_at": (utc_now() - timedelta(hours=1)).isoformat(),
            "urgency_option": "WITHIN_24H",
            "approx_location_label": "Guntur",
            "exact_pickup_address": "Plot 5",
        },
        headers=farmer_hdr,
    )
    assert create_res.status_code == 201
    listing_id = create_res.json()["id"]

    async def _simulate_committed() -> None:
        db = get_database()
        await db[collections.PRODUCE_LISTINGS].update_one(
            {"_id": str(uuid.UUID(listing_id))},
            {
                "$set": {
                    "available_quantity_grams": 60_000,
                    "reserved_quantity_grams": 40_000,
                    "status": ListingStatus.PARTIALLY_ALLOCATED.value,
                }
            },
        )
        await reset_mongo_clients()

    asyncio.run(_simulate_committed())

    price_change = client.patch(
        f"/api/v1/listings/{listing_id}",
        json={"floor_price_paise_per_kg": 2500},
        headers=farmer_hdr,
    )
    assert price_change.status_code == 409
    assert price_change.json()["error"]["code"] == "committed_inventory_locked"

    cancel_uncommitted = client.post(
        f"/api/v1/listings/{listing_id}/cancel-uncommitted",
        headers=farmer_hdr,
    )
    assert cancel_uncommitted.status_code == 200
    body = cancel_uncommitted.json()
    assert body["available_quantity_grams"] == 0
    assert body["reserved_quantity_grams"] == 40_000
    assert body["total_quantity_grams"] == 40_000
    assert body["status"] == ListingStatus.FULLY_ALLOCATED.value
