"""Template context shared across pages: shop info + the drawer menu."""
from .models import ShopSettings

# label, url-name, icon(svg id), color key  — matches the mobile app drawer
NAV = [
    ("Products", "products", "box", "blue"),
    ("Stock", "stock", "list", "slate"),
    ("Sales", "sales", "cart", "green"),
    ("Branch Transfer", "branch_transfer", "swap", "orange"),
    ("Packing Labour", "packing_labour", "bag", "indigo"),
    ("Personal Expenditure", "personal", "wallet", "red"),
    ("Stock History", "stock_history", "history", "slate"),
    ("Supplier Ledger", "supplier_ledger", "wallet", "amber"),
    ("Purchase Entries", "purchases", "cart", "amber"),
    ("Transportation", "transportation", "truck", "teal"),
    ("Reports", "reports", "chart", "purple"),
    ("Settings", "settings", "gear", "slate"),
]


def shop(request):
    return {"shop": ShopSettings.get(), "NAV": NAV}
