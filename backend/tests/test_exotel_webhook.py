"""Tests for Exotel Gather, Passthru, Switchcase, Dynamic Audio, and Restricted Gateway."""

import asyncio
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.logging import mask_sensitive_text
from app.core.security import hash_secret
from app.db import collections
from app.db.mongo import get_database
from app.exotel_gateway import create_exotel_gateway
from app.modules.listings.models import CropCatalog
from app.modules.users.models import FarmerProfile, User, UserRole


def test_query_param_pin_and_token_masking_in_logs() -> None:
    log_line = (
        'GET http://127.0.0.1:8000/api/v1/ivr/exotel/passthru'
        '?CallSid=exo-123&From=+919876543210&digits=1234%23&token=my-secret-token'
    )
    masked = mask_sensitive_text(log_line)
    assert "1234" not in masked
    assert "my-secret-token" not in masked
    assert "987654" not in masked
    assert "3210" in masked


def test_exotel_gather_passthru_switchcase_and_full_listing_flow(client: TestClient) -> None:
    settings = get_settings()
    raw_10 = f"94{uuid.uuid4().int % 100000000:08d}"
    phone = f"+91{raw_10}"
    exotel_caller_zero_prefixed = f"0{raw_10}"
    farmer_id_holder: list[str] = []

    async def _seed() -> None:
        db = get_database()
        crop = CropCatalog(
            code="TOMATO",
            name_en="Tomato",
            name_te="టమాటా",
            default_shelf_life_hours=48,
        )
        await db[collections.CROP_CATALOG].insert_one(crop.to_mongo())
        farmer = User(
            phone_number=phone,
            full_name="Exotel Test Farmer",
            preferred_language="te",
            role=UserRole.FARMER,
            password_hash=hash_secret("Pass#1234"),
            pin_hash=hash_secret("2468"),
            is_phone_verified=True,
        )
        farmer_id_holder.append(str(farmer.id))
        await db[collections.USERS].insert_one(farmer.to_mongo())
        await db[collections.FARMER_PROFILES].insert_one(
            FarmerProfile(
                user_id=farmer.id,
                village="Tenali",
                mandal="Tenali",
                district="Guntur",
                exact_pickup_address="Plot 5, Tenali",
                approx_latitude=16.24,
                approx_longitude=80.64,
            ).to_mongo()
        )

    asyncio.run(_seed())
    token = settings.ivr_webhook_secret
    call_sid = f"exo-{uuid.uuid4().hex[:10]}"

    # 1. Read-only Gather prompt retrieval (must NOT mutate state)
    gather1 = client.get(
        "/api/v1/ivr/exotel/gather",
        params={"CallSid": call_sid, "From": exotel_caller_zero_prefixed, "token": token},
    )
    assert gather1.status_code == 200
    g1_json = gather1.json()
    assert g1_json["gather_prompt"]["audio_url"].endswith(".wav")
    assert g1_json["max_input_digits"] == 6
    assert g1_json["finish_on_key"] == "#"
    assert g1_json["input_timeout"] == 10
    assert g1_json["repeat_menu"] == 2

    # 2. Switchcase reports AUTH_PIN
    sw1 = client.get(
        "/api/v1/ivr/exotel/switchcase",
        params={"CallSid": call_sid, "From": exotel_caller_zero_prefixed, "token": token},
    )
    assert sw1.status_code == 200
    assert sw1.headers["content-type"].startswith("text/plain")
    assert sw1.json() == {"select": "AUTH_PIN"}

    # 3. Wrong PIN in Passthru -> 302 Failure branch
    bad_pin = client.get(
        "/api/v1/ivr/exotel/passthru",
        params={
            "CallSid": call_sid,
            "From": exotel_caller_zero_prefixed,
            "Digits": '"9999#"',
            "CurrentTime": "2026-11-28T12:05:00+05:30",
            "token": token,
        },
        follow_redirects=False,
    )
    assert bad_pin.status_code == 302

    # 4. Correct PIN -> 200 OK + {"select": "MAIN_MENU"}
    ok_pin = client.get(
        "/api/v1/ivr/exotel/passthru",
        params={
            "CallSid": call_sid,
            "From": exotel_caller_zero_prefixed,
            "Digits": '"2468#"',
            "CurrentTime": "2026-11-28T12:05:05+05:30",
            "token": token,
        },
    )
    assert ok_pin.status_code == 200
    assert ok_pin.json() == {"select": "MAIN_MENU"}

    # 5. Complete Produce Registration via Exotel Passthru steps:
    #    1 (Sell) -> 1 (Crop #1) -> 50# (50 kg) -> 25# (Rs 25/kg) -> 3 (12h) -> 1 (Confirm)
    steps = [
        ("1", "SELL_SELECT_CROP", "t1"),
        ("1", "SELL_ENTER_QUANTITY", "t2"),
        ('"50#"', "SELL_ENTER_PRICE", "t3"),
        ('"25#"', "SELL_SELECT_URGENCY", "t4"),
        ("3", "SELL_CONFIRM", "t5"),
        ("1", "SELL_CREATED", "t6"),
    ]
    for digits, expected_state, ts in steps:
        res = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={
                "CallSid": call_sid,
                "From": exotel_caller_zero_prefixed,
                "Digits": digits,
                "CurrentTime": ts,
                "token": token,
            },
        )
        assert res.status_code == 200
        assert res.json() == {"select": expected_state}

    # Verify ProduceListing persisted in MongoDB!
    async def _check_listing() -> int:
        db = get_database()
        return await db[collections.PRODUCE_LISTINGS].count_documents(
            {"farmer_id": farmer_id_holder[0], "total_quantity_grams": 50_000}
        )

    assert asyncio.run(_check_listing()) == 1

    # 6. Dynamic Audio Prompt supports HEAD & GET with text/plain WAV URLs
    head_audio = client.head(
        "/api/v1/ivr/exotel/audio-prompt",
        params={"CallSid": call_sid, "From": exotel_caller_zero_prefixed, "token": token},
    )
    assert head_audio.status_code == 200
    assert head_audio.headers["content-type"].startswith("text/plain")

    get_audio = client.get(
        "/api/v1/ivr/exotel/audio-prompt",
        params={"CallSid": call_sid, "From": exotel_caller_zero_prefixed, "token": token},
    )
    assert get_audio.status_code == 200
    assert ".wav" in get_audio.text

    # 7. WAV static audio endpoint works
    wav_resp = client.get("/api/v1/ivr/audio/te/welcome.wav")
    assert wav_resp.status_code == 200
    assert wav_resp.content.startswith(b"RIFF")


