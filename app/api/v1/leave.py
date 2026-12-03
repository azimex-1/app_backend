import uuid
from datetime import date, datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.api.deps import DbSession, require_permission
from app.models.employee import Employee
from app.models.leave import LeaveRequest, LeaveType
from app.models.user import User
from app.schemas.leave import (
    LeaveBalanceRow,
    LeaveRequestCreate,
    LeaveRequestRead,
    LeaveReview,
    LeaveTypeRead,
    LeaveTypeWrite,
)

types_router = APIRouter()
requests_router = APIRouter()

_DEFAULT_TYPES = [
    # name, days/yr, paid  — seeded from the 2027 policy; edit to taste
    ("Annual", 30, True),
    ("Sick", 10, True),
    ("Compassionate", 5, True),
    ("Unpaid", 0, False),
]


def _inclusive_days(start: date, end: date) -> int:
    return (end - start).days + 1


# ── Leave types ──

@types_router.get("", response_model=list[LeaveTypeRead])
async def list_types(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
    active_only: bool = False,
) -> list[LeaveType]:
    stmt = select(LeaveType).order_by(LeaveType.name)
    if active_only:
        stmt = stmt.where(LeaveType.is_active.is_(True))
    return list((await db.scalars(stmt)).all())


@types_router.post("", response_model=LeaveTypeRead, status_code=status.HTTP_201_CREATED)
async def create_type(
    payload: LeaveTypeWrite,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.manage"))],
) -> LeaveType:
    lt = LeaveType(**payload.model_dump())
    db.add(lt)
    await db.commit()
    await db.refresh(lt)
    return lt


@types_router.put("/{type_id}", response_model=LeaveTypeRead)
async def update_type(
    type_id: uuid.UUID,
    payload: LeaveTypeWrite,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.manage"))],
) -> LeaveType:
    lt = await db.get(LeaveType, type_id)
    if lt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave type not found")
    for k, v in payload.model_dump().items():
        setattr(lt, k, v)
    await db.commit()
    await db.refresh(lt)
    return lt


@types_router.post("/seed-defaults", response_model=list[LeaveTypeRead])
async def seed_defaults(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.manage"))],
) -> list[LeaveType]:
    existing = {t.name for t in (await db.scalars(select(LeaveType))).all()}
    for name, days, paid in _DEFAULT_TYPES:
        if name not in existing:
            db.add(LeaveType(name=name, default_days_per_year=days, is_paid=paid))
    await db.commit()
    return list((await db.scalars(select(LeaveType).order_by(LeaveType.name))).all())


# ── Requests ──

def _to_request_read(req: LeaveRequest, emp_name: str | None, type_name: str | None, is_paid: bool | None) -> LeaveRequestRead:
    data = LeaveRequestRead.model_validate(req)
    data.employee_name = emp_name
    data.leave_type_name = type_name
    data.is_paid = is_paid
    return data


async def _request_row(db: DbSession, req_id: uuid.UUID) -> LeaveRequestRead:
    row = (
        await db.execute(
            select(LeaveRequest, Employee.name, LeaveType.name, LeaveType.is_paid)
            .join(Employee, Employee.id == LeaveRequest.employee_id)
            .join(LeaveType, LeaveType.id == LeaveRequest.leave_type_id)
            .where(LeaveRequest.id == req_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave request not found")
    req, emp_name, type_name, is_paid = row
    return _to_request_read(req, emp_name, type_name, is_paid)


@requests_router.get("/requests", response_model=list[LeaveRequestRead])
async def list_requests(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
    employee_id: uuid.UUID | None = None,
    status_filter: str | None = None,
) -> list[LeaveRequestRead]:
    stmt = (
        select(LeaveRequest, Employee.name, LeaveType.name, LeaveType.is_paid)
        .join(Employee, Employee.id == LeaveRequest.employee_id)
        .join(LeaveType, LeaveType.id == LeaveRequest.leave_type_id)
        .order_by(LeaveRequest.created_at.desc())
    )
    if employee_id is not None:
        stmt = stmt.where(LeaveRequest.employee_id == employee_id)
    if status_filter:
        stmt = stmt.where(LeaveRequest.status == status_filter)
    rows = (await db.execute(stmt)).all()
    return [_to_request_read(r, en, tn, ip) for r, en, tn, ip in rows]


@requests_router.post("/requests", response_model=LeaveRequestRead, status_code=status.HTTP_201_CREATED)
async def create_request(
    payload: LeaveRequestCreate,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("hr.view"))],
) -> LeaveRequestRead:
    if payload.end_date < payload.start_date:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "end_date is before start_date")
    lt = await db.get(LeaveType, payload.leave_type_id)
    if lt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave type not found")
    days = payload.days if payload.days is not None else _inclusive_days(payload.start_date, payload.end_date)
    req = LeaveRequest(
        employee_id=payload.employee_id,
        leave_type_id=payload.leave_type_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        days=days,
        reason=payload.reason,
        status="Pending",
        requested_by=current.id,
    )
    db.add(req)
    await db.commit()
    await db.refresh(req)
    return await _request_row(db, req.id)


