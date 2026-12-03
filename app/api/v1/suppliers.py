import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.api.deps import DbSession, require_permission
from app.models.suppliers import Supplier
from app.models.user import User
from app.schemas.suppliers import SupplierCreate, SupplierRead, SupplierUpdate

router = APIRouter()


@router.get("", response_model=list[SupplierRead])
async def list_suppliers(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("inventory.view"))],
    active_only: bool = False,
) -> list[Supplier]:
    stmt = select(Supplier).order_by(Supplier.name)
    if active_only:
        stmt = stmt.where(Supplier.is_active.is_(True))
    return list((await db.scalars(stmt)).all())


@router.post("", response_model=SupplierRead, status_code=status.HTTP_201_CREATED)
async def create_supplier(
    payload: SupplierCreate,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("inventory.manage"))],
) -> Supplier:
    supplier = Supplier(**payload.model_dump())
    db.add(supplier)
    await db.commit()
    await db.refresh(supplier)
    return supplier


@router.put("/{supplier_id}", response_model=SupplierRead)
async def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdate,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("inventory.manage"))],
) -> Supplier:
    supplier = await db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(status_code=404, detail="Supplier not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(supplier, field, value)
    await db.commit()
    await db.refresh(supplier)
    return supplier


@router.delete("/{supplier_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_supplier(
    supplier_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("inventory.manage"))],
) -> None:
    supplier = await db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(status_code=404, detail="Supplier not found")
    # Soft-delete to preserve history on past purchase orders.
    supplier.is_active = False
    await db.commit()