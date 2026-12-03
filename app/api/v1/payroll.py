import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import DbSession, require_permission
from app.models.payroll import PayrollRun, Payslip, PayslipLine
from app.models.user import User
from app.schemas.payroll import (
    LineCreate,
    MarkPaid,
    PayrollRunCreate,
    PayrollRunDetail,
    PayrollRunRead,
    PayslipRead,
)
from app.services import payroll as payroll_service

runs_router = APIRouter()
payslips_router = APIRouter()


async def _run_totals(db: DbSession, run_id: uuid.UUID) -> tuple[int, int, int]:
    row = (
        await db.execute(
            select(
                func.count(Payslip.id),
                func.coalesce(func.sum(Payslip.gross_minor), 0),
                func.coalesce(func.sum(Payslip.net_minor), 0),
            ).where(Payslip.payroll_run_id == run_id)
        )
    ).one()
    return int(row[0]), int(row[1]), int(row[2])


async def _run_read(db: DbSession, run: PayrollRun) -> PayrollRunRead:
    headcount, gross, net = await _run_totals(db, run.id)
    data = PayrollRunRead.model_validate(run)
    data.headcount = headcount
    data.total_gross_minor = gross
    data.total_net_minor = net
    return data


# ── Runs ──

@runs_router.get("", response_model=list[PayrollRunRead])
async def list_runs(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.payroll"))],
) -> list[PayrollRunRead]:
    runs = (await db.scalars(select(PayrollRun).order_by(PayrollRun.period_start.desc()))).all()
    return [await _run_read(db, r) for r in runs]


@runs_router.post("", response_model=PayrollRunDetail, status_code=status.HTTP_201_CREATED)
async def create_run(
    payload: PayrollRunCreate,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("hr.payroll"))],
) -> PayrollRunDetail:
    if payload.period_end < payload.period_start:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "period_end is before period_start")
    run = PayrollRun(
        period_start=payload.period_start,
        period_end=payload.period_end,
        pay_date=payload.pay_date,
        note=payload.note,
        status="draft",
        created_by=current.id,
    )
    db.add(run)
    await db.flush()
    await payroll_service.generate_run(db, run)
    await db.commit()
    return await _run_detail(db, run.id)


async def _run_detail(db: DbSession, run_id: uuid.UUID) -> PayrollRunDetail:
    run = (
        await db.scalars(
            select(PayrollRun)
            .where(PayrollRun.id == run_id)
            .options(selectinload(PayrollRun.payslips).selectinload(Payslip.lines))
        )
    ).first()
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payroll run not found")
    headcount, gross, net = await _run_totals(db, run.id)
    data = PayrollRunDetail.model_validate(run)
    data.headcount = headcount
    data.total_gross_minor = gross
    data.total_net_minor = net
    data.payslips.sort(key=lambda p: p.employee_name)
    return data


@runs_router.get("/{run_id}", response_model=PayrollRunDetail)
async def get_run(
    run_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.payroll"))],
) -> PayrollRunDetail:
    return await _run_detail(db, run_id)


@runs_router.post("/{run_id}/finalize", response_model=PayrollRunDetail)
async def finalize(
    run_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.payroll"))],
) -> PayrollRunDetail:
    run = await db.get(PayrollRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payroll run not found")
    if run.status != "draft":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only a draft run can be finalized")
    await payroll_service.finalize_run(db, run)
    await db.commit()
    return await _run_detail(db, run_id)


@runs_router.post("/{run_id}/mark-paid", response_model=PayrollRunDetail)
async def mark_paid(
    run_id: uuid.UUID,
    payload: MarkPaid,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.payroll"))],
) -> PayrollRunDetail:
    run = await db.get(PayrollRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payroll run not found")
    if run.status != "finalized":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Finalize the run before marking it paid")
    run.status = "paid"
    run.pay_date = payload.pay_date or run.pay_date or date.today()
    await db.commit()
    return await _run_detail(db, run_id)


@runs_router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_run(
    run_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.payroll"))],
) -> None:
    run = await db.get(PayrollRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payroll run not found")
    if run.status != "draft":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only a draft run can be deleted")
    await db.delete(run)
    await db.commit()


# ── Payslips (review-time adjustments) ──

async def _payslip_with_lines(db: DbSession, payslip_id: uuid.UUID) -> Payslip:
    ps = (
        await db.scalars(
            select(Payslip).where(Payslip.id == payslip_id).options(selectinload(Payslip.lines))
        )
    ).first()
    if ps is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payslip not found")
    return ps


@payslips_router.get("/{payslip_id}", response_model=PayslipRead)
async def get_payslip(
    payslip_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.payroll"))],
) -> Payslip:
    return await _payslip_with_lines(db, payslip_id)


@payslips_router.post("/{payslip_id}/lines", response_model=PayslipRead, status_code=status.HTTP_201_CREATED)
async def add_line(
    payslip_id: uuid.UUID,
    payload: LineCreate,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.payroll"))],
) -> Payslip:
    """Add a manual earning (overtime, bonus) or deduction (fine, breakage) to a
    draft payslip, then recompute the net."""
    if payload.kind not in ("earning", "deduction"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "kind must be earning or deduction")
    ps = await _payslip_with_lines(db, payslip_id)
    if ps.status != "draft":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Payslip is locked (run finalized)")
    ps.lines.append(PayslipLine(
        kind=payload.kind, source=payload.source, label=payload.label,
        amount_minor=payload.amount_minor, is_manual=True,
    ))
    payroll_service.recompute_payslip(ps)
    await db.commit()
    return await _payslip_with_lines(db, payslip_id)


@payslips_router.delete("/{payslip_id}/lines/{line_id}", response_model=PayslipRead)
async def delete_line(
    payslip_id: uuid.UUID,
    line_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.payroll"))],
) -> Payslip:
    ps = await _payslip_with_lines(db, payslip_id)
    if ps.status != "draft":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Payslip is locked (run finalized)")
    line = next((l for l in ps.lines if l.id == line_id), None)
    if line is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Line not found")
    if not line.is_manual:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only manually-added lines can be removed")
    ps.lines.remove(line)
    payroll_service.recompute_payslip(ps)
    await db.commit()
    return await _payslip_with_lines(db, payslip_id)