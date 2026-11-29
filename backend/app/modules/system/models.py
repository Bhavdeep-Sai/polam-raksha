"""Pydantic document models for scheduled jobs, outbox, audit logs, and idempotency."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from app.db.document import MongoDocument
from app.shared.time import utc_now


class ScheduledJob(MongoDocument):
    job_type: str
    payload_json: dict[str, Any] = Field(default_factory=dict)
    run_at: datetime
    status: str = "PENDING"
    attempts: int = Field(default=0, ge=0)
    last_error: str | None = None
    idempotency_key: str | None = None
    lease_owner: str | None = None
    lease_expires_at: datetime | None = None
    version: int = Field(default=1, ge=1)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class TransactionalOutboxEvent(MongoDocument):
    aggregate_type: str
    aggregate_id: uuid.UUID
    event_type: str
    payload_json: dict[str, Any] = Field(default_factory=dict)
    published_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)


class AuditEvent(MongoDocument):
    actor_user_id: uuid.UUID | None = None
    acting_as_farmer_id: uuid.UUID | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    ip_address: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class IdempotencyRecord(MongoDocument):
    idempotency_key: str
    actor_user_id: uuid.UUID
    endpoint: str
    request_hash: str
    response_status: int
    response_body_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
