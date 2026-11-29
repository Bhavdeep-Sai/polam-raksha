"""Pydantic document models for transport quotes and road distance cache."""

import uuid
from datetime import datetime

from pydantic import Field

from app.db.document import MongoDocument
from app.shared.time import utc_now


class TransportQuote(MongoDocument):
    listing_id: uuid.UUID
    buyer_id: uuid.UUID
    distance_meters: int = Field(ge=0)
    distance_kind: str = "APPROX_STRAIGHT_LINE"
    estimated_travel_seconds: int = Field(default=0, ge=0)
    fixed_pickup_cost_paise: int = Field(default=0, ge=0)
    variable_cost_paise: int = Field(default=0, ge=0)
    estimated_cost_paise: int = Field(ge=0)
    transport_responsibility: str = "BUYER_PICKUP"
    farmer_paid_cost_paise: int = Field(default=0, ge=0)
    provider_name: str = "local_haversine"
    created_at: datetime = Field(default_factory=utc_now)


class RoadDistanceCache(MongoDocument):
    origin_key: str
    dest_key: str
    distance_meters: int = Field(ge=0)
    duration_seconds: int = Field(ge=0)
    provider_name: str = "osrm"
    created_at: datetime = Field(default_factory=utc_now)
