from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class PayrollRunCreate(BaseModel):
    period_start: date
    period_end: date
    pay_date: date | None = None
    note: str | None = Field(default=None, max_length=500)


class MarkPaid(BaseModel):
    pay_date: date | None = None


class LineCreate(BaseModel):
    kind: str  # earning | deduction
    source: str = "other"  # overtime | bonus | fine | other | ...
    label: str = Field(min_length=1, max_length=120)
    amount_minor: int = Field(gt=0)


class PayslipLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    source: str
    label: str
    amount_minor: int
    is_manual: bool


class PayslipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    payroll_run_id: uuid.UUID
    employee_id: uuid.UUID
    employee_name: str
    base_salary_minor: int
    pay_frequency: str
    days_present: int
    days_absent: int
    half_days: int
    days_leave: int
    days_holiday: int
    gross_minor: int
    deduction_minor: int
    advance_recovered_minor: int
    net_minor: int
    carried_balance_minor: int
    status: str
    note: str | None
    lines: list[PayslipLineRead] = Field(default_factory=list)


class PayrollRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    period_start: date
    period_end: date
    pay_date: date | None
    status: str
    note: str | None
    created_at: datetime
    headcount: int = 0
    total_gross_minor: int = 0
    total_net_minor: int = 0


class PayrollRunDetail(PayrollRunRead):
    payslips: list[PayslipRead] = Field(default_factory=list)