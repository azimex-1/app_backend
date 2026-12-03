from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.deps import DbSession, require_permission
from app.models.advance import EmployeeAdvance
from app.models.contract import Contract
from app.models.employee import Employee
from app.models.hr_document import HrDocument
from app.models.payroll import PayrollRun, Payslip
from app.models.user import User

router = APIRouter()


class LatestRun(BaseModel):
    id: str
    period_start: date
    period_end: date
    status: str
    total_net_minor: int


class HrOverview(BaseModel):
    active_headcount: int
    advances_outstanding_minor: int
    active_advances_count: int
    documents_expiring_30d: int
    contracts_ending_30d: int
    latest_run: LatestRun | None = None


@router.get("/overview", response_model=HrOverview)
async def hr_overview(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
) -> HrOverview:
    today = date.today()
    soon = today + timedelta(days=30)

    headcount = await db.scalar(
        select(func.count(Employee.id)).where(Employee.is_archived.is_(False))
    )

    adv_row = (
        await db.execute(
            select(
                func.coalesce(func.sum(EmployeeAdvance.balance_minor), 0),
                func.count(EmployeeAdvance.id),
            ).where(EmployeeAdvance.status == "Active", EmployeeAdvance.balance_minor > 0)
        )
    ).one()

    docs_expiring = await db.scalar(
        select(func.count(HrDocument.id)).where(
            HrDocument.expiry_date.is_not(None),
            HrDocument.expiry_date >= today,
            HrDocument.expiry_date <= soon,
        )
    )

    contracts_ending = await db.scalar(
        select(func.count(Contract.id)).where(
            Contract.status == "Active",
            Contract.end_date.is_not(None),
            Contract.end_date >= today,
            Contract.end_date <= soon,
        )
    )

    run = (await db.scalars(select(PayrollRun).order_by(PayrollRun.period_start.desc()).limit(1))).first()
    latest = None
    if run is not None:
        net = await db.scalar(
            select(func.coalesce(func.sum(Payslip.net_minor), 0)).where(Payslip.payroll_run_id == run.id)
        )
        latest = LatestRun(
            id=str(run.id),
            period_start=run.period_start,
            period_end=run.period_end,
            status=run.status,
            total_net_minor=int(net or 0),
        )

    return HrOverview(
        active_headcount=int(headcount or 0),
        advances_outstanding_minor=int(adv_row[0]),
        active_advances_count=int(adv_row[1]),
        documents_expiring_30d=int(docs_expiring or 0),
        contracts_ending_30d=int(contracts_ending or 0),
        latest_run=latest,
    )