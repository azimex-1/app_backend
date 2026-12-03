from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class DisciplinaryCreate(BaseModel):
    employee_id: uuid.UUID
    action_level: str = "Verbal"
    category: str = "Other"
    incident_date: date | None = None
    issued_date: date
    description: str = Field(min_length=1, max_length=2000)
    action_taken: str | None = Field(default=None, max_length=1000)
    fine_amount_minor: int = Field(default=0, ge=0)
    currency: str = "GMD"
    expires_on: date | None = None
    note: str | None = Field(default=None, max_length=500)


class DisciplinaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_name: str | None = None
    action_level: str
    category: str
    incident_date: date | None
    issued_date: date
    description: str
    action_taken: str | None
    fine_amount_minor: int
    currency: str
    status: str
    expires_on: date | None
    acknowledged_at: datetime | None
    note: str | None
    created_at: datetime