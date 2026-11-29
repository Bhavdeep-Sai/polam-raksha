import asyncio
import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo.asynchronous.database import AsyncDatabase
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings
from app.core.security import create_access_token, hash_secret
from app.db import collections
from app.db.mongo import get_database, reset_mongo_clients
from app.modules.auctions.models import Auction, AuctionStatus, BidRevision
from app.modules.auctions.schemas import PlaceBidRequest
from app.modules.auctions.service import place_or_revise_bid
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.users.models import BuyerProfile, User, UserRole
from app.shared.time import utc_now
from app.workers.jobs import enqueue_job, process_due_jobs


async def _setup_open_auction_async(
    db: AsyncDatabase[dict[str, Any]],
    *,
    ends_in_seconds: int = 3600,
    hard_close_in_seconds: int = 4200,
) -> tuple[User, User, User, ProduceListing, Auction]:
    now = utc_now()
    crop = CropCatalog(
        code="TOMATO", name_en="Tomato", name_te="టమాటా", default_shelf_life_hours=48
    )
    farmer = User(
        email="auc_farmer@example.com",
        phone_number="+919600000001",
        full_name="Auction Farmer",
        role=UserRole.FARMER,
        password_hash=hash_secret("Pass!123"),
        pin_hash=hash_secret("1234"),
    )
    buyer1 = User(
        email="auc_buyer1@example.com",
        phone_number="+919600000002",
        full_name="Buyer One",
        role=UserRole.BUYER,
        password_hash=hash_secret("Pass!123"),
        pin_hash=hash_secret("1234"),
    )
    buyer2 = User(
        email="auc_buyer2@example.com",
        phone_number="+919600000003",
        full_name="Buyer Two",
        role=UserRole.BUYER,
        password_hash=hash_secret("Pass!123"),
        pin_hash=hash_secret("1234"),
    )
    await db[collections.CROP_CATALOG].insert_one(crop.to_mongo())
    await db[collections.USERS].insert_many(
        [farmer.to_mongo(), buyer1.to_mongo(), buyer2.to_mongo()]
    )
    await db[collections.BUYER_PROFILES].insert_many(
        [
            BuyerProfile(user_id=buyer1.id, business_name="B1", district="Guntur").to_mongo(),
            BuyerProfile(user_id=buyer2.id, business_name="B2", district="Guntur").to_mongo(),
        ]
    )

    listing = ProduceListing(
        farmer_id=farmer.id,
        created_by_user_id=farmer.id,
        crop_id=crop.id,
        status=ListingStatus.ACTIVE,
        total_quantity_grams=100_000,
        available_quantity_grams=100_000,
        reserved_quantity_grams=0,
        collected_quantity_grams=0,
        floor_price_paise_per_kg=2000,
        harvested_at=now - timedelta(hours=1),
        spoilage_deadline_at=now + timedelta(hours=12),
        approx_location_label="Tadikonda, Guntur",
        exact_pickup_address="Plot 1",
    )
    await db[collections.PRODUCE_LISTINGS].insert_one(listing.to_mongo())

    auction = Auction(
        listing_id=listing.id,
        status=AuctionStatus.OPEN,
        min_bid_paise_per_kg=2000,
        min_increment_paise_per_kg=50,
        starts_at=now - timedelta(minutes=5),
        ends_at=now + timedelta(seconds=ends_in_seconds),
        hard_close_at=now + timedelta(seconds=hard_close_in_seconds),
    )
    await db[collections.AUCTIONS].insert_one(auction.to_mongo())
    return farmer, buyer1, buyer2, listing, auction


def _setup_open_auction_sync(
    *,
    ends_in_seconds: int = 3600,
    hard_close_in_seconds: int = 4200,
) -> tuple[User, User, User, ProduceListing, Auction]:
    async def _run() -> tuple[User, User, User, ProduceListing, Auction]:
        db = get_database()
        res = await _setup_open_auction_async(
            db,
            ends_in_seconds=ends_in_seconds,
            hard_close_in_seconds=hard_close_in_seconds,
        )
        await reset_mongo_clients()
        return res

    return asyncio.run(_run())


