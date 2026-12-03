from __future__ import annotations

import uuid
from datetime import date, time

from pydantic import BaseModel, ConfigDict, Field


class AttendanceEntry(BaseModel):
    """One employee's mark within a bulk daily save."""
    employee_id: uuid.UUID
    status: str = Field(default="Present", max_length=20)
    check_in: time | None = None
    check_out: time | None = None
    note: str | None = Field(default=None, max_length=255)


class AttendanceBulkWrite(BaseModel):
    att_date: date
    entries: list[AttendanceEntry]


class AttendanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_name: str | None = None
    att_date: date
    status: str
    check_in: time | None
    check_out: time | None
    note: str | None


class AttendanceSummaryRow(BaseModel):
    """Per-employee counts for a month — payroll reads this."""
    employee_id: uuid.UUID
    employee_name: str | None = None
    present: int = 0
    absent: int = 0
    half_day: int = 0
    leave: int = 0
    holiday: int = 0
    total_marked: int = 0