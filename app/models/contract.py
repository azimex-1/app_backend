import uuid
from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin


class Contract(Base, UUIDMixin, TimestampMixin):
    """An employee's compensation record, effective from a start date. Pay is
    event-based: a raise or a new commission structure is a NEW contract, not an
    edit — so salary history is preserved. The active contract is the current pay.

    `contract_type` includes 'Verbal' so an undocumented hire still gets a pay
    record (the norm for informal roles)."""

    __tablename__ = "contracts"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    contract_type: Mapped[str] = mapped_column(String(30), nullable=False, default="Verbal")
    # Permanent | Fixed-term | Probation | Casual | Verbal

    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    base_salary_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    pay_frequency: Mapped[str] = mapped_column(String(20), nullable=False, default="Monthly")
    # Monthly | Weekly | Daily
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="GMD", server_default="GMD")

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active", server_default="Active")
    # Active | Expired | Terminated
    terms: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    components: Mapped[list["CompensationComponent"]] = relationship(
        back_populates="contract",
        cascade="all, delete-orphan",
        order_by="CompensationComponent.created_at",
    )


class CompensationComponent(Base, UUIDMixin, TimestampMixin):
    """An allowance or recurring deduction attached to a contract — transport,
    housing, food, a commission rate, a standing deduction. Payroll interprets
    `component_type` at run time; Phase 1 just records them."""

    __tablename__ = "compensation_components"

    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("contracts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)  # Transport, Housing, Commission...
    component_type: Mapped[str] = mapped_column(String(30), nullable=False, default="allowance_fixed")
    # allowance_fixed | allowance_percent | deduction_fixed | commission_percent

    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")  # for *_fixed
    rate_bps: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")       # for *_percent (1000 = 10%)

    taxable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)

    contract: Mapped[Contract] = relationship(back_populates="components")