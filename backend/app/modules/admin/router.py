import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings, get_settings
from app.db.mongo import get_db
from app.modules.admin.schemas import (
    AdminAuctionSummary,
    AdminFailedCollectionSummary,
    AdminOperationalOverview,
    AdminRecoverySummary,
    AdminUserSummary,
    AuditEventSummary,
    DisputeCaseSummary,
    OperatorPermissionSummary,
    ResolveDisputeRequest,
    UpdateUserStatusRequest,
    VerifyBuyerRequest,
)
from app.modules.admin.service import (
    get_operational_overview,
    list_admin_auctions,
    list_admin_failed_collections,
    list_admin_recoveries,
    list_admin_users,
    list_audit_events,
    list_disputes,
    list_operator_permissions,
    resolve_dispute,
    revoke_operator_permission,
    update_user_status,
    verify_buyer_profile,
)
from app.modules.auth.dependencies import require_roles
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get(
    "/overview",
    response_model=AdminOperationalOverview,
    summary="Get operational monitoring, worker, and external integration health",
)
async def admin_overview(
    _admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AdminOperationalOverview:
    return await get_operational_overview(db, settings=settings)


@router.get(
    "/users",
    response_model=list[AdminUserSummary],
    summary="List farmers, buyers, and operators",
)
async def admin_list_users(
    _admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    role: Annotated[UserRole | None, Query()] = None,
) -> list[AdminUserSummary]:
    return await list_admin_users(db, role=role)


@router.patch(
    "/users/{user_id}/status",
    response_model=AdminUserSummary,
    summary="Activate or deactivate a user account (records audit event)",
)
async def admin_update_user_status(
    user_id: uuid.UUID,
    payload: UpdateUserStatusRequest,
    request: Request,
    admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> AdminUserSummary:
    ip = request.client.host if request.client else None
    return await update_user_status(
        db,
        admin=admin,
        target_user_id=user_id,
        payload=payload,
        ip_address=ip,
    )


@router.post(
    "/buyers/{buyer_id}/verify",
    response_model=AdminUserSummary,
    summary="Review and update buyer verification status (records audit event)",
)
async def admin_verify_buyer(
    buyer_id: uuid.UUID,
    payload: VerifyBuyerRequest,
    request: Request,
    admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> AdminUserSummary:
    ip = request.client.host if request.client else None
    return await verify_buyer_profile(
        db,
        admin=admin,
        buyer_user_id=buyer_id,
        payload=payload,
        ip_address=ip,
    )


@router.get(
    "/operator-permissions",
    response_model=list[OperatorPermissionSummary],
    summary="List operator assisted-access relationships",
)
async def admin_list_operator_permissions(
    _admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> list[OperatorPermissionSummary]:
    return await list_operator_permissions(db)


@router.post(
    "/operator-permissions/{relationship_id}/revoke",
    response_model=OperatorPermissionSummary,
    summary="Revoke an operator assisted-access relationship (records audit event)",
)
async def admin_revoke_operator_permission(
    relationship_id: uuid.UUID,
    request: Request,
    admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> OperatorPermissionSummary:
    ip = request.client.host if request.client else None
    return await revoke_operator_permission(
        db,
        admin=admin,
        relationship_id=relationship_id,
        ip_address=ip,
    )


@router.get(
    "/disputes",
    response_model=list[DisputeCaseSummary],
    summary="List dispute cases for review",
)
async def admin_list_disputes(
    _admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> list[DisputeCaseSummary]:
    return await list_disputes(db)


@router.post(
    "/disputes/{dispute_id}/resolve",
    response_model=DisputeCaseSummary,
    summary="Update or resolve a dispute case (records audit event)",
)
async def admin_resolve_dispute(
    dispute_id: uuid.UUID,
    payload: ResolveDisputeRequest,
    request: Request,
    admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> DisputeCaseSummary:
    ip = request.client.host if request.client else None
    return await resolve_dispute(
        db,
        admin=admin,
        dispute_id=dispute_id,
        payload=payload,
        ip_address=ip,
    )


@router.get(
    "/auctions",
    response_model=list[AdminAuctionSummary],
    summary="List all marketplace auctions with farmer, crop, bid count, and allocation status",
)
async def admin_list_auctions(
    _admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    q: Annotated[str | None, Query()] = None,
    crop_code: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AdminAuctionSummary]:
    return await list_admin_auctions(
        db,
        q=q,
        crop_code=crop_code,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/failed-collections",
    response_model=list[AdminFailedCollectionSummary],
    summary="List cancelled, expired, disputed, and missed-collection orders",
)
async def admin_list_failed_collections(
    _admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    q: Annotated[str | None, Query()] = None,
    classification: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AdminFailedCollectionSummary]:
    return await list_admin_failed_collections(
        db, q=q, classification=classification, limit=limit, offset=offset
    )


@router.get(
    "/recovery",
    response_model=list[AdminRecoverySummary],
    summary="List marketplace cancellation recovery workflows and outcomes",
)
async def admin_list_recoveries(
    _admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AdminRecoverySummary]:
    return await list_admin_recoveries(db, limit=limit, offset=offset)


@router.get(
    "/audit-events",
    response_model=list[AuditEventSummary],
    summary="Explore immutable audit events",
)
async def admin_audit_events(
    _admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    action: Annotated[str | None, Query()] = None,
    resource_type: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AuditEventSummary]:
    return await list_audit_events(
        db,
        action=action,
        resource_type=resource_type,
        q=q,
        limit=limit,
        offset=offset,
    )
