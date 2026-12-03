from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field


class DepartmentWrite(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=255)
    is_active: bool = True


class DepartmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    description: str | None
    is_active: bool


class PositionWrite(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    department_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=255)
    is_active: bool = True


class PositionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    department_id: uuid.UUID | None
    department_name: str | None = None
    description: str | None
    is_active: bool