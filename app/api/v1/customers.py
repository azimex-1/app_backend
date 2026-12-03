import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select

from app.api.deps import DbSession, require_permission
from app.models.customer import Customer, CustomerLedgerEntry
from app.models.receipt import Receipt
from app.models.vehicle import Vehicle
from app.schemas.customer import (
    CustomerCreate,
    CustomerOverview,
    CustomerRead,
    CustomerSummary,
    CustomerUpdate,
)

router = APIRouter()

INACTIVE_DAYS = 90


async def _balance_minor(db: DbSession, customer_id: uuid.UUID) -> int:
    total = await db.scalar(
        select(
            func.coalesce(func.sum(CustomerLedgerEntry.debit_minor - CustomerLedgerEntry.credit_minor), 0)
        ).where(CustomerLedgerEntry.customer_id == customer_id)
    )
    return int(total or 0)


@router.get("/overview", response_model=CustomerOverview)
async def customers_overview(
    db: DbSession,
    _=Depends(require_permission("customers.view")),
) -> CustomerOverview:
    customers = list(
        (await db.scalars(select(Customer).where(Customer.is_archived.is_(False)))).all()
    )
    balances = {
        cid: int(b or 0)
        for cid, b in (
            await db.execute(
                select(
                    CustomerLedgerEntry.customer_id,
                    func.coalesce(func.sum(CustomerLedgerEntry.debit_minor - CustomerLedgerEntry.credit_minor), 0),
                ).group_by(CustomerLedgerEntry.customer_id)
            )
        ).all()
    }

    outstanding = 0
    accounts_with_balance = 0
    needs_attention = 0
    for c in customers:
        bal = balances.get(c.id, 0)
        if bal > 0:
            outstanding += bal
            accounts_with_balance += 1
        over_limit = c.credit_enabled and c.credit_limit_minor > 0 and bal > c.credit_limit_minor
        if over_limit or c.credit_hold_reason or c.status == "Credit Hold":
            needs_attention += 1

    month_start = date.today().replace(day=1)
    active = await db.scalar(
        select(func.count(func.distinct(Receipt.customer_id))).where(
            Receipt.customer_id.is_not(None),
            Receipt.status == "completed",
            Receipt.created_at >= datetime(month_start.year, month_start.month, 1, tzinfo=timezone.utc),
        )
    )

    return CustomerOverview(
        total_customers=len(customers),
        outstanding_credit_minor=outstanding,
        accounts_with_balance=accounts_with_balance,
        needs_attention=needs_attention,
        active_this_month=int(active or 0),
    )


@router.get("", response_model=list[CustomerRead])
async def list_customers(
    db: DbSession,
    _=Depends(require_permission("customers.view")),
    q: str | None = None,
    customer_type: str | None = None,
    status: str | None = None,
    credit_only: bool = False,
    has_balance: bool = False,
    inactive: bool = False,
    sort: str = "name",  # name | outstanding | lifetime | recent
    include_archived: bool = False,
) -> list[Customer]:
    balance_sub = (
        select(
            CustomerLedgerEntry.customer_id.label("cid"),
            func.coalesce(func.sum(CustomerLedgerEntry.debit_minor - CustomerLedgerEntry.credit_minor), 0).label("bal"),
        )
        .group_by(CustomerLedgerEntry.customer_id)
        .subquery()
    )
    sales_sub = (
        select(
            Receipt.customer_id.label("cid"),
            func.coalesce(func.sum(Receipt.total_minor), 0).label("lifetime"),
            func.max(Receipt.created_at).label("last_at"),
        )
        .where(Receipt.status == "completed", Receipt.customer_id.is_not(None))
        .group_by(Receipt.customer_id)
        .subquery()
    )

    bal = func.coalesce(balance_sub.c.bal, 0)
    lifetime = func.coalesce(sales_sub.c.lifetime, 0)
    last_at = sales_sub.c.last_at

    stmt = (
        select(Customer, bal, lifetime, last_at)
        .outerjoin(balance_sub, balance_sub.c.cid == Customer.id)
        .outerjoin(sales_sub, sales_sub.c.cid == Customer.id)
    )
    if not include_archived:
        stmt = stmt.where(Customer.is_archived.is_(False))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(
            Customer.name.ilike(like),
            Customer.phone.ilike(like),
            Customer.customer_code.ilike(like),
            Customer.contact_person.ilike(like),
            Customer.tax_number.ilike(like),
            Customer.id.in_(select(Vehicle.customer_id).where(Vehicle.registration.ilike(like))),
        ))
    if customer_type:
        stmt = stmt.where(Customer.customer_type == customer_type)
    if status:
        stmt = stmt.where(Customer.status == status)
    if credit_only:
        stmt = stmt.where(Customer.credit_enabled.is_(True))
    if has_balance:
        stmt = stmt.where(bal > 0)
    if inactive:
        cutoff = datetime.now(timezone.utc) - timedelta(days=INACTIVE_DAYS)
        stmt = stmt.where(or_(last_at.is_(None), last_at < cutoff))

    if sort == "outstanding":
        stmt = stmt.order_by(bal.desc())
    elif sort == "lifetime":
        stmt = stmt.order_by(lifetime.desc())
    elif sort == "recent":
        stmt = stmt.order_by(last_at.desc().nullslast())
    else:
        stmt = stmt.order_by(Customer.name)

    rows = (await db.execute(stmt)).all()
    out: list[Customer] = []
    for customer, balance, life, last in rows:
        customer.balance_minor = int(balance or 0)
        customer.lifetime_purchases_minor = int(life or 0)
        customer.last_purchase_at = last
        out.append(customer)
    return out


