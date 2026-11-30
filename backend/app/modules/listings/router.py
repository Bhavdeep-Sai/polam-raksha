import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status
from pydantic import BaseModel
from pymongo import ASCENDING, DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db import collections
from app.db.mongo import get_db
from app.modules.auctions.models import Auction, AuctionStatus
from app.modules.auth.dependencies import (
    authorize_farmer_access,
    get_current_user,
    require_roles,
)
from app.modules.listings.deadline_policy import compute_deadline_schedule
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.listings.schemas import (
    CreateCropRequest,
    CreateListingRequest,
    CropCatalogItem,
    FarmerListingDetailResponse,
    PublicListingResponse,
    SchedulePreviewRequest,
    SchedulePreviewResponse,
    UpdateCropRequest,
    UpdateListingRequest,
)
from app.modules.listings.service import (
    cancel_uncommitted_inventory,
    create_crop,
    create_produce_listing,
    list_active_crops,
    load_crops_by_ids,
    to_farmer_listing_detail,
    to_public_listing,
    update_crop,
    update_produce_listing,
)
from app.modules.listings.storage import get_photo_storage
from app.modules.users.models import User, UserRole
from app.shared.time import utc_now

crops_router = APIRouter(prefix="/crops", tags=["crops"])
router = APIRouter(prefix="/listings", tags=["listings"])


@crops_router.get(
    "",
    response_model=list[CropCatalogItem],
    summary="List bilingual crop catalog",
)
async def get_crop_catalog(
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    include_inactive: Annotated[bool, Query()] = False,
) -> list[CropCatalogItem]:
    return await list_active_crops(db, include_inactive=include_inactive)


