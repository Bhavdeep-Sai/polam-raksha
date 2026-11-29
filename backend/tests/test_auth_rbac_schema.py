import asyncio
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import WriteError

from app.core.security import hash_secret
from app.db import collections
from app.db.document import atomic_reserve_inventory
from app.db.migrations import ALL_COLLECTIONS
from app.db.mongo import get_database, reset_mongo_clients
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.users.models import AssistedAccessRelationship, User, UserRole
from app.shared.time import utc_now
from scripts.seed_demo import seed_demo_data


def _create_crop_sync() -> CropCatalog:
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


def _register_and_login(
    client: TestClient,
    *,
    phone: str,
    role: str,
    pin: str = "1234",
) -> tuple[str, dict[str, str]]:
    otp_res = client.post(
        "/api/v1/auth/otp/request",
        json={"phone_number": phone, "purpose": "REGISTER"},
    )
    assert otp_res.status_code == 200, otp_res.text
    otp_code = otp_res.json()["dev_otp_preview"]
    assert otp_code

    reg_payload: dict[str, object] = {
        "full_name": f"Test {role}",
        "role": role,
        "phone_number": phone,
        "pin": pin,
        "otp": otp_code,
        "preferred_language": "te",
    }
    if role == "FARMER":
        reg_payload["village"] = "Tadikonda"
        reg_payload["mandal"] = "Tadikonda"
        reg_payload["district"] = "Guntur"
        reg_payload["exact_pickup_address"] = "Secret Farm Gate 9, Tadikonda"

    reg_res = client.post("/api/v1/auth/register", json=reg_payload)
    assert reg_res.status_code == 201, reg_res.text
    assert reg_res.json()["is_phone_verified"] is True

    login_res = client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": phone, "pin": pin},
    )
    assert login_res.status_code == 200, login_res.text
    token = login_res.json()["access_token"]
    return token, {"Authorization": f"Bearer {token}"}


def test_passwords_and_pins_are_hashed_not_plaintext(client: TestClient) -> None:
    _register_and_login(
        client,
        phone="+919876543210",
        role="FARMER",
        pin="4829",
    )

    async def _check() -> User | None:
        db = get_database()
        doc = await db[collections.USERS].find_one({"phone_number": "+919876543210"})
        await reset_mongo_clients()
        return User.from_mongo(doc)

    user = asyncio.run(_check())
    assert user is not None
    assert user.email is None
    assert user.is_phone_verified is True
    assert user.pin_hash is not None
    assert user.pin_hash != "4829"
    assert user.pin_hash.startswith("$argon2")


def test_invalid_login_and_pin_lockout_are_rejected(client: TestClient) -> None:
    _register_and_login(
        client,
        phone="+919876543211",
        role="FARMER",
        pin="5678",
    )

    client.post(
        "/api/v1/auth/otp/request",
        json={"phone_number": "+919876543299", "purpose": "REGISTER"},
    )
    bad_otp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Bad OTP",
            "role": "FARMER",
            "phone_number": "+919876543299",
            "pin": "1234",
            "otp": "000000",
        },
    )
    assert bad_otp.status_code == 401
    assert bad_otp.json()["error"]["code"] == "invalid_otp"

    for _ in range(5):
        bad_pin = client.post(
            "/api/v1/auth/pin-login",
            json={"phone_number": "+919876543211", "pin": "0000"},
        )
        assert bad_pin.status_code == 401

    locked = client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": "+919876543211", "pin": "5678"},
    )
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "pin_locked"


def test_unauthorized_users_cannot_access_protected_routes(client: TestClient) -> None:
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "not_authenticated"


