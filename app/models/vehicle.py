import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class Vehicle(Base, UUIDMixin, TimestampMixin):
    """A vehicle belonging to a customer — the backbone of parts fitment and
    service history for garages and fleet operators."""

    __tablename__ = "vehicles"

    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    make: Mapped[str | None] = mapped_column(String(80), nullable=True)      # Toyota
    model: Mapped[str | None] = mapped_column(String(80), nullable=True)     # Prado
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    registration: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)  # BJL 1234 A
    vin: Mapped[str | None] = mapped_column(String(40), nullable=True)
    color: Mapped[str | None] = mapped_column(String(40), nullable=True)
    engine: Mapped[str | None] = mapped_column(String(120), nullable=True)   # "3.0 diesel", "C200"
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")