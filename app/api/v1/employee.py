import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import selectinload

from app.api.deps import DbSession, require_permission
from app.models.branch import Branch
from app.models.contract import CompensationComponent, Contract
from app.models.department import Department
from app.models.employee import Employee
from app.models.position import Position
from app.models.role import Role
from app.models.user import User
from app.schemas.contract import ContractRead, ContractWrite
from app.schemas.employee import EmployeeRead, EmployeeWrite

router = APIRouter()
contracts_router = APIRouter()


# ── helpers ──

async def _active_contract(db: DbSession, employee_id: uuid.UUID) -> Contract | None:
    return (
        await db.scalars(
            select(Contract)
            .where(Contract.employee_id == employee_id, Contract.status == "Active")
            .order_by(Contract.start_date.desc())
            .options(selectinload(Contract.components))
            .limit(1)
        )
    ).first()


async def _read_one(db: DbSession, employee_id: uuid.UUID) -> EmployeeRead:
    row = (
        await db.execute(
            select(Employee, Department.name, Position.name, Branch.name, Role.name)
            .outerjoin(Department, Department.id == Employee.department_id)
            .outerjoin(Position, Position.id == Employee.position_id)
            .outerjoin(Branch, Branch.id == Employee.branch_id)
            .outerjoin(Role, Role.id == Employee.role_id)
            .where(Employee.id == employee_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    emp, dept_name, pos_name, branch_name, role_name = row
    data = EmployeeRead.model_validate(emp)
    data.department_name = dept_name
    data.position_name = pos_name
    data.branch_name = branch_name
    data.role_name = role_name
    active = await _active_contract(db, employee_id)
    if active is not None:
        data.active_contract = ContractRead.model_validate(active)
    return data


def _build_contract(employee_id: uuid.UUID, payload: ContractWrite, created_by: uuid.UUID | None) -> Contract:
    contract = Contract(
        employee_id=employee_id,
        contract_type=payload.contract_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
        base_salary_minor=payload.base_salary_minor,
        pay_frequency=payload.pay_frequency,
        currency=payload.currency,
        terms=payload.terms,
        status="Active",
        created_by=created_by,
    )
    contract.components = [
        CompensationComponent(
            name=c.name,
            component_type=c.component_type,
            amount_minor=c.amount_minor,
            rate_bps=c.rate_bps,
            taxable=c.taxable,
            note=c.note,
        )
        for c in payload.components
    ]
    return contract


# ── Employees ──

@router.get("", response_model=list[EmployeeRead])
async def list_employees(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
    q: str | None = None,
    include_archived: bool = False,
) -> list[EmployeeRead]:
    stmt = (
        select(Employee, Department.name, Position.name, Branch.name, Role.name)
        .outerjoin(Department, Department.id == Employee.department_id)
        .outerjoin(Position, Position.id == Employee.position_id)
        .outerjoin(Branch, Branch.id == Employee.branch_id)
        .outerjoin(Role, Role.id == Employee.role_id)
        .order_by(Employee.name)
    )
    if not include_archived:
        stmt = stmt.where(Employee.is_archived.is_(False))
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Employee.name.ilike(like),
                Employee.phone.ilike(like),
                Employee.email.ilike(like),
                Employee.employee_code.ilike(like),
            )
        )
    rows = (await db.execute(stmt)).all()
    out: list[EmployeeRead] = []
    for emp, dept_name, pos_name, branch_name, role_name in rows:
        data = EmployeeRead.model_validate(emp)
        data.department_name = dept_name
        data.position_name = pos_name
        data.branch_name = branch_name
        data.role_name = role_name
        out.append(data)
    return out


@router.get("/{employee_id}", response_model=EmployeeRead)
async def get_employee(
    employee_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
) -> EmployeeRead:
    return await _read_one(db, employee_id)


@router.post("", response_model=EmployeeRead, status_code=status.HTTP_201_CREATED)
async def create_employee(
    payload: EmployeeWrite,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("hr.manage"))],
) -> EmployeeRead:
    emp_data = payload.model_dump(exclude={"contract", "is_archived"})
    emp = Employee(**emp_data, is_archived=payload.is_archived)
    db.add(emp)
    await db.flush()  # assign emp.id

    if payload.contract is not None:
        db.add(_build_contract(emp.id, payload.contract, current.id))

    await db.commit()
    return await _read_one(db, emp.id)


@router.put("/{employee_id}", response_model=EmployeeRead)
async def update_employee(
    employee_id: uuid.UUID,
    payload: EmployeeWrite,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.manage"))],
) -> EmployeeRead:
    emp = await db.get(Employee, employee_id)
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    # Update master fields only; pay is managed via contracts.
    for k, v in payload.model_dump(exclude={"contract"}).items():
        setattr(emp, k, v)
    await db.commit()
    return await _read_one(db, employee_id)


# ── Contracts (compensation history) ──

@contracts_router.get("/{employee_id}/contracts", response_model=list[ContractRead])
async def list_contracts(
    employee_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
) -> list[Contract]:
    return list(
        (
            await db.scalars(
                select(Contract)
                .where(Contract.employee_id == employee_id)
                .order_by(Contract.start_date.desc())
                .options(selectinload(Contract.components))
            )
        ).all()
    )


@contracts_router.post(
    "/{employee_id}/contracts", response_model=ContractRead, status_code=status.HTTP_201_CREATED
)
async def add_contract(
    employee_id: uuid.UUID,
    payload: ContractWrite,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("hr.manage"))],
) -> Contract:
    """Add a new compensation record (raise, renewal, new commission structure).
    Supersedes the current active contract — the old one is marked Expired."""
    emp = await db.get(Employee, employee_id)
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    # Supersede any currently-active contract.
    await db.execute(
        update(Contract)
        .where(Contract.employee_id == employee_id, Contract.status == "Active")
        .values(status="Expired")
    )
    contract = _build_contract(employee_id, payload, current.id)
    db.add(contract)
    await db.commit()
    # Re-load with components.
    return (
        await db.scalars(
            select(Contract)
            .where(Contract.id == contract.id)
            .options(selectinload(Contract.components))
        )
    ).one()