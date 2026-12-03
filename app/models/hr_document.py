import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin


class HrDocument(Base, UUIDMixin, TimestampMixin):
    """A stored file — either attached to an employee (scope='employee') or a
    company-wide document (scope='company'). Company documents may require
    acknowledgement (the policy rollout paper trail)."""

    __tablename__ = "hr_documents"

    scope: Mapped[str] = mapped_column(String(20), nullable=False, default="employee")
    # employee | company
    employee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), nullable=True, index=True
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(40), nullable=False, default="Other")
    # ID | Passport | Contract | Certificate | Permit | License | Policy | Handbook | Memo | Photo | Other

    # File metadata
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)        # original name
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)      # path under UPLOAD_DIR
    content_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    requires_acknowledgement: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)

    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    acknowledgements: Mapped[list["DocumentAcknowledgement"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentAcknowledgement(Base, UUIDMixin, TimestampMixin):
    """Records that an employee has acknowledged receipt of a document — the
    sign-off trail for policies, agreements and handbooks."""

    __tablename__ = "document_acknowledgements"
    __table_args__ = (
        UniqueConstraint("document_id", "employee_id", name="uq_doc_ack_doc_employee"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    acknowledged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )  # who recorded it (self via portal, or a manager on their behalf)

    document: Mapped[HrDocument] = relationship(back_populates="acknowledgements")