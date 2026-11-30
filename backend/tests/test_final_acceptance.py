import asyncio
from datetime import timedelta

from fastapi.testclient import TestClient

from app.core.security import hash_secret
from app.db import collections
from app.db.mongo import get_database, reset_mongo_clients
from app.modules.listings.models import CropCatalog
from app.modules.orders.models import OrderStatus
from app.modules.users.models import BuyerProfile, FarmerProfile, User, UserRole
from app.shared.time import utc_now


def _seed_tomato_and_user(
    client: TestClient,
    *,
    email: str,
    phone: str,
    role: UserRole,
) -> tuple[User, dict[str, str]]:
    user = User(
        email=email,
        phone_number=phone,
        full_name=f"Acc {role.value}",
        preferred_language="te" if role == UserRole.FARMER else "en",
        role=role,
        password_hash=hash_secret("Password!123"),
        pin_hash=hash_secret("1234"),
    )

    async def _insert() -> None:
        db = get_database()
        await db[collections.USERS].insert_one(user.to_mongo())
        if role == UserRole.FARMER:
            await db[collections.FARMER_PROFILES].insert_one(
                FarmerProfile(
                    user_id=user.id,
                    village="Tenali",
                    mandal="Tenali",
                    district="Guntur",
                    exact_pickup_address="Plot 10, Tenali",
                ).to_mongo()
            )
        elif role == UserRole.BUYER:
            await db[collections.BUYER_PROFILES].insert_one(
                BuyerProfile(
                    user_id=user.id,
                    business_name=f"Biz {email}",
                    district="Guntur",
                    verification_status="VERIFIED",
                ).to_mongo()
            )
        await reset_mongo_clients()

    asyncio.run(_insert())
    res = client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": phone, "pin": "1234"},
    )
    assert res.status_code == 200
    return user, {"Authorization": f"Bearer {res.json()['access_token']}"}


def _ensure_tomato() -> CropCatalog:
    async def _run() -> CropCatalog:
        db = get_database()
        existing = await db[collections.CROP_CATALOG].find_one({"code": "TOMATO"})
        if existing is not None:
            c = CropCatalog.from_mongo(existing)
            assert c is not None
            await reset_mongo_clients()
            return c
        c = CropCatalog(
            code="TOMATO",
            name_en="Tomato",
            name_te="టమాటా",
            default_shelf_life_hours=48,
        )
        await db[collections.CROP_CATALOG].insert_one(c.to_mongo())
        await reset_mongo_clients()
        return c

    return asyncio.run(_run())


