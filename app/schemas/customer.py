import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    customer_code: str | None = Field(default=None, max_length=40)
    customer_type: str | None = Field(default=None, max_length=60)
    contact_person: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=60)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    tax_number: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=2000)
    status: str = Field(default="Active", max_length=30)
    credit_enabled: bool = False
    credit_limit_minor: int = Field(default=0, ge=0)
    payment_terms: str | None = Field(default=None, max_length=30)
    credit_hold_reason: str | None = Field(default=None, max_length=500)
    default_discount_bps: int = Field(default=0, ge=0, le=10000)


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    customer_code: str | None = Field(default=None, max_length=40)
    customer_type: str | None = Field(default=None, max_length=60)
    contact_person: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=60)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    tax_number: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=2000)
    status: str | None = Field(default=None, max_length=30)
    is_archived: bool | None = None
    credit_enabled: bool | None = None
    credit_limit_minor: int | None = Field(default=None, ge=0)
    payment_terms: str | None = Field(default=None, max_length=30)
    credit_hold_reason: str | None = Field(default=None, max_length=500)
    default_discount_bps: int | None = Field(default=None, ge=0, le=10000)


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    customer_code: str | None = None
    customer_type: str | None
    contact_person: str | None
    phone: str | None
    email: str | None
    address: str | None
    tax_number: str | None
    notes: str | None
    status: str
    is_archived: bool
    credit_enabled: bool
    credit_limit_minor: int
    payment_terms: str | None
    credit_hold_reason: str | None
    default_discount_bps: int = 0
    # Current balance owed (derived from the ledger); populated on detail reads.
    balance_minor: int | None = None
    # Directory enrichment (populated on list reads).
    lifetime_purchases_minor: int | None = None
    last_purchase_at: datetime | None = None
    created_at: datetime


class CustomerOverview(BaseModel):
    """Command-center metrics for the Customers landing page."""
    total_customers: int
    outstanding_credit_minor: int       # sum of positive balances across accounts
    accounts_with_balance: int          # how many owe money
    needs_attention: int                # over credit limit or on credit hold
    active_this_month: int              # purchased this calendar month


class CustomerSummary(BaseModel):
    """360° stats for a single customer's Overview tab."""
    outstanding_minor: int
    available_credit_minor: int | None  # null if not on credit
    total_purchases_minor: int
    total_payments_minor: int
    avg_monthly_minor: int
    receipt_count: int
    last_purchase_at: datetime | None   # from receipts (timestamp)
    last_payment_at: date | None        # ledger entry_date is a date, not a datetime