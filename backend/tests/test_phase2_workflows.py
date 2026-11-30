import asyncio
from datetime import timedelta

from fastapi.testclient import TestClient

from app.core.security import hash_secret
from app.db import collections
from app.db.mongo import get_database, reset_mongo_clients
from app.modules.listings.models import CropCatalog
from app.modules.notifications.models import Notification, NotificationStatus
from app.modules.users.models import BuyerProfile, FarmerProfile, User, UserRole
from app.shared.time import utc_now


def _create_user_with_profile(
    client: TestClient,
    *,
    email: str,
    phone: str,
    role: UserRole,
) -> tuple[User, dict[str, str]]:
    user = User(
        email=email,
        phone_number=phone,
        full_name=f"Phase2 {role.value}",
        preferred_language="te" if role == UserRole.FARMER else "en",
        role=role,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )

    async def _insert() -> None:
        db = get_database()
        await db[collections.USERS].insert_one(user.to_mongo())
        if role == UserRole.FARMER:
            fp = FarmerProfile(
                user_id=user.id,
                village="Tenali",
                mandal="Tenali",
                district="Guntur",
                exact_pickup_address="Plot 10, Tenali",
            )
            await db[collections.FARMER_PROFILES].insert_one(fp.to_mongo())
        elif role == UserRole.BUYER:
            bp = BuyerProfile(
                user_id=user.id,
                business_name="Guntur Fresh Traders",
                district="Guntur",
                verification_status="VERIFIED",
            )
            await db[collections.BUYER_PROFILES].insert_one(bp.to_mongo())
        await reset_mongo_clients()

    asyncio.run(_insert())
    res = client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": phone, "pin": "1234"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    return user, {"Authorization": f"Bearer {token}"}


def test_admin_endpoints_crops_user_status_and_safeguards(client: TestClient) -> None:
    admin_user, admin_hdr = _create_user_with_profile(
        client,
        email="admin_p2@example.com",
        phone="+919822220001",
        role=UserRole.ADMIN,
    )
    farmer_user, farmer_hdr = _create_user_with_profile(
        client,
        email="farmer_p2@example.com",
        phone="+919822220002",
        role=UserRole.FARMER,
    )
    buyer_user, buyer_hdr = _create_user_with_profile(
        client,
        email="buyer_p2@example.com",
        phone="+919822220003",
        role=UserRole.BUYER,
    )

    # Non-admin denied
    assert client.get("/api/v1/admin/auctions", headers=farmer_hdr).status_code == 403
    assert client.get("/api/v1/admin/failed-collections", headers=buyer_hdr).status_code == 403
    assert client.get("/api/v1/admin/recovery", headers=farmer_hdr).status_code == 403
    assert (
        client.post(
            "/api/v1/crops",
            headers=farmer_hdr,
            json={"code": "MANGO", "name_en": "Mango", "name_te": "మామిడి"},
        ).status_code
        == 403
    )

    # Crop creation, duplicate rejection, edit, deactivate, and inactive listing lookup
    create_crop_res = client.post(
        "/api/v1/crops",
        headers=admin_hdr,
        json={
            "code": "MANGO",
            "name_en": "Mango",
            "name_te": "మామిడి",
            "name_hi": "आम",
            "name_ta": "மாம்பழம்",
            "default_shelf_life_hours": 72,
        },
    )
    assert create_crop_res.status_code == 201
    crop_id = create_crop_res.json()["id"]

    dup_crop_res = client.post(
        "/api/v1/crops",
        headers=admin_hdr,
        json={"code": "mango", "name_en": "Mango 2", "name_te": "మామిడి"},
    )
    assert dup_crop_res.status_code == 409

    # Create a listing using the new crop before deactivating it
    now = utc_now()
    listing_res = client.post(
        "/api/v1/listings",
        headers=farmer_hdr,
        json={
            "crop_id": crop_id,
            "quantity_value": 50,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": 3000,
            "harvested_at": (now - timedelta(hours=1)).isoformat(),
            "urgency_option": "WITHIN_24H",
            "quality_grade": "GRADE_A",
            "transport_responsibility": "BUYER_PICKUP",
            "approx_location_label": "Tenali, Guntur",
            "exact_pickup_address": "Plot 10, Tenali",
        },
    )
    assert listing_res.status_code == 201

    # Edit & deactivate crop
    patch_crop = client.patch(
        f"/api/v1/crops/{crop_id}",
        headers=admin_hdr,
        json={"name_en": "Banganapalli Mango", "is_active": False},
    )
    assert patch_crop.status_code == 200
    assert patch_crop.json()["is_active"] is False

    active_crops = client.get("/api/v1/crops").json()
    assert all(c["id"] != crop_id for c in active_crops)
    all_crops = client.get("/api/v1/crops?include_inactive=true").json()
    assert any(c["id"] == crop_id and c["name_en"] == "Banganapalli Mango" for c in all_crops)

    # Admin auctions & overview
    auctions = client.get("/api/v1/admin/auctions", headers=admin_hdr).json()
    assert len(auctions) == 1
    assert auctions[0]["farmer_name"] == farmer_user.full_name
    assert auctions[0]["crop_name_en"] == "Banganapalli Mango"

    overview = client.get("/api/v1/admin/overview", headers=admin_hdr).json()
    assert overview["total_farmers_count"] == 1
    assert overview["total_buyers_count"] == 1
    assert overview["verified_buyers_count"] == 1
    assert overview["active_auctions_count"] == 1

    # Admin cannot self-deactivate
    self_deact = client.patch(
        f"/api/v1/admin/users/{admin_user.id}/status",
        headers=admin_hdr,
        json={"is_active": False, "reason": "Testing self lockout"},
    )
    assert self_deact.status_code == 400

    # Deactivate buyer -> existing JWT immediately rejected
    deact_buyer = client.patch(
        f"/api/v1/admin/users/{buyer_user.id}/status",
        headers=admin_hdr,
        json={"is_active": False, "reason": "Policy violation test"},
    )
    assert deact_buyer.status_code == 200
    assert deact_buyer.json()["is_active"] is False
    assert client.get("/api/v1/buyers/me/profile", headers=buyer_hdr).status_code == 401

    # Audit events include actor_name & action
    audits = client.get("/api/v1/admin/audit-events", headers=admin_hdr).json()
    assert any(
        ev["action"] == "ADMIN_USER_STATUS_UPDATED" and ev["actor_name"] == admin_user.full_name
        for ev in audits
    )


