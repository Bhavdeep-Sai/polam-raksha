"""Pydantic document model for market reference prices."""

from datetime import datetime

from pydantic import Field

from app.db.document import MongoDocument
from app.shared.time import utc_now


class MarketReferencePrice(MongoDocument):
    commodity_code: str
    commodity_name_en: str
    commodity_name_te: str
    market_name: str
    district: str
    state: str = "Andhra Pradesh"
    grade: str = "FAQ"
    price_type: str = "MODAL"
    original_unit: str = "QUINTAL"
    original_price_paise: int = Field(gt=0)
    normalized_price_paise_per_kg: int = Field(gt=0)
    observed_at: datetime
    source_name: str = "CSV_IMPORT"
    is_simulated: bool = False
    created_at: datetime = Field(default_factory=utc_now)
