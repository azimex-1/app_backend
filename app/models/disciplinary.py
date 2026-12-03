import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class DisciplinaryRecord(Base, UUIDMixin, TimestampMixin):
    """A formal disciplinary action — the documented consequence trail. Uses
    progressive levels (Verbal → Written → Final → Suspension → Dismissal). May
    carry a fine (recorded here; the actual pay deduction is a payslip line) and
    an employee acknowledgement (the sign-off that it happened)."""

    __tablename__ = "disciplinary_records"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action_level: Mapped[str] = mapped_column(String(30), nullable=False, default="Verbal")
    # Verbal | Written | Final Written | Suspension | Dismissal
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="Other")
    # Lateness | Absenteeism | Misconduct | Insubordination | Negligence | Customer Service | Policy Violation | Other

    incident_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    issued_date: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str] = mapped_column(String(2000), nullable=False)       # what happened
    action_taken: Mapped[str | None] = mapped_column(String(1000), nullable=True)  # the consequence

    fine_amount_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="GMD", server_default="GMD")

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active", server_default="Active")
    # Active | Revoked | Expired
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)  # warnings often lapse after a period

    issued_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)