def test_farmer_and_buyer_self_service_profiles_and_notifications(client: TestClient) -> None:
    farmer, farmer_hdr = _create_user_with_profile(
        client,
        email="farmer_prof@example.com",
        phone="+919822220004",
        role=UserRole.FARMER,
    )
    buyer, buyer_hdr = _create_user_with_profile(
        client,
        email="buyer_prof@example.com",
        phone="+919822220005",
        role=UserRole.BUYER,
    )

    # Role isolation on profile endpoints
    assert client.get("/api/v1/farmers/me/profile", headers=buyer_hdr).status_code == 403
    assert client.get("/api/v1/buyers/me/profile", headers=farmer_hdr).status_code == 403

    # Farmer updates allowed fields
    fp_res = client.patch(
        "/api/v1/farmers/me/profile",
        headers=farmer_hdr,
        json={
            "full_name": "Updated Farmer Name",
            "preferred_language": "en",
            "village": "Duggirala",
        },
    )
    assert fp_res.status_code == 200
    assert fp_res.json()["full_name"] == "Updated Farmer Name"
    assert fp_res.json()["preferred_language"] == "en"
    assert fp_res.json()["village"] == "Duggirala"

    # Farmer cannot inject phone_number or role
    bad_fp = client.patch(
        "/api/v1/farmers/me/profile",
        headers=farmer_hdr,
        json={"phone_number": "+919999999999"},
    )
    assert bad_fp.status_code == 422

    # Buyer updates business_name -> triggers re-verification (VERIFIED -> PENDING)
    bp_res = client.patch(
        "/api/v1/buyers/me/profile",
        headers=buyer_hdr,
        json={"business_name": "New Traders Co", "gstin": "37AAAAA0000A1Z5"},
    )
    assert bp_res.status_code == 200
    assert bp_res.json()["business_name"] == "New Traders Co"
    assert bp_res.json()["verification_status"] == "PENDING"

    # Buyer cannot set verification_status or reliability_score
    bad_bp = client.patch(
        "/api/v1/buyers/me/profile",
        headers=buyer_hdr,
        json={"verification_status": "VERIFIED"},
    )
    assert bad_bp.status_code == 422

    # Notifications ownership & acknowledge-all
    async def _seed_notifs() -> tuple[str, str]:
        db = get_database()
        n1 = Notification(
            user_id=farmer.id,
            event_id="p2-notif-1",
            event_type="BID_SUBMITTED",
            channel="in_app",
            title="New Bid",
            body="Bid received",
            status=NotificationStatus.DELIVERED,
        )
        n2 = Notification(
            user_id=farmer.id,
            event_id="p2-notif-2",
            event_type="AUCTION_CLOSED",
            channel="in_app",
            title="Auction Closed",
            body="Review proposal",
            status=NotificationStatus.DELIVERED,
        )
        n_other = Notification(
            user_id=buyer.id,
            event_id="p2-notif-3",
            event_type="BID_SUBMITTED",
            channel="in_app",
            title="Buyer Bid",
            body="Submitted",
            status=NotificationStatus.DELIVERED,
        )
        await db[collections.NOTIFICATIONS].insert_many(
            [n1.to_mongo(), n2.to_mongo(), n_other.to_mongo()]
        )
        await reset_mongo_clients()
        return str(n1.id), str(n_other.id)

    n1_id, other_id = asyncio.run(_seed_notifs())

    # Cannot ack another user's notification
    assert (
        client.post(
            f"/api/v1/notifications/{other_id}/acknowledge", headers=farmer_hdr, json={}
        ).status_code
        == 404
    )

    # Ack all marks farmer's 2 unread notifications as ACKNOWLEDGED
    ack_all = client.post("/api/v1/notifications/acknowledge-all", headers=farmer_hdr, json={})
    assert ack_all.status_code == 200
    assert ack_all.json()["acknowledged_count"] == 2

    farmer_notifs = client.get("/api/v1/notifications", headers=farmer_hdr).json()
    assert all(n["status"] == "ACKNOWLEDGED" and n["is_read"] is True for n in farmer_notifs)

    # Buyer notification remains untouched
    buyer_notifs = client.get("/api/v1/notifications", headers=buyer_hdr).json()
    assert len(buyer_notifs) == 1
    assert buyer_notifs[0]["id"] == other_id
    assert buyer_notifs[0]["is_read"] is False
    assert n1_id != other_id


