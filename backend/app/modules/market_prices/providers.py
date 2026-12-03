import csv
import io
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

import httpx

logger = logging.getLogger(__name__)

PriceUnit = Literal["KG", "QUINTAL"]

_COMMODITY_META: dict[str, tuple[str, str]] = {
    "TOMATO": ("TOMATO", "టమాటా"),
    "ONION": ("ONION", "ఉల్లిపాయ"),
    "BRINJAL": ("BRINJAL", "వంకాయ"),
    "BHINDI": ("OKRA", "బెండకాయ"),
    "LADIES FINGER": ("OKRA", "బెండకాయ"),
    "OKRA": ("OKRA", "బెండకాయ"),
    "MANGO": ("MANGO", "మామిడి"),
    "POTATO": ("POTATO", "బంగాళాదుంప"),
    "BANANA": ("BANANA", "అరటిపండు"),
    "GREEN CHILLI": ("CHILLI", "పచ్చిమిర్చి"),
    "CHILLI": ("CHILLI", "మిరప"),
    "CHILLIES": ("CHILLI", "మిరప"),
    "CABAGE": ("CABBAGE", "క్యాబేజీ"),
    "CABBAGE": ("CABBAGE", "క్యాబేజీ"),
    "CAULIFLOWER": ("CAULIFLOWER", "కాలీఫ్లవర్"),
    "CUCUMBER": ("CUCUMBER", "దోసకాయ"),
    "BOTTLE GOURD": ("BOTTLE_GOURD", "సొరకాయ"),
    "BITTER GOURD": ("BITTER_GOURD", "కాకరకాయ"),
    "RIDGE GOURD": ("RIDGE_GOURD", "బీరకాయ"),
    "DRUMSTICK": ("DRUMSTICK", "మునగకాయ"),
    "PUMPKIN": ("PUMPKIN", "గుమ్మడికాయ"),
    "PAPAYA": ("PAPAYA", "బొప్పాయి"),
    "GUAVA": ("GUAVA", "జామపండు"),
    "POMEGRANATE": ("POMEGRANATE", "దానిమ్మ"),
}


def normalize_price_to_paise_per_kg(price_paise: int, unit: PriceUnit) -> int:
    """Convert price in paise per KG or per QUINTAL (100 kg) into integer paise/kg."""
    if price_paise <= 0:
        raise ValueError("price_paise must be positive")
    if unit == "QUINTAL":
        return max(1, round(price_paise / 100))
    return price_paise


def _map_commodity(raw_name: str) -> tuple[str, str, str]:
    clean = raw_name.strip()
    upper = clean.upper()
    for key, (code, te_name) in _COMMODITY_META.items():
        if key in upper:
            return code, clean, te_name
    return upper.replace(" ", "_")[:50] or "UNKNOWN", clean or "Unknown", clean or "Unknown"


def _parse_arrival_date(raw_date: Any) -> datetime:
    if isinstance(raw_date, str) and raw_date.strip():
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                dt = datetime.strptime(raw_date.strip(), fmt)
                return dt.replace(hour=12, minute=0, tzinfo=UTC)
            except ValueError:
                continue
    return datetime.now(UTC)


@dataclass(frozen=True)
class ImportedMarketRecord:
    commodity_code: str
    commodity_name_en: str
    commodity_name_te: str
    market_name: str
    district: str
    state: str
    grade: str
    price_type: str
    original_unit: PriceUnit
    original_price_paise: int
    normalized_price_paise_per_kg: int
    observed_at: datetime
    source_name: str
    is_simulated: bool


class MarketDataProvider(Protocol):
    def fetch_records(self) -> list[ImportedMarketRecord]: ...