def _auth_header(client: TestClient, phone_number: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/pin-login",
        json={"phone_number": phone_number, "pin": "1234"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_buyers_can_increase_bids_and_revisions_are_immutable(client: TestClient) -> None:
    _, buyer1, buyer2, _, auction = _setup_open_auction_sync()
    b1_hdr = _auth_header(client, buyer1.phone_number or "")
    b2_hdr = _auth_header(client, buyer2.phone_number or "")
    now = utc_now()

    bid1 = client.post(
        f"/api/v1/auctions/{auction.id}/bids",
        json={
            "bid_price_paise_per_kg": 2100,
            "requested_quantity_grams": 100_000,
            "min_acceptable_grams": 50_000,
            "estimated_collection_at": (now + timedelta(hours=4)).isoformat(),
            "standby_until": (now + timedelta(hours=6)).isoformat(),
            "idempotency_key": "idem-b1-1",
        },
        headers=b1_hdr,
    )
    assert bid1.status_code == 201, bid1.text
    assert bid1.json()["highest_unit_price_paise_per_kg"] == 2100

    bad_inc = client.post(
        f"/api/v1/auctions/{auction.id}/bids",
        json={
            "bid_price_paise_per_kg": 2120,
            "requested_quantity_grams": 100_000,
            "min_acceptable_grams": 100_000,
            "estimated_collection_at": (now + timedelta(hours=4)).isoformat(),
            "standby_until": (now + timedelta(hours=6)).isoformat(),
            "idempotency_key": "idem-b2-bad",
        },
        headers=b2_hdr,
    )
    assert bad_inc.status_code == 422
    assert bad_inc.json()["error"]["code"] == "bid_below_minimum_increment"

    partial = client.post(
        f"/api/v1/auctions/{auction.id}/bids",
        json={
            "bid_price_paise_per_kg": 2050,
            "requested_quantity_grams": 40_000,
            "min_acceptable_grams": 20_000,
            "estimated_collection_at": (now + timedelta(hours=4)).isoformat(),
            "standby_until": (now + timedelta(hours=6)).isoformat(),
            "idempotency_key": "idem-b2-partial",
        },
        headers=b2_hdr,
    )
    assert partial.status_code == 201

    rev2 = client.post(
        f"/api/v1/auctions/{auction.id}/bids",
        json={
            "bid_price_paise_per_kg": 2200,
            "requested_quantity_grams": 100_000,
            "min_acceptable_grams": 50_000,
            "estimated_collection_at": (now + timedelta(hours=4)).isoformat(),
            "standby_until": (now + timedelta(hours=6)).isoformat(),
            "idempotency_key": "idem-b1-2",
        },
        headers=b1_hdr,
    )
    assert rev2.status_code == 201
    assert len(rev2.json()["my_bid_revisions"]) == 2

    async def _check_revs() -> list[BidRevision]:
        db = get_database()
        docs = await db[collections.BID_REVISIONS].find(
            {"auction_id": str(auction.id), "buyer_id": str(buyer1.id)}
        ).to_list(length=20)
        await reset_mongo_clients()
        return [r for d in docs if (r := BidRevision.from_mongo(d)) is not None]

    b1_revs = asyncio.run(_check_revs())
    assert len(b1_revs) == 2
    assert sum(1 for r in b1_revs if r.is_active) == 1


def test_duplicate_idempotent_and_late_or_invalid_bids_rejected(
    client: TestClient,
) -> None:
    _, buyer1, _, _, auction = _setup_open_auction_sync()
    b1_hdr = _auth_header(client, buyer1.phone_number or "")
    now = utc_now()

    payload = {
        "bid_price_paise_per_kg": 2100,
        "requested_quantity_grams": 50_000,
        "min_acceptable_grams": 25_000,
        "estimated_collection_at": (now + timedelta(hours=3)).isoformat(),
        "standby_until": (now + timedelta(hours=5)).isoformat(),
        "idempotency_key": "idem-same-key",
    }
    first = client.post(f"/api/v1/auctions/{auction.id}/bids", json=payload, headers=b1_hdr)
    assert first.status_code == 201

    replay = client.post(f"/api/v1/auctions/{auction.id}/bids", json=payload, headers=b1_hdr)
    assert replay.status_code == 201
    assert replay.json()["version"] == first.json()["version"]
    assert len(replay.json()["my_bid_revisions"]) == 1

    below_reserve = client.post(
        f"/api/v1/auctions/{auction.id}/bids",
        json={**payload, "bid_price_paise_per_kg": 1500, "idempotency_key": "idem-low"},
        headers=b1_hdr,
    )
    assert below_reserve.status_code == 422
    assert below_reserve.json()["error"]["code"] == "bid_below_reserve"

    async def _expire_auction() -> None:
        db = get_database()
        await db[collections.AUCTIONS].update_one(
            {"_id": str(auction.id)},
            {"$set": {"ends_at": now - timedelta(seconds=5)}},
        )
        await reset_mongo_clients()

    asyncio.run(_expire_auction())

    late = client.post(
        f"/api/v1/auctions/{auction.id}/bids",
        json={**payload, "bid_price_paise_per_kg": 2300, "idempotency_key": "idem-late"},
        headers=b1_hdr,
    )
    assert late.status_code == 409
    assert late.json()["error"]["code"] == "auction_closed"


def test_soft_close_respects_hard_deadline_and_worker_closes_once(
    client: TestClient,
) -> None:
    _, buyer1, _, _, auction = _setup_open_auction_sync(
        ends_in_seconds=60, hard_close_in_seconds=150
    )
    b1_hdr = _auth_header(client, buyer1.phone_number or "")
    now = utc_now()

    async def _enqueue() -> None:
        db = get_database()
        await enqueue_job(
            db,
            job_type="AUCTION_CLOSE",
            payload={"auction_id": str(auction.id)},
            run_at=auction.ends_at,
            idempotency_key=f"auction_close:{auction.id}",
        )
        await reset_mongo_clients()

    asyncio.run(_enqueue())

    res = client.post(
        f"/api/v1/auctions/{auction.id}/bids",
        json={
            "bid_price_paise_per_kg": 2100,
            "requested_quantity_grams": 100_000,
            "min_acceptable_grams": 50_000,
            "estimated_collection_at": (now + timedelta(hours=3)).isoformat(),
            "standby_until": (now + timedelta(hours=5)).isoformat(),
            "idempotency_key": "idem-soft-1",
        },
        headers=b1_hdr,
    )
    assert res.status_code == 201
    body = res.json()
    assert body["soft_closed_triggered"] is True
    assert body["status"] == AuctionStatus.CLOSING.value
    assert body["ends_at"] <= body["hard_close_at"]

    async def _process_and_verify() -> None:
        db = get_database()
        closed_count = await process_due_jobs(db, now=utc_now() + timedelta(minutes=10))
        assert closed_count >= 1
        updated_doc = await db[collections.AUCTIONS].find_one({"_id": str(auction.id)})
        assert updated_doc is not None
        assert updated_doc["status"] == AuctionStatus.CLOSED.value

        second_count = await process_due_jobs(db, now=utc_now() + timedelta(minutes=11))
        assert second_count == 0
        closed_events = await db[collections.TRANSACTIONAL_OUTBOX_EVENTS].find(
            {
                "aggregate_id": str(auction.id),
                "event_type": "AUCTION_CLOSED",
            }
        ).to_list(length=20)
        assert len(closed_events) == 1

        jobs = await db[collections.SCHEDULED_JOBS].find({}).to_list(length=50)
        assert any(
            j["job_type"] == "APPROVAL_DEADLINE" and j["status"] == "PENDING" for j in jobs
        )
        await reset_mongo_clients()

    asyncio.run(_process_and_verify())


def test_websocket_requires_auth_and_sends_snapshot(client: TestClient) -> None:
    _, buyer1, _, _, auction = _setup_open_auction_sync()

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/auctions/{auction.id}"):
            pass

    token, _ = create_access_token(
        user_id=buyer1.id, role=buyer1.role, settings=get_settings()
    )
    with client.websocket_connect(f"/ws/auctions/{auction.id}?token={token}") as ws:
        msg = ws.receive_json()
        assert msg["event_type"] == "AUCTION_SNAPSHOT"
        assert msg["auction_id"] == str(auction.id)
        assert msg["entity_version"] == 1


@pytest.mark.asyncio
async def test_mongodb_replica_set_concurrent_bids_remain_consistent(
    mongo_db: AsyncDatabase[dict[str, Any]],
) -> None:
    """Run real concurrent async bids against MongoDB replica set transactions."""
    _, buyer1, buyer2, _, auction = await _setup_open_auction_async(mongo_db)

    async def _submit(buyer: User, price: int, key: str) -> str:
        now = utc_now()
        try:
            await place_or_revise_bid(
                mongo_db,
                auction_id=auction.id,
                buyer=buyer,
                payload=PlaceBidRequest(
                    bid_price_paise_per_kg=price,
                    requested_quantity_grams=100_000,
                    min_acceptable_grams=50_000,
                    estimated_collection_at=now + timedelta(hours=3),
                    standby_until=now + timedelta(hours=5),
                    idempotency_key=key,
                ),
            )
            return "ok"
        except Exception as exc:
            return str(exc)

    results = await asyncio.gather(
        _submit(buyer1, 2100, f"mongo-c1-{uuid.uuid4()}"),
        _submit(buyer2, 2100, f"mongo-c2-{uuid.uuid4()}"),
    )

    # Exactly one full-lot bid at 2100 succeeds; the second must be rejected by increment rule!
    assert results.count("ok") == 1