def test_buyers_cannot_perform_farmer_actions_and_farmers_isolated(
    client: TestClient,
) -> None:
    crop = _create_crop_sync()
    _, farmer1_hdr = _register_and_login(
        client,
        phone="+919800000001",
        role="FARMER",
    )
    _, farmer2_hdr = _register_and_login(
        client,
        phone="+919800000002",
        role="FARMER",
    )
    _, buyer_hdr = _register_and_login(
        client,
        phone="+919800000003",
        role="BUYER",
    )

    now = utc_now()
    listing_payload = {
        "crop_id": str(crop.id),
        "total_quantity_grams": 100_000,
        "floor_price_paise_per_kg": 2000,
        "harvested_at": (now - timedelta(hours=1)).isoformat(),
        "spoilage_deadline_at": (now + timedelta(hours=24)).isoformat(),
        "approx_location_label": "Tadikonda, Guntur",
        "exact_pickup_address": "Private Plot 99, Tadikonda",
    }

    buyer_create = client.post("/api/v1/listings", json=listing_payload, headers=buyer_hdr)
    assert buyer_create.status_code == 403

    farmer_create = client.post("/api/v1/listings", json=listing_payload, headers=farmer1_hdr)
    assert farmer_create.status_code == 201
    listing_id = farmer_create.json()["id"]

    public_res = client.get("/api/v1/listings")
    assert public_res.status_code == 200
    assert "exact_pickup_address" not in public_res.json()[0]

    other_patch = client.patch(
        f"/api/v1/listings/{listing_id}",
        json={"floor_price_paise_per_kg": 1500},
        headers=farmer2_hdr,
    )
    assert other_patch.status_code == 403


def test_operator_assisted_access_and_admin_impersonation_blocked(
    client: TestClient,
) -> None:
    crop = _create_crop_sync()
    _register_and_login(
        client,
        phone="+919811111111",
        role="FARMER",
    )

    async def _seed_op_and_admin() -> tuple[User, User, User]:
        db = get_database()
        farmer_doc = await db[collections.USERS].find_one({"phone_number": "+919811111111"})
        farmer = User.from_mongo(farmer_doc)
        assert farmer is not None
        operator = User(
            phone_number="+919822222222",
            full_name="Operator One",
            role=UserRole.OPERATOR,
            pin_hash=hash_secret("1234"),
        )
        admin = User(
            phone_number="+919833333333",
            full_name="Admin One",
            role=UserRole.ADMIN,
            pin_hash=hash_secret("9999"),
        )
        await db[collections.USERS].insert_many([operator.to_mongo(), admin.to_mongo()])
        await reset_mongo_clients()
        return farmer, operator, admin

    farmer, operator, _admin = asyncio.run(_seed_op_and_admin())

    op_token = client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": "+919822222222", "pin": "1234"},
    ).json()["access_token"]
    op_hdr = {"Authorization": f"Bearer {op_token}"}

    admin_token = client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": "+919833333333", "pin": "9999"},
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_token}"}

    unassigned_res = client.get(f"/api/v1/farmers/{farmer.id}/profile", headers=op_hdr)
    assert unassigned_res.status_code == 403
    assert unassigned_res.json()["error"]["code"] == "operator_not_assigned"

    now = utc_now()
    admin_create = client.post(
        "/api/v1/listings",
        json={
            "farmer_id": str(farmer.id),
            "crop_id": str(crop.id),
            "total_quantity_grams": 50_000,
            "floor_price_paise_per_kg": 1800,
            "harvested_at": (now - timedelta(hours=1)).isoformat(),
            "spoilage_deadline_at": (now + timedelta(hours=24)).isoformat(),
            "approx_location_label": "Tadikonda",
            "exact_pickup_address": "Plot 1",
        },
        headers=admin_hdr,
    )
    assert admin_create.status_code == 403

    async def _assign_op() -> None:
        db = get_database()
        rel = AssistedAccessRelationship(
            operator_id=operator.id,
            farmer_id=farmer.id,
            is_active=True,
        )
        await db[collections.ASSISTED_ACCESS_RELATIONSHIPS].insert_one(rel.to_mongo())
        await reset_mongo_clients()

    asyncio.run(_assign_op())

    assigned_res = client.get(f"/api/v1/farmers/{farmer.id}/profile", headers=op_hdr)
    assert assigned_res.status_code == 200
    assert assigned_res.json()["exact_pickup_address"] == "Secret Farm Gate 9, Tadikonda"

    async def _check_audit() -> dict[str, object] | None:
        db = get_database()
        audit = await db[collections.AUDIT_EVENTS].find_one(
            {
                "actor_user_id": str(operator.id),
                "acting_as_farmer_id": str(farmer.id),
                "action": "OPERATOR_VIEWED_FARMER_PROFILE",
            }
        )
        await reset_mongo_clients()
        return audit

    assert asyncio.run(_check_audit()) is not None


