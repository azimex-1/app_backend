import uuid
from datetime import date

from sqlalchemy import Date, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class EmployeeAdvance(Base, UUIDMixin, TimestampMixin):
    """A salary advance or loan given to an employee. `balance_minor` is the
    outstanding amount still to be recovered; payroll deducts against it each
    period and manual repayments reduce it directly. Settles at zero."""

    __tablename__ = "employee_advances"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)        # original advance
    balance_minor: Mapped[int] = mapped_column(Integer, nullable=False)       # still outstanding
    repayment_per_period_minor: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )  # planned deduction each payroll; 0 = recover in full next payroll

    date_issued: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="Active", server_default="Active"
    )  # Active | Settled | Cancelled
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )