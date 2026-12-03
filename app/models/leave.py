import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class LeaveType(Base, UUIDMixin, TimestampMixin):
    """A category of leave with a yearly entitlement — Annual, Sick, Unpaid.
    Paid types are not deducted at payroll; unpaid ones are. Global for now."""

    __tablename__ = "leave_types"

    name: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    default_days_per_year: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    is_paid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    requires_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


class LeaveRequest(Base, UUIDMixin, TimestampMixin):
    """An employee's request for leave. Pending → Approved / Declined (or
    Cancelled). `days` is the counted leave days (editable by HR). Approved paid
    leave within a payroll period is treated as paid; unpaid reduces pay."""

    __tablename__ = "leave_requests"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    leave_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leave_types.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Pending", server_default="Pending")
    # Pending | Approved | Declined | Cancelled

    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )  # self (portal) or a manager on their behalf
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(500), nullable=True)