def test_admin_failed_collections_and_recovery_classification(client: TestClient) -> None:
    _, admin_hdr = _create_user_with_profile(
        client,
        email="admin_fc@example.com",
        phone="+919822220006",
        role=UserRole.ADMIN,
    )
    _, farmer_hdr = _create_user_with_profile(
        client,
        email="farmer_fc@example.com",
        phone="+919822220007",
        role=UserRole.FARMER,
    )
    _, b1_hdr = _create_user_with_profile(
        client,
        email="b1_fc@example.com",
        phone="+919822220008",
        role=UserRole.BUYER,
    )
    _, b2_hdr = _create_user_with_profile(
        client,
        email="b2_fc@example.com",
        phone="+919822220009",
        role=UserRole.BUYER,
    )

    async def _seed_tomato() -> CropCatalog:
        db = get_database()
        c = CropCatalog(code="TOMATO", name_en="Tomato", name_te="టమాటా", default_shelf_life_hours=48)
        await db[collections.CROP_CATALOG].insert_one(c.to_mongo())
        await reset_mongo_clients()
        return c

    tomato = asyncio.run(_seed_tomato())
    now = utc_now()
    l_res = client.post(
        "/api/v1/listings",
        headers=farmer_hdr,
        json={
            "crop_id": str(tomato.id),
            "quantity_value": 100,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": 2000,
            "harvested_at": (now - timedelta(hours=1)).isoformat(),
            "urgency_option": "WITHIN_24H",
            "quality_grade": "GRADE_A",
            "transport_responsibility": "BUYER_PICKUP",
            "auto_allocate_approved": True,
            "approx_location_label": "Tenali",
            "exact_pickup_address": "Plot 1, Tenali",
        },
    )
    auction_id = l_res.json()["auction_id"]

    # Two buyers bid -> B1 wins, B2 is standby -> B1 cancels -> Recovery triggers
    b2_bid = client.post(
        f"/api/v1/auctions/{auction_id}/bids",
        headers=b2_hdr,
        json={
            "bid_price_paise_per_kg": 2200,
            "requested_quantity_grams": 100_000,
            "min_acceptable_grams": 50_000,
            "estimated_collection_at": (now + timedelta(hours=4)).isoformat(),
            "transport_responsibility": "BUYER_PICKUP",
            "estimated_transport_cost_paise": 5_000,
            "standby_until": (now + timedelta(hours=6)).isoformat(),
            "idempotency_key": "fc-b2",
        },
    )
    assert b2_bid.status_code == 201, b2_bid.text
    b1_bid = client.post(
        f"/api/v1/auctions/{auction_id}/bids",
        headers=b1_hdr,
        json={
            "bid_price_paise_per_kg": 2500,
            "requested_quantity_grams": 100_000,
            "min_acceptable_grams": 50_000,
            "estimated_collection_at": (now + timedelta(hours=4)).isoformat(),
            "transport_responsibility": "BUYER_PICKUP",
            "estimated_transport_cost_paise": 5_000,
            "standby_until": (now + timedelta(hours=6)).isoformat(),
            "idempotency_key": "fc-b1",
        },
    )
    assert b1_bid.status_code == 201, b1_bid.text
    run_id = client.post(
        f"/api/v1/allocations/auctions/{auction_id}/run",
        headers=farmer_hdr,
        json={"strategy": "REVENUE_FIRST", "min_net_revenue_paise": 0},
    ).json()["id"]
    client.post(f"/api/v1/allocations/{run_id}/approve", headers=farmer_hdr, json={})

    b1_orders = client.get("/api/v1/orders/mine", headers=b1_hdr).json()
    order_id = b1_orders[0]["id"]
    client.post(f"/api/v1/orders/{order_id}/confirm", headers=b1_hdr, json={})
    client.post(
        f"/api/v1/orders/{order_id}/cancel",
        headers=b1_hdr,
        json={"reason": "Truck breakdown"},
    )

    failed = client.get("/api/v1/admin/failed-collections", headers=admin_hdr).json()
    assert len(failed) == 1
    assert failed[0]["failure_classification"] == "CANCELLED_BY_BUYER"
    assert failed[0]["failure_reason"] == "Truck breakdown"

    recoveries = client.get("/api/v1/admin/recovery", headers=admin_hdr).json()
    assert len(recoveries) == 1
    assert recoveries[0]["recovered_quantity_grams"] == 100_000
    assert recoveries[0]["final_outcome"] == "RECOVERED"
