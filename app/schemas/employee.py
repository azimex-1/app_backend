import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.contract import ContractRead, ContractWrite


class PermissionItem(BaseModel):
    group: str
    key: str
    label: str


class RoleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    description: str | None
    is_system: bool
    permissions: list[str]


class RoleWrite(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    description: str | None = Field(default=None, max_length=255)
    permissions: list[str] = Field(default_factory=list)


class EmployeeBase(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    employee_code: str | None = Field(default=None, max_length=40)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=20)
    national_id: str | None = Field(default=None, max_length=60)
    photo_url: str | None = Field(default=None, max_length=500)
    department_id: uuid.UUID | None = None
    position_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    role_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    status: str = Field(default="Active", max_length=20)
    hire_date: date | None = None
    notes: str | None = Field(default=None, max_length=1000)


class EmployeeWrite(EmployeeBase):
    # On create, an optional initial compensation contract is created in one go.
    contract: ContractWrite | None = None
    is_archived: bool = False


class EmployeeRead(EmployeeBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    is_archived: bool
    created_at: datetime
    # Denormalised display names, filled by the endpoint
    department_name: str | None = None
    position_name: str | None = None
    branch_name: str | None = None
    role_name: str | None = None
    # The current compensation (active contract), filled by the endpoint
    active_contract: ContractRead | None = None