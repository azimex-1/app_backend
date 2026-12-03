import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.api.deps import DbSession, require_permission
from app.models.department import Department
from app.models.position import Position
from app.models.user import User
from app.schemas.org_structure import (
    DepartmentRead,
    DepartmentWrite,
    PositionRead,
    PositionWrite,
)

departments_router = APIRouter()
positions_router = APIRouter()


# ── Departments ──

@departments_router.get("", response_model=list[DepartmentRead])
async def list_departments(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
    active_only: bool = False,
) -> list[Department]:
    stmt = select(Department).order_by(Department.name)
    if active_only:
        stmt = stmt.where(Department.is_active.is_(True))
    return list((await db.scalars(stmt)).all())


@departments_router.post("", response_model=DepartmentRead, status_code=status.HTTP_201_CREATED)
async def create_department(
    payload: DepartmentWrite,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.manage"))],
) -> Department:
    dept = Department(**payload.model_dump())
    db.add(dept)
    await db.commit()
    await db.refresh(dept)
    return dept


@departments_router.put("/{department_id}", response_model=DepartmentRead)
async def update_department(
    department_id: uuid.UUID,
    payload: DepartmentWrite,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.manage"))],
) -> Department:
    dept = await db.get(Department, department_id)
    if dept is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Department not found")
    for k, v in payload.model_dump().items():
        setattr(dept, k, v)
    await db.commit()
    await db.refresh(dept)
    return dept


# ── Positions ──

def _position_read(pos: Position, dept_name: str | None) -> PositionRead:
    data = PositionRead.model_validate(pos)
    data.department_name = dept_name
    return data


@positions_router.get("", response_model=list[PositionRead])
async def list_positions(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
    active_only: bool = False,
) -> list[PositionRead]:
    stmt = (
        select(Position, Department.name)
        .outerjoin(Department, Department.id == Position.department_id)
        .order_by(Position.name)
    )
    if active_only:
        stmt = stmt.where(Position.is_active.is_(True))
    rows = (await db.execute(stmt)).all()
    return [_position_read(pos, name) for pos, name in rows]


@positions_router.post("", response_model=PositionRead, status_code=status.HTTP_201_CREATED)
async def create_position(
    payload: PositionWrite,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.manage"))],
) -> PositionRead:
    pos = Position(**payload.model_dump())
    db.add(pos)
    await db.commit()
    await db.refresh(pos)
    dept_name = None
    if pos.department_id:
        dept_name = await db.scalar(select(Department.name).where(Department.id == pos.department_id))
    return _position_read(pos, dept_name)


@positions_router.put("/{position_id}", response_model=PositionRead)
async def update_position(
    position_id: uuid.UUID,
    payload: PositionWrite,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.manage"))],
) -> PositionRead:
    pos = await db.get(Position, position_id)
    if pos is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Position not found")
    for k, v in payload.model_dump().items():
        setattr(pos, k, v)
    await db.commit()
    await db.refresh(pos)
    dept_name = None
    if pos.department_id:
        dept_name = await db.scalar(select(Department.name).where(Department.id == pos.department_id))
    return _position_read(pos, dept_name)