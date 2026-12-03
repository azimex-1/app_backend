from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class DocumentAckRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_name: str | None = None
    acknowledged_at: datetime


class HrDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    scope: str
    employee_id: uuid.UUID | None
    employee_name: str | None = None
    title: str
    doc_type: str
    file_name: str
    content_type: str | None
    size_bytes: int
    issue_date: date | None
    expiry_date: date | None
    requires_acknowledgement: bool
    note: str | None
    created_at: datetime
    ack_count: int = 0  # how many employees have acknowledged (company docs)