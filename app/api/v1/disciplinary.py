import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, status
from sqlalchemy import select

from app.api.deps import DbSession, require_permission
from app.models.disciplinary import DisciplinaryRecord
from app.models.employee import Employee
from app.models.user import User
from app.schemas.disciplinary import DisciplinaryCreate, DisciplinaryRead

router = APIRouter()


def _to_read(rec: DisciplinaryRecord, name: str | None) -> DisciplinaryRead:
    data = DisciplinaryRead.model_validate(rec)
    data.employee_name = name
    return data


async def _row(db: DbSession, rec_id: uuid.UUID) -> DisciplinaryRead:
    row = (
        await db.execute(
            select(DisciplinaryRecord, Employee.name)
            .join(Employee, Employee.id == DisciplinaryRecord.employee_id)
            .where(DisciplinaryRecord.id == rec_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Record not found")
    rec, name = row
    return _to_read(rec, name)


@router.get("", response_model=list[DisciplinaryRead])
async def list_records(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
    employee_id: uuid.UUID | None = None,
    status_filter: str | None = None,
) -> list[DisciplinaryRead]:
    stmt = (
        select(DisciplinaryRecord, Employee.name)
        .join(Employee, Employee.id == DisciplinaryRecord.employee_id)
        .order_by(DisciplinaryRecord.issued_date.desc())
    )
    if employee_id is not None:
        stmt = stmt.where(DisciplinaryRecord.employee_id == employee_id)
    if status_filter:
        stmt = stmt.where(DisciplinaryRecord.status == status_filter)
    rows = (await db.execute(stmt)).all()
    return [_to_read(rec, name) for rec, name in rows]


@router.post("", response_model=DisciplinaryRead, status_code=status.HTTP_201_CREATED)
async def create_record(
    payload: DisciplinaryCreate,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("hr.manage"))],
) -> DisciplinaryRead:
    emp = await db.get(Employee, payload.employee_id)
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    rec = DisciplinaryRecord(**payload.model_dump(), issued_by=current.id, status="Active")
    db.add(rec)
    await db.commit()
    await db.refresh(rec)
    return _to_read(rec, emp.name)


@router.post("/{record_id}/acknowledge", response_model=DisciplinaryRead)
async def acknowledge(
    record_id: uuid.UUID,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("hr.manage"))],
) -> DisciplinaryRead:
    """Record the employee's acknowledgement that the action was received.
    (Self-service employees will hit this for themselves once the portal exists.)"""
    rec = await db.get(DisciplinaryRecord, record_id)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Record not found")
    rec.acknowledged_at = datetime.now(timezone.utc)
    rec.acknowledged_by = current.id
    await db.commit()
    return await _row(db, record_id)


@router.post("/{record_id}/revoke", response_model=DisciplinaryRead)
async def revoke(
    record_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.manage"))],
    reason: str | None = Form(None),
) -> DisciplinaryRead:
    rec = await db.get(DisciplinaryRecord, record_id)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Record not found")
    rec.status = "Revoked"
    if reason:
        rec.note = ((rec.note + " | ") if rec.note else "") + f"Revoked: {reason}"
    await db.commit()
    return await _row(db, record_id)