import asyncio
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongo import get_database, get_db
from app.modules.auctions.router import _authenticate_ws_user
from app.modules.auth.dependencies import get_current_user
from app.modules.notifications.schemas import NotificationResponse
from app.modules.notifications.service import (
    acknowledge_all_notifications,
    acknowledge_notification,
    list_user_notifications,
    register_push_subscription,
)
from app.modules.users.models import User

router = APIRouter(prefix="/notifications", tags=["notifications"])
ws_router = APIRouter(tags=["notifications-ws"])


class PushSubscriptionRequest(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1000)
    p256dh: str = Field(min_length=10, max_length=300)
    auth: str = Field(min_length=8, max_length=200)


@router.post("/push-subscriptions", summary="Register a browser Web Push subscription")
async def save_push_subscription(
    payload: PushSubscriptionRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> dict[str, Any]:
    await register_push_subscription(
        db,
        user_id=current_user.id,
        endpoint=payload.endpoint,
        p256dh=payload.p256dh,
        auth=payload.auth,
    )
    return {"subscribed": True}


@router.get(
    "",
    response_model=list[NotificationResponse],
    summary="List current user notifications",
)
async def get_my_notifications(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> list[NotificationResponse]:
    rows = await list_user_notifications(db, user_id=current_user.id)
    return [NotificationResponse.model_validate(r, from_attributes=True) for r in rows]


@router.post(
    "/{notification_id}/acknowledge",
    response_model=NotificationResponse,
    summary="Acknowledge and mark a notification as read",
)
async def ack_my_notification(
    notification_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> NotificationResponse:
    row = await acknowledge_notification(
        db, user_id=current_user.id, notification_id=notification_id
    )
    return NotificationResponse.model_validate(row, from_attributes=True)


@router.post(
    "/acknowledge-all",
    summary="Mark all notifications for the current user as read",
)
async def ack_all_my_notifications(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> dict[str, int]:
    count = await acknowledge_all_notifications(db, user_id=current_user.id)
    return {"acknowledged_count": count}


@ws_router.websocket("/ws/notifications")
async def notifications_websocket(
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    db = get_database()
    user = await _authenticate_ws_user(db, token)
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    last_count = -1
    try:
        while True:
            items = await list_user_notifications(db, user_id=user.id, limit=25)
            if len(items) != last_count:
                last_count = len(items)
                await websocket.send_json(
                    {
                        "event_type": "NOTIFICATIONS_SNAPSHOT",
                        "items": [
                            NotificationResponse.model_validate(
                                r, from_attributes=True
                            ).model_dump(mode="json")
                            for r in items
                        ],
                    }
                )
            await asyncio.sleep(1.5)
    except WebSocketDisconnect:
        return