def test_restricted_exotel_gateway_blocks_non_exotel_routes() -> None:
    gateway = create_exotel_gateway()
    with TestClient(gateway) as gw_client:
        assert gw_client.get("/health").status_code == 200
        assert gw_client.get("/docs").status_code == 404
        assert gw_client.get("/openapi.json").status_code == 404
        assert gw_client.post("/api/v1/auth/otp/request", json={}).status_code == 404
        assert gw_client.get("/api/v1/admin/overview").status_code == 404
        assert gw_client.get("/api/v1/admin/demo/status").status_code == 404
        assert gw_client.get("/api/v1/ivr/audio/te/welcome.wav").status_code == 200


def test_static_gather_direct_passthru_and_diagnostic_logs(
    client: TestClient, caplog: object
) -> None:
    import logging

    settings = get_settings()
    raw_10 = f"95{uuid.uuid4().int % 100000000:08d}"
    # Register farmer with 10-digit phone (without +91) to verify resilient lookup
    farmer_phone_10 = raw_10

    async def _seed_farmer() -> None:
        db = get_database()
        farmer = User(
            phone_number=farmer_phone_10,
            full_name="Static Gather Farmer",
            preferred_language="te",
            role=UserRole.FARMER,
            password_hash=hash_secret("Pass#1234"),
            pin_hash=hash_secret("2468"),
            is_phone_verified=True,
        )
        await db[collections.USERS].insert_one(farmer.to_mongo())
        await db[collections.FARMER_PROFILES].insert_one(
            FarmerProfile(
                user_id=farmer.id,
                village="Tenali",
                mandal="Tenali",
                district="Guntur",
                exact_pickup_address="Plot 8, Tenali",
                approx_latitude=16.24,
                approx_longitude=80.64,
            ).to_mongo()
        )

    asyncio.run(_seed_farmer())

    # Test 1: Static Gather direct Passthru with lowercase `digits` & `From=0...` (NO prior /gather)
    with caplog.at_level(logging.INFO, logger="polamraksha.exotel"):  # type: ignore[attr-defined]
        resp1 = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={
                "CallSid": f"exo-static-1-{uuid.uuid4().hex[:6]}",
                "From": f"0{raw_10}",
                "digits": '"2468#"',
                "CurrentTime": "2026-11-28T13:26:00+05:30",
                "token": settings.ivr_webhook_secret,
            },
        )
    assert resp1.status_code == 200
    assert resp1.json() == {"select": "MAIN_MENU"}

    # Test 2: Static Gather direct Passthru with uppercase `Digits` & `CallFrom=91...`
    resp2 = client.get(
        "/api/v1/ivr/exotel/passthru",
        params={
            "CallSid": f"exo-static-2-{uuid.uuid4().hex[:6]}",
            "CallFrom": f"91{raw_10}",
            "Digits": '"2468#"',
            "CurrentTime": "2026-11-28T13:26:05+05:30",
            "token": settings.ivr_webhook_secret,
        },
    )
    assert resp2.status_code == 200
    assert resp2.json() == {"select": "MAIN_MENU"}

    joined_logs = "\n".join(
        r.getMessage()
        for r in caplog.records  # type: ignore[attr-defined]
        if r.name == "polamraksha.exotel"
    )
    assert "token_valid=True" in joined_logs
    assert "session_ms=" in joined_logs
    assert "step_ms=" in joined_logs
    assert "total_ms=" in joined_logs
    assert "digits_length=4" in joined_logs
    assert "state_before=AUTH_PIN" in joined_logs
    assert "state_after=MAIN_MENU" in joined_logs
    assert "pin_verified=True" in joined_logs
    assert "http_status=200" in joined_logs
    assert "2468" not in joined_logs
    assert raw_10 not in joined_logs
    assert settings.ivr_webhook_secret not in joined_logs


