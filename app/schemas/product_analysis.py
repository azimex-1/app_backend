from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel


class SalePoint(BaseModel):
    date: datetime
    quantity: int
    amount_minor: int


class PurchasePoint(BaseModel):
    date: date | None
    supplier_name: str | None
    quantity: int
    unit_cost_minor: int
    status: str


class ProductAnalysis(BaseModel):
    sales_90d_units: int
    sales_90d_revenue_minor: int
    sales_90d_orders: int
    recent_sales: list[SalePoint]
    recent_purchases: list[PurchasePoint]