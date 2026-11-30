import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Request, status
from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongo import get_db
from app.modules.allocation.schemas import (
    AllocationRunResponse,
    ApproveAllocationRequest,
    RejectAllocationRequest,
    RunAllocationRequest,
)
from app.modules.allocation.service import (
    approve_allocation_run,
    list_all_allocation_runs,
    list_runs_for_auction,
    reject_allocation_run,
    run_allocation_for_auction,
)
from app.modules.auth.dependencies import get_current_user, require_roles
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/allocations", tags=["allocations"])


@router.post(
    "/auctions/{auction_id}/run",
    response_model=AllocationRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run OR-Tools CP-SAT allocation for an auction",
)
async def trigger_allocation_run(
    auction_id: uuid.UUID,
    payload: RunAllocationRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> AllocationRunResponse:
    ip = request.client.host if request.client else None
    return await run_allocation_for_auction(
        db,
        auction_id=auction_id,
        payload=payload,
        current_user=current_user,
        ip_address=ip,
    )


@router.post(
    "/{run_id}/approve",
    response_model=AllocationRunResponse,
    summary="Farmer or assigned operator approves and commits an allocation run",
)
async def approve_allocation(
    run_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    payload: Annotated[ApproveAllocationRequest | None, Body()] = None,
) -> AllocationRunResponse:
    ip = request.client.host if request.client else None
    return await approve_allocation_run(
        db,
        run_id=run_id,
        current_user=current_user,
        consent_confirmed=payload.consent_confirmed if payload else None,
        ip_address=ip,
    )


@router.post(
    "/{run_id}/reject",
    response_model=AllocationRunResponse,
    summary="Farmer or assigned operator rejects a pending allocation proposal",
)
async def reject_allocation(
    run_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    payload: Annotated[RejectAllocationRequest | None, Body()] = None,
) -> AllocationRunResponse:
    ip = request.client.host if request.client else None
    return await reject_allocation_run(
        db,
        run_id=run_id,
        current_user=current_user,
        reason=payload.reason if payload else None,
        consent_confirmed=payload.consent_confirmed if payload else None,
        ip_address=ip,
    )


@router.get(
    "/auctions/{auction_id}",
    response_model=list[AllocationRunResponse],
    summary="List allocation runs and solver explanations for an auction",
)
async def get_auction_allocations(
    auction_id: uuid.UUID,
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> list[AllocationRunResponse]:
    return await list_runs_for_auction(db, auction_id=auction_id)


@router.get(
    "/runs",
    response_model=list[AllocationRunResponse],
    summary="List recent allocation runs across the platform (admin only)",
)
async def get_admin_allocation_runs(
    _admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> list[AllocationRunResponse]:
    return await list_all_allocation_runs(db)