def test_static_gather_all_crops_correction_duplicate_and_malformed(client: TestClient) -> None:
    settings = get_settings()
    token = settings.ivr_webhook_secret
    raw_10 = f"96{uuid.uuid4().int % 100000000:08d}"
    phone = f"+91{raw_10}"
    farmer_id_holder: list[str] = []

    async def _seed() -> None:
        db = get_database()
        from app.db.migrations import ensure_default_crop_catalog

        await ensure_default_crop_catalog(db)
        farmer = User(
            phone_number=phone,
            full_name="Multi Crop Farmer",
            preferred_language="te",
            role=UserRole.FARMER,
            password_hash=hash_secret("Pass#1234"),
            pin_hash=hash_secret("1357"),
            is_phone_verified=True,
        )
        farmer_id_holder.append(str(farmer.id))
        await db[collections.USERS].insert_one(farmer.to_mongo())
        await db[collections.FARMER_PROFILES].insert_one(
            FarmerProfile(
                user_id=farmer.id,
                village="Tadikonda",
                mandal="Tadikonda",
                district="Guntur",
                exact_pickup_address="Plot 12, Tadikonda",
                approx_latitude=16.42,
                approx_longitude=80.45,
            ).to_mongo()
        )

    asyncio.run(_seed())

    # 1. Malformed request without CallSid or From -> 400 and no bogus session created
    malformed = client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"Digits": "1", "token": token},
    )
    assert malformed.status_code == 400

    # 2. Full Static Gather -> Passthru flow for Tomato (1), Onion (2), Brinjal (3)
    cases = [
        ("1", "TOMATO", "45#", 45_000, "30#", 3000, "1"),
        ("2", "ONION", "120#", 120_000, "22#", 2200, "2"),
        ("3", "BRINJAL", "80#", 80_000, "40#", 4000, "4"),
    ]
    for crop_digit, expected_code, qty_d, expected_g, price_d, expected_p, urg_d in cases:
        csid = f"exo-crop-{expected_code}-{uuid.uuid4().hex[:6]}"
        r_pin = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={"CallSid": csid, "From": phone, "Digits": '"1357#"', "CurrentTime": "t0", "token": token},
        )
        assert r_pin.status_code == 200
        assert r_pin.json() == {"select": "MAIN_MENU"}

        r_sell = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={"CallSid": csid, "From": phone, "Digits": "1", "CurrentTime": "t1", "token": token},
        )
        assert r_sell.status_code == 200
        assert r_sell.json() == {"select": "SELL_SELECT_CROP"}

        # Invalid crop digit (9) must return 302 (never misleading 200)
        r_bad_crop = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={"CallSid": csid, "From": phone, "Digits": "9", "CurrentTime": "t1b", "token": token},
            follow_redirects=False,
        )
        assert r_bad_crop.status_code == 302

        r_crop = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={"CallSid": csid, "From": phone, "Digits": crop_digit, "CurrentTime": "t2", "token": token},
        )
        assert r_crop.status_code == 200
        assert r_crop.json() == {"select": "SELL_ENTER_QUANTITY"}

        r_qty = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={"CallSid": csid, "From": phone, "Digits": qty_d, "CurrentTime": "t3", "token": token},
        )
        assert r_qty.status_code == 200
        assert r_qty.json() == {"select": "SELL_ENTER_PRICE"}

        r_price = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={"CallSid": csid, "From": phone, "Digits": price_d, "CurrentTime": "t4", "token": token},
        )
        assert r_price.status_code == 200
        assert r_price.json() == {"select": "SELL_SELECT_URGENCY"}

        r_urg = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={"CallSid": csid, "From": phone, "Digits": urg_d, "CurrentTime": "t5", "token": token},
        )
        assert r_urg.status_code == 200
        assert r_urg.json() == {"select": "SELL_CONFIRM"}

        # For Tomato, test correction (2 -> SELL_ENTER_QUANTITY) before confirming
        if expected_code == "TOMATO":
            r_corr = client.get(
                "/api/v1/ivr/exotel/passthru",
                params={"CallSid": csid, "From": phone, "Digits": "2", "CurrentTime": "t5b", "token": token},
            )
            assert r_corr.status_code == 200
            assert r_corr.json() == {"select": "SELL_ENTER_QUANTITY"}
            # Re-enter qty, price, urgency
            client.get(
                "/api/v1/ivr/exotel/passthru",
                params={"CallSid": csid, "From": phone, "Digits": qty_d, "CurrentTime": "t5c", "token": token},
            )
            client.get(
                "/api/v1/ivr/exotel/passthru",
                params={"CallSid": csid, "From": phone, "Digits": price_d, "CurrentTime": "t5d", "token": token},
            )
            client.get(
                "/api/v1/ivr/exotel/passthru",
                params={"CallSid": csid, "From": phone, "Digits": urg_d, "CurrentTime": "t5e", "token": token},
            )

        # Confirm (1) + duplicate webhook retry
        r_conf = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={"CallSid": csid, "From": phone, "Digits": "1", "CurrentTime": "t6", "token": token},
        )
        assert r_conf.status_code == 200
        assert r_conf.json() == {"select": "SELL_CREATED"}

        r_dup = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={"CallSid": csid, "From": phone, "Digits": "1", "CurrentTime": "t6", "token": token},
        )
        assert r_dup.status_code == 200

    # Verify all 3 listings exist in MongoDB (no duplicates) & appear on buyer public endpoint
    async def _count_listings() -> int:
        db = get_database()
        return await db[collections.PRODUCE_LISTINGS].count_documents(
            {"farmer_id": farmer_id_holder[0]}
        )

    assert asyncio.run(_count_listings()) == 3
    public_listings = client.get("/api/v1/listings")
    assert public_listings.status_code == 200
    assert len(public_listings.json()) == 3


