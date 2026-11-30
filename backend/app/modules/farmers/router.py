import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import AppError
from app.db import collections
from app.db.mongo import get_db
from app.modules.auth.dependencies import (
    authorize_farmer_access,
    get_current_user,
    require_roles,
)
from app.modules.auth.service import record_audit_event
from app.modules.farmers.service import (
    AssistedFarmerOnboardRequest,
    AssistedFarmerSummary,
    OperatorAssistedOverviewResponse,
    get_operator_assisted_overview,
    onboard_farmer_assisted,
)
from app.modules.users.models import BuyerProfile, FarmerProfile, User, UserRole
from app.shared.time import utc_now

router = APIRouter(prefix="/farmers", tags=["farmers"])
buyers_router = APIRouter(prefix="/buyers", tags=["buyers"])


class FarmerPrivateProfileResponse(BaseModel):
    farmer_id: uuid.UUID
    full_name: str
    phone_number: str | None
    village: str
    mandal: str
    district: str
    state: str
    exact_pickup_address: str


class FarmerSelfProfileResponse(FarmerPrivateProfileResponse):
    preferred_language: str
    location_consent_given: bool


class FarmerSelfProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    preferred_language: Literal["te", "en", "hi", "ta"] | None = None
    village: str | None = Field(default=None, min_length=2, max_length=120)
    mandal: str | None = Field(default=None, min_length=2, max_length=120)
    district: str | None = Field(default=None, min_length=2, max_length=120)
    state: str | None = Field(default=None, min_length=2, max_length=120)
    exact_pickup_address: str | None = Field(default=None, min_length=3, max_length=500)
    location_consent_given: bool | None = None


class BuyerSelfProfileResponse(BaseModel):
    buyer_id: uuid.UUID
    full_name: str
    preferred_language: str
    phone_number: str | None
    business_name: str
    buyer_type: str
    district: str
    state: str
    gstin: str | None = None
    verification_status: str
    is_restricted: bool
    reliability_score: int
    is_active: bool


class BuyerSelfProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    preferred_language: Literal["te", "en", "hi", "ta"] | None = None
    business_name: str | None = Field(default=None, min_length=2, max_length=180)
    buyer_type: str | None = Field(default=None, min_length=2, max_length=60)
    district: str | None = Field(default=None, min_length=2, max_length=120)
    state: str | None = Field(default=None, min_length=2, max_length=120)
    gstin: str | None = Field(default=None, max_length=32)


