import uuid
from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin


class PayrollRun(Base, UUIDMixin, TimestampMixin):
    """One payroll run for a pay period. Draft → Finalized (locks payslips and
    recovers advances) → Paid (records the cash-out)."""

    __tablename__ = "payroll_runs"

    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    pay_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    # draft | finalized | paid
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    payslips: Mapped[list["Payslip"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class Payslip(Base, UUIDMixin, TimestampMixin):
    """One employee's pay for one run. Numbers are SNAPSHOTTED here (and in its
    lines), so the slip never changes when a contract changes later."""

    __tablename__ = "payslips"

    payroll_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payroll_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # snapshots (immutable once written)
    employee_name: Mapped[str] = mapped_column(String(150), nullable=False)
    base_salary_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    pay_frequency: Mapped[str] = mapped_column(String(20), nullable=False, default="Monthly")

    # attendance tallies for the period
    days_present: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    days_absent: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    half_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    days_leave: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    days_holiday: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    # money (minor units, bututs)
    gross_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    deduction_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    advance_recovered_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    net_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    carried_balance_minor: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )  # advance balance NOT recovered this run (rolls forward)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)

    run: Mapped[PayrollRun] = relationship(back_populates="payslips")
    lines: Mapped[list["PayslipLine"]] = relationship(
        back_populates="payslip", cascade="all, delete-orphan", order_by="PayslipLine.created_at"
    )


class PayslipLine(Base, UUIDMixin, TimestampMixin):
    """A single earning or deduction on a payslip — the frozen breakdown."""

    __tablename__ = "payslip_lines"

    payslip_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payslips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # earning | deduction
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="other")
    # base | allowance | overtime | bonus | absence | loan | fine | statutory | other
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_manual: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    payslip: Mapped[Payslip] = relationship(back_populates="lines")


class AdvanceRepayment(Base, UUIDMixin, TimestampMixin):
    """Links an advance recovery to the payslip that made it — auditable and
    reversible if a finalized run is ever reopened."""

    __tablename__ = "advance_repayments"

    advance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employee_advances.id", ondelete="CASCADE"), nullable=False, index=True
    )
    payslip_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payslips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)