@router.post("", response_model=CustomerRead, status_code=status.HTTP_201_CREATED)
async def create_customer(payload: CustomerCreate, db: DbSession, _=Depends(require_permission("customers.manage"))) -> Customer:
    customer = Customer(**payload.model_dump())
    db.add(customer)
    await db.commit()
    await db.refresh(customer)
    return customer


@router.get("/{customer_id}/summary", response_model=CustomerSummary)
async def customer_summary(
    customer_id: uuid.UUID, db: DbSession, _=Depends(require_permission("customers.view"))
) -> CustomerSummary:
    customer = await db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")

    # Purchases (from receipts)
    prow = (
        await db.execute(
            select(
                func.coalesce(func.sum(Receipt.total_minor), 0),
                func.count(Receipt.id),
                func.min(Receipt.created_at),
                func.max(Receipt.created_at),
            ).where(Receipt.customer_id == customer_id, Receipt.status == "completed")
        )
    ).one()
    total_purchases, receipt_count, first_at, last_purchase_at = (
        int(prow[0] or 0), int(prow[1] or 0), prow[2], prow[3],
    )

    # Payments (from the ledger)
    pay = (
        await db.execute(
            select(
                func.coalesce(func.sum(CustomerLedgerEntry.credit_minor), 0),
                func.max(CustomerLedgerEntry.entry_date),
            ).where(
                CustomerLedgerEntry.customer_id == customer_id,
                CustomerLedgerEntry.entry_type == "payment",
            )
        )
    ).one()
    total_payments, last_payment_at = int(pay[0] or 0), pay[1]

    outstanding = await _balance_minor(db, customer_id)
    available = (customer.credit_limit_minor - outstanding) if customer.credit_enabled else None

    # Average monthly spend over the active window (at least one month).
    months = 1
    if first_at is not None:
        delta = datetime.now(timezone.utc) - first_at
        months = max(1, round(delta.days / 30))
    avg_monthly = round(total_purchases / months)

    return CustomerSummary(
        outstanding_minor=outstanding,
        available_credit_minor=available,
        total_purchases_minor=total_purchases,
        total_payments_minor=total_payments,
        avg_monthly_minor=avg_monthly,
        receipt_count=receipt_count,
        last_purchase_at=last_purchase_at,
        last_payment_at=last_payment_at,
    )


@router.get("/{customer_id}", response_model=CustomerRead)
async def get_customer(customer_id: uuid.UUID, db: DbSession, _=Depends(require_permission("customers.view"))) -> Customer:
    customer = await db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    customer.balance_minor = await _balance_minor(db, customer_id)
    row = (
        await db.execute(
            select(func.coalesce(func.sum(Receipt.total_minor), 0), func.max(Receipt.created_at)).where(
                Receipt.customer_id == customer_id, Receipt.status == "completed"
            )
        )
    ).one()
    customer.lifetime_purchases_minor = int(row[0] or 0)
    customer.last_purchase_at = row[1]
    return customer


@router.put("/{customer_id}", response_model=CustomerRead)
async def update_customer(customer_id: uuid.UUID, payload: CustomerUpdate, db: DbSession, _=Depends(require_permission("customers.manage"))) -> Customer:
    customer = await db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(customer, field, value)
    await db.commit()
    await db.refresh(customer)
    return customer