def test_exotel_main_menu_options_2_3_4_5_0_complete_flows(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import timedelta

    from app.modules.allocation.schemas import RunAllocationRequest
    from app.modules.allocation.service import run_allocation_for_auction
    from app.modules.allocation.solver import AllocationStrategy
    from app.modules.auctions.models import Auction, AuctionStatus
    from app.modules.auctions.schemas import PlaceBidRequest
    from app.modules.auctions.service import place_or_revise_bid
    from app.modules.listings.models import ProduceListing
    from app.modules.users.models import BuyerProfile
    from app.shared.time import utc_now

    settings = get_settings()
    monkeypatch.setattr(settings, "ivr_advanced_features_enabled", True)
    token = settings.ivr_webhook_secret
    phone = f"+9192{uuid.uuid4().int % 100000000:08d}"
    holder: dict[str, object] = {}

    async def _seed_multi() -> None:
        db = get_database()
        from app.db.migrations import ensure_default_crop_catalog

        await ensure_default_crop_catalog(db)
        now = utc_now()
        farmer = User(
            phone_number=phone,
            full_name="Menu Options Farmer",
            preferred_language="te",
            role=UserRole.FARMER,
            password_hash=hash_secret("Pass#1234"),
            pin_hash=hash_secret("2468"),
            is_phone_verified=True,
        )
        buyer = User(
            phone_number=f"+9191{uuid.uuid4().int % 100000000:08d}",
            full_name="Menu Buyer",
            preferred_language="en",
            role=UserRole.BUYER,
            password_hash=hash_secret("Pass#1234"),
            pin_hash=hash_secret("1234"),
            is_phone_verified=True,
        )
        await db[collections.USERS].insert_many([farmer.to_mongo(), buyer.to_mongo()])
        await db[collections.FARMER_PROFILES].insert_one(
            FarmerProfile(
                user_id=farmer.id,
                village="Tenali",
                mandal="Tenali",
                district="Guntur",
                exact_pickup_address="Plot 7, Tenali",
                approx_latitude=16.24,
                approx_longitude=80.64,
            ).to_mongo()
        )
        await db[collections.BUYER_PROFILES].insert_one(
            BuyerProfile(
                user_id=buyer.id,
                business_name="Menu Buyer Mart",
                district="Guntur",
                verification_status="VERIFIED",
                reliability_score=95,
            ).to_mongo()
        )
        crop_doc = await db[collections.CROP_CATALOG].find_one({"code": "TOMATO"})
        assert crop_doc is not None
        crop_id = uuid.UUID(crop_doc["_id"])

        l1 = ProduceListing(
            farmer_id=farmer.id,
            created_by_user_id=farmer.id,
            crop_id=crop_id,
            total_quantity_grams=50_000,
            available_quantity_grams=50_000,
            floor_price_paise_per_kg=2000,
            harvested_at=now - timedelta(hours=1),
            spoilage_deadline_at=now + timedelta(hours=12),
            approx_location_label="Tenali",
            exact_pickup_address="Plot 7, Tenali",
        )
        l2 = ProduceListing(
            farmer_id=farmer.id,
            created_by_user_id=farmer.id,
            crop_id=crop_id,
            total_quantity_grams=80_000,
            available_quantity_grams=80_000,
            floor_price_paise_per_kg=2500,
            harvested_at=now - timedelta(hours=1),
            spoilage_deadline_at=now + timedelta(hours=12),
            approx_location_label="Tenali",
            exact_pickup_address="Plot 7, Tenali",
        )
        await db[collections.PRODUCE_LISTINGS].insert_many([l1.to_mongo(), l2.to_mongo()])
        a1 = Auction(
            listing_id=l1.id,
            status=AuctionStatus.OPEN,
            min_bid_paise_per_kg=2000,
            starts_at=now - timedelta(minutes=5),
            ends_at=now + timedelta(minutes=10),
            hard_close_at=now + timedelta(minutes=20),
        )
        await db[collections.AUCTIONS].insert_one(a1.to_mongo())
        await place_or_revise_bid(
            db,
            auction_id=a1.id,
            buyer=buyer,
            payload=PlaceBidRequest(
                bid_price_paise_per_kg=2200,
                requested_quantity_grams=50_000,
                min_acceptable_grams=20_000,
                estimated_collection_at=now + timedelta(hours=3),
                transport_responsibility="BUYER_PICKUP",
                estimated_transport_cost_paise=0,
                standby_until=now + timedelta(hours=8),
                idempotency_key=f"menu-bid-{a1.id}",
            ),
        )
        await run_allocation_for_auction(
            db,
            auction_id=a1.id,
            payload=RunAllocationRequest(strategy=AllocationStrategy.REVENUE_FIRST),
            current_user=farmer,
        )
        holder["l1_id"] = str(l1.id)
        holder["l2_id"] = str(l2.id)

    # First verify Option 0 (HELP) and Option 2/3 when no listings exist for a fresh farmer
    empty_phone = f"+9190{uuid.uuid4().int % 100000000:08d}"

    async def _seed_empty_farmer() -> None:
        db = get_database()
        u = User(
            phone_number=empty_phone,
            full_name="Empty Farmer",
            preferred_language="te",
            role=UserRole.FARMER,
            password_hash=hash_secret("Pass#1234"),
            pin_hash=hash_secret("1111"),
            is_phone_verified=True,
        )
        await db[collections.USERS].insert_one(u.to_mongo())

    asyncio.run(_seed_empty_farmer())
    cs_empty = f"exo-empty-{uuid.uuid4().hex[:6]}"
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs_empty, "From": empty_phone, "Digits": '"1111#"', "CurrentTime": "e0", "token": token},
    ).json() == {"select": "MAIN_MENU"}

    # Option 0 (HELP) must return 200 OK + {"select": "HELP"}
    r_help = client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs_empty, "From": empty_phone, "Digits": "0", "CurrentTime": "e1", "token": token},
    )
    assert r_help.status_code == 200
    assert r_help.json() == {"select": "HELP"}

    # Option 2 with no listings -> 200 OK {"select": "NO_ACTIVE_LISTING"}
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs_empty, "From": empty_phone, "Digits": "2", "CurrentTime": "e2", "token": token},
    ).json() == {"select": "NO_ACTIVE_LISTING"}

    # Option 3 with no pending offers -> 200 OK {"select": "NO_PENDING_OFFER"}
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs_empty, "From": empty_phone, "Digits": "3", "CurrentTime": "e3", "token": token},
    ).json() == {"select": "NO_PENDING_OFFER"}

    # Now seed multi-listing farmer and test Options 2, 3, 4, 5
    asyncio.run(_seed_multi())

    # Option 2 (Status with 2 listings -> STATUS_SELECT_LISTING -> pick 1 -> AUCTION_STATUS)
    cs2 = f"exo-opt2-{uuid.uuid4().hex[:6]}"
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs2, "From": phone, "Digits": '"2468#"', "CurrentTime": "t0", "token": token},
    ).json() == {"select": "MAIN_MENU"}
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs2, "From": phone, "Digits": "2", "CurrentTime": "t1", "token": token},
    ).json() == {"select": "STATUS_SELECT_LISTING"}
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs2, "From": phone, "Digits": "1", "CurrentTime": "t2", "token": token},
    ).json() == {"select": "AUCTION_STATUS"}

    # Option 3 (Approve Offer -> OFFER_APPROVAL -> 1 -> OFFER_APPROVED)
    cs3 = f"exo-opt3-{uuid.uuid4().hex[:6]}"
    client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs3, "From": phone, "Digits": '"2468#"', "CurrentTime": "t0", "token": token},
    )
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs3, "From": phone, "Digits": "3", "CurrentTime": "t1", "token": token},
    ).json() == {"select": "OFFER_APPROVAL"}
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs3, "From": phone, "Digits": "1", "CurrentTime": "t2", "token": token},
    ).json() == {"select": "OFFER_APPROVED"}

    # Option 4 (Change Reserve Price on remaining editable listing l2 -> PRICE_ENTER_NEW -> 28# -> PRICE_CONFIRM -> 1 -> PRICE_UPDATED)
    cs4 = f"exo-opt4-{uuid.uuid4().hex[:6]}"
    client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs4, "From": phone, "Digits": '"2468#"', "CurrentTime": "t0", "token": token},
    )
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs4, "From": phone, "Digits": "4", "CurrentTime": "t1", "token": token},
    ).json() == {"select": "PRICE_ENTER_NEW"}
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs4, "From": phone, "Digits": '"28#"', "CurrentTime": "t2", "token": token},
    ).json() == {"select": "PRICE_CONFIRM"}
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs4, "From": phone, "Digits": "1", "CurrentTime": "t3", "token": token},
    ).json() == {"select": "PRICE_UPDATED"}

    # Verify l2 price updated in MongoDB
    async def _check_price() -> int:
        doc = await get_database()[collections.PRODUCE_LISTINGS].find_one({"_id": holder["l2_id"]})
        assert doc is not None
        return int(doc["floor_price_paise_per_kg"])

    assert asyncio.run(_check_price()) == 2800

    # Option 5 (Cancel listing l2 -> CANCEL_CONFIRM -> 2 keeps it, then 1 cancels uncommitted)
    cs5 = f"exo-opt5-{uuid.uuid4().hex[:6]}"
    client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs5, "From": phone, "Digits": '"2468#"', "CurrentTime": "t0", "token": token},
    )
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs5, "From": phone, "Digits": "5", "CurrentTime": "t1", "token": token},
    ).json() == {"select": "CANCEL_CONFIRM"}
    # Press 2 to reject cancellation -> stays ACTIVE
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs5, "From": phone, "Digits": "2", "CurrentTime": "t2", "token": token},
    ).json() == {"select": "MAIN_MENU"}
    # Now re-enter 5 and press 1 to confirm cancellation
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs5, "From": phone, "Digits": "5", "CurrentTime": "t3", "token": token},
    ).json() == {"select": "CANCEL_CONFIRM"}
    assert client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs5, "From": phone, "Digits": "1", "CurrentTime": "t4", "token": token},
    ).json() == {"select": "LISTING_CANCELLED"}


