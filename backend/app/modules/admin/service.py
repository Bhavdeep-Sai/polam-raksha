import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import status
from pymongo import DESCENDING, ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.core.errors import AppError
from app.db import collections
from app.modules.admin.schemas import (
    AdminAuctionSummary,
    AdminFailedCollectionSummary,
    AdminOperationalOverview,
    AdminRecoverySummary,
    AdminUserSummary,
    AuditEventSummary,
    DisputeCaseSummary,
    IntegrationHealthItem,
    OperatorPermissionSummary,
    ResolveDisputeRequest,
    UpdateUserStatusRequest,
    VerifyBuyerRequest,
)
from app.modules.allocation.models import AllocationRun, AllocationRunStatus
from app.modules.auctions.models import Auction, AuctionStatus
from app.modules.auth.service import record_audit_event
from app.modules.listings.models import ListingStatus, ProduceListing
from app.modules.listings.service import load_crops_by_ids
from app.modules.orders.models import DisputeCase, Order, OrderStatus
from app.modules.system.models import AuditEvent
from app.modules.users.models import (
    AssistedAccessRelationship,
    BuyerProfile,
    FarmerProfile,
    User,
    UserRole,
)
from app.shared.time import utc_now


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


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
        elif u.role == UserRole.OPERATOR:
            verification_status = u.operator_approval_status or (
                "APPROVED" if u.is_active else "PENDING"
            )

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
    if user.role == UserRole.ADMIN and not payload.is_active:
        active_admins = await db[collections.USERS].count_documents(
            {"role": UserRole.ADMIN.value, "is_active": True}
        )
        if active_admins <= 1:
            raise AppError(
                code="cannot_deactivate_last_admin",
                message="Cannot deactivate the last active administrator account",
                status_code=status.HTTP_409_CONFLICT,
            )

    previous = user.is_active
    set_fields: dict[str, Any] = {"is_active": payload.is_active, "updated_at": utc_now()}
    if user.role == UserRole.OPERATOR:
        next_approval = payload.approval_status or (
            "APPROVED" if payload.is_active else user.operator_approval_status
        )
        if next_approval is not None:
            set_fields["operator_approval_status"] = next_approval
    updated_doc = await db[collections.USERS].find_one_and_update(
        {"_id": str(user.id)},
        {"$set": set_fields},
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
            "approval_status": updated_user.operator_approval_status,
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
        verification_status=(
            updated_user.operator_approval_status
            if updated_user.role == UserRole.OPERATOR
            else None
        ),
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
    q: str | None = None,
    limit: int = 100,
    offset: int = 0,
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
        .skip(max(0, offset))
        .limit(limit)
        .to_list(length=limit)
    )
    rows = [r for doc in docs if (r := AuditEvent.from_mongo(doc)) is not None]
    user_ids = {
        str(uid)
        for r in rows
        for uid in (r.actor_user_id, r.acting_as_farmer_id)
        if uid is not None
    }
    users_by_id: dict[str, User] = {}
    if user_ids:
        u_docs = await db[collections.USERS].find(
            {"_id": {"$in": list(user_ids)}}
        ).to_list(length=len(user_ids))
        for d in u_docs:
            u = User.from_mongo(d)
            if u is not None:
                users_by_id[str(u.id)] = u

    summaries: list[AuditEventSummary] = []
    q_lower = q.strip().lower() if q and q.strip() else None
    for r in rows:
        actor = users_by_id.get(str(r.actor_user_id)) if r.actor_user_id else None
        farmer = (
            users_by_id.get(str(r.acting_as_farmer_id))
            if r.acting_as_farmer_id
            else None
        )
        safe_meta = {
            k: v
            for k, v in r.metadata_json.items()
            if not any(
                s in k.lower() for s in ("pin", "otp", "token", "secret", "password")
            )
        }
        item = AuditEventSummary(
            id=r.id,
            actor_user_id=r.actor_user_id,
            actor_name=actor.full_name if actor else None,
            actor_role=actor.role.value if actor else None,
            acting_as_farmer_id=r.acting_as_farmer_id,
            farmer_name=farmer.full_name if farmer else None,
            action=r.action,
            resource_type=r.resource_type,
            resource_id=r.resource_id,
            metadata_json=safe_meta,
            ip_address=r.ip_address,
            created_at=r.created_at,
        )
        if q_lower:
            hay = " ".join(
                filter(
                    None,
                    [
                        item.action,
                        item.actor_name,
                        item.actor_role,
                        item.farmer_name,
                        item.resource_type,
                        item.resource_id,
                    ],
                )
            ).lower()
            if q_lower not in hay:
                continue
        summaries.append(item)
    return summaries


