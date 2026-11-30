import asyncio
from datetime import timedelta

from fastapi.testclient import TestClient

from app.core.security import hash_secret
from app.db import collections
from app.db.mongo import get_database, reset_mongo_clients
from app.modules.listings.models import CropCatalog, ListingStatus
from app.modules.users.models import User, UserRole
from app.shared.time import utc_now


def _seed_crops() -> tuple[CropCatalog, CropCatalog]:
    async def _run() -> tuple[CropCatalog, CropCatalog]:
        db = get_database()
        tomato = CropCatalog(
            code="TOMATO",
            name_en="Tomato",
            name_te="టమాటా",
            default_shelf_life_hours=48,
        )
        okra = CropCatalog(
            code="OKRA",
            name_en="Okra",
            name_te="బెండకాయ",
            default_shelf_life_hours=36,
        )
        await db[collections.CROP_CATALOG].insert_many([tomato.to_mongo(), okra.to_mongo()])
        await reset_mongo_clients()
        return tomato, okra

    return asyncio.run(_run())


def _create_and_login(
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


def test_farmer_reserve_price_edit_syncs_auction_and_blocks_after_commit(
    client: TestClient,
) -> None:
    tomato, _ = _seed_crops()
    _, farmer_headers = _create_and_login(
        client,
        email="f1_phase1@example.com",
        phone="+919811110001",
        role=UserRole.FARMER,
    )
    _, buyer_headers = _create_and_login(
        client,
        email="b1_phase1@example.com",
        phone="+919811110002",
        role=UserRole.BUYER,
    )

    now = utc_now()
    listing_res = client.post(
        "/api/v1/listings",
        headers=farmer_headers,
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
            "exact_pickup_address": "Plot 1, Tenali",
        },
    )
    assert listing_res.status_code == 201
    listing_id = listing_res.json()["id"]
    auction_id = listing_res.json()["auction_id"]

    # Buyer places a bid at 2100 paise/kg
    bid_res = client.post(
        f"/api/v1/auctions/{auction_id}/bids",
        headers=buyer_headers,
        json={
            "bid_price_paise_per_kg": 2100,
            "requested_quantity_grams": 60_000,
            "min_acceptable_grams": 30_000,
            "estimated_collection_at": (now + timedelta(hours=10)).isoformat(),
            "transport_responsibility": "BUYER_PICKUP",
            "estimated_transport_cost_paise": 10_000,
            "standby_until": (now + timedelta(hours=14)).isoformat(),
            "idempotency_key": "p1-bid-1",
        },
    )
    assert bid_res.status_code == 201

    # Farmer raises reserve price to 2300 paise/kg -> bid 2100 becomes ineligible
    patch_res = client.patch(
        f"/api/v1/listings/{listing_id}",
        headers=farmer_headers,
        json={"floor_price_paise_per_kg": 2300},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["floor_price_paise_per_kg"] == 2300

    auction_detail = client.get(
        f"/api/v1/auctions/{auction_id}", headers=buyer_headers
    ).json()
    assert auction_detail["min_bid_paise_per_kg"] == 2300
    assert len(auction_detail["active_offers"]) == 0
    assert len(auction_detail["my_bid_revisions"]) == 1

    my_bids = client.get("/api/v1/auctions/my-bids", headers=buyer_headers).json()
    assert len(my_bids) == 1
    assert my_bids[0]["is_eligible_for_reserve"] is False

    # Buyer revises bid to 2400 paise/kg -> eligible again
    bid2_res = client.post(
        f"/api/v1/auctions/{auction_id}/bids",
        headers=buyer_headers,
        json={
            "bid_price_paise_per_kg": 2400,
            "requested_quantity_grams": 60_000,
            "min_acceptable_grams": 30_000,
            "estimated_collection_at": (now + timedelta(hours=10)).isoformat(),
            "transport_responsibility": "BUYER_PICKUP",
            "estimated_transport_cost_paise": 10_000,
            "standby_until": (now + timedelta(hours=14)).isoformat(),
            "idempotency_key": "p1-bid-2",
        },
    )
    assert bid2_res.status_code == 201

    # Run and approve allocation -> inventory becomes committed
    run_res = client.post(
        f"/api/v1/allocations/auctions/{auction_id}/run",
        headers=farmer_headers,
        json={"strategy": "REVENUE_FIRST", "min_net_revenue_paise": 0},
    )
    assert run_res.status_code == 201
    run_id = run_res.json()["id"]

    approve_res = client.post(
        f"/api/v1/allocations/{run_id}/approve",
        headers=farmer_headers,
        json={},
    )
    assert approve_res.status_code == 200

    # Reserve edit must now be blocked because inventory is committed
    blocked_patch = client.patch(
        f"/api/v1/listings/{listing_id}",
        headers=farmer_headers,
        json={"floor_price_paise_per_kg": 2500},
    )
    assert blocked_patch.status_code == 409


def test_farmer_allocation_rejection_preserves_inventory_and_handles_expiry(
    client: TestClient,
) -> None:
    tomato, _ = _seed_crops()
    _, farmer_headers = _create_and_login(
        client,
        email="f2_phase1@example.com",
        phone="+919811110003",
        role=UserRole.FARMER,
    )
    _, buyer_headers = _create_and_login(
        client,
        email="b2_phase1@example.com",
        phone="+919811110004",
        role=UserRole.BUYER,
    )

    now = utc_now()
    listing_res = client.post(
        "/api/v1/listings",
        headers=farmer_headers,
        json={
            "crop_id": str(tomato.id),
            "quantity_value": 50,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": 2000,
            "harvested_at": (now - timedelta(hours=1)).isoformat(),
            "urgency_option": "WITHIN_24H",
            "quality_grade": "GRADE_A",
            "transport_responsibility": "BUYER_PICKUP",
            "approx_location_label": "Guntur",
            "exact_pickup_address": "Plot 2, Guntur",
        },
    )
    assert listing_res.status_code == 201
    listing_id = listing_res.json()["id"]
    auction_id = listing_res.json()["auction_id"]

    client.post(
        f"/api/v1/auctions/{auction_id}/bids",
        headers=buyer_headers,
        json={
            "bid_price_paise_per_kg": 2200,
            "requested_quantity_grams": 50_000,
            "min_acceptable_grams": 25_000,
            "estimated_collection_at": (now + timedelta(hours=8)).isoformat(),
            "transport_responsibility": "BUYER_PICKUP",
            "estimated_transport_cost_paise": 5_000,
            "standby_until": (now + timedelta(hours=12)).isoformat(),
            "idempotency_key": "p1-rej-bid-1",
        },
    )
    run_res = client.post(
        f"/api/v1/allocations/auctions/{auction_id}/run",
        headers=farmer_headers,
        json={"strategy": "REVENUE_FIRST", "min_net_revenue_paise": 0},
    )
    run_id = run_res.json()["id"]

    # Reject allocation
    rej_res = client.post(
        f"/api/v1/allocations/{run_id}/reject",
        headers=farmer_headers,
        json={"reason": "Price too low"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["is_rejected"] is True
    assert rej_res.json()["rejection_reason"] == "Price too low"

    # Idempotent repeat reject
    rej_repeat = client.post(
        f"/api/v1/allocations/{run_id}/reject",
        headers=farmer_headers,
        json={"reason": "Price too low"},
    )
    assert rej_repeat.status_code == 200

    # Zero orders created, inventory preserved
    farmer_orders = client.get("/api/v1/orders/mine", headers=farmer_headers).json()
    assert len(farmer_orders) == 0
    my_listings = client.get("/api/v1/listings/mine", headers=farmer_headers).json()
    assert my_listings[0]["available_quantity_grams"] == 50_000

    # Buyer /my-bids shows REJECTED outcome
    my_bids = client.get("/api/v1/auctions/my-bids", headers=buyer_headers).json()
    assert my_bids[0]["allocation_outcome"] == "REJECTED"

    # Cannot approve an already rejected run
    bad_approve = client.post(
        f"/api/v1/allocations/{run_id}/approve",
        headers=farmer_headers,
        json={},
    )
    assert bad_approve.status_code == 409

    # New run + expired spoilage deadline -> rejecting transitions listing to EXPIRED
    run2_res = client.post(
        f"/api/v1/allocations/auctions/{auction_id}/run",
        headers=farmer_headers,
        json={"strategy": "RESCUE_FIRST", "min_net_revenue_paise": 0},
    )
    run2_id = run2_res.json()["id"]

    async def _expire_deadline() -> None:
        db = get_database()
        await db[collections.PRODUCE_LISTINGS].update_one(
            {"_id": listing_id},
            {"$set": {"spoilage_deadline_at": utc_now() - timedelta(minutes=5)}},
        )
        await reset_mongo_clients()

    asyncio.run(_expire_deadline())

    rej2_res = client.post(
        f"/api/v1/allocations/{run2_id}/reject",
        headers=farmer_headers,
        json={"reason": "Expired"},
    )
    assert rej2_res.status_code == 200
    my_listings_after = client.get("/api/v1/listings/mine", headers=farmer_headers).json()
    assert my_listings_after[0]["status"] == ListingStatus.EXPIRED.value


def test_buyer_marketplace_filters_and_operator_assisted_workflow(
    client: TestClient,
) -> None:
    tomato, okra = _seed_crops()
    _, op_headers = _create_and_login(
        client,
        email="op_phase1@example.com",
        phone="+919811110005",
        role=UserRole.OPERATOR,
    )
    _, other_op_headers = _create_and_login(
        client,
        email="op2_phase1@example.com",
        phone="+919811110006",
        role=UserRole.OPERATOR,
    )
    _, buyer_headers = _create_and_login(
        client,
        email="b3_phase1@example.com",
        phone="+919811110007",
        role=UserRole.BUYER,
    )

    # Operator onboards farmer
    onboard_res = client.post(
        "/api/v1/farmers/assisted",
        headers=op_headers,
        json={
            "full_name": "Assisted Farmer Ramu",
            "preferred_language": "te",
            "phone_number": "+919811110008",
            "village": "Mangalagiri",
            "mandal": "Mangalagiri",
            "district": "Guntur",
            "consent_method": "IN_PERSON_VERBAL",
            "consent_confirmed": True,
        },
    )
    assert onboard_res.status_code == 201
    farmer_id = onboard_res.json()["farmer_id"]

    now = utc_now()
    l1 = client.post(
        "/api/v1/listings",
        headers=op_headers,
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
            "approx_location_label": "Mangalagiri, Guntur",
            "exact_pickup_address": "Plot 3, Mangalagiri",
        },
    )
    assert l1.status_code == 201
    auction_id = l1.json()["auction_id"]

    l2 = client.post(
        "/api/v1/listings",
        headers=op_headers,
        json={
            "farmer_id": farmer_id,
            "consent_confirmed": True,
            "crop_id": str(okra.id),
            "quantity_value": 25,
            "quantity_unit": "KG",
            "floor_price_paise_per_kg": 4000,
            "harvested_at": (now - timedelta(hours=1)).isoformat(),
            "urgency_option": "WITHIN_24H",
            "quality_grade": "GRADE_A",
            "transport_responsibility": "BUYER_PICKUP",
            "approx_location_label": "Vijayawada, Krishna",
            "exact_pickup_address": "Plot 4, Vijayawada",
        },
    )
    assert l2.status_code == 201

    # Buyer marketplace filters
    by_crop = client.get("/api/v1/auctions?crop_code=TOMATO", headers=buyer_headers).json()
    assert len(by_crop) == 1
    assert by_crop[0]["id"] == auction_id

    by_price = client.get("/api/v1/auctions?max_price_paise=2500", headers=buyer_headers).json()
    assert len(by_price) == 1
    assert by_price[0]["id"] == auction_id

    by_qty = client.get("/api/v1/auctions?min_qty_grams=50000", headers=buyer_headers).json()
    assert len(by_qty) == 1

    by_loc = client.get("/api/v1/auctions?q=Vijayawada", headers=buyer_headers).json()
    assert len(by_loc) == 1
    assert by_loc[0]["crop_code"] == "OKRA"

    # Unassigned operator is blocked
    unassigned_res = client.get(
        f"/api/v1/listings/mine?farmer_id={farmer_id}",
        headers=other_op_headers,
    )
    assert unassigned_res.status_code == 403

    # Buyer bids, operator runs allocation
    client.post(
        f"/api/v1/auctions/{auction_id}/bids",
        headers=buyer_headers,
        json={
            "bid_price_paise_per_kg": 2400,
            "requested_quantity_grams": 100_000,
            "min_acceptable_grams": 50_000,
            "estimated_collection_at": (now + timedelta(hours=10)).isoformat(),
            "transport_responsibility": "BUYER_PICKUP",
            "estimated_transport_cost_paise": 10_000,
            "standby_until": (now + timedelta(hours=14)).isoformat(),
            "idempotency_key": "p1-op-bid-1",
        },
    )
    run_res = client.post(
        f"/api/v1/allocations/auctions/{auction_id}/run",
        headers=op_headers,
        json={"strategy": "REVENUE_FIRST", "min_net_revenue_paise": 0},
    )
    run_id = run_res.json()["id"]

    # Operator approval without explicit consent_confirmed=True must fail
    no_consent = client.post(
        f"/api/v1/allocations/{run_id}/approve",
        headers=op_headers,
        json={"consent_confirmed": False},
    )
    assert no_consent.status_code == 422

    # Operator approval with consent_confirmed=True succeeds
    with_consent = client.post(
        f"/api/v1/allocations/{run_id}/approve",
        headers=op_headers,
        json={"consent_confirmed": True},
    )
    assert with_consent.status_code == 200

    # Operator orders endpoint returns assigned farmer's order, and NOT to unassigned operator
    op_orders = client.get("/api/v1/orders/mine", headers=op_headers).json()
    assert len(op_orders) == 1
    order_id = op_orders[0]["id"]

    other_op_orders = client.get("/api/v1/orders/mine", headers=other_op_headers).json()
    assert len(other_op_orders) == 0

    # Buyer confirms -> Operator records collection & payment ack
    confirm_res = client.post(
        f"/api/v1/orders/{order_id}/confirm", headers=buyer_headers, json={}
    )
    assert confirm_res.status_code == 200

    collect_res = client.post(
        f"/api/v1/orders/{order_id}/collect",
        headers=op_headers,
        json={"collected_quantity_grams": 100_000},
    )
    assert collect_res.status_code == 200
    assert collect_res.json()["status"] == "COLLECTED"

    pay_res = client.post(
        f"/api/v1/orders/{order_id}/payment-ack",
        headers=op_headers,
        json={"payment_method": "UPI", "amount_paise": 240_000, "reference": "UPI123"},
    )
    assert pay_res.status_code == 200

    overview = client.get("/api/v1/farmers/assisted", headers=op_headers).json()
    assert len(overview["farmers"]) == 1
    assert any(
        ev["acting_as_farmer_id"] == farmer_id for ev in overview["audit_history"]
    )