def test_exotel_dynamic_audio_prompt_headers_urls_and_wav_format(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import io
    import wave

    from app.exotel_gateway import create_exotel_gateway
    from app.modules.listings.models import ProduceListing
    from app.shared.time import utc_now

    settings = get_settings()
    monkeypatch.setattr(settings, "ivr_advanced_features_enabled", True)
    monkeypatch.setattr(settings, "ivr_dynamic_audio_enabled", True)
    token = settings.ivr_webhook_secret
    phone = f"+9193{uuid.uuid4().int % 100000000:08d}"
    local_caller = f"0{phone[3:]}"

    async def _seed_single() -> None:
        db = get_database()
        from app.db.migrations import ensure_default_crop_catalog

        await ensure_default_crop_catalog(db)
        farmer = User(
            phone_number=phone,
            full_name="Audio Prompt Farmer",
            preferred_language="te",
            role=UserRole.FARMER,
            pin_hash=hash_secret("2468"),
            is_verified=True,
        )
        await db[collections.USERS].insert_one(farmer.to_mongo())
        await db[collections.FARMER_PROFILES].insert_one(
            FarmerProfile(
                user_id=farmer.id,
                village="Tenali",
                mandal="Tenali",
                district="Guntur",
                state="Andhra Pradesh",
                exact_pickup_address="Tenali Yard",
                farmer_scale="SMALL",
            ).to_mongo()
        )
        crop_doc = await db[collections.CROP_CATALOG].find_one({"code": "TOMATO"})
        assert crop_doc is not None
        now = utc_now()
        listing = ProduceListing(
            farmer_id=farmer.id,
            created_by_user_id=farmer.id,
            crop_id=uuid.UUID(crop_doc["_id"]),
            total_quantity_grams=50_000,
            available_quantity_grams=50_000,
            floor_price_paise_per_kg=2500,
            harvested_at=now,
            urgency_option="URGENT_24H",
            collection_deadline_at=now,
            spoilage_deadline_at=now,
            approx_location_label="Tenali, Guntur",
            exact_pickup_address="Tenali Yard",
            consent_confirmed=True,
        )
        await db[collections.PRODUCE_LISTINGS].insert_one(listing.to_mongo())

    asyncio.run(_seed_single())

    gateway = create_exotel_gateway()
    with TestClient(gateway) as gw_client:
        csid = f"exo-dyn-{uuid.uuid4().hex[:8]}"
        # 1. Authenticate via Static Gather Passthru
        auth_res = gw_client.get(
            "/api/v1/ivr/exotel/passthru",
            params={
                "CallSid": csid,
                "From": local_caller,
                "Digits": '"2468#"',
                "CurrentTime": "t0",
                "token": token,
            },
        )
        assert auth_res.status_code == 200
        assert auth_res.json() == {"select": "MAIN_MENU"}

        # 2. Press 2 -> AUCTION_STATUS (session_state returns to MAIN_MENU, but last_prompt is AUCTION_STATUS)
        opt2_res = gw_client.get(
            "/api/v1/ivr/exotel/passthru",
            params={
                "CallSid": csid,
                "From": local_caller,
                "Digits": "2",
                "CurrentTime": "t1",
                "token": token,
            },
        )
        assert opt2_res.status_code == 200
        assert opt2_res.json() == {"select": "AUCTION_STATUS"}

        # 3. Call Dynamic Greeting audio-prompt (GET & HEAD) via simulated tunnel host
        monkeypatch.setattr(settings, "ivr_public_base_url", None)
        tunnel_headers = {"Host": "tablet-sharply-justness.ngrok-free.dev", "X-Forwarded-Proto": "https"}
        head_res = gw_client.head(
            "/api/v1/ivr/exotel/audio-prompt",
            params={"CallSid": csid, "From": local_caller, "token": token},
            headers=tunnel_headers,
        )
        get_res = gw_client.get(
            "/api/v1/ivr/exotel/audio-prompt",
            params={"CallSid": csid, "From": local_caller, "token": token},
            headers=tunnel_headers,
        )
        assert head_res.status_code == 200
        assert get_res.status_code == 200
        assert head_res.headers["content-type"] == "text/plain"
        assert get_res.headers["content-type"] == "text/plain"
        assert head_res.headers["content-length"] == get_res.headers["content-length"]
        assert head_res.text == ""

        urls = [line.strip() for line in get_res.text.splitlines() if line.strip()]
        assert len(urls) == 1
        assert urls[0].startswith("https://tablet-sharply-justness.ngrok-free.dev/api/v1/ivr/exotel/")
        assert "invalid_input.wav" not in urls[0]
        assert "/dynamic-audio/" in urls[0]
        assert "sig=" in urls[0] and "exp=" in urls[0] and "sid=" in urls[0]

        # 4. Verify signed WAV is reachable through the gateway & is 8kHz mono 16-bit PCM
        for u in urls:
            path = "/" + u.split("://", 1)[1].split("/", 1)[1]
            wav_head = gw_client.head(path)
            wav_get = gw_client.get(path)
            assert wav_head.status_code == 200
            assert wav_get.status_code == 200
            assert wav_head.headers["content-length"] == str(len(wav_get.content))
            with wave.open(io.BytesIO(wav_get.content), "rb") as w:
                assert w.getframerate() == 8000
                assert w.getnchannels() == 1
                assert w.getsampwidth() == 2
                assert w.getnframes() > 8000  # Composed multi-clip announcement (>1s)

        # 5. Tampered / expired signed URL must be rejected with 403 Forbidden
        tampered_path = path.replace("sig=", "sig=deadbeef")
        assert gw_client.get(tampered_path).status_code == 403

    log_text = capsys.readouterr().out
    assert "Exotel dynamic audio-prompt" in log_text
    assert "prompt_key=AUCTION_STATUS" in log_text
    assert "2468" not in log_text
    assert token not in log_text


def test_dynamic_audio_composer_all_personalized_prompts_and_cleanup(tmp_path: Any) -> None:
    import os
    import time
    import wave

    from app.modules.ivr.audio_composer import (
        cleanup_expired_dynamic_audio,
        compose_number_clips,
        compose_prompt_sequence,
        compose_signed_dynamic_audio_url,
        verify_signed_dynamic_audio,
    )

    # Number composition: integers, thousands, and decimals
    assert compose_number_clips(25) == ["num_25.wav"]
    assert compose_number_clips(1250) == ["num_1000.wav", "num_200.wav", "num_50.wav"]
    assert compose_number_clips(27.5) == ["num_27.wav", "num_point.wav", "num_5.wav"]

    # Every personalized prompt produces a non-empty, semantically labeled sequence
    cases = [
        {
            "prompt_key": "AUCTION_STATUS",
            "language": "te",
            "params": {
                "crop_code": "TOMATO",
                "available_kg": 50,
                "committed_kg": 10,
                "floor_price_inr": 25.5,
                "auction_status": "OPEN",
                "order_status": "CONFIRMED",
                "order_qty_kg": 10,
                "remaining_minutes": 180,
            },
        },
        {
            "prompt_key": "STATUS_SELECT_LISTING",
            "language": "te",
            "params": {
                "options_items": [
                    {"index": 1, "crop_code": "TOMATO", "available_kg": 50, "auction_status": "ACTIVE"},
                    {"index": 2, "crop_code": "ONION", "available_kg": 80, "auction_status": "PARTIALLY_ALLOCATED"},
                ]
            },
        },
        {
            "prompt_key": "OFFER_SELECT",
            "language": "te",
            "params": {
                "options_items": [
                    {"index": 1, "crop_code": "BRINJAL", "qty_kg": 40, "net_inr": 1200}
                ]
            },
        },
        {
            "prompt_key": "OFFER_APPROVAL",
            "language": "te",
            "params": {
                "crop_code": "BRINJAL",
                "qty_kg": 40,
                "gross_inr": 1200,
                "net_inr": 1200,
                "remaining_minutes": 90,
            },
        },
        {
            "prompt_key": "PRICE_SELECT_LISTING",
            "language": "te",
            "params": {
                "options_items": [
                    {"index": 1, "crop_code": "ONION", "available_kg": 60, "floor_price_inr": 22}
                ]
            },
        },
        {
            "prompt_key": "PRICE_CONFIRM",
            "language": "te",
            "params": {"crop_code": "ONION", "existing_price_inr": 22, "price_inr": 28},
        },
        {
            "prompt_key": "CANCEL_SELECT_LISTING",
            "language": "te",
            "params": {
                "options_items": [{"index": 1, "crop_code": "TOMATO", "available_kg": 35}]
            },
        },
        {
            "prompt_key": "CANCEL_CONFIRM",
            "language": "te",
            "params": {"crop_code": "TOMATO", "uncommitted_kg": 35},
        },
        {
            "prompt_key": "SELL_CONFIRM",
            "language": "te",
            "params": {
                "crop_code": "TOMATO",
                "quantity_kg": 50,
                "price_inr": 25,
                "remaining_minutes": 360,
            },
        },
    ]

    for payload in cases:
        seq = compose_prompt_sequence(payload)
        assert len(seq) >= 3, f"Expected composed clips for {payload['prompt_key']}"
        assert "invalid_input.wav" not in seq

        res = compose_signed_dynamic_audio_url(
            payload,
            session_id="sess-123",
            base_url="https://example.trycloudflare.com",
            secret="test-secret",
            dynamic_dir=tmp_path,
            ttl_seconds=120,
        )
        assert res is not None
        url, used = res
        assert len(used) >= 1
        clip_name = url.split("/dynamic-audio/", 1)[1].split("?", 1)[0]
        clip_path = tmp_path / clip_name
        assert clip_path.exists()
        with wave.open(str(clip_path), "rb") as w:
            assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (8000, 1, 2)

    # Signature expiration & cleanup verification
    assert not verify_signed_dynamic_audio(
        clip_id="abc",
        session_id="sess-123",
        exp=int(time.time()) - 10,
        sig="deadbeef",
        secret="test-secret",
    )
    stale = tmp_path / "stale_clip.wav"
    stale.write_bytes(b"stale")
    old_ts = time.time() - 500
    os.utime(stale, (old_ts, old_ts))
    removed = cleanup_expired_dynamic_audio(dynamic_dir=tmp_path, ttl_seconds=180)
    assert removed >= 1
    assert not stale.exists()


def test_hackathon_simplified_ivr_menu_and_status_classification(client: TestClient) -> None:
    import pathlib
    import wave
    from datetime import timedelta

    from app.modules.allocation.models import AllocationRun, AllocationRunStatus
    from app.modules.auctions.models import Auction, AuctionStatus
    from app.modules.listings.models import ListingStatus, ProduceListing
    from app.modules.orders.models import Order, OrderStatus
    from app.shared.time import utc_now

    settings = get_settings()
    assert settings.ivr_advanced_features_enabled is False
    assert settings.ivr_dynamic_audio_enabled is False
    token = settings.ivr_webhook_secret
    phone = f"+9194{uuid.uuid4().int % 100000000:08d}"
    holder: dict[str, Any] = {}

    async def _seed_farmer() -> None:
        db = get_database()
        from app.db.migrations import ensure_default_crop_catalog

        await ensure_default_crop_catalog(db)
        farmer = User(
            phone_number=phone,
            full_name="Hackathon Farmer",
            preferred_language="te",
            role=UserRole.FARMER,
            pin_hash=hash_secret("2468"),
            is_verified=True,
        )
        await db[collections.USERS].insert_one(farmer.to_mongo())
        await db[collections.FARMER_PROFILES].insert_one(
            FarmerProfile(
                user_id=farmer.id,
                village="Tenali",
                mandal="Tenali",
                district="Guntur",
                state="Andhra Pradesh",
                exact_pickup_address="Tenali Yard",
                farmer_scale="SMALL",
            ).to_mongo()
        )
        crop_doc = await db[collections.CROP_CATALOG].find_one({"code": "TOMATO"})
        assert crop_doc is not None
        holder["farmer_id"] = farmer.id
        holder["crop_id"] = uuid.UUID(crop_doc["_id"])

    asyncio.run(_seed_farmer())

    def _call_opt2(tag: str) -> str:
        cs = f"exo-hk-{tag}-{uuid.uuid4().hex[:6]}"
        assert (
            client.get(
                "/api/v1/ivr/exotel/passthru",
                params={"CallSid": cs, "From": phone, "Digits": '"2468#"', "CurrentTime": "t0", "token": token},
            ).json()
            == {"select": "MAIN_MENU"}
        )
        res = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={"CallSid": cs, "From": phone, "Digits": "2", "CurrentTime": "t1", "token": token},
        )
        assert res.status_code == 200
        return str(res.json()["select"])

    # 1. No listings -> NO_ACTIVE_LISTING; options 3/4/5 disabled
    assert _call_opt2("none") == "NO_ACTIVE_LISTING"
    cs_dis = f"exo-hk-dis-{uuid.uuid4().hex[:6]}"
    client.get(
        "/api/v1/ivr/exotel/passthru",
        params={"CallSid": cs_dis, "From": phone, "Digits": '"2468#"', "CurrentTime": "t0", "token": token},
    )
    for opt in ("3", "4", "5"):
        r_opt = client.get(
            "/api/v1/ivr/exotel/passthru",
            params={"CallSid": cs_dis, "From": phone, "Digits": opt, "CurrentTime": f"t-{opt}", "token": token},
            follow_redirects=False,
        )
        assert r_opt.json() if r_opt.status_code == 200 else r_opt.status_code == 302
        if r_opt.status_code == 200:
            assert r_opt.json()["select"] == "MAIN_MENU"

    # 2. Active listing -> PRODUCE_ACTIVE (completed historical order must NOT override)
    async def _add_historical_and_active() -> None:
        db = get_database()
        now = utc_now()
        old_listing = ProduceListing(
            farmer_id=holder["farmer_id"],
            created_by_user_id=holder["farmer_id"],
            crop_id=holder["crop_id"],
            total_quantity_grams=20_000,
            available_quantity_grams=0,
            collected_quantity_grams=20_000,
            status=ListingStatus.COMPLETED,
            floor_price_paise_per_kg=2000,
            harvested_at=now - timedelta(days=3),
            urgency_option="URGENT_24H",
            collection_deadline_at=now - timedelta(days=2),
            spoilage_deadline_at=now - timedelta(days=2),
            approx_location_label="Tenali",
            exact_pickup_address="Tenali Yard",
            consent_confirmed=True,
        )
        await db[collections.PRODUCE_LISTINGS].insert_one(old_listing.to_mongo())
        buyer_id = uuid.uuid4()
        old_order = Order(
            allocation_id=uuid.uuid4(),
            listing_id=old_listing.id,
            farmer_id=holder["farmer_id"],
            buyer_id=buyer_id,
            quantity_grams=20_000,
            unit_price_paise_per_kg=2200,
            total_amount_paise=44000,
            transport_cost_paise=0,
            status=OrderStatus.COLLECTED,
            pickup_deadline_at=now - timedelta(days=2),
        )
        await db[collections.ORDERS].insert_one(old_order.to_mongo())
        active_listing = ProduceListing(
            farmer_id=holder["farmer_id"],
            created_by_user_id=holder["farmer_id"],
            crop_id=holder["crop_id"],
            total_quantity_grams=50_000,
            available_quantity_grams=50_000,
            status=ListingStatus.ACTIVE,
            floor_price_paise_per_kg=2500,
            harvested_at=now,
            urgency_option="URGENT_24H",
            collection_deadline_at=now + timedelta(hours=12),
            spoilage_deadline_at=now + timedelta(hours=24),
            approx_location_label="Tenali",
            exact_pickup_address="Tenali Yard",
            consent_confirmed=True,
        )
        await db[collections.PRODUCE_LISTINGS].insert_one(active_listing.to_mongo())
        auction = Auction(
            listing_id=active_listing.id,
            status=AuctionStatus.OPEN,
            min_bid_paise_per_kg=2500,
            min_increment_paise_per_kg=50,
            starts_at=now,
            ends_at=now + timedelta(hours=2),
            hard_close_at=now + timedelta(hours=4),
        )
        await db[collections.AUCTIONS].insert_one(auction.to_mongo())
        holder["active_listing"] = active_listing
        holder["auction"] = auction

    asyncio.run(_add_historical_and_active())
    assert _call_opt2("active") == "PRODUCE_ACTIVE"

    # 3. Confirmed order with remaining qty -> PARTIALLY_ALLOCATED; full -> PRODUCE_ALLOCATED
    async def _add_confirmed_partial() -> None:
        db = get_database()
        now = utc_now()
        lst: ProduceListing = holder["active_listing"]
        order = Order(
            allocation_id=uuid.uuid4(),
            listing_id=lst.id,
            farmer_id=holder["farmer_id"],
            buyer_id=uuid.uuid4(),
            quantity_grams=20_000,
            unit_price_paise_per_kg=2600,
            total_amount_paise=52000,
            transport_cost_paise=0,
            status=OrderStatus.CONFIRMED,
            pickup_deadline_at=now + timedelta(hours=12),
        )
        await db[collections.ORDERS].insert_one(order.to_mongo())
        holder["order_id"] = order.id

    asyncio.run(_add_confirmed_partial())
    assert _call_opt2("partial") == "PARTIALLY_ALLOCATED"

    # 4. Valid unapproved SOLVED AllocationRun -> APPROVAL_PENDING (highest priority)
    async def _add_pending_run() -> None:
        db = get_database()
        run = AllocationRun(
            auction_id=holder["auction"].id,
            strategy="REVENUE_FIRST",
            status=AllocationRunStatus.SOLVED,
            is_approved=False,
            gross_revenue_paise=100_000,
            transportation_cost_paise=0,
            estimated_net_revenue_paise=100_000,
        )
        await db[collections.ALLOCATION_RUNS].insert_one(run.to_mongo())

    asyncio.run(_add_pending_run())
    assert _call_opt2("approval") == "APPROVAL_PENDING"

    # 5. Verify all 8 hackathon static Telugu WAV files exist and are 8kHz mono 16-bit PCM
    te_dir = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "public" / "audio" / "te"
    for fname in (
        "main_menu.wav",
        "produce_active.wav",
        "approval_pending.wav",
        "produce_allocated.wav",
        "partially_allocated.wav",
        "produce_completed.wav",
        "no_active_listing.wav",
        "help.wav",
    ):
        p = te_dir / fname
        assert p.exists(), f"Missing hackathon WAV: {fname}"
        with wave.open(str(p), "rb") as w:
            assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (8000, 1, 2)


