from datetime import date, datetime, time, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.deps import DbSession, require_permission
from app.models.product import Product
from app.models.receipt import Receipt, ReceiptItem
from app.models.user import User
from app.schemas.report import DashboardStats, LowStockItem, TopSeller

router = APIRouter()

_COMPLETED = "completed"


def _today_start() -> datetime:
    return datetime.combine(date.today(), time.min)


def _month_start() -> datetime:
    return datetime.combine(date.today().replace(day=1), time.min)


@router.get("/dashboard", response_model=DashboardStats)
async def dashboard(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("reports.view"))],
) -> DashboardStats:
    today = _today_start()
    month = _month_start()

    async def _revenue(since: datetime) -> int:
        return int(
            await db.scalar(
                select(func.coalesce(func.sum(Receipt.total_minor), 0)).where(
                    Receipt.status == _COMPLETED, Receipt.created_at >= since
                )
            )
            or 0
        )

    async def _count(since: datetime) -> int:
        return int(
            await db.scalar(
                select(func.count(Receipt.id)).where(
                    Receipt.status == _COMPLETED, Receipt.created_at >= since
                )
            )
            or 0
        )

    # Month profit = item revenue − COGS (current cost), over items that still map to a product.
    item_revenue = int(
        await db.scalar(
            select(func.coalesce(func.sum(ReceiptItem.line_total_minor), 0))
            .select_from(ReceiptItem)
            .join(Receipt, Receipt.id == ReceiptItem.receipt_id)
            .join(Product, Product.id == ReceiptItem.product_id)
            .where(Receipt.status == _COMPLETED, Receipt.created_at >= month)
        )
        or 0
    )
    cogs = int(
        await db.scalar(
            select(
                func.coalesce(
                    func.sum(ReceiptItem.quantity * func.coalesce(Product.cost_price_minor, 0)), 0
                )
            )
            .select_from(ReceiptItem)
            .join(Receipt, Receipt.id == ReceiptItem.receipt_id)
            .join(Product, Product.id == ReceiptItem.product_id)
            .where(Receipt.status == _COMPLETED, Receipt.created_at >= month)
        )
        or 0
    )

    low_stock_count = int(
        await db.scalar(
            select(func.count(Product.id)).where(
                Product.track_stock.is_(True),
                Product.quantity <= Product.reorder_level,
            )
        )
        or 0
    )
    stock_value = int(
        await db.scalar(
            select(
                func.coalesce(
                    func.sum(Product.quantity * func.coalesce(Product.cost_price_minor, 0)), 0
                )
            ).where(Product.track_stock.is_(True))
        )
        or 0
    )

    return DashboardStats(
        today_revenue_minor=await _revenue(today),
        today_sales_count=await _count(today),
        month_revenue_minor=await _revenue(month),
        month_sales_count=await _count(month),
        month_gross_profit_minor=item_revenue - cogs,
        low_stock_count=low_stock_count,
        stock_value_minor=stock_value,
    )


@router.get("/low-stock", response_model=list[LowStockItem])
async def low_stock(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("reports.view"))],
) -> list[LowStockItem]:
    rows = (
        await db.scalars(
            select(Product)
            .where(Product.track_stock.is_(True), Product.quantity <= Product.reorder_level)
            .order_by(Product.quantity)
        )
    ).all()
    return [
        LowStockItem(
            product_id=p.id, name=p.name, sku=p.sku, quantity=p.quantity, reorder_level=p.reorder_level
        )
        for p in rows
    ]


@router.get("/top-sellers", response_model=list[TopSeller])
async def top_sellers(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("reports.view"))],
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=10, ge=1, le=50),
) -> list[TopSeller]:
    since = datetime.combine(date.today() - timedelta(days=days - 1), time.min)
    stmt = (
        select(
            ReceiptItem.product_id,
            func.max(ReceiptItem.product_name).label("name"),
            func.max(ReceiptItem.sku).label("sku"),
            func.sum(ReceiptItem.quantity).label("qty"),
            func.sum(ReceiptItem.line_total_minor).label("revenue"),
        )
        .join(Receipt, Receipt.id == ReceiptItem.receipt_id)
        .where(Receipt.status == _COMPLETED, Receipt.created_at >= since)
        .group_by(ReceiptItem.product_id)
        .order_by(func.sum(ReceiptItem.quantity).desc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    return [
        TopSeller(
            product_id=pid,
            name=name,
            sku=sku,
            quantity_sold=int(qty or 0),
            revenue_minor=int(revenue or 0),
        )
        for (pid, name, sku, qty, revenue) in rows
    ]