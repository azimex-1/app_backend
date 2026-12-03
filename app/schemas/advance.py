from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class AdvanceCreate(BaseModel):
    employee_id: uuid.UUID
    amount_minor: int = Field(gt=0)
    repayment_per_period_minor: int = Field(default=0, ge=0)
    date_issued: date
    reason: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=500)


class AdvanceRepay(BaseModel):
    amount_minor: int = Field(gt=0)


class AdvanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_name: str | None = None
    amount_minor: int
    balance_minor: int
    repayment_per_period_minor: int
    date_issued: date
    reason: str | None
    status: str
    note: str | None