def test_ngrok_public_base_url_host_spoofing_and_gateway_isolation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pydantic import ValidationError

    from app.core.config import Settings

    # 1. Invalid IVR_PUBLIC_BASE_URL values must be rejected by Settings
    for bad_url in (
        "ftp://tablet-sharply-justness.ngrok-free.dev",
        "not-a-url",
        "https://tablet-sharply-justness.ngrok-free.dev/some/path",
        "https://user@tablet-sharply-justness.ngrok-free.dev",
    ):
        with pytest.raises(ValidationError):
            Settings(ivr_public_base_url=bad_url)

    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            jwt_secret_key="a" * 32,
            ivr_webhook_secret="b" * 24,
            cookie_secure=True,
            cors_origins=["https://app.polamraksha.example"],
            ivr_public_base_url="http://tablet-sharply-justness.ngrok-free.dev",
        )

    # 2. Configured IVR_PUBLIC_BASE_URL overrides untrusted Host / X-Forwarded-Host headers
    settings = get_settings()
    monkeypatch.setattr(
        settings, "ivr_public_base_url", "https://tablet-sharply-justness.ngrok-free.dev"
    )
    gateway = create_exotel_gateway()
    with TestClient(gateway) as gw_client:
        spoof_headers = {
            "Host": "evil.attacker.example",
            "X-Forwarded-Host": "evil.attacker.example",
            "X-Forwarded-Proto": "http",
        }
        gather = gw_client.get(
            "/api/v1/ivr/exotel/gather",
            params={
                "CallSid": f"exo-ngrok-{uuid.uuid4().hex[:6]}",
                "From": "+919000000001",
                "token": settings.ivr_webhook_secret,
            },
            headers=spoof_headers,
        )
        assert gather.status_code == 200
        audio_url = gather.json()["gather_prompt"]["audio_url"]
        assert audio_url.startswith(
            "https://tablet-sharply-justness.ngrok-free.dev/api/v1/ivr/audio/"
        )

        # 3. Malformed X-Forwarded-Host rejected with 400 when IVR_PUBLIC_BASE_URL is unset
        monkeypatch.setattr(settings, "ivr_public_base_url", None)
        bad_host = gw_client.get(
            "/api/v1/ivr/exotel/gather",
            params={
                "CallSid": f"exo-badhost-{uuid.uuid4().hex[:6]}",
                "From": "+919000000001",
                "token": settings.ivr_webhook_secret,
            },
            headers={"X-Forwarded-Host": "evil.com/injected"},
        )
        assert bad_host.status_code == 400

        # 4. Restricted gateway blocks /docs, /openapi.json, /api/v1/auth/me, /api/v1/admin/overview
        assert gw_client.get("/health").status_code == 200
        assert gw_client.get("/docs").status_code == 404
        assert gw_client.get("/openapi.json").status_code == 404
        assert gw_client.get("/api/v1/auth/me").status_code == 404
        assert gw_client.get("/api/v1/admin/overview").status_code == 404
