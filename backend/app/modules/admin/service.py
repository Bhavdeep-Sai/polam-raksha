import uuid
from datetime import datetime
from typing import Any

from fastapi import status
from pymongo import DESCENDING, ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.core.errors import AppError
from app.db import collections
from app.modules.admin.schemas import (
    AdminOperationalOverview,
    AdminUserSummary,
    AuditEventSummary,
    DisputeCaseSummary,
    IntegrationHealthItem,
    OperatorPermissionSummary,
    ResolveDisputeRequest,
    UpdateUserStatusRequest,
    VerifyBuyerRequest,
)
from app.modules.auctions.models import AuctionStatus
from app.modules.auth.service import record_audit_event
from app.modules.listings.models import ListingStatus
from app.modules.orders.models import DisputeCase, OrderStatus
from app.modules.system.models import AuditEvent
from app.modules.users.models import (
    AssistedAccessRelationship,
    BuyerProfile,
    FarmerProfile,
    User,
    UserRole,
)
from app.shared.time import utc_now


async def list_admin_users(
    db: AsyncDatabase[dict[str, Any]], *, role: UserRole | None = None, limit: int = 100
) -> list[AdminUserSummary]:
    query: dict[str, Any] = {}
    if role is not None:
        query["role"] = role.value
    user_docs = await (
        db[collections.USERS]
        .find(query)
        .sort("created_at", DESCENDING)
        .limit(limit)
        .to_list(length=limit)
    )
    users = [u for doc in user_docs if (u := User.from_mongo(doc)) is not None]
    if not users:
        return []

    farmer_ids = [str(u.id) for u in users if u.role == UserRole.FARMER]
    buyer_ids = [str(u.id) for u in users if u.role == UserRole.BUYER]

    farmer_profiles: dict[uuid.UUID, FarmerProfile] = {}
    if farmer_ids:
        fp_docs = await db[collections.FARMER_PROFILES].find(
            {"user_id": {"$in": farmer_ids}}
        ).to_list(length=len(farmer_ids))
        for doc in fp_docs:
            fp = FarmerProfile.from_mongo(doc)
            if fp is not None:
                farmer_profiles[fp.user_id] = fp

    buyer_profiles: dict[uuid.UUID, BuyerProfile] = {}
    if buyer_ids:
        bp_docs = await db[collections.BUYER_PROFILES].find(
            {"user_id": {"$in": buyer_ids}}
        ).to_list(length=len(buyer_ids))
        for doc in bp_docs:
            bp = BuyerProfile.from_mongo(doc)
            if bp is not None:
                buyer_profiles[bp.user_id] = bp

    results: list[AdminUserSummary] = []
    for u in users:
        district: str | None = None
        verification_status: str | None = None
        is_restricted: bool | None = None
        reliability_score: int | None = None
        if u.role == UserRole.FARMER:
            fp = farmer_profiles.get(u.id)
            if fp is not None:
                district = fp.district
        elif u.role == UserRole.BUYER:
            bp = buyer_profiles.get(u.id)
            if bp is not None:
                district = bp.district
                verification_status = bp.verification_status
                is_restricted = bp.is_restricted
                reliability_score = bp.reliability_score

        results.append(
            AdminUserSummary(
                id=u.id,
                full_name=u.full_name,
                email=u.email,
                phone_number=u.phone_number,
                role=u.role.value,
                is_active=u.is_active,
                district=district,
                verification_status=verification_status,
                is_restricted=is_restricted,
                reliability_score=reliability_score,
                created_at=u.created_at,
            )
        )
    return results


