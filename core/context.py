"""Template context shared across pages: shop info + the drawer menu."""
import hashlib
from pathlib import Path

from django.conf import settings

from .models import ShopSettings

_CSS = Path(settings.BASE_DIR) / "static" / "css" / "app.css"
_ver = {"mtime": None, "v": ""}


def asset_version():
    """Short hash of app.css, so the page asks for ?v=<hash> and phones
    fetch the new stylesheet as soon as it changes."""
    try:
        mtime = _CSS.stat().st_mtime
    except OSError:
        return ""
    if mtime != _ver["mtime"]:
        _ver["v"] = hashlib.md5(_CSS.read_bytes()).hexdigest()[:8]
        _ver["mtime"] = mtime
    return _ver["v"]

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
    return {"shop": ShopSettings.get(), "NAV": NAV, "ASSET_V": asset_version()}