def test_refresh_token_rotation_csrf_and_logout(client: TestClient) -> None:
    _register_and_login(
        client,
        phone="+919844444444",
        role="BUYER",
    )

    no_csrf = client.post("/api/v1/auth/refresh")
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "csrf_validation_failed"

    csrf_token = client.cookies.get("polam_csrf_token")
    first_refresh = client.cookies.get("polam_refresh_token")
    assert csrf_token and first_refresh

    rotated = client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert rotated.status_code == 200
    second_refresh = client.cookies.get("polam_refresh_token")
    second_csrf = client.cookies.get("polam_csrf_token")
    assert second_refresh and second_refresh != first_refresh

    client.cookies.clear()
    reuse = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": first_refresh},
    )
    assert reuse.status_code == 401
    assert reuse.json()["error"]["code"] == "refresh_token_reused"

    assert second_csrf and second_refresh
    blocked = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": second_refresh},
    )
    assert blocked.status_code == 401

    client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": "+919844444444", "pin": "1234"},
    )
    logout_csrf = client.cookies.get("polam_csrf_token") or ""
    logout_res = client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": logout_csrf},
    )
    assert logout_res.status_code == 200
    assert logout_res.json()["status"] == "logged_out"


@pytest.mark.asyncio
async def test_invalid_inventory_values_rejected_by_database(
    mongo_db: AsyncDatabase[dict[str, object]],
) -> None:
    crop = CropCatalog(code="TOMATO", name_en="Tomato", name_te="టమాటా")
    farmer = User(
        phone_number="+919855555555",
        full_name="Inventory Farmer",
        role=UserRole.FARMER,
        pin_hash=hash_secret("1234"),
    )
    await mongo_db[collections.CROP_CATALOG].insert_one(crop.to_mongo())
    await mongo_db[collections.USERS].insert_one(farmer.to_mongo())

    now = utc_now()
    # Direct negative quantity insert must be rejected by MongoDB $jsonSchema validator
    with pytest.raises(WriteError):
        await mongo_db[collections.PRODUCE_LISTINGS].insert_one(
            {
                "_id": str(uuid.uuid4()),
                "farmer_id": str(farmer.id),
                "created_by_user_id": str(farmer.id),
                "crop_id": str(crop.id),
                "status": ListingStatus.ACTIVE.value,
                "total_quantity_grams": 1000,
                "available_quantity_grams": -10,
                "reserved_quantity_grams": 0,
                "collected_quantity_grams": 0,
                "floor_price_paise_per_kg": 1000,
                "harvested_at": now,
                "spoilage_deadline_at": now + timedelta(hours=10),
                "version": 1,
            }
        )

    # Atomic conditional reservation prevents overselling beyond available_quantity_grams
    valid_listing = ProduceListing(
        farmer_id=farmer.id,
        created_by_user_id=farmer.id,
        crop_id=crop.id,
        status=ListingStatus.ACTIVE,
        total_quantity_grams=1000,
        available_quantity_grams=800,
        reserved_quantity_grams=200,
        collected_quantity_grams=0,
        floor_price_paise_per_kg=1000,
        harvested_at=now,
        spoilage_deadline_at=now + timedelta(hours=10),
        approx_location_label="Guntur",
        exact_pickup_address="Plot 1",
    )
    await mongo_db[collections.PRODUCE_LISTINGS].insert_one(valid_listing.to_mongo())

    # Attempting to reserve 900g when only 800g is available must fail atomically
    from app.core.errors import AppError

    with pytest.raises(AppError) as exc_info:
        await atomic_reserve_inventory(
            mongo_db, listing_id=valid_listing.id, reserve_grams=900
        )
    assert exc_info.value.code == "insufficient_inventory"


@pytest.mark.asyncio
async def test_demo_seeder_populates_simulated_data(
    mongo_db: AsyncDatabase[dict[str, object]],
) -> None:
    await seed_demo_data(mongo_db)
    crops = await mongo_db[collections.CROP_CATALOG].find({}).to_list(length=50)
    assert len(crops) == 5
    simulated_listings = await mongo_db[collections.PRODUCE_LISTINGS].find(
        {"is_simulated": True}
    ).to_list(length=50)
    assert len(simulated_listings) == 1
    assert uuid.UUID(str(simulated_listings[0]["_id"]))
    assert len(ALL_COLLECTIONS) >= 20