async def update_user_status(
    db: AsyncDatabase[dict[str, Any]],
    *,
    admin: User,
    target_user_id: uuid.UUID,
    payload: UpdateUserStatusRequest,
    ip_address: str | None,
) -> AdminUserSummary:
    user_doc = await db[collections.USERS].find_one({"_id": str(target_user_id)})
    user = User.from_mongo(user_doc)
    if user is None:
        raise AppError(
            code="user_not_found",
            message="User not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if user.id == admin.id and not payload.is_active:
        raise AppError(
            code="cannot_deactivate_self",
            message="Administrators cannot deactivate their own account",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    previous = user.is_active
    updated_doc = await db[collections.USERS].find_one_and_update(
        {"_id": str(user.id)},
        {"$set": {"is_active": payload.is_active, "updated_at": utc_now()}},
        return_document=ReturnDocument.AFTER,
    )
    updated_user = User.from_mongo(updated_doc)
    assert updated_user is not None

    await record_audit_event(
        db,
        actor_user_id=admin.id,
        action="ADMIN_USER_STATUS_UPDATED",
        resource_type="user",
        resource_id=str(updated_user.id),
        metadata={
            "previous_is_active": previous,
            "new_is_active": payload.is_active,
            "reason": payload.reason,
        },
        ip_address=ip_address,
    )
    return AdminUserSummary(
        id=updated_user.id,
        full_name=updated_user.full_name,
        email=updated_user.email,
        phone_number=updated_user.phone_number,
        role=updated_user.role.value,
        is_active=updated_user.is_active,
        created_at=updated_user.created_at,
    )


async def verify_buyer_profile(
    db: AsyncDatabase[dict[str, Any]],
    *,
    admin: User,
    buyer_user_id: uuid.UUID,
    payload: VerifyBuyerRequest,
    ip_address: str | None,
) -> AdminUserSummary:
    user_doc = await db[collections.USERS].find_one(
        {"_id": str(buyer_user_id), "role": UserRole.BUYER.value}
    )
    profile_doc = await db[collections.BUYER_PROFILES].find_one(
        {"user_id": str(buyer_user_id)}
    )
    user = User.from_mongo(user_doc)
    profile = BuyerProfile.from_mongo(profile_doc)
    if user is None or profile is None:
        raise AppError(
            code="buyer_not_found",
            message="Buyer profile not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    prev_status = profile.verification_status
    updated_profile_doc = await db[collections.BUYER_PROFILES].find_one_and_update(
        {"_id": str(profile.id)},
        {
            "$set": {
                "verification_status": payload.verification_status,
                "is_restricted": payload.is_restricted,
                "updated_at": utc_now(),
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    updated_profile = BuyerProfile.from_mongo(updated_profile_doc)
    assert updated_profile is not None

    await record_audit_event(
        db,
        actor_user_id=admin.id,
        action="ADMIN_BUYER_VERIFIED",
        resource_type="buyer_profile",
        resource_id=str(updated_profile.id),
        metadata={
            "buyer_user_id": str(buyer_user_id),
            "previous_status": prev_status,
            "new_status": payload.verification_status,
            "is_restricted": payload.is_restricted,
            "notes": payload.notes,
        },
        ip_address=ip_address,
    )
    return AdminUserSummary(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone_number=user.phone_number,
        role=user.role.value,
        is_active=user.is_active,
        district=updated_profile.district,
        verification_status=updated_profile.verification_status,
        is_restricted=updated_profile.is_restricted,
        reliability_score=updated_profile.reliability_score,
        created_at=user.created_at,
    )


async def list_operator_permissions(
    db: AsyncDatabase[dict[str, Any]],
) -> list[OperatorPermissionSummary]:
    rel_docs = await (
        db[collections.ASSISTED_ACCESS_RELATIONSHIPS]
        .find({})
        .sort("granted_at", DESCENDING)
        .to_list(length=500)
    )
    rels = [
        r
        for doc in rel_docs
        if (r := AssistedAccessRelationship.from_mongo(doc)) is not None
    ]
    if not rels:
        return []

    user_ids = list({str(r.operator_id) for r in rels} | {str(r.farmer_id) for r in rels})
    user_docs = await db[collections.USERS].find({"_id": {"$in": user_ids}}).to_list(
        length=len(user_ids)
    )
    users_by_id = {
        u.id: u for doc in user_docs if (u := User.from_mongo(doc)) is not None
    }

    out: list[OperatorPermissionSummary] = []
    for r in rels:
        op_user = users_by_id.get(r.operator_id)
        f_user = users_by_id.get(r.farmer_id)
        out.append(
            OperatorPermissionSummary(
                id=r.id,
                operator_id=r.operator_id,
                operator_name=op_user.full_name if op_user else "Unknown",
                farmer_id=r.farmer_id,
                farmer_name=f_user.full_name if f_user else "Unknown",
                is_active=r.is_active,
                consent_method=r.consent_method,
                granted_at=r.granted_at,
                revoked_at=r.revoked_at,
            )
        )
    return out


async def revoke_operator_permission(
    db: AsyncDatabase[dict[str, Any]],
    *,
    admin: User,
    relationship_id: uuid.UUID,
    ip_address: str | None,
) -> OperatorPermissionSummary:
    now = utc_now()
    updated_doc = await db[collections.ASSISTED_ACCESS_RELATIONSHIPS].find_one_and_update(
        {"_id": str(relationship_id)},
        {"$set": {"is_active": False, "revoked_at": now}},
        return_document=ReturnDocument.AFTER,
    )
    rel = AssistedAccessRelationship.from_mongo(updated_doc)
    if rel is None:
        raise AppError(
            code="permission_not_found",
            message="Assisted-access relationship not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    await record_audit_event(
        db,
        actor_user_id=admin.id,
        action="ADMIN_OPERATOR_PERMISSION_REVOKED",
        resource_type="assisted_access_relationship",
        resource_id=str(rel.id),
        metadata={"operator_id": str(rel.operator_id), "farmer_id": str(rel.farmer_id)},
        ip_address=ip_address,
    )
    op_user = User.from_mongo(
        await db[collections.USERS].find_one({"_id": str(rel.operator_id)})
    )
    f_user = User.from_mongo(
        await db[collections.USERS].find_one({"_id": str(rel.farmer_id)})
    )
    return OperatorPermissionSummary(
        id=rel.id,
        operator_id=rel.operator_id,
        operator_name=op_user.full_name if op_user else "Unknown",
        farmer_id=rel.farmer_id,
        farmer_name=f_user.full_name if f_user else "Unknown",
        is_active=rel.is_active,
        consent_method=rel.consent_method,
        granted_at=rel.granted_at,
        revoked_at=rel.revoked_at,
    )


async def list_disputes(db: AsyncDatabase[dict[str, Any]]) -> list[DisputeCaseSummary]:
    docs = await (
        db[collections.DISPUTE_CASES]
        .find({})
        .sort("created_at", DESCENDING)
        .to_list(length=200)
    )
    rows = [r for doc in docs if (r := DisputeCase.from_mongo(doc)) is not None]
    return [DisputeCaseSummary.model_validate(r, from_attributes=True) for r in rows]


async def resolve_dispute(
    db: AsyncDatabase[dict[str, Any]],
    *,
    admin: User,
    dispute_id: uuid.UUID,
    payload: ResolveDisputeRequest,
    ip_address: str | None,
) -> DisputeCaseSummary:
    update_fields: dict[str, Any] = {
        "status": payload.status,
        "resolution_notes": payload.resolution_notes,
        "resolved_by_admin_id": str(admin.id),
    }
    if payload.status == "RESOLVED":
        update_fields["resolved_at"] = utc_now()

    updated_doc = await db[collections.DISPUTE_CASES].find_one_and_update(
        {"_id": str(dispute_id)},
        {"$set": update_fields},
        return_document=ReturnDocument.AFTER,
    )
    dispute = DisputeCase.from_mongo(updated_doc)
    if dispute is None:
        raise AppError(
            code="dispute_not_found",
            message="Dispute case not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    await record_audit_event(
        db,
        actor_user_id=admin.id,
        action="ADMIN_DISPUTE_UPDATED",
        resource_type="dispute_case",
        resource_id=str(dispute.id),
        metadata={"status": payload.status, "order_id": str(dispute.order_id)},
        ip_address=ip_address,
    )
    return DisputeCaseSummary.model_validate(dispute, from_attributes=True)


async def list_audit_events(
    db: AsyncDatabase[dict[str, Any]],
    *,
    action: str | None = None,
    resource_type: str | None = None,
    limit: int = 100,
) -> list[AuditEventSummary]:
    query: dict[str, Any] = {}
    if action:
        query["action"] = action
    if resource_type:
        query["resource_type"] = resource_type
    docs = await (
        db[collections.AUDIT_EVENTS]
        .find(query)
        .sort("created_at", DESCENDING)
        .limit(limit)
        .to_list(length=limit)
    )
    rows = [r for doc in docs if (r := AuditEvent.from_mongo(doc)) is not None]
    return [AuditEventSummary.model_validate(r, from_attributes=True) for r in rows]


async def get_operational_overview(
    db: AsyncDatabase[dict[str, Any]], *, settings: Settings, now: datetime | None = None
) -> AdminOperationalOverview:
    current_time = now or utc_now()
    active_auctions = await db[collections.AUCTIONS].count_documents(
        {"status": {"$in": [AuctionStatus.OPEN.value, AuctionStatus.CLOSING.value]}}
    )
    pending_confirmations = await db[collections.ORDERS].count_documents(
        {"status": OrderStatus.PENDING_CONFIRMATION.value}
    )
    expired_listings = await db[collections.PRODUCE_LISTINGS].count_documents(
        {"status": ListingStatus.EXPIRED.value}
    )
    failed_collections = await db[collections.ORDERS].count_documents(
        {
            "$or": [
                {
                    "status": {
                        "$in": [OrderStatus.EXPIRED.value, OrderStatus.CANCELLED_BY_BUYER.value]
                    }
                },
                {
                    "status": OrderStatus.CONFIRMED.value,
                    "pickup_deadline_at": {"$lt": current_time},
                },
            ]
        }
    )
    recovery_events = await db[collections.ORDERS].count_documents(
        {"status": OrderStatus.RECOVERED.value}
    )
    open_disputes = await db[collections.DISPUTE_CASES].count_documents(
        {"status": {"$ne": "RESOLVED"}}
    )
    pending_jobs = await db[collections.SCHEDULED_JOBS].count_documents({"status": "PENDING"})
    failed_jobs = await db[collections.SCHEDULED_JOBS].count_documents(
        {"status": {"$in": ["FAILED", "DEAD_LETTER"]}}
    )
    unpublished_outbox = await db[collections.TRANSACTIONAL_OUTBOX_EVENTS].count_documents(
        {"published_at": None}
    )

    integrations = [
        IntegrationHealthItem(
            name="OSRM Routing",
            configured=bool(settings.osrm_base_url),
            mode="EXTERNAL_WITH_FALLBACK" if settings.osrm_base_url else "LOCAL_HAVERSINE_FALLBACK",
            detail=settings.osrm_base_url or "Using cached matrix + approximate Haversine fallback",
        ),
        IntegrationHealthItem(
            name="data.gov.in Market Prices",
            configured=bool(settings.data_gov_in_api_key),
            mode="LIVE_API_AVAILABLE" if settings.data_gov_in_api_key else "CSV_LOCAL_IMPORT_ONLY",
            detail=(
                "API key configured"
                if settings.data_gov_in_api_key
                else "Offline CSV/JSON import mode"
            ),
        ),
        IntegrationHealthItem(
            name="Telephony / IVR Webhook",
            configured=bool(settings.ivr_webhook_secret),
            mode="LOCAL_SIMULATOR_AND_WEBHOOK",
            detail="Provider-independent state machine active",
        ),
    ]

    return AdminOperationalOverview(
        active_auctions_count=int(active_auctions),
        pending_confirmations_count=int(pending_confirmations),
        expired_listings_count=int(expired_listings),
        failed_collections_count=int(failed_collections),
        recovery_events_count=int(recovery_events),
        open_disputes_count=int(open_disputes),
        pending_jobs_count=int(pending_jobs),
        failed_jobs_count=int(failed_jobs),
        unpublished_outbox_count=int(unpublished_outbox),
        integrations=integrations,
    )
