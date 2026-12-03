from fastapi import APIRouter

from app.api.v1 import (
    advance,
    attendance,
    employee,
    hr_document,
    hr_overview,
    org_structure,
    payroll,
    reports,
    suppliers,
    purchase_orders,
    stock_ledger,
    stock_transfer,
    stock_adjustment,
    stock_count,
    locations,
    leave,
    auth,
    branches,
    organizations,
    permissions,
    product_import,
    products,
    currency_rate,
    saved_ticket,
    pos_session,
    refund,
    customer_ledger,
    customers,
    payment,
    reference,
    receipts,
    roles,
    disciplinary,
    users,
    vehicle,
)

api_router = APIRouter()
api_router.include_router(products.router, prefix="/products", tags=["products"])
api_router.include_router(product_import.router, prefix="/products/import", tags=["product-import"])
api_router.include_router(receipts.router, prefix="/receipts", tags=["receipts"])
api_router.include_router(reference.brands_router, prefix="/brands", tags=["brands"])
api_router.include_router(reference.categories_router, prefix="/categories", tags=["categories"])
api_router.include_router(reference.units_router, prefix="/units", tags=["units"])
api_router.include_router(payment.payment_types_router, prefix="/payment-types", tags=["payment-types"])
api_router.include_router(payment.accounts_router, prefix="/payment-accounts", tags=["payment-accounts"])
api_router.include_router(customers.router, prefix="/customers", tags=["customers"])
api_router.include_router(customer_ledger.router, prefix="/customers", tags=["customer-ledger"])
api_router.include_router(currency_rate.router, prefix="/currency-rates", tags=["currency-rates"])
api_router.include_router(saved_ticket.router, prefix="/saved-tickets", tags=["saved-tickets"])
api_router.include_router(pos_session.router, prefix="/pos-sessions", tags=["pos-sessions"])
api_router.include_router(refund.router, prefix="/receipts", tags=["refunds"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(organizations.router, prefix="/organizations", tags=["organizations"])
api_router.include_router(branches.router, prefix="/branches", tags=["branches"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(roles.router, prefix="/roles", tags=["roles"])
api_router.include_router(permissions.router, prefix="/permissions", tags=["permissions"])
api_router.include_router(locations.router, prefix="/locations", tags=["locations"])
api_router.include_router(locations.item_locations_router, prefix="/products", tags=["item-locations"])
api_router.include_router(stock_count.router, prefix="/stock-counts", tags=["stock-count"])
api_router.include_router(stock_adjustment.router, prefix="/stock-adjustments", tags=["stock-adjustment"])
api_router.include_router(stock_transfer.router, prefix="/stock-transfers", tags=["stock-transfer"])
api_router.include_router(stock_ledger.router, prefix="/stock-movements", tags=["stock-ledger"])
api_router.include_router(suppliers.router, prefix="/suppliers", tags=["suppliers"])
api_router.include_router(purchase_orders.router, prefix="/purchase-orders", tags=["purchase-orders"])
api_router.include_router(reports.router, prefix="/reports", tags=["reports"])
api_router.include_router(employee.router, prefix="/employees", tags=["employees"])
api_router.include_router(employee.contracts_router, prefix="/employees", tags=["contracts"])
api_router.include_router(org_structure.departments_router, prefix="/departments", tags=["departments"])
api_router.include_router(org_structure.positions_router, prefix="/positions", tags=["positions"])
api_router.include_router(attendance.router, prefix="/attendance", tags=["attendance"])
api_router.include_router(advance.router, prefix="/advances", tags=["advances"])
api_router.include_router(hr_document.router, prefix="/hr-documents", tags=["hr-documents"])
api_router.include_router(payroll.runs_router, prefix="/payroll/runs", tags=["payroll"])
api_router.include_router(payroll.payslips_router, prefix="/payroll/payslips", tags=["payroll"])
api_router.include_router(hr_overview.router, prefix="/hr", tags=["hr"])
api_router.include_router(leave.types_router, prefix="/leave-types", tags=["leave"])
api_router.include_router(leave.requests_router, prefix="/leave", tags=["leave"])
api_router.include_router(disciplinary.router, prefix="/disciplinary", tags=["disciplinary"])
api_router.include_router(vehicle.router, tags=["vehicles"])