from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class ComponentWrite(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    component_type: str = "allowance_fixed"
    # allowance_fixed | allowance_percent | deduction_fixed | commission_percent
    amount_minor: int = Field(default=0, ge=0)
    rate_bps: int = Field(default=0, ge=0)
    taxable: bool = True
    note: str | None = Field(default=None, max_length=255)


class ComponentRead(ComponentWrite):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


class ContractWrite(BaseModel):
    contract_type: str = "Verbal"
    start_date: date
    end_date: date | None = None
    base_salary_minor: int = Field(default=0, ge=0)
    pay_frequency: str = "Monthly"
    currency: str = "GMD"
    terms: str | None = Field(default=None, max_length=2000)
    components: list[ComponentWrite] = Field(default_factory=list)


class ContractRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    employee_id: uuid.UUID
    contract_type: str
    start_date: date
    end_date: date | None
    base_salary_minor: int
    pay_frequency: str
    currency: str
    status: str
    terms: str | None
    components: list[ComponentRead] = Field(default_factory=list)