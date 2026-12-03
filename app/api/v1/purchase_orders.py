import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select

from app.api.deps import DbSession, require_permission
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderLine
from app.models.suppliers import Supplier
from app.models.user import User
from app.schemas.purchase_order import (
    PurchaseOrderCreate,
    PurchaseOrderRead,
    PurchaseOrderSummary,
    ReceivePayload,
)
from app.services.stock import apply_movement

router = APIRouter()

_RECEIVABLE = {"ordered", "partially_received"}


async def _next_po_number(db: DbSession) -> str:
    count = await db.scalar(select(func.count(PurchaseOrder.id))) or 0
    return f"PO-{count + 1:05d}"


@router.get("", response_model=list[PurchaseOrderSummary])
async def list_purchase_orders(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("inventory.view"))],
    status_filter: str | None = None,
) -> list[PurchaseOrder]:
    stmt = select(PurchaseOrder).order_by(PurchaseOrder.created_at.desc())
    if status_filter:
        stmt = stmt.where(PurchaseOrder.status == status_filter)
    return list((await db.scalars(stmt)).all())


@router.get("/{po_id}", response_model=PurchaseOrderRead)
async def get_purchase_order(
    po_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("inventory.view"))],
) -> PurchaseOrder:
    po = await db.get(PurchaseOrder, po_id)
    if po is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    return po


@router.post("", response_model=PurchaseOrderRead, status_code=status.HTTP_201_CREATED)
async def create_purchase_order(
    payload: PurchaseOrderCreate,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("inventory.manage"))],
) -> PurchaseOrder:
    supplier_name: str | None = None
    if payload.supplier_id is not None:
        supplier = await db.get(Supplier, payload.supplier_id)
        if supplier is None:
            raise HTTPException(status_code=400, detail="Supplier not found")
        supplier_name = supplier.name

    product_ids = [l.product_id for l in payload.lines]
    products = {
        p.id: p for p in (await db.scalars(select(Product).where(Product.id.in_(product_ids)))).all()
    }

    lines: list[PurchaseOrderLine] = []
    subtotal = 0
    for line in payload.lines:
        product = products.get(line.product_id)
        if product is None:
            raise HTTPException(status_code=400, detail=f"Product {line.product_id} not found")
        line_total = line.unit_cost_minor * line.quantity
        subtotal += line_total
        lines.append(
            PurchaseOrderLine(
                product_id=product.id,
                product_name=product.name,
                sku=product.sku,
                quantity_ordered=line.quantity,
                quantity_received=0,
                unit_cost_minor=line.unit_cost_minor,
                line_total_minor=line_total,
            )
        )

    po = PurchaseOrder(
        po_number=await _next_po_number(db),
        supplier_id=payload.supplier_id,
        supplier_name=supplier_name,
        status="ordered",
        order_date=date.today(),
        expected_date=payload.expected_date,
        currency=payload.currency,
        subtotal_minor=subtotal,
        notes=payload.notes,
        created_by=current.id,
        lines=lines,
    )
    db.add(po)
    await db.commit()
    await db.refresh(po)
    return po


@router.post("/{po_id}/receive", response_model=PurchaseOrderRead)
async def receive_purchase_order(
    po_id: uuid.UUID,
    payload: ReceivePayload,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("inventory.manage"))],
) -> PurchaseOrder:
    """Receive some or all of the ordered quantities. Raises stock for what
    was received, updates item cost, and advances the PO status. Can be
    called repeatedly until fully received (or closed short)."""
    po = await db.get(PurchaseOrder, po_id)
    if po is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    if po.status not in _RECEIVABLE:
        raise HTTPException(status_code=400, detail=f"Cannot receive a '{po.status}' order")

    lines_by_id = {l.id: l for l in po.lines}
    any_received = False

    for rl in payload.lines:
        if rl.quantity <= 0:
            continue
        line = lines_by_id.get(rl.line_id)
        if line is None:
            raise HTTPException(status_code=400, detail=f"Line {rl.line_id} not on this order")
        remaining = line.quantity_ordered - line.quantity_received
        if rl.quantity > remaining:
            raise HTTPException(
                status_code=400,
                detail=f"{line.product_name}: received {rl.quantity} exceeds remaining {remaining}",
            )
        if line.product_id is not None:
            await apply_movement(
                db,
                product_id=line.product_id,
                quantity_change=rl.quantity,
                movement_type="receive",
                reference=po.po_number,
                created_by=current.id,
            )
            product = await db.get(Product, line.product_id)
            if product is not None:
                product.cost_price_minor = line.unit_cost_minor
                product.cost_currency = po.currency
        line.quantity_received += rl.quantity
        any_received = True

    if not any_received:
        raise HTTPException(status_code=400, detail="Nothing to receive")

    # Advance status.
    total_ordered = sum(l.quantity_ordered for l in po.lines)
    total_received = sum(l.quantity_received for l in po.lines)
    if total_received >= total_ordered:
        po.status = "received"
        po.received_date = date.today()
    else:
        po.status = "partially_received"

    await db.commit()
    await db.refresh(po)
    return po


@router.post("/{po_id}/close", response_model=PurchaseOrderRead)
async def close_purchase_order(
    po_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("inventory.manage"))],
) -> PurchaseOrder:
    """Finalize a short order: no more receiving. Use when a supplier won't
    fulfill the rest."""
    po = await db.get(PurchaseOrder, po_id)
    if po is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    if po.status not in _RECEIVABLE:
        raise HTTPException(status_code=400, detail=f"Cannot close a '{po.status}' order")
    po.status = "closed"
    await db.commit()
    await db.refresh(po)
    return po


@router.post("/{po_id}/cancel", response_model=PurchaseOrderRead)
async def cancel_purchase_order(
    po_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("inventory.manage"))],
) -> PurchaseOrder:
    """Cancel an order before anything is received."""
    po = await db.get(PurchaseOrder, po_id)
    if po is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    if po.status != "ordered":
        raise HTTPException(
            status_code=400, detail="Only an order with nothing received can be cancelled; use Close instead"
        )
    po.status = "cancelled"
    await db.commit()
    await db.refresh(po)
    return po