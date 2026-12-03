from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


# ── Leave types ──

class LeaveTypeWrite(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    default_days_per_year: int = Field(default=0, ge=0)
    is_paid: bool = True
    requires_approval: bool = True
    is_active: bool = True


class LeaveTypeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    default_days_per_year: int
    is_paid: bool
    requires_approval: bool
    is_active: bool


# ── Requests ──

class LeaveRequestCreate(BaseModel):
    employee_id: uuid.UUID
    leave_type_id: uuid.UUID
    start_date: date
    end_date: date
    days: int | None = None  # defaults to inclusive day count if omitted
    reason: str | None = Field(default=None, max_length=500)


class LeaveReview(BaseModel):
    review_note: str | None = Field(default=None, max_length=500)


class LeaveRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_name: str | None = None
    leave_type_id: uuid.UUID
    leave_type_name: str | None = None
    is_paid: bool | None = None
    start_date: date
    end_date: date
    days: int
    reason: str | None
    status: str
    reviewed_at: datetime | None
    review_note: str | None
    created_at: datetime


# ── Balances ──

class LeaveBalanceRow(BaseModel):
    leave_type_id: uuid.UUID
    leave_type_name: str
    is_paid: bool
    entitlement_days: int
    taken_days: int
    pending_days: int
    remaining_days: int