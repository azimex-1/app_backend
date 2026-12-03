"""Payroll computation.

The whole engine in one place. For each active employee in a run's period:

    basic + allowances  −  absence deductions  −  advance repayment  =  net

Day rate for absences = monthly salary / 26 (the shop's rule). Numbers are
snapshotted onto the payslip and its lines, so a slip never changes afterward.
Commission / profit-share is intentionally left out for now (needs sales data).
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.advance import EmployeeAdvance
from app.models.attendance import AttendanceRecord
from app.models.contract import Contract
from app.models.employee import Employee
from app.models.payroll import AdvanceRepayment, PayrollRun, Payslip, PayslipLine

MONTHLY_DIVISOR = 26
WEEKLY_DIVISOR = 6


def _component_amount(component_type: str, amount_minor: int, rate_bps: int, base_minor: int) -> int:
    """Resolve an allowance/deduction line to money. Commission is skipped (0)."""
    if component_type in ("allowance_fixed", "deduction_fixed"):
        return amount_minor
    if component_type == "allowance_percent":
        return round(base_minor * rate_bps / 10000)
    # commission_percent -> deferred (needs sales); contributes nothing for now
    return 0


async def _active_contract(db: AsyncSession, employee_id: uuid.UUID, as_of) -> Contract | None:
    return (
        await db.scalars(
            select(Contract)
            .where(
                Contract.employee_id == employee_id,
                Contract.status == "Active",
                Contract.start_date <= as_of,
            )
            .order_by(Contract.start_date.desc())
            .options(selectinload(Contract.components))
            .limit(1)
        )
    ).first()


async def _attendance_counts(db: AsyncSession, employee_id, start, end) -> dict[str, int]:
    rows = (
        await db.scalars(
            select(AttendanceRecord).where(
                AttendanceRecord.employee_id == employee_id,
                AttendanceRecord.att_date >= start,
                AttendanceRecord.att_date <= end,
            )
        )
    ).all()
    counts = {"Present": 0, "Absent": 0, "Half-day": 0, "Leave": 0, "Holiday": 0}
    for r in rows:
        if r.status in counts:
            counts[r.status] += 1
    return counts


def recompute_payslip(payslip: Payslip) -> None:
    """Re-derive totals from the lines. Net never goes below zero."""
    gross = sum(l.amount_minor for l in payslip.lines if l.kind == "earning")
    deduction = sum(l.amount_minor for l in payslip.lines if l.kind == "deduction")
    advance = sum(l.amount_minor for l in payslip.lines if l.source == "loan")
    payslip.gross_minor = gross
    payslip.deduction_minor = deduction
    payslip.advance_recovered_minor = advance
    payslip.net_minor = max(0, gross - deduction)


async def build_payslip(db: AsyncSession, run: PayrollRun, employee: Employee) -> Payslip:
    """Create (unsaved) a draft payslip for one employee against the run."""
    contract = await _active_contract(db, employee.id, run.period_end)
    base = contract.base_salary_minor if contract else 0
    freq = contract.pay_frequency if contract else "Monthly"
    counts = await _attendance_counts(db, employee.id, run.period_start, run.period_end)

    payslip = Payslip(
        payroll_run_id=run.id,
        employee_id=employee.id,
        employee_name=employee.name,
        base_salary_minor=base,
        pay_frequency=freq,
        days_present=counts["Present"],
        days_absent=counts["Absent"],
        half_days=counts["Half-day"],
        days_leave=counts["Leave"],
        days_holiday=counts["Holiday"],
        status="draft",
        note=None if contract else "No active contract",
    )
    lines: list[PayslipLine] = []

    absent_equiv = counts["Absent"] + 0.5 * counts["Half-day"]

    if freq == "Daily":
        # Pay only for days worked; nothing to deduct.
        worked = counts["Present"] + 0.5 * counts["Half-day"]
        gross_base = round(base * worked)
        lines.append(PayslipLine(kind="earning", source="base",
                                 label=f"Daily wage ({worked:g} days)", amount_minor=gross_base))
    else:
        divisor = MONTHLY_DIVISOR if freq == "Monthly" else WEEKLY_DIVISOR
        lines.append(PayslipLine(kind="earning", source="base", label="Basic salary", amount_minor=base))
        if absent_equiv > 0 and base > 0:
            day_rate = round(base / divisor)
            lines.append(PayslipLine(
                kind="deduction", source="absence",
                label=f"Absences ({absent_equiv:g}d @ salary/{divisor})",
                amount_minor=round(day_rate * absent_equiv),
            ))

    # Allowances & standing deductions from the contract
    if contract:
        for c in contract.components:
            amt = _component_amount(c.component_type, c.amount_minor, c.rate_bps, base)
            if amt <= 0:
                continue
            if c.component_type.startswith("allowance"):
                lines.append(PayslipLine(kind="earning", source="allowance", label=c.name, amount_minor=amt))
            elif c.component_type.startswith("deduction"):
                lines.append(PayslipLine(kind="deduction", source="other", label=c.name, amount_minor=amt))

    # Earnings − non-advance deductions, before advance recovery
    gross = sum(l.amount_minor for l in lines if l.kind == "earning")
    ded_before = sum(l.amount_minor for l in lines if l.kind == "deduction")
    pre_net = gross - ded_before

    # Advance recovery — never pushes net below zero (so nobody repays more than earned)
    advances = (
        await db.scalars(
            select(EmployeeAdvance)
            .where(
                EmployeeAdvance.employee_id == employee.id,
                EmployeeAdvance.status == "Active",
                EmployeeAdvance.balance_minor > 0,
            )
            .order_by(EmployeeAdvance.date_issued)
        )
    ).all()
    planned = 0
    for a in advances:
        step = a.repayment_per_period_minor if a.repayment_per_period_minor > 0 else a.balance_minor
        planned += min(step, a.balance_minor)
    recover = min(planned, max(0, pre_net))
    if recover > 0:
        lines.append(PayslipLine(kind="deduction", source="loan", label="Advance repayment", amount_minor=recover))

    payslip.carried_balance_minor = planned - recover  # rolls into next run
    payslip.lines = lines
    recompute_payslip(payslip)
    return payslip


async def generate_run(db: AsyncSession, run: PayrollRun) -> None:
    """Draft a payslip for every active (non-archived) employee."""
    employees = (
        await db.scalars(
            select(Employee).where(Employee.is_archived.is_(False)).order_by(Employee.name)
        )
    ).all()
    for emp in employees:
        db.add(await build_payslip(db, run, emp))


async def finalize_run(db: AsyncSession, run: PayrollRun) -> None:
    """Lock payslips and recover advances. Distributes each payslip's advance
    recovery across that employee's active advances (oldest first)."""
    payslips = (
        await db.scalars(
            select(Payslip).where(Payslip.payroll_run_id == run.id).options(selectinload(Payslip.lines))
        )
    ).all()
    for ps in payslips:
        to_recover = ps.advance_recovered_minor
        if to_recover > 0:
            advances = (
                await db.scalars(
                    select(EmployeeAdvance)
                    .where(
                        EmployeeAdvance.employee_id == ps.employee_id,
                        EmployeeAdvance.status == "Active",
                        EmployeeAdvance.balance_minor > 0,
                    )
                    .order_by(EmployeeAdvance.date_issued)
                )
            ).all()
            for a in advances:
                if to_recover <= 0:
                    break
                take = min(to_recover, a.balance_minor)
                a.balance_minor -= take
                if a.balance_minor == 0:
                    a.status = "Settled"
                db.add(AdvanceRepayment(advance_id=a.id, payslip_id=ps.id, amount_minor=take))
                to_recover -= take
        ps.status = "finalized"
    run.status = "finalized"