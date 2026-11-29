import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import status
from pydantic import BaseModel, Field
from pymongo import DESCENDING
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.errors import AppError
from app.db import collections
from app.db.mongo import run_in_transaction
from app.modules.auth.service import record_audit_event
from app.modules.system.models import AuditEvent
from app.modules.users.models import (
    AssistedAccessRelationship,
    FarmerProfile,
    User,
    UserRole,
)

ConsentMethod = Literal["IN_PERSON_VERBAL", "KEYPAD_PIN", "SIGNED_FORM"]


class AssistedFarmerOnboardRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    preferred_language: Literal["te", "en", "hi", "ta"] = "te"
    phone_number: str | None = Field(default=None, min_length=10, max_length=20)
    village: str = Field(min_length=2, max_length=120)
    mandal: str = Field(default="Unspecified", min_length=2, max_length=120)
    district: str = Field(min_length=2, max_length=120)
    approx_location_label: str | None = Field(default=None, max_length=180)
    exact_pickup_address: str | None = Field(default=None, max_length=500)
    consent_method: ConsentMethod = "IN_PERSON_VERBAL"
    consent_confirmed: bool


class AssistedFarmerSummary(BaseModel):
    farmer_id: uuid.UUID
    full_name: str
    preferred_language: str
    phone_number: str | None
    village: str
    district: str
    consent_method: str
    granted_at: datetime


class AssistedActionAuditItem(BaseModel):
    id: uuid.UUID
    action: str
    acting_as_farmer_id: uuid.UUID | None
    resource_type: str
    resource_id: str | None
    created_at: datetime


class OperatorAssistedOverviewResponse(BaseModel):
    farmers: list[AssistedFarmerSummary]
    audit_history: list[AssistedActionAuditItem]


async def onboard_farmer_assisted(
    db: AsyncDatabase[dict[str, Any]],
    *,
    operator: User,
    payload: AssistedFarmerOnboardRequest,
    ip_address: str | None = None,
) -> AssistedFarmerSummary:
    """Register a farmer without requiring Aadhaar, bank details, or smartphone ownership."""
    if not payload.consent_confirmed:
        raise AppError(
            code="farmer_consent_required",
            message="Explicit farmer consent is required for assisted registration",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    async def _txn(
        session: AsyncClientSession,
    ) -> tuple[User, FarmerProfile, AssistedAccessRelationship]:
        if payload.phone_number:
            existing = await db[collections.USERS].find_one(
                {"phone_number": payload.phone_number},
                {"_id": 1},
                session=session,
            )
            if existing is not None:
                raise AppError(
                    code="phone_already_registered",
                    message="A user with this phone number already exists",
                    status_code=status.HTTP_409_CONFLICT,
                )

        farmer = User(
            full_name=payload.full_name,
            preferred_language=payload.preferred_language,
            phone_number=payload.phone_number,
            role=UserRole.FARMER,
            is_active=True,
        )
        await db[collections.USERS].insert_one(farmer.to_mongo(), session=session)

        profile = FarmerProfile(
            user_id=farmer.id,
            village=payload.village,
            mandal=payload.mandal,
            district=payload.district,
            exact_pickup_address=payload.exact_pickup_address
            or f"{payload.village}, {payload.district}",
        )
        await db[collections.FARMER_PROFILES].insert_one(profile.to_mongo(), session=session)

        relationship = AssistedAccessRelationship(
            operator_id=operator.id,
            farmer_id=farmer.id,
            is_active=True,
            consent_method=payload.consent_method,
            notes=f"Assisted onboarding via {payload.consent_method}",
        )
        await db[collections.ASSISTED_ACCESS_RELATIONSHIPS].insert_one(
            relationship.to_mongo(), session=session
        )

        await record_audit_event(
            db,
            actor_user_id=operator.id,
            acting_as_farmer_id=farmer.id,
            action="OPERATOR_ASSISTED_FARMER_ONBOARDING",
            resource_type="assisted_access_relationship",
            resource_id=str(relationship.id),
            metadata={
                "consent_method": payload.consent_method,
                "consent_confirmed": True,
            },
            ip_address=ip_address,
            session=session,
        )
        return farmer, profile, relationship

    try:
        farmer, profile, relationship = await run_in_transaction(db, _txn)
    except DuplicateKeyError as exc:
        raise AppError(
            code="phone_already_registered",
            message="A user with this phone number already exists",
            status_code=status.HTTP_409_CONFLICT,
        ) from exc

    return AssistedFarmerSummary(
        farmer_id=farmer.id,
        full_name=farmer.full_name,
        preferred_language=farmer.preferred_language,
        phone_number=farmer.phone_number,
        village=profile.village,
        district=profile.district,
        consent_method=relationship.consent_method,
        granted_at=relationship.granted_at,
    )


async def get_operator_assisted_overview(
    db: AsyncDatabase[dict[str, Any]],
    *,
    operator: User,
) -> OperatorAssistedOverviewResponse:
    rel_docs = await (
        db[collections.ASSISTED_ACCESS_RELATIONSHIPS]
        .find({"operator_id": str(operator.id), "is_active": True})
        .sort("granted_at", DESCENDING)
        .to_list(length=500)
    )
    relationships = [
        rel
        for doc in rel_docs
        if (rel := AssistedAccessRelationship.from_mongo(doc)) is not None
    ]

    farmer_ids = [str(rel.farmer_id) for rel in relationships]
    users_by_id: dict[str, User] = {}
    profiles_by_user_id: dict[str, FarmerProfile] = {}

    if farmer_ids:
        user_docs = await db[collections.USERS].find({"_id": {"$in": farmer_ids}}).to_list(
            length=len(farmer_ids)
        )
        for doc in user_docs:
            user = User.from_mongo(doc)
            if user is not None:
                users_by_id[str(user.id)] = user

        profile_docs = await db[collections.FARMER_PROFILES].find(
            {"user_id": {"$in": farmer_ids}}
        ).to_list(length=len(farmer_ids))
        for doc in profile_docs:
            profile = FarmerProfile.from_mongo(doc)
            if profile is not None:
                profiles_by_user_id[str(profile.user_id)] = profile

    farmers: list[AssistedFarmerSummary] = []
    for rel in relationships:
        user = users_by_id.get(str(rel.farmer_id))
        profile = profiles_by_user_id.get(str(rel.farmer_id))
        if user is None or profile is None:
            continue
        farmers.append(
            AssistedFarmerSummary(
                farmer_id=user.id,
                full_name=user.full_name,
                preferred_language=user.preferred_language,
                phone_number=user.phone_number,
                village=profile.village,
                district=profile.district,
                consent_method=rel.consent_method,
                granted_at=rel.granted_at,
            )
        )

    audit_docs = await (
        db[collections.AUDIT_EVENTS]
        .find({"actor_user_id": str(operator.id)})
        .sort("created_at", DESCENDING)
        .limit(30)
        .to_list(length=30)
    )
    audit_history = [
        AssistedActionAuditItem(
            id=event.id,
            action=event.action,
            acting_as_farmer_id=event.acting_as_farmer_id,
            resource_type=event.resource_type,
            resource_id=event.resource_id,
            created_at=event.created_at,
        )
        for doc in audit_docs
        if (event := AuditEvent.from_mongo(doc)) is not None
    ]

    return OperatorAssistedOverviewResponse(
        farmers=farmers,
        audit_history=audit_history,
    )
