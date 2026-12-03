import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.api.deps import DbSession, require_permission
from app.models.customer import Customer
from app.models.vehicle import Vehicle
from app.schemas.vehicle import VehicleRead, VehicleWrite

# Mounted with no prefix — paths are absolute so they can be customer-scoped
# (list/create) or vehicle-scoped (update/delete).
router = APIRouter()


@router.get("/customers/{customer_id}/vehicles", response_model=list[VehicleRead], tags=["vehicles"])
async def list_vehicles(
    customer_id: uuid.UUID, db: DbSession, _=Depends(require_permission("customers.view"))
) -> list[Vehicle]:
    return list(
        (
            await db.scalars(
                select(Vehicle).where(Vehicle.customer_id == customer_id).order_by(Vehicle.created_at.desc())
            )
        ).all()
    )


@router.post(
    "/customers/{customer_id}/vehicles",
    response_model=VehicleRead,
    status_code=status.HTTP_201_CREATED,
    tags=["vehicles"],
)
async def create_vehicle(
    customer_id: uuid.UUID,
    payload: VehicleWrite,
    db: DbSession,
    _=Depends(require_permission("customers.manage")),
) -> Vehicle:
    if await db.get(Customer, customer_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    vehicle = Vehicle(customer_id=customer_id, **payload.model_dump())
    db.add(vehicle)
    await db.commit()
    await db.refresh(vehicle)
    return vehicle


@router.put("/vehicles/{vehicle_id}", response_model=VehicleRead, tags=["vehicles"])
async def update_vehicle(
    vehicle_id: uuid.UUID,
    payload: VehicleWrite,
    db: DbSession,
    _=Depends(require_permission("customers.manage")),
) -> Vehicle:
    vehicle = await db.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vehicle not found")
    for k, v in payload.model_dump().items():
        setattr(vehicle, k, v)
    await db.commit()
    await db.refresh(vehicle)
    return vehicle


@router.delete("/vehicles/{vehicle_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["vehicles"])
async def delete_vehicle(
    vehicle_id: uuid.UUID, db: DbSession, _=Depends(require_permission("customers.manage"))
) -> None:
    vehicle = await db.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vehicle not found")
    await db.delete(vehicle)
    await db.commit()