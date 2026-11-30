import uuid
from datetime import UTC
from typing import Any

from fastapi import status
from pymongo import ASCENDING
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import AppError
from app.db import collections
from app.db.document import atomic_update_with_version
from app.db.mongo import run_in_transaction
from app.modules.auctions.models import Auction, AuctionStatus
from app.modules.auth.dependencies import authorize_farmer_access
from app.modules.auth.service import record_audit_event
from app.modules.listings.deadline_policy import compute_deadline_schedule
from app.modules.listings.models import CropCatalog, ListingStatus, ProduceListing
from app.modules.listings.schemas import (
    CreateCropRequest,
    CreateListingRequest,
    CropCatalogItem,
    FarmerListingDetailResponse,
    PublicListingResponse,
    QuantityUnit,
    UpdateCropRequest,
    UpdateListingRequest,
)
from app.modules.logistics.geocoding import resolve_location_coordinates
from app.modules.system.models import TransactionalOutboxEvent
from app.modules.users.models import User, UserRole
from app.shared.time import utc_now
from app.workers.jobs import enqueue_job

ALLOWED_LISTING_TRANSITIONS: dict[ListingStatus, set[ListingStatus]] = {
    ListingStatus.DRAFT: {ListingStatus.ACTIVE, ListingStatus.CANCELLED},
    ListingStatus.ACTIVE: {
        ListingStatus.PARTIALLY_ALLOCATED,
        ListingStatus.FULLY_ALLOCATED,
        ListingStatus.ALLOCATED,
        ListingStatus.CANCELLED,
        ListingStatus.EXPIRED,
    },
    ListingStatus.PARTIALLY_ALLOCATED: {
        ListingStatus.FULLY_ALLOCATED,
        ListingStatus.COMPLETED,
        ListingStatus.CANCELLED,
        ListingStatus.EXPIRED,
    },
    ListingStatus.FULLY_ALLOCATED: {
        ListingStatus.COMPLETED,
        ListingStatus.CANCELLED,
    },
    ListingStatus.ALLOCATED: {ListingStatus.COMPLETED, ListingStatus.CANCELLED},
    ListingStatus.COMPLETED: set(),
    ListingStatus.CANCELLED: set(),
    ListingStatus.EXPIRED: set(),
}


