import uuid

from pydantic import BaseModel


class DashboardStats(BaseModel):
    today_revenue_minor: int
    today_sales_count: int
    month_revenue_minor: int
    month_sales_count: int
    month_gross_profit_minor: int  # item revenue − cost of goods sold (current cost)
    low_stock_count: int
    stock_value_minor: int  # qty on hand × cost


class LowStockItem(BaseModel):
    product_id: uuid.UUID
    name: str
    sku: str
    quantity: int
    reorder_level: int


class TopSeller(BaseModel):
    product_id: uuid.UUID | None = None
    name: str
    sku: str
    quantity_sold: int
    revenue_minor: int