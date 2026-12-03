import uuid
from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin

# The canonical RBAC Role lives in app/models/role.py (table "roles").
# ARCHITECTURE: Employee is the central HR entity. `user_id` is an OPTIONAL link
# to a login account (app/models/user.py) — most employees never have one. The
# person is the Employee; the login is merely their access identity.
# Pay lives on the active Contract (app/models/contract.py), not here.


class Employee(Base, UUIDMixin, TimestampMixin):
    """Employee / staff master record — the central HR entity."""

    __tablename__ = "employees"

    # Identity
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    employee_code: Mapped[str | None] = mapped_column(String(40), nullable=True)  # e.g. EMP-001
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    national_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Organisation links
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    position_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("positions.id", ondelete="SET NULL"), nullable=True
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    # Optional RBAC role hint (kept for continuity); real access is via user_id.
    role_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roles.id", ondelete="SET NULL"), nullable=True
    )
    # Optional login account. The access-identity separation.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, unique=True
    )

    # Contact
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Lifecycle
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    # Probation | Active | Suspended | On leave | Resigned | Terminated | Retired
    hire_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)