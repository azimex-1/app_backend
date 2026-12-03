import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field


# ── Create ──
class PurchaseOrderLineCreate(BaseModel):
    product_id: uuid.UUID
    quantity: int = Field(gt=0)  # quantity ordered
    unit_cost_minor: int = Field(ge=0)  # cost per unit, minor units (bututs)


class PurchaseOrderCreate(BaseModel):
    supplier_id: uuid.UUID | None = None
    expected_date: date | None = None
    currency: str = Field(default="GMD", min_length=3, max_length=3)
    notes: str | None = Field(default=None, max_length=500)
    lines: list[PurchaseOrderLineCreate] = Field(min_length=1)


# ── Receive (partial) ──
class ReceiveLine(BaseModel):
    line_id: uuid.UUID
    quantity: int = Field(ge=0)  # quantity received now (0 = skip this line)


class ReceivePayload(BaseModel):
    lines: list[ReceiveLine] = Field(min_length=1)


# ── Read ──
class PurchaseOrderLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    product_id: uuid.UUID | None = None
    product_name: str
    sku: str | None = None
    quantity_ordered: int
    quantity_received: int
    unit_cost_minor: int
    line_total_minor: int

    @computed_field
    @property
    def quantity_remaining(self) -> int:
        return max(0, self.quantity_ordered - self.quantity_received)


class PurchaseOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    po_number: str
    supplier_id: uuid.UUID | None = None
    supplier_name: str | None = None
    status: str
    order_date: date | None = None
    expected_date: date | None = None
    received_date: date | None = None
    currency: str
    subtotal_minor: int
    notes: str | None = None
    created_at: datetime
    lines: list[PurchaseOrderLineRead] = []


class PurchaseOrderSummary(BaseModel):
    """List row — no lines, for a fast index."""
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    po_number: str
    supplier_name: str | None = None
    status: str
    expected_date: date | None = None
    received_date: date | None = None
    currency: str
    subtotal_minor: int
    created_at: datetime