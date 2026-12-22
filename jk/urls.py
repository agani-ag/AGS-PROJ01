from django.contrib import admin
from django.urls import path
from core import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("products/", views.products, name="products"),
    path("sales/", views.sales, name="sales"),
    path("sales/history/", views.sales, name="sales_history"),
    path("stock/", views.stock, name="stock"),
    path("stock/total/", views.total_stock, name="total_stock"),
    path("stock/balance/", views.balance_stock, name="balance_stock"),
    path("stock/history/", views.stock_history, name="stock_history"),
    path("stock/sales-history/", views.stock_sales_history, name="stock_sales_history"),
    path("supplier-ledger/", views.supplier_ledger, name="supplier_ledger"),
    path("purchases/", views.purchases, name="purchases"),
    path("personal/", views.personal, name="personal"),
    path("expenses/", views.expenses, name="expenses"),
    path("transportation/", views.transportation, name="transportation"),
    path("packing-labour/", views.packing_labour, name="packing_labour"),
    path("branch-transfer/", views.branch_transfer, name="branch_transfer"),
    path("today/", views.today_summary, name="today_summary"),
    path("monthly/", views.monthly_summary, name="monthly_summary"),
    path("reports/", views.reports, name="reports"),
    path("settings/", views.settings_view, name="settings"),
]
