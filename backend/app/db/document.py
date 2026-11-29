"""Base Pydantic document model and reusable atomic MongoDB data-access helpers."""

import uuid
from collections.abc import Mapping
from datetime import datetime
from enum import Enum
from typing import Any, Self

from fastapi import status
from pydantic import BaseModel, ConfigDict, Field
from pymongo import ReturnDocument
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import AppError
from app.db import collections
from app.shared.time import utc_now


def serialize_mongo_value(value: Any) -> Any:
    """Recursively serialize Python/Pydantic values into BSON-friendly primitives."""
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {k: serialize_mongo_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [serialize_mongo_value(v) for v in value]
    return value


class MongoDocument(BaseModel):
    """Typed Pydantic base model for MongoDB documents."""

    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True,
        arbitrary_types_allowed=True,
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, alias="_id")

    def to_mongo(self) -> dict[str, Any]:
        """Serialize model to a MongoDB-ready dictionary with string `_id`."""
        raw = self.model_dump(by_alias=True)
        return {k: serialize_mongo_value(v) for k, v in raw.items()}

    @classmethod
    def from_mongo(cls, doc: Mapping[str, Any] | None) -> Self | None:
        """Deserialize a MongoDB document into this Pydantic model."""
        if doc is None:
            return None
        return cls.model_validate(dict(doc))


async def atomic_update_with_version(
    collection: AsyncCollection[dict[str, Any]],
    *,
    doc_id: uuid.UUID | str,
    expected_version: int,
    set_fields: dict[str, Any],
    inc_fields: dict[str, int] | None = None,
    extra_filter: dict[str, Any] | None = None,
    session: AsyncClientSession | None = None,
    conflict_message: str = "Document was modified concurrently; please retry",
) -> dict[str, Any]:
    """Perform optimistic concurrency control update using the document's `version` field."""
    filter_query: dict[str, Any] = {
        "_id": str(doc_id),
        "version": expected_version,
    }
    if extra_filter:
        filter_query.update(extra_filter)

    inc_payload: dict[str, int] = {"version": 1}
    if inc_fields:
        inc_payload.update(inc_fields)

    serialized_set = {k: serialize_mongo_value(v) for k, v in set_fields.items()}
    serialized_set.setdefault("updated_at", utc_now())

    updated = await collection.find_one_and_update(
        filter_query,
        {"$set": serialized_set, "$inc": inc_payload},
        return_document=ReturnDocument.AFTER,
        session=session,
    )
    if updated is None:
        exists = await collection.find_one({"_id": str(doc_id)}, {"_id": 1}, session=session)
        if exists is None:
            raise AppError(
                code="resource_not_found",
                message="Target document was not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        raise AppError(
            code="optimistic_lock_conflict",
            message=conflict_message,
            status_code=status.HTTP_409_CONFLICT,
        )
    return updated


async def atomic_reserve_inventory(
    db: AsyncDatabase[dict[str, Any]],
    *,
    listing_id: uuid.UUID | str,
    reserve_grams: int,
    session: AsyncClientSession | None = None,
) -> dict[str, Any]:
    """Atomically reserve available produce grams using a conditional MongoDB update."""
    if reserve_grams <= 0:
        raise AppError(
            code="invalid_quantity",
            message="Reservation quantity must be positive",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    now: datetime = utc_now()
    updated = await db[collections.PRODUCE_LISTINGS].find_one_and_update(
        {
            "_id": str(listing_id),
            "available_quantity_grams": {"$gte": reserve_grams},
        },
        {
            "$inc": {
                "available_quantity_grams": -reserve_grams,
                "reserved_quantity_grams": reserve_grams,
                "version": 1,
            },
            "$set": {"updated_at": now},
        },
        return_document=ReturnDocument.AFTER,
        session=session,
    )
    if updated is None:
        raise AppError(
            code="insufficient_inventory",
            message="Insufficient available produce quantity for reservation",
            status_code=status.HTTP_409_CONFLICT,
        )
    return updated


async def atomic_release_inventory(
    db: AsyncDatabase[dict[str, Any]],
    *,
    listing_id: uuid.UUID | str,
    release_grams: int,
    session: AsyncClientSession | None = None,
) -> dict[str, Any]:
    """Atomically release reserved quantity back to available_quantity_grams."""
    if release_grams <= 0:
        raise AppError(
            code="invalid_quantity",
            message="Release quantity must be positive",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    now: datetime = utc_now()
    updated = await db[collections.PRODUCE_LISTINGS].find_one_and_update(
        {
            "_id": str(listing_id),
            "reserved_quantity_grams": {"$gte": release_grams},
        },
        {
            "$inc": {
                "reserved_quantity_grams": -release_grams,
                "available_quantity_grams": release_grams,
                "version": 1,
            },
            "$set": {"updated_at": now},
        },
        return_document=ReturnDocument.AFTER,
        session=session,
    )
    if updated is None:
        raise AppError(
            code="inventory_release_exceeds_reserved",
            message="Cannot release more quantity than currently reserved",
            status_code=status.HTTP_409_CONFLICT,
        )
    return updated
