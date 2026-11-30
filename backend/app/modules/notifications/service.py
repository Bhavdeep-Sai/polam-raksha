import logging
import uuid
from datetime import datetime
from typing import Any, Protocol

from fastapi import status
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.errors import AppError
from app.db import collections
from app.modules.notifications.models import Notification, NotificationStatus
from app.modules.system.models import TransactionalOutboxEvent
from app.shared.time import utc_now

logger = logging.getLogger(__name__)

SUPPORTED_NOTIFICATION_EVENTS = {
    "NEW_ELIGIBLE_LISTING",
    "BID_SUBMITTED",
    "BID_SURPASSED",
    "AUCTION_EXTENDED",
    "AUCTION_CLOSED",
    "FARMER_APPROVAL_REQUIRED",
    "BUYER_CONFIRMATION_REQUIRED",
    "BUYER_CANCELLATION",
    "RECOVERY_OFFER_AVAILABLE",
    "COLLECTION_DEADLINE_APPROACHING",
    "COLLECTION_COMPLETED",
}


class TelephonyNotificationProvider(Protocol):
    """Optional external telephony/SMS notification provider."""

    def send_message(self, *, user_id: uuid.UUID, title: str, body: str) -> tuple[bool, str]:
        """Return (accepted, provider_detail)."""
        ...


class SmsNotificationProvider(Protocol):
    """Optional transactional SMS provider."""

    def send_sms(self, *, user_id: uuid.UUID, title: str, body: str) -> tuple[bool, str]:
        ...


class WebPushNotificationProvider(Protocol):
    """Optional VAPID browser Web Push provider."""

    def send_push(self, *, user_id: uuid.UUID, title: str, body: str) -> tuple[bool, str]:
        ...


async def register_push_subscription(
    db: AsyncDatabase[dict[str, Any]],
    *,
    user_id: uuid.UUID,
    endpoint: str,
    p256dh: str,
    auth: str,
) -> dict[str, Any]:
    """Persist a browser Web Push subscription for a user."""
    now = utc_now()
    doc = {
        "_id": endpoint,
        "user_id": str(user_id),
        "endpoint": endpoint,
        "p256dh": p256dh,
        "auth": auth,
        "updated_at": now,
    }
    await db["push_subscriptions"].update_one({"_id": endpoint}, {"$set": doc}, upsert=True)
    return doc


async def emit_notification_outbox(
    db: AsyncDatabase[dict[str, Any]],
    *,
    event_id: str,
    event_type: str,
    recipient_user_ids: list[uuid.UUID],
    title: str,
    body: str,
    channels: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
    session: AsyncClientSession | None = None,
) -> TransactionalOutboxEvent:
    """Enqueue a notification event into the transactional outbox inside the caller transaction."""
    outbox = TransactionalOutboxEvent(
        aggregate_type="notification",
        aggregate_id=uuid.uuid4(),
        event_type=event_type,
        payload_json={
            "event_id": event_id,
            "event_type": event_type,
            "recipient_user_ids": [str(uid) for uid in recipient_user_ids],
            "title": title,
            "body": body,
            "channels": channels or ["in_app", "websocket"],
            "metadata": metadata or {},
        },
    )
    await db[collections.TRANSACTIONAL_OUTBOX_EVENTS].insert_one(
        outbox.to_mongo(), session=session
    )
    return outbox


