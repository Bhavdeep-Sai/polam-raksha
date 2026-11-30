import asyncio
import uuid
from datetime import datetime
from typing import Annotated, Any

import jwt
from fastapi import (
    APIRouter,
    Depends,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db import collections
from app.db.mongo import get_database, get_db
from app.modules.auctions.schemas import (
    AuctionDetailResponse,
    AuctionEventEnvelope,
    BuyerBidSummaryResponse,
    PlaceBidRequest,
)
from app.modules.auctions.service import (
    get_auction_detail,
    list_buyer_bids,
    list_open_auctions,
    place_or_revise_bid,
)
from app.modules.auth.dependencies import get_current_user, require_roles
from app.modules.system.models import TransactionalOutboxEvent
from app.modules.users.models import User, UserRole
from app.shared.time import utc_now

router = APIRouter(prefix="/auctions", tags=["auctions"])
ws_router = APIRouter(tags=["auctions-ws"])


@router.get(
    "",
    response_model=list[AuctionDetailResponse],
    summary="List open and closing auctions with optional marketplace filters",
)
async def get_open_auctions(
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    crop_code: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
    max_price_paise: Annotated[int | None, Query(ge=1)] = None,
    min_qty_grams: Annotated[int | None, Query(ge=1)] = None,
    status_filter: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AuctionDetailResponse]:
    return await list_open_auctions(
        db,
        crop_code=crop_code,
        q=q,
        max_price_paise=max_price_paise,
        min_qty_grams=min_qty_grams,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/my-bids",
    response_model=list[BuyerBidSummaryResponse],
    summary="List authenticated buyer's bids, revisions, eligibility, and outcomes",
)
async def get_my_bids(
    buyer: Annotated[User, Depends(require_roles(UserRole.BUYER))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> list[BuyerBidSummaryResponse]:
    return await list_buyer_bids(db, buyer=buyer)


@router.get(
    "/{auction_id}",
    response_model=AuctionDetailResponse,
    summary="Get authoritative auction snapshot and eligible offers",
)
async def get_auction(
    auction_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> AuctionDetailResponse:
    return await get_auction_detail(db, auction_id=auction_id, current_user=current_user)


@router.post(
    "/{auction_id}/bids",
    response_model=AuctionDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Place or revise a competitive bid (buyer only, transactional & idempotent)",
)
async def submit_bid(
    auction_id: uuid.UUID,
    payload: PlaceBidRequest,
    request: Request,
    buyer: Annotated[User, Depends(require_roles(UserRole.BUYER))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> AuctionDetailResponse:
    ip = request.client.host if request.client else None
    return await place_or_revise_bid(
        db,
        auction_id=auction_id,
        buyer=buyer,
        payload=payload,
        ip_address=ip,
    )


async def _authenticate_ws_user(
    db: AsyncDatabase[dict[str, Any]], token: str | None
) -> User | None:
    if not token:
        return None
    settings = get_settings()
    try:
        payload = decode_access_token(token, settings)
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.InvalidTokenError, KeyError, ValueError):
        return None

    user_doc = await db[collections.USERS].find_one({"_id": str(user_id)})
    user = User.from_mongo(user_doc)
    if user is None or not user.is_active:
        return None
    return user


@ws_router.websocket("/ws/auctions/{auction_id}")
async def auction_updates_ws(
    websocket: WebSocket,
    auction_id: uuid.UUID,
    token: Annotated[str | None, Query()] = None,
) -> None:
    """Authenticated WebSocket stream backed by MongoDB transactional outbox polling."""
    db = get_database()
    user = await _authenticate_ws_user(db, token)
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    last_seen_at: datetime = utc_now()

    try:
        snapshot = await get_auction_detail(db, auction_id=auction_id, current_user=user)
        last_seen_at = snapshot.server_time_utc
        envelope = AuctionEventEnvelope(
            event_id=uuid.uuid4(),
            event_type="AUCTION_SNAPSHOT",
            auction_id=auction_id,
            server_timestamp=snapshot.server_time_utc,
            entity_version=snapshot.version,
            payload=snapshot.model_dump(mode="json"),
        )
        await websocket.send_json(envelope.model_dump(mode="json"))

        while True:
            await asyncio.sleep(0.5)
            event_docs = await (
                db[collections.TRANSACTIONAL_OUTBOX_EVENTS]
                .find(
                    {
                        "aggregate_type": "auction",
                        "aggregate_id": str(auction_id),
                        "created_at": {"$gt": last_seen_at},
                    }
                )
                .sort("created_at", ASCENDING)
                .to_list(length=100)
            )
            for doc in event_docs:
                ev = TransactionalOutboxEvent.from_mongo(doc)
                if ev is None:
                    continue
                last_seen_at = ev.created_at
                out_env = AuctionEventEnvelope(
                    event_id=ev.id,
                    event_type=ev.event_type,
                    auction_id=auction_id,
                    server_timestamp=ev.created_at,
                    entity_version=int(ev.payload_json.get("entity_version", 1)),
                    payload=ev.payload_json,
                )
                await websocket.send_json(out_env.model_dump(mode="json"))
    except WebSocketDisconnect:
        return
    except Exception:
        await websocket.close(code=status.WS_1011_INTERNAL_ERROR)