async def get_operational_overview(
    db: AsyncDatabase[dict[str, Any]], *, settings: Settings, now: datetime | None = None
) -> AdminOperationalOverview:
    current_time = now or utc_now()
    total_farmers = await db[collections.USERS].count_documents(
        {"role": UserRole.FARMER.value}
    )
    total_buyers = await db[collections.USERS].count_documents(
        {"role": UserRole.BUYER.value}
    )
    verified_buyers = await db[collections.BUYER_PROFILES].count_documents(
        {"verification_status": "VERIFIED"}
    )
    active_operators = await db[collections.USERS].count_documents(
        {"role": UserRole.OPERATOR.value, "is_active": True}
    )
    active_listings = await db[collections.PRODUCE_LISTINGS].count_documents(
        {
            "status": {
                "$in": [
                    ListingStatus.ACTIVE.value,
                    ListingStatus.PARTIALLY_ALLOCATED.value,
                ]
            }
        }
    )
    active_auctions = await db[collections.AUCTIONS].count_documents(
        {"status": {"$in": [AuctionStatus.OPEN.value, AuctionStatus.CLOSING.value]}}
    )
    pending_allocations = await db[collections.ALLOCATION_RUNS].count_documents(
        {
            "status": AllocationRunStatus.SOLVED.value,
            "is_approved": False,
            "is_rejected": {"$ne": True},
        }
    )
    pending_confirmations = await db[collections.ORDERS].count_documents(
        {"status": OrderStatus.PENDING_CONFIRMATION.value}
    )
    confirmed_orders = await db[collections.ORDERS].count_documents(
        {
            "status": {
                "$in": [
                    OrderStatus.CONFIRMED.value,
                    OrderStatus.RECOVERED.value,
                    OrderStatus.IN_TRANSIT.value,
                ]
            }
        }
    )
    completed_collections = await db[collections.ORDERS].count_documents(
        {"status": OrderStatus.COLLECTED.value}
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

    order_docs = await db[collections.ORDERS].find(
        {
            "status": {
                "$in": [
                    OrderStatus.CONFIRMED.value,
                    OrderStatus.RECOVERED.value,
                    OrderStatus.IN_TRANSIT.value,
                    OrderStatus.COLLECTED.value,
                ]
            }
        }
    ).to_list(length=5000)
    collected_order_ids = [
        str(od["_id"])
        for od in order_docs
        if od.get("status") == OrderStatus.COLLECTED.value
    ]
    collection_docs = (
        await db[collections.COLLECTION_RECORDS]
        .find({"order_id": {"$in": collected_order_ids}})
        .to_list(length=5000)
        if collected_order_ids
        else []
    )
    collected_by_order: dict[str, int] = {}
    for cd in collection_docs:
        oid = str(cd.get("order_id"))
        collected_by_order[oid] = collected_by_order.get(oid, 0) + int(
            cd.get("collected_quantity_grams") or 0
        )

    total_collected_grams = 0
    estimated_farmer_revenue_paise = 0
    reported_payments_paise = 0
    for od in order_docs:
        o = Order.from_mongo(od)
        if o is None:
            continue
        if o.status == OrderStatus.COLLECTED:
            total_collected_grams += collected_by_order.get(str(o.id), o.quantity_grams)
        estimated_farmer_revenue_paise += o.total_amount_paise
        reported_payments_paise += o.payment_reported_paise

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
        total_farmers_count=int(total_farmers),
        total_buyers_count=int(total_buyers),
        verified_buyers_count=int(verified_buyers),
        active_operators_count=int(active_operators),
        active_listings_count=int(active_listings),
        active_auctions_count=int(active_auctions),
        pending_allocation_approvals_count=int(pending_allocations),
        pending_confirmations_count=int(pending_confirmations),
        confirmed_orders_count=int(confirmed_orders),
        completed_collections_count=int(completed_collections),
        expired_listings_count=int(expired_listings),
        failed_collections_count=int(failed_collections),
        recovery_events_count=int(recovery_events),
        total_collected_grams=int(total_collected_grams),
        estimated_farmer_revenue_paise=int(estimated_farmer_revenue_paise),
        reported_payments_paise=int(reported_payments_paise),
        open_disputes_count=int(open_disputes),
        pending_jobs_count=int(pending_jobs),
        failed_jobs_count=int(failed_jobs),
        unpublished_outbox_count=int(unpublished_outbox),
        integrations=integrations,
    )