async def process_notification_outbox(
    db: AsyncDatabase[dict[str, Any]],
    *,
    now: datetime | None = None,
    telephony_provider: TelephonyNotificationProvider | None = None,
    batch_size: int = 50,
    session: AsyncClientSession | None = None,
) -> int:
    """Process unpublished notification outbox events with event_id deduplication."""
    current_time = now or utc_now()
    event_docs = await (
        db[collections.TRANSACTIONAL_OUTBOX_EVENTS]
        .find({"aggregate_type": "notification", "published_at": None}, session=session)
        .sort("created_at", ASCENDING)
        .limit(batch_size)
        .to_list(length=batch_size)
    )
    events = [
        ev
        for doc in event_docs
        if (ev := TransactionalOutboxEvent.from_mongo(doc)) is not None
    ]

    created_count = 0
    seen_keys: set[tuple[uuid.UUID, str, str]] = set()
    for ev in events:
        payload = ev.payload_json
        event_id = str(payload.get("event_id") or ev.id)
        event_type = str(payload.get("event_type") or ev.event_type)
        title = str(payload.get("title") or event_type)
        body = str(payload.get("body") or "")
        channels = [str(c) for c in (payload.get("channels") or ["in_app"])]
        metadata = dict(payload.get("metadata") or {})
        raw_recipients = payload.get("recipient_user_ids") or []

        for raw_uid in raw_recipients:
            uid = uuid.UUID(str(raw_uid))
            for channel in channels:
                dedup_key = (uid, event_id, channel)
                if dedup_key in seen_keys:
                    continue
                existing = await db[collections.NOTIFICATIONS].find_one(
                    {"user_id": str(uid), "event_id": event_id, "channel": channel},
                    {"_id": 1},
                    session=session,
                )
                if existing is not None:
                    seen_keys.add(dedup_key)
                    continue
                seen_keys.add(dedup_key)

                notif_status = NotificationStatus.PENDING.value
                delivered_at: datetime | None = None
                provider_message: str | None = None

                if channel == "in_app":
                    notif_status = NotificationStatus.DELIVERED.value
                    delivered_at = current_time
                elif channel == "websocket":
                    notif_status = NotificationStatus.PENDING.value
                    provider_message = "Queued for active WebSocket delivery."
                elif channel in {"browser", "web_push"}:
                    notif_status = NotificationStatus.PENDING.value
                    provider_message = "Queued for browser Web Push delivery."
                elif channel in {"telephone", "sms"}:
                    if telephony_provider is None:
                        notif_status = NotificationStatus.FAILED.value
                        provider_message = (
                            f"{channel.upper()} provider not configured; "
                            "in-app notification created."
                        )
                    else:
                        ok, detail = telephony_provider.send_message(
                            user_id=uid, title=title, body=body
                        )
                        notif_status = (
                            NotificationStatus.PENDING.value
                            if ok
                            else NotificationStatus.FAILED.value
                        )
                        delivered_at = None
                        provider_message = detail

                notif = Notification(
                    user_id=uid,
                    event_id=event_id,
                    event_type=event_type,
                    channel=channel,
                    status=notif_status,
                    title=title,
                    body=body,
                    provider_message=provider_message,
                    metadata_json=metadata,
                    is_read=False,
                    delivered_at=delivered_at,
                )
                try:
                    await db[collections.NOTIFICATIONS].insert_one(
                        notif.to_mongo(), session=session
                    )
                    created_count += 1
                except DuplicateKeyError:
                    pass

        await db[collections.TRANSACTIONAL_OUTBOX_EVENTS].update_one(
            {"_id": str(ev.id)},
            {"$set": {"published_at": current_time}},
            session=session,
        )

    return created_count


async def list_user_notifications(
    db: AsyncDatabase[dict[str, Any]],
    *,
    user_id: uuid.UUID,
    limit: int = 50,
) -> list[Notification]:
    docs = await (
        db[collections.NOTIFICATIONS]
        .find({"user_id": str(user_id)})
        .sort("created_at", DESCENDING)
        .limit(limit)
        .to_list(length=limit)
    )
    return [n for doc in docs if (n := Notification.from_mongo(doc)) is not None]


async def acknowledge_notification(
    db: AsyncDatabase[dict[str, Any]],
    *,
    user_id: uuid.UUID,
    notification_id: uuid.UUID,
) -> Notification:
    existing_doc = await db[collections.NOTIFICATIONS].find_one(
        {"_id": str(notification_id), "user_id": str(user_id)}
    )
    existing = Notification.from_mongo(existing_doc)
    if existing is None:
        raise AppError(
            code="notification_not_found",
            message="Notification not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    now = utc_now()
    updated_doc = await db[collections.NOTIFICATIONS].find_one_and_update(
        {"_id": str(notification_id), "user_id": str(user_id)},
        {
            "$set": {
                "status": NotificationStatus.ACKNOWLEDGED.value,
                "is_read": True,
                "acknowledged_at": existing.acknowledged_at or now,
                "delivered_at": existing.delivered_at or now,
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    updated = Notification.from_mongo(updated_doc)
    assert updated is not None
    return updated


async def acknowledge_all_notifications(
    db: AsyncDatabase[dict[str, Any]],
    *,
    user_id: uuid.UUID,
) -> int:
    now = utc_now()
    result = await db[collections.NOTIFICATIONS].update_many(
        {
            "user_id": str(user_id),
            "status": {"$ne": NotificationStatus.ACKNOWLEDGED.value},
        },
        {
            "$set": {
                "status": NotificationStatus.ACKNOWLEDGED.value,
                "is_read": True,
                "acknowledged_at": now,
            }
        },
    )
    return int(result.modified_count)