@router.get(
    "/me/profile",
    response_model=FarmerSelfProfileResponse,
    summary="Get authenticated farmer's self-service profile",
)
async def get_my_farmer_profile(
    farmer: Annotated[User, Depends(require_roles(UserRole.FARMER))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> FarmerSelfProfileResponse:
    profile_doc = await db[collections.FARMER_PROFILES].find_one({"user_id": str(farmer.id)})
    profile = FarmerProfile.from_mongo(profile_doc)
    if profile is None:
        raise AppError(
            code="farmer_profile_not_found",
            message="Farmer profile not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return FarmerSelfProfileResponse(
        farmer_id=farmer.id,
        full_name=farmer.full_name,
        preferred_language=farmer.preferred_language,
        phone_number=farmer.phone_number,
        village=profile.village,
        mandal=profile.mandal,
        district=profile.district,
        state=profile.state,
        exact_pickup_address=profile.exact_pickup_address,
        location_consent_given=profile.location_consent_given,
    )


@router.patch(
    "/me/profile",
    response_model=FarmerSelfProfileResponse,
    summary="Update authenticated farmer's allowed profile fields",
)
async def update_my_farmer_profile(
    payload: FarmerSelfProfileUpdateRequest,
    request: Request,
    farmer: Annotated[User, Depends(require_roles(UserRole.FARMER))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> FarmerSelfProfileResponse:
    profile_doc = await db[collections.FARMER_PROFILES].find_one({"user_id": str(farmer.id)})
    profile = FarmerProfile.from_mongo(profile_doc)
    if profile is None:
        raise AppError(
            code="farmer_profile_not_found",
            message="Farmer profile not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    now = utc_now()
    user_updates: dict[str, Any] = {}
    if payload.full_name is not None:
        user_updates["full_name"] = payload.full_name.strip()
    if payload.preferred_language is not None:
        user_updates["preferred_language"] = payload.preferred_language
    if user_updates:
        user_updates["updated_at"] = now
        await db[collections.USERS].update_one(
            {"_id": str(farmer.id)}, {"$set": user_updates}
        )

    profile_updates: dict[str, Any] = {}
    for field in ("village", "mandal", "district", "state", "exact_pickup_address"):
        val = getattr(payload, field)
        if val is not None:
            profile_updates[field] = val.strip()
    if payload.location_consent_given is not None:
        profile_updates["location_consent_given"] = payload.location_consent_given
    if profile_updates:
        profile_updates["updated_at"] = now
        await db[collections.FARMER_PROFILES].update_one(
            {"_id": str(profile.id)}, {"$set": profile_updates}
        )

    if user_updates or profile_updates:
        await record_audit_event(
            db,
            actor_user_id=farmer.id,
            action="FARMER_PROFILE_UPDATED",
            resource_type="farmer_profile",
            resource_id=str(profile.id),
            metadata={
                "updated_fields": sorted(
                    list(user_updates.keys()) + list(profile_updates.keys())
                )
            },
            ip_address=request.client.host if request.client else None,
        )

    refreshed_user = User.from_mongo(
        await db[collections.USERS].find_one({"_id": str(farmer.id)})
    )
    refreshed_profile = FarmerProfile.from_mongo(
        await db[collections.FARMER_PROFILES].find_one({"_id": str(profile.id)})
    )
    assert refreshed_user is not None and refreshed_profile is not None
    return FarmerSelfProfileResponse(
        farmer_id=refreshed_user.id,
        full_name=refreshed_user.full_name,
        preferred_language=refreshed_user.preferred_language,
        phone_number=refreshed_user.phone_number,
        village=refreshed_profile.village,
        mandal=refreshed_profile.mandal,
        district=refreshed_profile.district,
        state=refreshed_profile.state,
        exact_pickup_address=refreshed_profile.exact_pickup_address,
        location_consent_given=refreshed_profile.location_consent_given,
    )


@buyers_router.get(
    "/me/profile",
    response_model=BuyerSelfProfileResponse,
    summary="Get authenticated buyer's self-service profile",
)
async def get_my_buyer_profile(
    buyer: Annotated[User, Depends(require_roles(UserRole.BUYER))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> BuyerSelfProfileResponse:
    profile_doc = await db[collections.BUYER_PROFILES].find_one({"user_id": str(buyer.id)})
    profile = BuyerProfile.from_mongo(profile_doc)
    if profile is None:
        raise AppError(
            code="buyer_profile_not_found",
            message="Buyer profile not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return BuyerSelfProfileResponse(
        buyer_id=buyer.id,
        full_name=buyer.full_name,
        preferred_language=buyer.preferred_language,
        phone_number=buyer.phone_number,
        business_name=profile.business_name,
        buyer_type=profile.buyer_type,
        district=profile.district,
        state=profile.state,
        gstin=profile.gstin,
        verification_status=profile.verification_status,
        is_restricted=profile.is_restricted,
        reliability_score=profile.reliability_score,
        is_active=buyer.is_active,
    )


@buyers_router.patch(
    "/me/profile",
    response_model=BuyerSelfProfileResponse,
    summary="Update authenticated buyer's allowed profile fields",
)
async def update_my_buyer_profile(
    payload: BuyerSelfProfileUpdateRequest,
    request: Request,
    buyer: Annotated[User, Depends(require_roles(UserRole.BUYER))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> BuyerSelfProfileResponse:
    profile_doc = await db[collections.BUYER_PROFILES].find_one({"user_id": str(buyer.id)})
    profile = BuyerProfile.from_mongo(profile_doc)
    if profile is None:
        raise AppError(
            code="buyer_profile_not_found",
            message="Buyer profile not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    now = utc_now()
    user_updates: dict[str, Any] = {}
    if payload.full_name is not None:
        user_updates["full_name"] = payload.full_name.strip()
    if payload.preferred_language is not None:
        user_updates["preferred_language"] = payload.preferred_language
    if user_updates:
        user_updates["updated_at"] = now
        await db[collections.USERS].update_one(
            {"_id": str(buyer.id)}, {"$set": user_updates}
        )

    profile_updates: dict[str, Any] = {}
    for field in ("business_name", "buyer_type", "district", "state"):
        val = getattr(payload, field)
        if val is not None:
            profile_updates[field] = val.strip()
    if payload.gstin is not None:
        profile_updates["gstin"] = payload.gstin.strip() or None

    # Re-verification policy: changing verified business identity resets verification to PENDING
    reverification_triggered = False
    if profile.verification_status == "VERIFIED" and (
        (
            "business_name" in profile_updates
            and profile_updates["business_name"] != profile.business_name
        )
        or ("gstin" in profile_updates and profile_updates["gstin"] != profile.gstin)
    ):
        profile_updates["verification_status"] = "PENDING"
        reverification_triggered = True

    if profile_updates:
        profile_updates["updated_at"] = now
        await db[collections.BUYER_PROFILES].update_one(
            {"_id": str(profile.id)}, {"$set": profile_updates}
        )

    if user_updates or profile_updates:
        await record_audit_event(
            db,
            actor_user_id=buyer.id,
            action="BUYER_PROFILE_UPDATED",
            resource_type="buyer_profile",
            resource_id=str(profile.id),
            metadata={
                "updated_fields": sorted(
                    list(user_updates.keys()) + list(profile_updates.keys())
                ),
                "reverification_triggered": reverification_triggered,
            },
            ip_address=request.client.host if request.client else None,
        )

    refreshed_user = User.from_mongo(
        await db[collections.USERS].find_one({"_id": str(buyer.id)})
    )
    refreshed_profile = BuyerProfile.from_mongo(
        await db[collections.BUYER_PROFILES].find_one({"_id": str(profile.id)})
    )
    assert refreshed_user is not None and refreshed_profile is not None
    return BuyerSelfProfileResponse(
        buyer_id=refreshed_user.id,
        full_name=refreshed_user.full_name,
        preferred_language=refreshed_user.preferred_language,
        phone_number=refreshed_user.phone_number,
        business_name=refreshed_profile.business_name,
        buyer_type=refreshed_profile.buyer_type,
        district=refreshed_profile.district,
        state=refreshed_profile.state,
        gstin=refreshed_profile.gstin,
        verification_status=refreshed_profile.verification_status,
        is_restricted=refreshed_profile.is_restricted,
        reliability_score=refreshed_profile.reliability_score,
        is_active=refreshed_user.is_active,
    )


@router.post(
    "/assisted",
    response_model=AssistedFarmerSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Register a farmer via an authorized operator with recorded consent",
)
async def create_assisted_farmer(
    payload: AssistedFarmerOnboardRequest,
    request: Request,
    operator: Annotated[User, Depends(require_roles(UserRole.OPERATOR))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> AssistedFarmerSummary:
    ip = request.client.host if request.client else None
    return await onboard_farmer_assisted(
        db,
        operator=operator,
        payload=payload,
        ip_address=ip,
    )


@router.get(
    "/assisted",
    response_model=OperatorAssistedOverviewResponse,
    summary="List farmers assigned to the current operator and assisted audit history",
)
async def list_assisted_farmers(
    operator: Annotated[User, Depends(require_roles(UserRole.OPERATOR))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> OperatorAssistedOverviewResponse:
    return await get_operator_assisted_overview(db, operator=operator)


@router.get(
    "/{farmer_id}/profile",
    response_model=FarmerPrivateProfileResponse,
    summary="Get private farmer profile (farmer owner or assigned operator only)",
)
async def get_farmer_private_profile(
    farmer_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> FarmerPrivateProfileResponse:
    farmer = await authorize_farmer_access(
        farmer_id=farmer_id, current_user=current_user, db=db
    )
    profile_doc = await db[collections.FARMER_PROFILES].find_one({"user_id": str(farmer.id)})
    profile = FarmerProfile.from_mongo(profile_doc)
    if profile is None:
        raise AppError(
            code="farmer_profile_not_found",
            message="Farmer profile not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if current_user.role == UserRole.OPERATOR:
        await record_audit_event(
            db,
            actor_user_id=current_user.id,
            acting_as_farmer_id=farmer.id,
            action="OPERATOR_VIEWED_FARMER_PROFILE",
            resource_type="farmer_profile",
            resource_id=str(profile.id),
            ip_address=request.client.host if request.client else None,
        )

    return FarmerPrivateProfileResponse(
        farmer_id=farmer.id,
        full_name=farmer.full_name,
        phone_number=farmer.phone_number,
        village=profile.village,
        mandal=profile.mandal,
        district=profile.district,
        state=profile.state,
        exact_pickup_address=profile.exact_pickup_address,
    )
