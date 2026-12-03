import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.api.deps import DbSession, require_permission
from app.models.advance import EmployeeAdvance
from app.models.employee import Employee
from app.models.user import User
from app.schemas.advance import AdvanceCreate, AdvanceRead, AdvanceRepay

router = APIRouter()


def _to_read(adv: EmployeeAdvance, name: str | None) -> AdvanceRead:
    data = AdvanceRead.model_validate(adv)
    data.employee_name = name
    return data


@router.get("", response_model=list[AdvanceRead])
async def list_advances(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
    employee_id: uuid.UUID | None = None,
    status_filter: str | None = None,
) -> list[AdvanceRead]:
    stmt = (
        select(EmployeeAdvance, Employee.name)
        .join(Employee, Employee.id == EmployeeAdvance.employee_id)
        .order_by(EmployeeAdvance.date_issued.desc())
    )
    if employee_id is not None:
        stmt = stmt.where(EmployeeAdvance.employee_id == employee_id)
    if status_filter:
        stmt = stmt.where(EmployeeAdvance.status == status_filter)
    rows = (await db.execute(stmt)).all()
    return [_to_read(adv, name) for adv, name in rows]


@router.post("", response_model=AdvanceRead, status_code=status.HTTP_201_CREATED)
async def create_advance(
    payload: AdvanceCreate,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("hr.manage"))],
) -> AdvanceRead:
    emp = await db.get(Employee, payload.employee_id)
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    adv = EmployeeAdvance(
        employee_id=payload.employee_id,
        amount_minor=payload.amount_minor,
        balance_minor=payload.amount_minor,  # nothing repaid yet
        repayment_per_period_minor=payload.repayment_per_period_minor,
        date_issued=payload.date_issued,
        reason=payload.reason,
        note=payload.note,
        status="Active",
        created_by=current.id,
    )
    db.add(adv)
    await db.commit()
    await db.refresh(adv)
    return _to_read(adv, emp.name)


@router.post("/{advance_id}/repay", response_model=AdvanceRead)
async def repay_advance(
    advance_id: uuid.UUID,
    payload: AdvanceRepay,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.manage"))],
) -> AdvanceRead:
    """Record a manual repayment (e.g. employee pays cash back). Payroll
    deductions reduce the same balance when a run is posted."""
    adv = await db.get(EmployeeAdvance, advance_id)
    if adv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Advance not found")
    if adv.status != "Active":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Advance is not active")
    adv.balance_minor = max(0, adv.balance_minor - payload.amount_minor)
    if adv.balance_minor == 0:
        adv.status = "Settled"
    await db.commit()
    await db.refresh(adv)
    emp = await db.get(Employee, adv.employee_id)
    return _to_read(adv, emp.name if emp else None)


@router.post("/{advance_id}/cancel", response_model=AdvanceRead)
async def cancel_advance(
    advance_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.manage"))],
) -> AdvanceRead:
    """Write off / cancel an advance. It stops being recovered by payroll."""
    adv = await db.get(EmployeeAdvance, advance_id)
    if adv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Advance not found")
    adv.status = "Cancelled"
    await db.commit()
    await db.refresh(adv)
    emp = await db.get(Employee, adv.employee_id)
    return _to_read(adv, emp.name if emp else None)