@crops_router.post(
    "",
    response_model=CropCatalogItem,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new crop in the catalog (admin only)",
)
async def admin_create_crop(
    payload: CreateCropRequest,
    request: Request,
    admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> CropCatalogItem:
    ip = request.client.host if request.client else None
    return await create_crop(db, admin=admin, payload=payload, ip_address=ip)


@crops_router.patch(
    "/{crop_id}",
    response_model=CropCatalogItem,
    summary="Update or activate/deactivate a crop (admin only)",
)
async def admin_update_crop(
    crop_id: uuid.UUID,
    payload: UpdateCropRequest,
    request: Request,
    admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> CropCatalogItem:
    ip = request.client.host if request.client else None
    return await update_crop(
        db, admin=admin, crop_id=crop_id, payload=payload, ip_address=ip
    )


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


async def _expire_overdue_uncommitted(
    db: AsyncDatabase[dict[str, Any]],
    listings: list[ProduceListing],
    auctions_by_listing: dict[uuid.UUID, Auction] | None = None,
) -> None:
    """Persist EXPIRED status for active uncommitted listings whose spoilage deadline passed."""
    now = utc_now()
    for item in listings:
        if (
            item.status == ListingStatus.ACTIVE
            and item.reserved_quantity_grams == 0
            and item.collected_quantity_grams == 0
            and _ensure_utc(item.spoilage_deadline_at) <= now
        ):
            item.status = ListingStatus.EXPIRED
            item.updated_at = now
            await db[collections.PRODUCE_LISTINGS].update_one(
                {"_id": str(item.id), "status": ListingStatus.ACTIVE.value},
                {"$set": {"status": ListingStatus.EXPIRED.value, "updated_at": now}},
            )
            if auctions_by_listing is not None:
                auction = auctions_by_listing.get(item.id)
                if auction is not None and auction.status in {
                    AuctionStatus.OPEN,
                    AuctionStatus.SCHEDULED,
                    AuctionStatus.CLOSING,
                }:
                    auction.status = AuctionStatus.CLOSED
                    await db[collections.AUCTIONS].update_one(
                        {"_id": str(auction.id)},
                        {"$set": {"status": AuctionStatus.CLOSED.value, "updated_at": now}},
                    )


@router.get(
    "",
    response_model=list[PublicListingResponse],
    summary="List active produce listings with approximate locations only",
)
async def list_public_listings(
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> list[PublicListingResponse]:
    now = utc_now()
    docs = await (
        db[collections.PRODUCE_LISTINGS]
        .find(
            {
                "status": {
                    "$in": [ListingStatus.ACTIVE.value, ListingStatus.PARTIALLY_ALLOCATED.value]
                },
                "spoilage_deadline_at": {"$gt": now},
            }
        )
        .sort("spoilage_deadline_at", ASCENDING)
        .to_list(length=200)
    )
    listings = [
        item for doc in docs if (item := ProduceListing.from_mongo(doc)) is not None
    ]
    crops_by_id = await load_crops_by_ids(db, [item.crop_id for item in listings])
    return [
        to_public_listing(item, crops_by_id.get(str(item.crop_id)))
        for item in listings
    ]


@router.get(
    "/mine",
    response_model=list[FarmerListingDetailResponse],
    summary="List listings for the authenticated farmer or assigned farmer",
)
async def list_my_listings(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    farmer_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[FarmerListingDetailResponse]:
    target_farmer_id = farmer_id or current_user.id
    farmer = await authorize_farmer_access(
        farmer_id=target_farmer_id,
        current_user=current_user,
        db=db,
    )
    docs = await (
        db[collections.PRODUCE_LISTINGS]
        .find({"farmer_id": str(farmer.id)})
        .sort("created_at", DESCENDING)
        .to_list(length=200)
    )
    listings = [
        item for doc in docs if (item := ProduceListing.from_mongo(doc)) is not None
    ]
    if not listings:
        return []
    listing_ids = [str(item.id) for item in listings]
    auction_docs = await db[collections.AUCTIONS].find(
        {"listing_id": {"$in": listing_ids}}
    ).to_list(length=len(listing_ids))
    auctions_by_listing = {
        a.listing_id: a
        for doc in auction_docs
        if (a := Auction.from_mongo(doc)) is not None
    }
    await _expire_overdue_uncommitted(db, listings, auctions_by_listing)
    crops_by_id = await load_crops_by_ids(db, [item.crop_id for item in listings])
    return [
        to_farmer_listing_detail(
            item,
            auctions_by_listing.get(item.id),
            crops_by_id.get(str(item.crop_id)),
        )
        for item in listings
    ]


@router.post(
    "/schedule-preview",
    response_model=SchedulePreviewResponse,
    summary="Preview feasible auction, approval, recovery, and collection deadlines",
)
async def preview_schedule(
    payload: SchedulePreviewRequest,
    _current_user: Annotated[User, Depends(get_current_user)],
) -> SchedulePreviewResponse:
    schedule = compute_deadline_schedule(
        now=utc_now(),
        urgency_option=payload.urgency_option,
        custom_collection_deadline_at=payload.custom_collection_deadline_at,
    )
    return SchedulePreviewResponse(
        urgency_option=schedule.urgency_option,
        is_direct_offer_mode=schedule.is_direct_offer_mode,
        auction_opens_at=schedule.auction_opens_at,
        initial_bidding_close_at=schedule.initial_bidding_close_at,
        hard_bidding_close_at=schedule.hard_bidding_close_at,
        farmer_approval_deadline_at=schedule.farmer_approval_deadline_at,
        buyer_confirmation_deadline_at=schedule.buyer_confirmation_deadline_at,
        recovery_deadline_at=schedule.recovery_deadline_at,
        collection_deadline_at=schedule.collection_deadline_at,
    )


@router.post(
    "",
    response_model=FarmerListingDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a produce listing and linked auction (farmer or assigned operator only)",
)
async def create_listing(
    payload: CreateListingRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> FarmerListingDetailResponse:
    ip = request.client.host if request.client else None
    return await create_produce_listing(
        db,
        payload=payload,
        current_user=current_user,
        ip_address=ip,
    )


@router.patch(
    "/{listing_id}",
    response_model=FarmerListingDetailResponse,
    summary="Update a produce listing (owner farmer or assigned operator only)",
)
async def update_listing(
    listing_id: uuid.UUID,
    payload: UpdateListingRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> FarmerListingDetailResponse:
    ip = request.client.host if request.client else None
    return await update_produce_listing(
        db,
        listing_id=listing_id,
        payload=payload,
        current_user=current_user,
        ip_address=ip,
    )


@router.post(
    "/{listing_id}/cancel-uncommitted",
    response_model=FarmerListingDetailResponse,
    summary="Cancel uncommitted available quantity while preserving committed orders",
)
async def cancel_uncommitted(
    listing_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> FarmerListingDetailResponse:
    ip = request.client.host if request.client else None
    return await cancel_uncommitted_inventory(
        db,
        listing_id=listing_id,
        current_user=current_user,
        ip_address=ip,
    )


class ListingReceiptResponse(BaseModel):
    listing_id: uuid.UUID
    farmer_id: uuid.UUID
    farmer_name: str
    crop_name_en: str
    crop_name_te: str
    total_quantity_grams: int
    floor_price_paise_per_kg: int
    collection_deadline_at: datetime
    operator_or_centre_info: str


@router.get(
    "/{listing_id}/receipt",
    response_model=ListingReceiptResponse,
    summary="Printable listing receipt for farmers and assisted operators",
)
async def get_listing_receipt(
    listing_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> ListingReceiptResponse:
    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one({"_id": str(listing_id)})
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None:
        raise AppError(
            code="listing_not_found",
            message="Produce listing not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    farmer = await authorize_farmer_access(
        farmer_id=listing.farmer_id, current_user=current_user, db=db
    )
    crop_doc = await db[collections.CROP_CATALOG].find_one({"_id": str(listing.crop_id)})
    crop = CropCatalog.from_mongo(crop_doc)
    creator_doc = await db[collections.USERS].find_one({"_id": str(listing.created_by_user_id)})
    creator = User.from_mongo(creator_doc)
    centre_info = (
        f"Assisted by {creator.full_name} ({creator.phone_number or 'Operator Centre'})"
        if creator and creator.id != farmer.id
        else "Self-registered via PolamRaksha"
    )
    return ListingReceiptResponse(
        listing_id=listing.id,
        farmer_id=farmer.id,
        farmer_name=farmer.full_name,
        crop_name_en=crop.name_en if crop else "Crop",
        crop_name_te=crop.name_te if crop else "పంట",
        total_quantity_grams=listing.total_quantity_grams,
        floor_price_paise_per_kg=listing.floor_price_paise_per_kg,
        collection_deadline_at=listing.spoilage_deadline_at,
        operator_or_centre_info=centre_info,
    )


@router.post("/photos", status_code=status.HTTP_201_CREATED, summary="Upload a produce photo")
async def upload_produce_photo(
    file: Annotated[UploadFile, File(...)],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    farmer_id: Annotated[uuid.UUID | None, Query()] = None,
) -> dict[str, Any]:
    target_farmer_id = farmer_id or current_user.id
    await authorize_farmer_access(farmer_id=target_farmer_id, current_user=current_user, db=db)
    raw = await file.read()
    storage = get_photo_storage(settings)
    stored = await storage.save_photo(
        farmer_id=target_farmer_id, data=raw, api_v1_prefix=settings.api_v1_prefix
    )
    return {
        "object_key": stored.object_key,
        "url": stored.url,
        "content_type": stored.content_type,
        "size_bytes": stored.size_bytes,
    }


@router.get("/photos/{farmer_id}/{filename}", summary="Fetch a stored produce photo")
async def get_produce_photo(
    farmer_id: uuid.UUID,
    filename: str,
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    storage = get_photo_storage(settings)
    res = await storage.read_photo(object_key=f"{farmer_id}/{filename}")
    if res is None:
        raise AppError(
            code="photo_not_found",
            message="Produce photo not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    content, mime = res
    return Response(
        content=content,
        media_type=mime,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "public, max-age=86400"},
    )


@router.delete("/photos/{farmer_id}/{filename}", summary="Delete a stored produce photo")
async def delete_produce_photo(
    farmer_id: uuid.UUID,
    filename: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, bool]:
    await authorize_farmer_access(farmer_id=farmer_id, current_user=current_user, db=db)
    storage = get_photo_storage(settings)
    deleted = await storage.delete_photo(object_key=f"{farmer_id}/{filename}")
    return {"deleted": deleted}
