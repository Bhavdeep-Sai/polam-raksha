"""FastAPI router for production order management and buyer reliability."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongo import get_db
from app.modules.auth.dependencies import get_current_user, require_roles
from app.modules.orders.models import DisputeCase
from app.modules.orders.schemas import (
    BuyerReliabilitySummaryResponse,
    CancelOrderRequest,
    CollectOrderRequest,
    ConfirmOrderRequest,
    DisputeOrderRequest,
    OrderSummaryResponse,
    PaymentAckRequest,
)
from app.modules.orders.service import (
    acknowledge_order_payment,
    cancel_order,
    collect_order,
    confirm_order,
    dispute_order,
    get_buyer_reliability_summary,
    get_order_detail,
    list_my_orders,
)
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.get("/mine", response_model=list[OrderSummaryResponse])
async def get_my_orders(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> list[OrderSummaryResponse]:
    return await list_my_orders(db, current_user=current_user)


@router.get("/reliability/me", response_model=BuyerReliabilitySummaryResponse)
async def get_my_reliability(
    current_user: Annotated[User, Depends(require_roles(UserRole.BUYER, UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> BuyerReliabilitySummaryResponse:
    return await get_buyer_reliability_summary(db, buyer_id=current_user.id)


@router.get("/{order_id}", response_model=OrderSummaryResponse)
async def get_order_by_id(
    order_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> OrderSummaryResponse:
    return await get_order_detail(db, order_id=order_id, current_user=current_user)


@router.post("/{order_id}/confirm", response_model=OrderSummaryResponse)
async def confirm_order_endpoint(
    order_id: uuid.UUID,
    payload: ConfirmOrderRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_roles(UserRole.BUYER, UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> OrderSummaryResponse:
    ip = request.client.host if request.client else None
    return await confirm_order(
        db, order_id=order_id, payload=payload, current_user=current_user, ip_address=ip
    )


@router.post("/{order_id}/cancel")
async def cancel_order_endpoint(
    order_id: uuid.UUID,
    payload: CancelOrderRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_roles(UserRole.BUYER, UserRole.ADMIN))],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> dict[str, Any]:
    ip = request.client.host if request.client else None
    order_resp, recovery = await cancel_order(
        db, order_id=order_id, payload=payload, current_user=current_user, ip_address=ip
    )
    return {
        "order": order_resp.model_dump(mode="json"),
        "recovery": {
            "status": recovery.status,
            "released_grams": recovery.released_grams,
            "allocation_run_id": str(recovery.allocation_run_id)
            if recovery.allocation_run_id
            else None,
            "recovered_order_ids": [str(oid) for oid in recovery.recovered_order_ids],
            "message": recovery.message,
        }
        if recovery
        else None,
    }


@router.post("/{order_id}/collect", response_model=OrderSummaryResponse)
async def collect_order_endpoint(
    order_id: uuid.UUID,
    payload: CollectOrderRequest,
    request: Request,
    current_user: Annotated[
        User, Depends(require_roles(UserRole.FARMER, UserRole.OPERATOR, UserRole.ADMIN))
    ],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> OrderSummaryResponse:
    ip = request.client.host if request.client else None
    return await collect_order(
        db, order_id=order_id, payload=payload, current_user=current_user, ip_address=ip
    )


@router.post("/{order_id}/payment-ack", response_model=OrderSummaryResponse)
async def payment_ack_endpoint(
    order_id: uuid.UUID,
    payload: PaymentAckRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> OrderSummaryResponse:
    ip = request.client.host if request.client else None
    return await acknowledge_order_payment(
        db, order_id=order_id, payload=payload, current_user=current_user, ip_address=ip
    )


@router.post("/{order_id}/dispute", response_model=DisputeCase)
async def dispute_order_endpoint(
    order_id: uuid.UUID,
    payload: DisputeOrderRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
) -> DisputeCase:
    ip = request.client.host if request.client else None
    return await dispute_order(
        db, order_id=order_id, payload=payload, current_user=current_user, ip_address=ip
    )

