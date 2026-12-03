import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api.deps import DbSession, require_permission
from app.models.attendance import AttendanceRecord
from app.models.employee import Employee
from app.models.user import User
from app.schemas.attendance import (
    AttendanceBulkWrite,
    AttendanceRead,
    AttendanceSummaryRow,
)

router = APIRouter()

_STATUS_KEYS = {
    "Present": "present",
    "Absent": "absent",
    "Half-day": "half_day",
    "Leave": "leave",
    "Holiday": "holiday",
}


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return start, end


@router.get("", response_model=list[AttendanceRead])
async def list_attendance(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
    att_date: date = Query(...),
) -> list[AttendanceRead]:
    """All attendance rows marked on a given day, with employee names."""
    rows = (
        await db.execute(
            select(AttendanceRecord, Employee.name)
            .join(Employee, Employee.id == AttendanceRecord.employee_id)
            .where(AttendanceRecord.att_date == att_date)
            .order_by(Employee.name)
        )
    ).all()
    out: list[AttendanceRead] = []
    for rec, name in rows:
        data = AttendanceRead.model_validate(rec)
        data.employee_name = name
        out.append(data)
    return out


@router.post("/bulk", response_model=list[AttendanceRead])
async def save_attendance_bulk(
    payload: AttendanceBulkWrite,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("hr.manage"))],
) -> list[AttendanceRead]:
    """Upsert a day's attendance. One row per (employee, date): existing marks
    are updated, new ones inserted."""
    existing = {
        rec.employee_id: rec
        for rec in (
            await db.scalars(
                select(AttendanceRecord).where(
                    AttendanceRecord.att_date == payload.att_date
                )
            )
        ).all()
    }
    for entry in payload.entries:
        rec = existing.get(entry.employee_id)
        if rec is None:
            rec = AttendanceRecord(
                employee_id=entry.employee_id,
                att_date=payload.att_date,
                created_by=current.id,
            )
            db.add(rec)
            existing[entry.employee_id] = rec
        rec.status = entry.status
        rec.check_in = entry.check_in
        rec.check_out = entry.check_out
        rec.note = entry.note
    await db.commit()

    # Return the saved day, with names.
    rows = (
        await db.execute(
            select(AttendanceRecord, Employee.name)
            .join(Employee, Employee.id == AttendanceRecord.employee_id)
            .where(AttendanceRecord.att_date == payload.att_date)
            .order_by(Employee.name)
        )
    ).all()
    out: list[AttendanceRead] = []
    for rec, name in rows:
        data = AttendanceRead.model_validate(rec)
        data.employee_name = name
        out.append(data)
    return out


@router.get("/summary", response_model=list[AttendanceSummaryRow])
async def attendance_summary(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
) -> list[AttendanceSummaryRow]:
    """Per-employee status counts for a month — payroll reads this to work out
    unpaid absences. Includes every non-archived employee, even with no marks."""
    start, end = _month_bounds(year, month)

    employees = (
        await db.execute(
            select(Employee.id, Employee.name)
            .where(Employee.is_archived.is_(False))
            .order_by(Employee.name)
        )
    ).all()
    summary = {
        emp_id: AttendanceSummaryRow(employee_id=emp_id, employee_name=name)
        for emp_id, name in employees
    }

    records = (
        await db.scalars(
            select(AttendanceRecord).where(
                AttendanceRecord.att_date >= start,
                AttendanceRecord.att_date < end,
            )
        )
    ).all()
    for rec in records:
        row = summary.get(rec.employee_id)
        if row is None:
            continue  # archived employee with old marks — skip
        key = _STATUS_KEYS.get(rec.status)
        if key:
            setattr(row, key, getattr(row, key) + 1)
            row.total_marked += 1

    return list(summary.values())