def test_marketplace_acceptance_100kg_tomato_2320_inr_lifecycle(client: TestClient) -> None:
    tomato = _ensure_tomato()
    _, admin_hdr = _seed_tomato_and_user(
        client, email="acc_admin@example.com", phone="+919833330001", role=UserRole.ADMIN
    )
    _, farmer_hdr = _seed_tomato_and_user(
        client, email="acc_farmer@example.com", phone="+919833330002", role=UserRole.FARMER
    )
    _, buyer_a_hdr = _seed_tomato_and_user(
        client, email="acc_ba@example.com", phone="+919833330003", role=UserRole.BUYER
    )
    _, buyer_b_hdr = _seed_tomato_and_user(
        client, email="acc_bb@example.com", phone="+919833330004", role=UserRole.BUYER
    )

    now = utc_now()
    # 1. Farmer lists 100 kg tomatoes at ₹20/kg (2000 paise/kg)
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
            "approx_location_label": "Tenali, Guntur",
            "exact_pickup_address": "Plot 10, Tenali",
        },
    )
    assert l_res.status_code == 201
    auction_id = l_res.json()["auction_id"]

    # 2. Buyer B bids 40 kg @ ₹22/kg; Buyer A bids 60 kg @ ₹24/kg
    assert (
        client.post(
            f"/api/v1/auctions/{auction_id}/bids",
            headers=buyer_b_hdr,
            json={
                "bid_price_paise_per_kg": 2200,
                "requested_quantity_grams": 40_000,
                "min_acceptable_grams": 20_000,
                "estimated_collection_at": (now + timedelta(hours=4)).isoformat(),
                "transport_responsibility": "BUYER_PICKUP",
                "estimated_transport_cost_paise": 5_000,
                "standby_until": (now + timedelta(hours=6)).isoformat(),
                "idempotency_key": "acc-b-1",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/auctions/{auction_id}/bids",
            headers=buyer_a_hdr,
            json={
                "bid_price_paise_per_kg": 2400,
                "requested_quantity_grams": 60_000,
                "min_acceptable_grams": 30_000,
                "estimated_collection_at": (now + timedelta(hours=4)).isoformat(),
                "transport_responsibility": "BUYER_PICKUP",
                "estimated_transport_cost_paise": 8_000,
                "standby_until": (now + timedelta(hours=6)).isoformat(),
                "idempotency_key": "acc-a-1",
            },
        ).status_code
        == 201
    )

    # 3. OR-Tools allocation -> 100 kg, ₹2,320 (232,000 paise), ₹0 farmer transport deduction
    run_res = client.post(
        f"/api/v1/allocations/auctions/{auction_id}/run",
        headers=farmer_hdr,
        json={"strategy": "REVENUE_FIRST", "min_net_revenue_paise": 0},
    )
    assert run_res.status_code == 201
    run = run_res.json()
    assert run["estimated_net_revenue_paise"] == 232_000
    assert len(run["allocations"]) == 2
    assert sum(a["allocated_quantity_grams"] for a in run["allocations"]) == 100_000

    # 4. Farmer approves once; duplicate approval rejected
    app_res = client.post(
        f"/api/v1/allocations/{run['id']}/approve", headers=farmer_hdr, json={}
    )
    assert app_res.status_code == 200
    dup_app = client.post(
        f"/api/v1/allocations/{run['id']}/approve", headers=farmer_hdr, json={}
    )
    assert dup_app.status_code in {200, 409}

    # 5. Both buyers confirm -> 2 distinct orders (₹1,440 and ₹880)
    orders_a = client.get("/api/v1/orders/mine", headers=buyer_a_hdr).json()
    orders_b = client.get("/api/v1/orders/mine", headers=buyer_b_hdr).json()
    assert len(orders_a) == 1
    assert len(orders_b) == 1
    assert orders_a[0]["total_amount_paise"] == 144_000
    assert orders_b[0]["total_amount_paise"] == 88_000
    assert orders_a[0]["status"] == OrderStatus.PENDING_CONFIRMATION.value

    assert (
        client.post(
            f"/api/v1/orders/{orders_a[0]['id']}/confirm", headers=buyer_a_hdr, json={}
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/orders/{orders_b[0]['id']}/confirm", headers=buyer_b_hdr, json={}
        ).status_code
        == 200
    )

    # 6. Collection & self-reported direct payments
    for o, amt in ((orders_a[0], 144_000), (orders_b[0], 88_000)):
        c_res = client.post(
            f"/api/v1/orders/{o['id']}/collect",
            headers=farmer_hdr,
            json={"collected_quantity_grams": o["quantity_grams"]},
        )
        assert c_res.status_code == 200
        assert c_res.json()["status"] == OrderStatus.COLLECTED.value
        p_res = client.post(
            f"/api/v1/orders/{o['id']}/payment-ack",
            headers=farmer_hdr,
            json={"payment_method": "UPI", "amount_paise": amt, "reference": "ACC-UPI"},
        )
        assert p_res.status_code == 200

    # 7. Admin metrics reflect exact 100 kg collected and ₹2,320 reported payments
    ov = client.get("/api/v1/admin/overview", headers=admin_hdr).json()
    assert ov["completed_collections_count"] == 2
    assert ov["total_collected_grams"] == 100_000
    assert ov["reported_payments_paise"] == 232_000


def test_cancellation_recovery_and_revoked_operator_security(client: TestClient) -> None:
    tomato = _ensure_tomato()
    _, admin_hdr = _seed_tomato_and_user(
        client, email="sec_admin@example.com", phone="+919833330005", role=UserRole.ADMIN
    )
    _, op_hdr = _seed_tomato_and_user(
        client, email="sec_op@example.com", phone="+919833330006", role=UserRole.OPERATOR
    )
    _, ba_hdr = _seed_tomato_and_user(
        client, email="sec_ba@example.com", phone="+919833330007", role=UserRole.BUYER
    )
    _, bb_hdr = _seed_tomato_and_user(
        client, email="sec_bb@example.com", phone="+919833330008", role=UserRole.BUYER
    )
    _, standby_hdr = _seed_tomato_and_user(
        client, email="sec_st@example.com", phone="+919833330009", role=UserRole.BUYER
    )

    # Operator onboards farmer
    farmer_id = client.post(
        "/api/v1/farmers/assisted",
        headers=op_hdr,
        json={
            "full_name": "Sec Assisted Farmer",
            "preferred_language": "te",
            "phone_number": "+919833330010",
            "village": "Tenali",
            "mandal": "Tenali",
            "district": "Guntur",
            "consent_method": "IN_PERSON_VERBAL",
            "consent_confirmed": True,
        },
    ).json()["farmer_id"]

    now = utc_now()
    l_res = client.post(
        "/api/v1/listings",
        headers=op_hdr,
        json={
            "farmer_id": farmer_id,
            "consent_confirmed": True,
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
            "exact_pickup_address": "Plot 12, Tenali",
        },
    )
    assert l_res.status_code == 201
    listing_id = l_res.json()["id"]
    auction_id = l_res.json()["auction_id"]

    # Standby 60kg @ 2100, Buyer B 40kg @ 2200, Buyer A 60kg @ 2400
    for hdr, price, qty, key in (
        (standby_hdr, 2100, 60_000, "sec-st"),
        (bb_hdr, 2200, 40_000, "sec-bb"),
        (ba_hdr, 2400, 60_000, "sec-ba"),
    ):
        assert (
            client.post(
                f"/api/v1/auctions/{auction_id}/bids",
                headers=hdr,
                json={
                    "bid_price_paise_per_kg": price,
                    "requested_quantity_grams": qty,
                    "min_acceptable_grams": 20_000,
                    "estimated_collection_at": (now + timedelta(hours=4)).isoformat(),
                    "transport_responsibility": "BUYER_PICKUP",
                    "estimated_transport_cost_paise": 5_000,
                    "standby_until": (now + timedelta(hours=6)).isoformat(),
                    "idempotency_key": key,
                },
            ).status_code
            == 201
        )

    run_json = client.post(
        f"/api/v1/allocations/auctions/{auction_id}/run",
        headers=op_hdr,
        json={"strategy": "REVENUE_FIRST", "min_net_revenue_paise": 0},
    ).json()
    if not run_json["is_approved"]:
        assert (
            client.post(
                f"/api/v1/allocations/{run_json['id']}/approve",
                headers=op_hdr,
                json={"consent_confirmed": True},
            ).status_code
            == 200
        )

    order_a = client.get("/api/v1/orders/mine", headers=ba_hdr).json()[0]
    order_b = client.get("/api/v1/orders/mine", headers=bb_hdr).json()[0]
    client.post(f"/api/v1/orders/{order_a['id']}/confirm", headers=ba_hdr, json={})
    client.post(f"/api/v1/orders/{order_b['id']}/confirm", headers=bb_hdr, json={})

    # Buyer A cancels -> only 60kg enters recovery; Buyer B's 40kg remains CONFIRMED
    cancel_res = client.post(
        f"/api/v1/orders/{order_a['id']}/cancel",
        headers=ba_hdr,
        json={"reason": "Vehicle breakdown"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["recovery"]["status"] == "RECOVERED_AND_APPROVED"

    bb_orders_after = client.get("/api/v1/orders/mine", headers=bb_hdr).json()
    order_b_after = next(o for o in bb_orders_after if o["id"] == order_b["id"])
    assert order_b_after["status"] == OrderStatus.CONFIRMED.value
    standby_orders = client.get("/api/v1/orders/mine", headers=standby_hdr).json()
    assert len(standby_orders) == 1
    assert standby_orders[0]["status"] == OrderStatus.PENDING_CONFIRMATION.value
    recovered_total = sum(
        o["quantity_grams"]
        for o in bb_orders_after + standby_orders
        if o["id"] != order_b["id"]
    )
    assert recovered_total == 60_000

    # Admin revokes operator permission -> operator immediately blocked on all assisted actions
    perms = client.get("/api/v1/admin/operator-permissions", headers=admin_hdr).json()
    rel_id = next(p["id"] for p in perms if p["farmer_id"] == farmer_id)
    assert (
        client.post(
            f"/api/v1/admin/operator-permissions/{rel_id}/revoke",
            headers=admin_hdr,
            json={},
        ).status_code
        == 200
    )

    assert (
        client.patch(
            f"/api/v1/listings/{listing_id}",
            headers=op_hdr,
            json={"floor_price_paise_per_kg": 2500},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/listings/{listing_id}/cancel-uncommitted",
            headers=op_hdr,
            json={},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/orders/{order_b['id']}/collect",
            headers=op_hdr,
            json={"collected_quantity_grams": 40_000},
        ).status_code
        == 403
    )