async def _taken_pending(db: DbSession, employee_id, leave_type_id, year: int) -> tuple[int, int]:
    """Approved and pending days for an employee+type in a calendar year."""
    start, end = date(year, 1, 1), date(year, 12, 31)
    rows = (
        await db.scalars(
            select(LeaveRequest).where(
                LeaveRequest.employee_id == employee_id,
                LeaveRequest.leave_type_id == leave_type_id,
                LeaveRequest.start_date >= start,
                LeaveRequest.start_date <= end,
                LeaveRequest.status.in_(["Approved", "Pending"]),
            )
        )
    ).all()
    taken = sum(r.days for r in rows if r.status == "Approved")
    pending = sum(r.days for r in rows if r.status == "Pending")
    return taken, pending


@requests_router.post("/requests/{req_id}/approve", response_model=LeaveRequestRead)
async def approve_request(
    req_id: uuid.UUID,
    payload: LeaveReview,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("hr.manage"))],
) -> LeaveRequestRead:
    req = await db.get(LeaveRequest, req_id)
    if req is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave request not found")
    if req.status != "Pending":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only a pending request can be approved")
    lt = await db.get(LeaveType, req.leave_type_id)
    # Enforce entitlement for paid types — can't overdraw holiday.
    if lt and lt.is_paid and lt.default_days_per_year > 0:
        taken, _ = await _taken_pending(db, req.employee_id, req.leave_type_id, req.start_date.year)
        if taken + req.days > lt.default_days_per_year:
            remaining = lt.default_days_per_year - taken
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Over entitlement: {remaining} {lt.name} day(s) left, request is {req.days}. "
                f"Reduce the days or use unpaid leave for the excess.",
            )
    req.status = "Approved"
    req.reviewed_by = current.id
    req.reviewed_at = datetime.now(timezone.utc)
    req.review_note = payload.review_note
    await db.commit()
    return await _request_row(db, req.id)


@requests_router.post("/requests/{req_id}/decline", response_model=LeaveRequestRead)
async def decline_request(
    req_id: uuid.UUID,
    payload: LeaveReview,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("hr.manage"))],
) -> LeaveRequestRead:
    req = await db.get(LeaveRequest, req_id)
    if req is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave request not found")
    if req.status != "Pending":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only a pending request can be declined")
    req.status = "Declined"
    req.reviewed_by = current.id
    req.reviewed_at = datetime.now(timezone.utc)
    req.review_note = payload.review_note
    await db.commit()
    return await _request_row(db, req.id)


@requests_router.post("/requests/{req_id}/cancel", response_model=LeaveRequestRead)
async def cancel_request(
    req_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
) -> LeaveRequestRead:
    req = await db.get(LeaveRequest, req_id)
    if req is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave request not found")
    if req.status not in ("Pending", "Approved"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This request can't be cancelled")
    req.status = "Cancelled"
    await db.commit()
    return await _request_row(db, req.id)


@requests_router.get("/balance", response_model=list[LeaveBalanceRow])
async def leave_balance(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
    employee_id: uuid.UUID,
    year: int | None = None,
) -> list[LeaveBalanceRow]:
    yr = year or date.today().year
    types = (await db.scalars(select(LeaveType).where(LeaveType.is_active.is_(True)).order_by(LeaveType.name))).all()
    out: list[LeaveBalanceRow] = []
    for lt in types:
        taken, pending = await _taken_pending(db, employee_id, lt.id, yr)
        out.append(LeaveBalanceRow(
            leave_type_id=lt.id,
            leave_type_name=lt.name,
            is_paid=lt.is_paid,
            entitlement_days=lt.default_days_per_year,
            taken_days=taken,
            pending_days=pending,
            remaining_days=lt.default_days_per_year - taken,
        ))
    return out