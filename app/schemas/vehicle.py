from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field


class VehicleWrite(BaseModel):
    make: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    year: int | None = Field(default=None, ge=1900, le=2100)
    registration: str | None = Field(default=None, max_length=40)
    vin: str | None = Field(default=None, max_length=40)
    color: str | None = Field(default=None, max_length=40)
    engine: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)
    is_active: bool = True


class VehicleRead(VehicleWrite):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    customer_id: uuid.UUID