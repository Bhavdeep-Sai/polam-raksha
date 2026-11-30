import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db import collections
from app.db.mongo import get_db
from app.modules.auctions.models import Auction, AuctionStatus
from app.modules.auth.dependencies import get_current_user, get_optional_current_user
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.logistics.economics import (
    TransportResponsibility,
    calculate_transport_economics,
)
from app.modules.logistics.geocoding import (
    is_legacy_default_coords,
    resolve_location_coordinates,
)
from app.modules.logistics.models import TransportQuote
from app.modules.logistics.routing import resolve_route_with_cache
from app.modules.users.models import BuyerProfile, User, UserRole
from app.shared.time import utc_now

router = APIRouter(prefix="/logistics", tags=["logistics"])


class TransportQuoteRequest(BaseModel):
    listing_id: uuid.UUID
    dest_latitude: float | None = Field(default=None, ge=-90, le=90)
    dest_longitude: float | None = Field(default=None, ge=-180, le=180)
    quantity_grams: int = Field(gt=0)
    transport_responsibility: TransportResponsibility = "BUYER_PICKUP"
    fixed_pickup_cost_paise: int = Field(default=5000, ge=0)


class TransportQuoteResponse(BaseModel):
    quote_id: uuid.UUID
    listing_id: uuid.UUID
    distance_meters: int
    distance_kind: str
    is_approximate: bool
    estimated_travel_seconds: int
    fixed_pickup_cost_paise: int
    variable_cost_paise: int
    total_transport_cost_paise: int
    transport_responsibility: TransportResponsibility
    farmer_paid_cost_paise: int
    buyer_paid_cost_paise: int
    gross_sales_revenue_paise: int
    estimated_net_sales_revenue_paise: int
    provider_name: str
    disclaimer: str


class MapPointResponse(BaseModel):
    listing_id: uuid.UUID
    label: str
    crop_name_en: str = "Produce"
    crop_name_te: str | None = None
    crop_name_hi: str | None = None
    crop_name_ta: str | None = None
    latitude: float
    longitude: float
    is_exact: bool
    exact_pickup_address: str | None = None
    available_quantity_grams: int
    floor_price_paise_per_kg: int