def parse_market_csv(
    csv_text: str, *, source_name: str = "CSV_IMPORT", is_simulated: bool = False
) -> list[ImportedMarketRecord]:
    """Parse CSV market dataset with explicit unit normalization."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    records: list[ImportedMarketRecord] = []
    for row in reader:
        unit_raw = str(row.get("original_unit", "QUINTAL")).upper()
        unit: PriceUnit = "QUINTAL" if unit_raw == "QUINTAL" else "KG"
        orig_paise = int(row["original_price_paise"])
        obs_dt = datetime.fromisoformat(row["observed_at"])
        if obs_dt.tzinfo is None:
            obs_dt = obs_dt.replace(tzinfo=UTC)
        records.append(
            ImportedMarketRecord(
                commodity_code=str(row["commodity_code"]).upper(),
                commodity_name_en=str(row["commodity_name_en"]),
                commodity_name_te=str(row.get("commodity_name_te") or row["commodity_name_en"]),
                market_name=str(row["market_name"]),
                district=str(row["district"]),
                state=str(row.get("state", "Andhra Pradesh")),
                grade=str(row.get("grade", "FAQ")),
                price_type=str(row.get("price_type", "MODAL")),
                original_unit=unit,
                original_price_paise=orig_paise,
                normalized_price_paise_per_kg=normalize_price_to_paise_per_kg(orig_paise, unit),
                observed_at=obs_dt.astimezone(UTC),
                source_name=source_name,
                is_simulated=is_simulated,
            )
        )
    return records


_DATA_GOV_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
}


class OptionalDataGovInProvider:
    """Optional Data.gov.in AGMARKNET API adapter; degrades gracefully without API key."""

    def __init__(
        self, api_key: str | None, resource_id: str = "9ef84268-d588-465a-a308-a864a43d0070"
    ) -> None:
        self.api_key = api_key
        self.resource_id = resource_id

    @staticmethod
    def _parse_payload(payload: dict[str, Any]) -> list[ImportedMarketRecord]:
        records: list[ImportedMarketRecord] = []
        for item in payload.get("records", []):
            try:
                modal_inr_quintal = int(float(item.get("modal_price", 0)))
            except (TypeError, ValueError):
                continue
            if modal_inr_quintal <= 0:
                continue
            orig_paise = modal_inr_quintal * 100
            code, name_en, name_te = _map_commodity(str(item.get("commodity", "Unknown")))
            records.append(
                ImportedMarketRecord(
                    commodity_code=code,
                    commodity_name_en=name_en,
                    commodity_name_te=name_te,
                    market_name=str(item.get("market", "Unknown")),
                    district=str(item.get("district", "Unknown")),
                    state=str(item.get("state", "Andhra Pradesh")),
                    grade=str(item.get("grade", "FAQ")),
                    price_type="MODAL",
                    original_unit="QUINTAL",
                    original_price_paise=orig_paise,
                    normalized_price_paise_per_kg=normalize_price_to_paise_per_kg(
                        orig_paise, "QUINTAL"
                    ),
                    observed_at=_parse_arrival_date(item.get("arrival_date")),
                    source_name="DATA_GOV_IN",
                    is_simulated=False,
                )
            )
        return records

    def fetch_records(self) -> list[ImportedMarketRecord]:
        if not self.api_key:
            return []
        url = f"https://api.data.gov.in/resource/{self.resource_id}"
        try:
            with httpx.Client(timeout=15.0, headers=_DATA_GOV_HEADERS) as client:
                resp = client.get(
                    url,
                    params={"api-key": self.api_key, "format": "json", "limit": 50},
                )
                resp.raise_for_status()
                return self._parse_payload(resp.json())
        except Exception as exc:
            logger.warning("Optional Data.gov.in fetch failed: %s", exc)
            return []

    async def fetch_records_async(self) -> list[ImportedMarketRecord]:
        if not self.api_key:
            return []
        url = f"https://api.data.gov.in/resource/{self.resource_id}"
        collected: list[ImportedMarketRecord] = []
        try:
            async with httpx.AsyncClient(timeout=20.0, headers=_DATA_GOV_HEADERS) as client:
                for state in ("Andhra Pradesh", "Telangana"):
                    resp = await client.get(
                        url,
                        params={
                            "api-key": self.api_key,
                            "format": "json",
                            "limit": 25,
                            "filters[state.keyword]": state,
                        },
                    )
                    if resp.status_code == 200:
                        collected.extend(self._parse_payload(resp.json()))

                if not collected:
                    resp = await client.get(
                        url,
                        params={"api-key": self.api_key, "format": "json", "limit": 40},
                    )
                    resp.raise_for_status()
                    collected.extend(self._parse_payload(resp.json()))
            return collected
        except Exception as exc:
            logger.warning("Optional Data.gov.in async fetch failed: %s", exc)
            return []