def convert_to_grams(
    *, quantity_value: float | None, unit: QuantityUnit, raw_grams: int | None
) -> int:
    """Convert caller-supplied quantity and unit into integer grams."""
    if raw_grams is not None:
        return raw_grams
    if quantity_value is None or quantity_value <= 0:
        raise AppError(
            code="invalid_quantity",
            message="A positive quantity_value or total_quantity_grams is required",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    multiplier = {"GRAM": 1, "KG": 1000, "QUINTAL": 100_000}[unit]
    grams = round(quantity_value * multiplier)
    if grams <= 0:
        raise AppError(
            code="invalid_quantity",
            message="Converted quantity in grams must be positive",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return grams


def _crop_fields(crop: CropCatalog | None) -> dict[str, str | None]:
    if crop is None:
        return {
            "crop_code": None,
            "crop_name_en": None,
            "crop_name_te": None,
            "crop_name_hi": None,
            "crop_name_ta": None,
        }
    return {
        "crop_code": crop.code,
        "crop_name_en": crop.name_en,
        "crop_name_te": crop.name_te,
        "crop_name_hi": crop.name_hi,
        "crop_name_ta": crop.name_ta,
    }


async def load_crops_by_ids(
    db: AsyncDatabase[dict[str, Any]],
    crop_ids: list[uuid.UUID | str],
    *,
    session: AsyncClientSession | None = None,
) -> dict[str, CropCatalog]:
    """Batch-load CropCatalog records by UUID/string/ObjectId in one MongoDB query."""
    if not crop_ids:
        return {}
    id_candidates: list[Any] = []
    for cid in crop_ids:
        s = str(cid)
        if s not in id_candidates:
            id_candidates.append(s)
    docs = await db[collections.CROP_CATALOG].find(
        {"_id": {"$in": id_candidates}}, session=session
    ).to_list(length=len(id_candidates) + 10)
    result: dict[str, CropCatalog] = {}
    for doc in docs:
        crop = CropCatalog.from_mongo(doc)
        if crop is not None:
            result[str(crop.id)] = crop
    return result


def to_public_listing(
    listing: ProduceListing, crop: CropCatalog | None = None
) -> PublicListingResponse:
    return PublicListingResponse(
        id=listing.id,
        crop_id=listing.crop_id,
        **_crop_fields(crop),
        status=listing.status,
        available_quantity_grams=listing.available_quantity_grams,
        floor_price_paise_per_kg=listing.floor_price_paise_per_kg,
        harvested_at=listing.harvested_at,
        spoilage_deadline_at=listing.spoilage_deadline_at,
        approx_location_label=listing.approx_location_label,
        approx_latitude=listing.approx_latitude,
        approx_longitude=listing.approx_longitude,
        quality_grade=listing.quality_grade,
        transport_responsibility=listing.transport_responsibility,
        urgency_option=listing.urgency_option,
        is_direct_offer_mode=listing.is_direct_offer_mode,
        is_simulated=listing.is_simulated,
    )


def to_farmer_listing_detail(
    listing: ProduceListing,
    auction: Auction | None,
    crop: CropCatalog | None = None,
) -> FarmerListingDetailResponse:
    return FarmerListingDetailResponse(
        id=listing.id,
        crop_id=listing.crop_id,
        **_crop_fields(crop),
        status=listing.status,
        available_quantity_grams=listing.available_quantity_grams,
        floor_price_paise_per_kg=listing.floor_price_paise_per_kg,
        harvested_at=listing.harvested_at,
        spoilage_deadline_at=listing.spoilage_deadline_at,
        approx_location_label=listing.approx_location_label,
        approx_latitude=listing.approx_latitude,
        approx_longitude=listing.approx_longitude,
        quality_grade=listing.quality_grade,
        transport_responsibility=listing.transport_responsibility,
        urgency_option=listing.urgency_option,
        is_direct_offer_mode=listing.is_direct_offer_mode,
        is_simulated=listing.is_simulated,
        farmer_id=listing.farmer_id,
        created_by_user_id=listing.created_by_user_id,
        total_quantity_grams=listing.total_quantity_grams,
        reserved_quantity_grams=listing.reserved_quantity_grams,
        collected_quantity_grams=listing.collected_quantity_grams,
        auto_allocate_approved=listing.auto_allocate_approved,
        bidding_initial_close_at=listing.bidding_initial_close_at,
        bidding_hard_close_at=listing.bidding_hard_close_at,
        farmer_approval_deadline_at=listing.farmer_approval_deadline_at,
        buyer_confirmation_deadline_at=listing.buyer_confirmation_deadline_at,
        recovery_deadline_at=listing.recovery_deadline_at,
        auction_id=auction.id if auction else None,
        auction_status=auction.status if auction else None,
    )


def _to_crop_item(row: CropCatalog) -> CropCatalogItem:
    return CropCatalogItem(
        id=row.id,
        code=row.code,
        name_en=row.name_en,
        name_te=row.name_te,
        name_hi=row.name_hi,
        name_ta=row.name_ta,
        unit_label_en=row.unit_label_en,
        unit_label_te=row.unit_label_te,
        default_shelf_life_hours=row.default_shelf_life_hours,
        is_active=row.is_active,
    )


async def list_active_crops(
    db: AsyncDatabase[dict[str, Any]], *, include_inactive: bool = False
) -> list[CropCatalogItem]:
    query: dict[str, Any] = {} if include_inactive else {"is_active": True}
    docs = await (
        db[collections.CROP_CATALOG]
        .find(query)
        .sort("name_en", ASCENDING)
        .to_list(length=200)
    )
    items: list[CropCatalogItem] = []
    for doc in docs:
        row = CropCatalog.from_mongo(doc)
        if row is not None:
            items.append(_to_crop_item(row))
    return items


async def create_crop(
    db: AsyncDatabase[dict[str, Any]],
    *,
    admin: User,
    payload: CreateCropRequest,
    ip_address: str | None = None,
) -> CropCatalogItem:
    normalized_code = payload.code.strip().upper()
    existing = await db[collections.CROP_CATALOG].find_one(
        {"code": {"$regex": f"^{normalized_code}$", "$options": "i"}}
    )
    if existing is not None:
        raise AppError(
            code="duplicate_crop_code",
            message=f"Crop code '{normalized_code}' already exists",
            status_code=status.HTTP_409_CONFLICT,
        )
    crop = CropCatalog(
        code=normalized_code,
        name_en=payload.name_en.strip(),
        name_te=payload.name_te.strip(),
        name_hi=payload.name_hi.strip() if payload.name_hi else None,
        name_ta=payload.name_ta.strip() if payload.name_ta else None,
        unit_label_en=payload.unit_label_en.strip(),
        unit_label_te=payload.unit_label_te.strip(),
        default_shelf_life_hours=payload.default_shelf_life_hours,
        is_active=True,
    )
    await db[collections.CROP_CATALOG].insert_one(crop.to_mongo())
    await record_audit_event(
        db,
        actor_user_id=admin.id,
        action="CROP_CREATED",
        resource_type="crop",
        resource_id=str(crop.id),
        metadata={"code": crop.code, "name_en": crop.name_en},
        ip_address=ip_address,
    )
    return _to_crop_item(crop)


async def update_crop(
    db: AsyncDatabase[dict[str, Any]],
    *,
    admin: User,
    crop_id: uuid.UUID,
    payload: UpdateCropRequest,
    ip_address: str | None = None,
) -> CropCatalogItem:
    doc = await db[collections.CROP_CATALOG].find_one({"_id": str(crop_id)})
    crop = CropCatalog.from_mongo(doc)
    if crop is None:
        raise AppError(
            code="crop_not_found",
            message="Crop not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    updates: dict[str, Any] = {}
    for field in ("name_en", "name_te", "name_hi", "name_ta", "unit_label_en", "unit_label_te"):
        val = getattr(payload, field)
        if val is not None:
            updates[field] = val.strip() if val.strip() else None
    if payload.default_shelf_life_hours is not None:
        updates["default_shelf_life_hours"] = payload.default_shelf_life_hours
    if payload.is_active is not None:
        updates["is_active"] = payload.is_active

    if updates:
        await db[collections.CROP_CATALOG].update_one(
            {"_id": str(crop.id)},
            {"$set": updates},
        )
        updated_doc = await db[collections.CROP_CATALOG].find_one({"_id": str(crop.id)})
        updated = CropCatalog.from_mongo(updated_doc)
        assert updated is not None
        crop = updated
        await record_audit_event(
            db,
            actor_user_id=admin.id,
            action="CROP_UPDATED",
            resource_type="crop",
            resource_id=str(crop.id),
            metadata={"code": crop.code, "updated_fields": sorted(updates.keys())},
            ip_address=ip_address,
        )
    return _to_crop_item(crop)


async def create_produce_listing(
    db: AsyncDatabase[dict[str, Any]],
    *,
    payload: CreateListingRequest,
    current_user: User,
    ip_address: str | None = None,
) -> FarmerListingDetailResponse:
    """Create a produce listing and its linked auction using the shared deadline policy."""
    target_farmer_id = payload.farmer_id or current_user.id
    farmer = await authorize_farmer_access(
        farmer_id=target_farmer_id,
        current_user=current_user,
        db=db,
    )

    if current_user.role == UserRole.OPERATOR and not payload.consent_confirmed:
        raise AppError(
            code="farmer_consent_required",
            message="Operator must confirm farmer consent before creating an assisted listing",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    total_grams = convert_to_grams(
        quantity_value=payload.quantity_value,
        unit=payload.quantity_unit,
        raw_grams=payload.total_quantity_grams,
    )

    now = utc_now()
    harvested_at = (
        payload.harvested_at.replace(tzinfo=UTC)
        if payload.harvested_at.tzinfo is None
        else payload.harvested_at.astimezone(UTC)
    )
    urgency_option = payload.urgency_option
    custom_deadline = payload.spoilage_deadline_at
    if custom_deadline is not None and urgency_option == "WITHIN_24H":
        urgency_option = "CUSTOM"

    schedule = compute_deadline_schedule(
        now=now,
        urgency_option=urgency_option,
        custom_collection_deadline_at=custom_deadline,
    )

    if schedule.collection_deadline_at <= harvested_at:
        raise AppError(
            code="invalid_spoilage_deadline",
            message="Collection deadline must be after harvested_at",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    crop_doc = await db[collections.CROP_CATALOG].find_one({"_id": str(payload.crop_id)})
    crop = CropCatalog.from_mongo(crop_doc)
    if crop is None:
        raise AppError(
            code="crop_not_found",
            message="Crop catalog entry not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    resolved_lat = payload.approx_latitude
    resolved_lon = payload.approx_longitude
    if resolved_lat is None or resolved_lon is None:
        inferred_lat, inferred_lon = await resolve_location_coordinates(
            payload.approx_location_label
        )
        if resolved_lat is None:
            resolved_lat = inferred_lat
        if resolved_lon is None:
            resolved_lon = inferred_lon

    async def _txn(session: AsyncClientSession) -> tuple[ProduceListing, Auction]:
        listing = ProduceListing(
            farmer_id=farmer.id,
            created_by_user_id=current_user.id,
            crop_id=crop.id,
            status=ListingStatus.ACTIVE,
            total_quantity_grams=total_grams,
            available_quantity_grams=total_grams,
            reserved_quantity_grams=0,
            collected_quantity_grams=0,
            floor_price_paise_per_kg=payload.floor_price_paise_per_kg,
            harvested_at=harvested_at,
            spoilage_deadline_at=schedule.collection_deadline_at,
            approx_location_label=payload.approx_location_label,
            approx_latitude=resolved_lat,
            approx_longitude=resolved_lon,
            exact_pickup_address=payload.exact_pickup_address,
            quality_grade=payload.quality_grade,
            photo_urls_json=payload.photo_urls,
            transport_responsibility=payload.transport_responsibility,
            auto_allocate_approved=payload.auto_allocate_approved,
            urgency_option=schedule.urgency_option,
            is_direct_offer_mode=schedule.is_direct_offer_mode,
            bidding_initial_close_at=schedule.initial_bidding_close_at,
            bidding_hard_close_at=schedule.hard_bidding_close_at,
            farmer_approval_deadline_at=schedule.farmer_approval_deadline_at,
            buyer_confirmation_deadline_at=schedule.buyer_confirmation_deadline_at,
            recovery_deadline_at=schedule.recovery_deadline_at,
        )
        await db[collections.PRODUCE_LISTINGS].insert_one(listing.to_mongo(), session=session)

        auction = Auction(
            listing_id=listing.id,
            status=AuctionStatus.OPEN,
            min_bid_paise_per_kg=payload.floor_price_paise_per_kg,
            starts_at=schedule.auction_opens_at,
            ends_at=schedule.initial_bidding_close_at,
            hard_close_at=schedule.hard_bidding_close_at,
        )
        await db[collections.AUCTIONS].insert_one(auction.to_mongo(), session=session)

        await enqueue_job(
            db,
            job_type="AUCTION_CLOSE",
            payload={"auction_id": str(auction.id)},
            run_at=auction.ends_at,
            idempotency_key=f"auction_close:{auction.id}",
            session=session,
        )

        await record_audit_event(
            db,
            actor_user_id=current_user.id,
            acting_as_farmer_id=farmer.id if current_user.role == UserRole.OPERATOR else None,
            action="LISTING_CREATED",
            resource_type="produce_listing",
            resource_id=str(listing.id),
            metadata={
                "urgency_option": schedule.urgency_option,
                "is_direct_offer_mode": schedule.is_direct_offer_mode,
                "consent_recorded": payload.consent_confirmed,
                "auction_id": str(auction.id),
            },
            ip_address=ip_address,
            session=session,
        )
        return listing, auction

    listing, auction = await run_in_transaction(db, _txn)
    crops = await load_crops_by_ids(db, [listing.crop_id])
    return to_farmer_listing_detail(listing, auction, crops.get(str(listing.crop_id)))


async def update_produce_listing(
    db: AsyncDatabase[dict[str, Any]],
    *,
    listing_id: uuid.UUID,
    payload: UpdateListingRequest,
    current_user: User,
    ip_address: str | None = None,
) -> FarmerListingDetailResponse:
    async def _txn(session: AsyncClientSession) -> tuple[ProduceListing, Auction | None]:
        listing_doc = await db[collections.PRODUCE_LISTINGS].find_one(
            {"_id": str(listing_id)}, session=session
        )
        listing = ProduceListing.from_mongo(listing_doc)
        if listing is None:
            raise AppError(
                code="listing_not_found",
                message="Produce listing not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        await authorize_farmer_access(farmer_id=listing.farmer_id, current_user=current_user, db=db)
        if current_user.role == UserRole.OPERATOR and payload.consent_confirmed is False:
            raise AppError(
                code="farmer_consent_required",
                message="Explicit farmer consent is required for operator listing updates",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        auction_doc = await db[collections.AUCTIONS].find_one(
            {"listing_id": str(listing.id)}, session=session
        )
        auction = Auction.from_mongo(auction_doc)
        has_committed_inventory = (
            listing.reserved_quantity_grams > 0 or listing.collected_quantity_grams > 0
        )

        set_fields: dict[str, Any] = {}
        old_floor = listing.floor_price_paise_per_kg
        if payload.floor_price_paise_per_kg is not None:
            if has_committed_inventory:
                raise AppError(
                    code="committed_inventory_locked",
                    message="Agreed floor price cannot be modified once inventory is committed",
                    status_code=status.HTTP_409_CONFLICT,
                )
            if listing.status != ListingStatus.ACTIVE:
                raise AppError(
                    code="listing_not_editable",
                    message="Reserve price can only be updated while listing is active",
                    status_code=status.HTTP_409_CONFLICT,
                )
            if auction is not None and auction.status not in {
                AuctionStatus.OPEN,
                AuctionStatus.SCHEDULED,
            }:
                raise AppError(
                    code="auction_closed_for_price_edit",
                    message="Reserve price cannot be changed after auction has closed or cancelled",
                    status_code=status.HTTP_409_CONFLICT,
                )
            set_fields["floor_price_paise_per_kg"] = payload.floor_price_paise_per_kg

        if payload.status is not None and payload.status != listing.status:
            allowed = ALLOWED_LISTING_TRANSITIONS.get(listing.status, set())
            if payload.status not in allowed:
                raise AppError(
                    code="invalid_listing_transition",
                    message=(
                        f"Transition from {listing.status.value} to {payload.status.value} "
                        "is not allowed"
                    ),
                    status_code=status.HTTP_409_CONFLICT,
                )
            if payload.status == ListingStatus.CANCELLED and has_committed_inventory:
                raise AppError(
                    code="committed_inventory_locked",
                    message=(
                        "Cannot cancel entire listing while committed inventory exists; "
                        "cancel uncommitted quantity instead"
                    ),
                    status_code=status.HTTP_409_CONFLICT,
                )
            set_fields["status"] = payload.status.value

        if set_fields:
            updated_doc = await atomic_update_with_version(
                db[collections.PRODUCE_LISTINGS],
                doc_id=listing.id,
                expected_version=listing.version,
                set_fields=set_fields,
                session=session,
            )
            updated_listing = ProduceListing.from_mongo(updated_doc)
            assert updated_listing is not None
            listing = updated_listing

            if payload.floor_price_paise_per_kg is not None and auction is not None:
                updated_auction_doc = await atomic_update_with_version(
                    db[collections.AUCTIONS],
                    doc_id=auction.id,
                    expected_version=auction.version,
                    set_fields={"min_bid_paise_per_kg": payload.floor_price_paise_per_kg},
                    session=session,
                )
                updated_auction = Auction.from_mongo(updated_auction_doc)
                assert updated_auction is not None
                auction = updated_auction
                outbox = TransactionalOutboxEvent(
                    aggregate_type="auction",
                    aggregate_id=auction.id,
                    event_type="AUCTION_UPDATED",
                    payload_json={
                        "auction_id": str(auction.id),
                        "min_bid_paise_per_kg": payload.floor_price_paise_per_kg,
                        "entity_version": auction.version,
                    },
                )
                await db[collections.TRANSACTIONAL_OUTBOX_EVENTS].insert_one(
                    outbox.to_mongo(), session=session
                )

        await record_audit_event(
            db,
            actor_user_id=current_user.id,
            acting_as_farmer_id=(
                listing.farmer_id if current_user.role == UserRole.OPERATOR else None
            ),
            action="LISTING_UPDATED",
            resource_type="produce_listing",
            resource_id=str(listing.id),
            metadata={
                "old_floor_price_paise_per_kg": old_floor,
                "new_floor_price_paise_per_kg": listing.floor_price_paise_per_kg,
                "consent_evidence": (
                    "OPERATOR_RECORDED_ASSISTED_CONSENT"
                    if current_user.role == UserRole.OPERATOR
                    else "FARMER_SELF_AUTHENTICATED"
                ),
            },
            ip_address=ip_address,
            session=session,
        )
        return listing, auction

    listing, auction = await run_in_transaction(db, _txn)
    crops = await load_crops_by_ids(db, [listing.crop_id])
    return to_farmer_listing_detail(listing, auction, crops.get(str(listing.crop_id)))


async def cancel_uncommitted_inventory(
    db: AsyncDatabase[dict[str, Any]],
    *,
    listing_id: uuid.UUID,
    current_user: User,
    ip_address: str | None = None,
) -> FarmerListingDetailResponse:
    """Cancel only uncommitted available_quantity_grams while preserving committed quantities."""
    listing_doc = await db[collections.PRODUCE_LISTINGS].find_one({"_id": str(listing_id)})
    listing = ProduceListing.from_mongo(listing_doc)
    if listing is None:
        raise AppError(
            code="listing_not_found",
            message="Produce listing not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    await authorize_farmer_access(farmer_id=listing.farmer_id, current_user=current_user, db=db)

    async def _txn(session: AsyncClientSession) -> tuple[ProduceListing, Auction | None]:
        fresh_doc = await db[collections.PRODUCE_LISTINGS].find_one(
            {"_id": str(listing_id)}, session=session
        )
        fresh = ProduceListing.from_mongo(fresh_doc)
        assert fresh is not None

        cancelled_grams = fresh.available_quantity_grams
        committed_grams = fresh.reserved_quantity_grams + fresh.collected_quantity_grams
        new_total = committed_grams if committed_grams > 0 else fresh.total_quantity_grams
        new_status = (
            ListingStatus.FULLY_ALLOCATED if committed_grams > 0 else ListingStatus.CANCELLED
        )

        updated_doc = await atomic_update_with_version(
            db[collections.PRODUCE_LISTINGS],
            doc_id=fresh.id,
            expected_version=fresh.version,
            set_fields={
                "available_quantity_grams": 0,
                "total_quantity_grams": new_total,
                "status": new_status.value,
            },
            session=session,
        )
        updated_listing = ProduceListing.from_mongo(updated_doc)
        assert updated_listing is not None

        auction_doc = await db[collections.AUCTIONS].find_one(
            {"listing_id": str(fresh.id)}, session=session
        )
        auction = Auction.from_mongo(auction_doc)
        if auction is not None and committed_grams == 0:
            updated_auction_doc = await atomic_update_with_version(
                db[collections.AUCTIONS],
                doc_id=auction.id,
                expected_version=auction.version,
                set_fields={"status": AuctionStatus.CANCELLED.value},
                session=session,
            )
            auction = Auction.from_mongo(updated_auction_doc)

        await record_audit_event(
            db,
            actor_user_id=current_user.id,
            acting_as_farmer_id=(
                fresh.farmer_id if current_user.role == UserRole.OPERATOR else None
            ),
            action="LISTING_UNCOMMITTED_CANCELLED",
            resource_type="produce_listing",
            resource_id=str(fresh.id),
            metadata={
                "cancelled_available_grams": cancelled_grams,
                "consent_evidence": (
                    "OPERATOR_RECORDED_ASSISTED_CONSENT"
                    if current_user.role == UserRole.OPERATOR
                    else "FARMER_SELF_AUTHENTICATED"
                ),
            },
            ip_address=ip_address,
            session=session,
        )
        return updated_listing, auction

    updated_listing, auction = await run_in_transaction(db, _txn)
    crops = await load_crops_by_ids(db, [updated_listing.crop_id])
    return to_farmer_listing_detail(
        updated_listing, auction, crops.get(str(updated_listing.crop_id))
    )
