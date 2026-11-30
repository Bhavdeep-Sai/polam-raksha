"""Pydantic document models for allocation runs and buyer allocations."""

import enum
import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from app.db.document import MongoDocument
from app.shared.time import utc_now


class AllocationRunStatus(enum.StrEnum):
    PENDING = "PENDING"
    SOLVED = "SOLVED"
    INFEASIBLE = "INFEASIBLE"
    FAILED = "FAILED"


class AllocationRun(MongoDocument):
    auction_id: uuid.UUID
    status: AllocationRunStatus = AllocationRunStatus.PENDING
    solver_status: str = "PENDING"
    algorithm_version: str = "cp-sat-v1.0"
    strategy: str = "REVENUE_FIRST"
    input_snapshot_json: dict[str, Any] = Field(default_factory=dict)
    explanations_json: list[str] = Field(default_factory=list)
    gross_revenue_paise: int = 0
    transportation_cost_paise: int = 0
    estimated_net_revenue_paise: int = 0
    unallocated_quantity_grams: int = 0
    execution_time_ms: int = 0
    is_approved: bool = False
    approved_at: datetime | None = None
    is_rejected: bool = False
    rejected_at: datetime | None = None
    rejection_reason: str | None = None
    objective_value_paise: int | None = None
    created_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None


class Allocation(MongoDocument):
    allocation_run_id: uuid.UUID
    auction_id: uuid.UUID
    buyer_id: uuid.UUID
    allocated_quantity_grams: int = Field(gt=0)
    unit_price_paise_per_kg: int = Field(gt=0)
    transport_cost_paise: int = Field(default=0, ge=0)
    created_at: datetime = Field(default_factory=utc_now)