@router.post(
    "/quote",
    response_model=TransportQuoteResponse,
    summary="Calculate route distance, travel estimate, and transport economics",
)
async def create_transport_quote(
    payload: TransportQuoteRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TransportQuoteResponse:
    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one(
        {"_id": str(payload.listing_id)}
    )
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None:
        raise AppError(
            code="listing_not_found",
            message="Produce listing not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    origin_lat = listing.exact_latitude or listing.approx_latitude or 16.42
    origin_lon = listing.exact_longitude or listing.approx_longitude or 80.45

    dest_lat = payload.dest_latitude
    dest_lon = payload.dest_longitude
    if dest_lat is None or dest_lon is None:
        buyer_doc = await db[collections.BUYER_PROFILES].find_one(
            {"user_id": str(current_user.id)}
        )
        buyer_profile = BuyerProfile.from_mongo(buyer_doc)
        if (
            buyer_profile
            and buyer_profile.latitude is not None
            and buyer_profile.longitude is not None
        ):
            dest_lat = buyer_profile.latitude
            dest_lon = buyer_profile.longitude
        else:
            dest_lat = 16.5062
            dest_lon = 80.6480

    route = await resolve_route_with_cache(
        db,
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        dest_lat=dest_lat,
        dest_lon=dest_lon,
        osrm_base_url=settings.osrm_base_url,
        osrm_timeout_seconds=settings.osrm_timeout_seconds,
    )

    econ = calculate_transport_economics(
        quantity_grams=payload.quantity_grams,
        gross_unit_price_paise_per_kg=listing.floor_price_paise_per_kg,
        distance_meters=route.distance_meters,
        estimated_travel_seconds=route.estimated_travel_seconds,
        transport_responsibility=payload.transport_responsibility,
        fixed_pickup_cost_paise=payload.fixed_pickup_cost_paise,
    )

    quote = TransportQuote(
        listing_id=listing.id,
        buyer_id=current_user.id,
        distance_meters=route.distance_meters,
        distance_kind=route.distance_kind,
        estimated_travel_seconds=route.estimated_travel_seconds,
        fixed_pickup_cost_paise=econ.fixed_pickup_cost_paise,
        variable_cost_paise=econ.variable_cost_paise,
        estimated_cost_paise=econ.total_transport_cost_paise,
        transport_responsibility=econ.transport_responsibility,
        farmer_paid_cost_paise=econ.farmer_paid_cost_paise,
        provider_name=route.provider_name,
    )
    await db[collections.TRANSPORT_QUOTES].insert_one(quote.to_mongo())

    return TransportQuoteResponse(
        quote_id=quote.id,
        listing_id=listing.id,
        distance_meters=route.distance_meters,
        distance_kind=route.distance_kind,
        is_approximate=route.is_approximate,
        estimated_travel_seconds=route.estimated_travel_seconds,
        fixed_pickup_cost_paise=econ.fixed_pickup_cost_paise,
        variable_cost_paise=econ.variable_cost_paise,
        total_transport_cost_paise=econ.total_transport_cost_paise,
        transport_responsibility=econ.transport_responsibility,
        farmer_paid_cost_paise=econ.farmer_paid_cost_paise,
        buyer_paid_cost_paise=econ.buyer_paid_cost_paise,
        gross_sales_revenue_paise=econ.gross_sales_revenue_paise,
        estimated_net_sales_revenue_paise=econ.estimated_net_sales_revenue_paise,
        provider_name=route.provider_name,
        disclaimer=route.disclaimer,
    )


@router.get(
    "/map-points",
    response_model=list[MapPointResponse],
    summary="List approximate produce map points (precise coords only for authorized participants)",
)
async def get_map_points(
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    current_user: Annotated[User | None, Depends(get_optional_current_user)] = None,
) -> list[MapPointResponse]:
    now = utc_now()
    docs = await db[collections.PRODUCE_LISTINGS].find(
        {
            "status": {
                "$in": [
                    ListingStatus.ACTIVE.value,
                    ListingStatus.PARTIALLY_ALLOCATED.value,
                ]
            },
            "available_quantity_grams": {"$gt": 0},
            "spoilage_deadline_at": {"$gt": now},
        }
    ).to_list(length=200)
    listings = [
        item for doc in docs if (item := ProduceListing.from_mongo(doc)) is not None
    ]

    if not listings:
        return []

    listing_ids = [str(item.id) for item in listings]
    auction_docs = await db[collections.AUCTIONS].find(
        {
            "listing_id": {"$in": listing_ids},
            "status": {"$in": [AuctionStatus.OPEN.value, AuctionStatus.CLOSING.value]},
            "ends_at": {"$gt": now},
        }
    ).to_list(length=200)
    active_listing_ids = {
        auction.listing_id
        for doc in auction_docs
        if (auction := Auction.from_mongo(doc)) is not None
    }
    listings = [item for item in listings if item.id in active_listing_ids]
    if not listings:
        return []

    crop_ids = list({str(item.crop_id) for item in listings})
    crop_docs = await db[collections.CROP_CATALOG].find(
        {"_id": {"$in": crop_ids}}
    ).to_list(length=200)
    crops_by_id = {
        crop.id: crop
        for doc in crop_docs
        if (crop := CropCatalog.from_mongo(doc)) is not None
    }

    authorized_farmer_ids: set[uuid.UUID] = set()
    authorized_listing_ids: set[uuid.UUID] = set()
    if current_user is not None and listings:
        if current_user.role == UserRole.OPERATOR:
            farmer_ids = [str(item.farmer_id) for item in listings]
            rel_docs = await db[collections.ASSISTED_ACCESS_RELATIONSHIPS].find(
                {
                    "operator_id": str(current_user.id),
                    "farmer_id": {"$in": farmer_ids},
                    "is_active": True,
                },
                {"farmer_id": 1},
            ).to_list(length=500)
            authorized_farmer_ids = {uuid.UUID(d["farmer_id"]) for d in rel_docs}
        elif current_user.role == UserRole.BUYER:
            order_docs = await db[collections.ORDERS].find(
                {
                    "listing_id": {"$in": [str(item.id) for item in listings]},
                    "buyer_id": str(current_user.id),
                },
                {"listing_id": 1},
            ).to_list(length=500)
            authorized_listing_ids = {uuid.UUID(d["listing_id"]) for d in order_docs}

    points: list[MapPointResponse] = []
    for item in listings:
        needs_geocode = (
            item.approx_latitude is None
            or item.approx_longitude is None
            or is_legacy_default_coords(
                item.approx_latitude,
                item.approx_longitude,
                item.approx_location_label,
            )
        )
        if needs_geocode:
            lat, lon = await resolve_location_coordinates(item.approx_location_label)
            await db[collections.PRODUCE_LISTINGS].update_one(
                {"_id": str(item.id)},
                {"$set": {"approx_latitude": lat, "approx_longitude": lon}},
            )
        else:
            assert item.approx_latitude is not None
            assert item.approx_longitude is not None
            lat = item.approx_latitude
            lon = item.approx_longitude
        is_exact = False
        exact_addr: str | None = None

        if current_user is not None:
            is_owner = current_user.id == item.farmer_id
            is_assigned_op = item.farmer_id in authorized_farmer_ids
            has_order = item.id in authorized_listing_ids
            if (is_owner or is_assigned_op or has_order) and item.exact_latitude is not None:
                lat = item.exact_latitude
                lon = item.exact_longitude or lon
                is_exact = True
                exact_addr = item.exact_pickup_address

        crop = crops_by_id.get(item.crop_id)
        points.append(
            MapPointResponse(
                listing_id=item.id,
                label=item.approx_location_label,
                crop_name_en=crop.name_en if crop else "Produce",
                crop_name_te=crop.name_te if crop else None,
                crop_name_hi=crop.name_hi if crop else None,
                crop_name_ta=crop.name_ta if crop else None,
                latitude=lat,
                longitude=lon,
                is_exact=is_exact,
                exact_pickup_address=exact_addr,
                available_quantity_grams=item.available_quantity_grams,
                floor_price_paise_per_kg=item.floor_price_paise_per_kg,
            )
        )
    return points