async def list_admin_auctions(
    db: AsyncDatabase[dict[str, Any]],
    *,
    q: str | None = None,
    crop_code: str | None = None,
    status_filter: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[AdminAuctionSummary]:
    query: dict[str, Any] = {}
    if status_filter:
        query["status"] = status_filter
    docs = await (
        db[collections.AUCTIONS]
        .find(query)
        .sort("created_at", DESCENDING)
        .limit(300)
        .to_list(length=300)
    )
    auctions = [a for d in docs if (a := Auction.from_mongo(d)) is not None]
    if not auctions:
        return []

    listing_ids = [str(a.listing_id) for a in auctions]
    listing_docs = await db[collections.PRODUCE_LISTINGS].find(
        {"_id": {"$in": listing_ids}}
    ).to_list(length=len(listing_ids))
    listings_by_id = {
        item.id: item
        for d in listing_docs
        if (item := ProduceListing.from_mongo(d)) is not None
    }
    crops_by_id = await load_crops_by_ids(
        db, [item.crop_id for item in listings_by_id.values()]
    )

    farmer_ids = list({str(item.farmer_id) for item in listings_by_id.values()})
    farmer_docs = (
        await db[collections.USERS]
        .find({"_id": {"$in": farmer_ids}})
        .to_list(length=len(farmer_ids))
        if farmer_ids
        else []
    )
    farmers_by_id = {
        u.id: u for d in farmer_docs if (u := User.from_mongo(d)) is not None
    }

    auction_ids = [str(a.id) for a in auctions]
    bid_docs = await db[collections.BID_REVISIONS].find(
        {"auction_id": {"$in": auction_ids}, "is_active": True},
        {"auction_id": 1},
    ).to_list(length=2000)
    bids_count_by_auction: dict[str, int] = {}
    for bd in bid_docs:
        aid = str(bd.get("auction_id"))
        bids_count_by_auction[aid] = bids_count_by_auction.get(aid, 0) + 1

    run_docs = await (
        db[collections.ALLOCATION_RUNS]
        .find({"auction_id": {"$in": auction_ids}})
        .sort("created_at", DESCENDING)
        .to_list(length=500)
    )
    latest_run_by_auction: dict[str, AllocationRun] = {}
    for rd in run_docs:
        r = AllocationRun.from_mongo(rd)
        if r is not None and str(r.auction_id) not in latest_run_by_auction:
            latest_run_by_auction[str(r.auction_id)] = r

    order_docs = await db[collections.ORDERS].find(
        {"listing_id": {"$in": listing_ids}}, {"_id": 1, "listing_id": 1}
    ).to_list(length=1000)
    orders_by_listing: dict[str, list[uuid.UUID]] = {}
    for od in order_docs:
        lid = str(od.get("listing_id"))
        orders_by_listing.setdefault(lid, []).append(uuid.UUID(str(od["_id"])))

    q_lower = q.strip().lower() if q and q.strip() else None
    crop_upper = crop_code.strip().upper() if crop_code and crop_code.strip() else None

    matched: list[AdminAuctionSummary] = []
    for auction in auctions:
        listing = listings_by_id.get(auction.listing_id)
        if listing is None:
            continue
        crop = crops_by_id.get(str(listing.crop_id))
        if crop_upper and (crop is None or crop.code.upper() != crop_upper):
            continue
        farmer = farmers_by_id.get(listing.farmer_id)
        farmer_name = farmer.full_name if farmer else "Unknown Farmer"
        latest_run = latest_run_by_auction.get(str(auction.id))
        alloc_status = (
            "APPROVED"
            if latest_run and latest_run.is_approved
            else "REJECTED"
            if latest_run and latest_run.is_rejected
            else latest_run.status.value
            if latest_run
            else "NONE"
        )
        summary = AdminAuctionSummary(
            id=auction.id,
            listing_id=listing.id,
            farmer_id=listing.farmer_id,
            farmer_name=farmer_name,
            crop_id=listing.crop_id,
            crop_code=crop.code if crop else None,
            crop_name_en=crop.name_en if crop else None,
            crop_name_te=crop.name_te if crop else None,
            crop_name_hi=crop.name_hi if crop else None,
            crop_name_ta=crop.name_ta if crop else None,
            total_quantity_grams=listing.total_quantity_grams,
            available_quantity_grams=listing.available_quantity_grams,
            min_bid_paise_per_kg=auction.min_bid_paise_per_kg,
            bids_count=bids_count_by_auction.get(str(auction.id), 0),
            status=auction.status.value,
            starts_at=auction.starts_at,
            ends_at=auction.ends_at,
            collection_deadline_at=listing.spoilage_deadline_at,
            allocation_status=alloc_status,
            order_ids=orders_by_listing.get(str(listing.id), []),
            is_simulated=listing.is_simulated,
        )
        if q_lower:
            hay = " ".join(
                filter(
                    None,
                    [
                        str(summary.id),
                        summary.farmer_name,
                        summary.crop_name_en,
                        summary.crop_name_te,
                        summary.crop_code,
                    ],
                )
            ).lower()
            if q_lower not in hay:
                continue
        matched.append(summary)
    return matched[offset : offset + limit]


async def list_admin_failed_collections(
    db: AsyncDatabase[dict[str, Any]],
    *,
    q: str | None = None,
    classification: str | None = None,
    limit: int = 100,
    offset: int = 0,
    now: datetime | None = None,
) -> list[AdminFailedCollectionSummary]:
    current_time = now or utc_now()
    dispute_docs = await db[collections.DISPUTE_CASES].find({}).to_list(length=500)
    disputes_by_order: dict[str, DisputeCase] = {}
    for dd in dispute_docs:
        dc = DisputeCase.from_mongo(dd)
        if dc is not None:
            disputes_by_order[str(dc.order_id)] = dc

    order_docs = await (
        db[collections.ORDERS]
        .find({})
        .sort("updated_at", DESCENDING)
        .limit(400)
        .to_list(length=400)
    )
    orders = [o for d in order_docs if (o := Order.from_mongo(d)) is not None]
    if not orders:
        return []

    listing_ids = list({str(o.listing_id) for o in orders})
    listing_docs = await db[collections.PRODUCE_LISTINGS].find(
        {"_id": {"$in": listing_ids}}
    ).to_list(length=len(listing_ids))
    listings_by_id = {
        item.id: item
        for d in listing_docs
        if (item := ProduceListing.from_mongo(d)) is not None
    }
    crops_by_id = await load_crops_by_ids(
        db, [item.crop_id for item in listings_by_id.values()]
    )

    user_ids = list({str(uid) for o in orders for uid in (o.farmer_id, o.buyer_id)})
    user_docs = (
        await db[collections.USERS].find({"_id": {"$in": user_ids}}).to_list(length=len(user_ids))
        if user_ids
        else []
    )
    users_by_id = {u.id: u for d in user_docs if (u := User.from_mongo(d)) is not None}

    q_lower = q.strip().lower() if q and q.strip() else None
    results: list[AdminFailedCollectionSummary] = []

    for order in orders:
        dispute = disputes_by_order.get(str(order.id))
        is_overdue_confirmed = (
            order.status in {OrderStatus.CONFIRMED, OrderStatus.RECOVERED, OrderStatus.IN_TRANSIT}
            and _ensure_utc(order.pickup_deadline_at) < current_time
        )
        if order.status == OrderStatus.CANCELLED_BY_BUYER:
            cls_label = "CANCELLED_BY_BUYER"
        elif order.status == OrderStatus.EXPIRED:
            cls_label = "EXPIRED"
        elif is_overdue_confirmed:
            cls_label = "MISSED_COLLECTION"
        elif dispute is not None:
            cls_label = "DISPUTED"
        else:
            continue

        if classification and cls_label != classification:
            continue

        listing = listings_by_id.get(order.listing_id)
        crop = crops_by_id.get(str(listing.crop_id)) if listing else None
        farmer = users_by_id.get(order.farmer_id)
        buyer = users_by_id.get(order.buyer_id)
        recovery_eligible = (
            listing is not None
            and _ensure_utc(listing.spoilage_deadline_at) > current_time
            and listing.available_quantity_grams > 0
        )
        recovered_order = next(
            (o for o in orders if o.recovered_from_order_id == order.id), None
        )
        rec_status = (
            f"RECOVERED ({recovered_order.status.value})"
            if recovered_order
            else "ELIGIBLE"
            if recovery_eligible
            else "NOT_ELIGIBLE"
        )
        row = AdminFailedCollectionSummary(
            order_id=order.id,
            listing_id=order.listing_id,
            farmer_id=order.farmer_id,
            farmer_name=farmer.full_name if farmer else "Farmer",
            buyer_id=order.buyer_id,
            buyer_name=buyer.full_name if buyer else "Buyer",
            crop_code=crop.code if crop else None,
            crop_name_en=crop.name_en if crop else None,
            crop_name_te=crop.name_te if crop else None,
            crop_name_hi=crop.name_hi if crop else None,
            crop_name_ta=crop.name_ta if crop else None,
            affected_quantity_grams=order.quantity_grams,
            pickup_deadline_at=order.pickup_deadline_at,
            failure_timestamp=order.cancelled_at or order.updated_at,
            failure_classification=cls_label,
            failure_reason=order.cancellation_reason
            or (dispute.reason if dispute else None),
            payment_status=order.payment_status,
            recovery_eligible=recovery_eligible,
            recovery_status=rec_status,
        )
        if q_lower:
            hay = " ".join(
                filter(
                    None,
                    [
                        str(row.order_id),
                        row.farmer_name,
                        row.buyer_name,
                        row.crop_name_en,
                        row.failure_classification,
                    ],
                )
            ).lower()
            if q_lower not in hay:
                continue
        results.append(row)

    return results[offset : offset + limit]


async def list_admin_recoveries(
    db: AsyncDatabase[dict[str, Any]],
    *,
    limit: int = 100,
    offset: int = 0,
) -> list[AdminRecoverySummary]:
    cancelled_or_recovered = await (
        db[collections.ORDERS]
        .find(
            {
                "$or": [
                    {"status": OrderStatus.CANCELLED_BY_BUYER.value},
                    {"status": OrderStatus.RECOVERED.value},
                    {"recovered_from_order_id": {"$ne": None}},
                ]
            }
        )
        .sort("updated_at", DESCENDING)
        .limit(300)
        .to_list(length=300)
    )
    orders = [o for d in cancelled_or_recovered if (o := Order.from_mongo(d)) is not None]
    if not orders:
        return []

    listing_ids = list({str(o.listing_id) for o in orders})
    listing_docs = await db[collections.PRODUCE_LISTINGS].find(
        {"_id": {"$in": listing_ids}}
    ).to_list(length=len(listing_ids))
    listings_by_id = {
        item.id: item
        for d in listing_docs
        if (item := ProduceListing.from_mongo(d)) is not None
    }
    crops_by_id = await load_crops_by_ids(
        db, [item.crop_id for item in listings_by_id.values()]
    )

    farmer_ids = list({str(o.farmer_id) for o in orders})
    farmer_docs = await db[collections.USERS].find(
        {"_id": {"$in": farmer_ids}}
    ).to_list(length=len(farmer_ids))
    farmers_by_id = {
        u.id: u for d in farmer_docs if (u := User.from_mongo(d)) is not None
    }

    auction_docs = await db[collections.AUCTIONS].find(
        {"listing_id": {"$in": listing_ids}}
    ).to_list(length=len(listing_ids))
    auctions_by_listing = {
        a.listing_id: a for d in auction_docs if (a := Auction.from_mongo(d)) is not None
    }
    auction_ids = [str(a.id) for a in auctions_by_listing.values()]

    run_docs = (
        await db[collections.ALLOCATION_RUNS]
        .find({"auction_id": {"$in": auction_ids}})
        .to_list(length=500)
        if auction_ids
        else []
    )
    runs_by_auction: dict[str, list[AllocationRun]] = {}
    for rd in run_docs:
        r = AllocationRun.from_mongo(rd)
        if r is not None:
            runs_by_auction.setdefault(str(r.auction_id), []).append(r)

    bid_docs = (
        await db[collections.BID_REVISIONS]
        .find({"auction_id": {"$in": auction_ids}, "is_active": True})
        .to_list(length=1000)
        if auction_ids
        else []
    )
    standby_by_auction: dict[str, int] = {}
    for bd in bid_docs:
        if bd.get("standby_until"):
            aid = str(bd.get("auction_id"))
            standby_by_auction[aid] = standby_by_auction.get(aid, 0) + 1

    recovered_by_orig: dict[uuid.UUID, list[Order]] = {}
    for o in orders:
        if o.recovered_from_order_id is not None:
            recovered_by_orig.setdefault(o.recovered_from_order_id, []).append(o)

    source_orders = [
        o
        for o in orders
        if o.status == OrderStatus.CANCELLED_BY_BUYER or o.recovered_from_order_id is None
    ]

    results: list[AdminRecoverySummary] = []
    for orig in source_orders:
        listing = listings_by_id.get(orig.listing_id)
        if listing is None:
            continue
        crop = crops_by_id.get(str(listing.crop_id))
        farmer = farmers_by_id.get(orig.farmer_id)
        auction = auctions_by_listing.get(listing.id)
        runs = runs_by_auction.get(str(auction.id), []) if auction else []
        rec_orders = recovered_by_orig.get(orig.id, [])
        recovered_grams = sum(ro.quantity_grams for ro in rec_orders)
        remaining_unallocated = max(0, orig.quantity_grams - recovered_grams)

        latest_run = runs[0] if runs else None
        farmer_approval_status = (
            "APPROVED"
            if latest_run and latest_run.is_approved
            else "REJECTED"
            if latest_run and latest_run.is_rejected
            else "PENDING"
        )
        buyer_conf_status = (
            rec_orders[0].status.value if rec_orders else "NO_RECOVERY_ORDER"
        )
        final_outcome = (
            "RECOVERED"
            if recovered_grams >= orig.quantity_grams and rec_orders
            else "PARTIALLY_RECOVERED"
            if recovered_grams > 0
            else "UNRECOVERED"
        )
        results.append(
            AdminRecoverySummary(
                original_order_id=orig.id,
                original_allocation_id=orig.allocation_id,
                listing_id=listing.id,
                farmer_name=farmer.full_name if farmer else "Farmer",
                crop_name_en=crop.name_en if crop else None,
                crop_name_te=crop.name_te if crop else None,
                crop_name_hi=crop.name_hi if crop else None,
                crop_name_ta=crop.name_ta if crop else None,
                affected_quantity_grams=orig.quantity_grams,
                recovery_trigger=orig.cancellation_reason or "Buyer cancellation",
                remaining_collection_deadline_at=listing.spoilage_deadline_at,
                standby_buyers_count=standby_by_auction.get(str(auction.id), 0)
                if auction
                else 0,
                recovery_allocation_runs_count=len(runs),
                farmer_approval_status=farmer_approval_status,
                buyer_confirmation_status=buyer_conf_status,
                recovered_quantity_grams=recovered_grams,
                remaining_unallocated_grams=remaining_unallocated,
                final_outcome=final_outcome,
                created_at=orig.cancelled_at or orig.updated_at,
            )
        )
    return results[offset : offset + limit]
