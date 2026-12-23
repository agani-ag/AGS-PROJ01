"""Views for the JK Traders web app."""
import re
from datetime import date
from django.contrib import messages
from django.contrib.auth import (authenticate, login as dj_login,
                                 logout as dj_logout, update_session_auth_hash)
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import User
from datetime import timedelta
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.utils import timezone
from . import models
from .templatetags.money import inr, to_local_date


# ---------------------------------------------------------------- offline (PWA)
SW_JS = r"""
const CACHE = 'jk-cache-v3';
const ASSETS = [
  '/static/css/app.css',
  '/static/manifest.webmanifest',
  '/static/img/icon-192.png'
];
self.addEventListener('install', function (e) {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then(function (c) {
    return c.addAll(ASSETS).catch(function () {});
  }));
});
self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (ks) {
    return Promise.all(ks.map(function (k) { if (k !== CACHE) return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});
self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);
  if (url.origin !== location.origin) return;
  // live status checks and the private owner page: always straight to the network, never cached
  if (url.pathname === '/status.json' || url.pathname.startsWith('/admin')) return;
  if (url.pathname.startsWith('/static/')) {
    // Exact URL from cache, refreshed in the background. The stylesheet URL
    // carries ?v=<hash>, so a changed file is a new URL and is fetched fresh.
    // Offline with no exact copy: use any cached version of the file.
    e.respondWith(caches.open(CACHE).then(function (ca) {
      return ca.match(req).then(function (hit) {
        var net = fetch(req).then(function (r) {
          if (r && r.ok) ca.put(req, r.clone());
          return r;
        }).catch(function () { return hit || ca.match(req, {ignoreSearch: true}); });
        return hit || net;
      });
    }));
    return;
  }
  // pages: try network, save a copy, fall back to cache (then last dashboard)
  e.respondWith(
    fetch(req).then(function (r) {
      if (r && r.ok && r.type === 'basic') {
        var cp = r.clone(); caches.open(CACHE).then(function (ca) { ca.put(req, cp); });
      }
      return r;
    }).catch(function () {
      return caches.match(req).then(function (c) { return c || caches.match('/'); });
    })
  );
});
"""


def service_worker(request):
    resp = HttpResponse(SW_JS, content_type="application/javascript")
    resp["Service-Worker-Allowed"] = "/"
    resp["Cache-Control"] = "no-cache"
    return resp


# ---------------------------------------------------------------- form helpers
def _f(request, key, default=0.0):
    """Parse a POST value as float, tolerating blanks/garbage."""
    try:
        return float(request.POST.get(key) or default)
    except (TypeError, ValueError):
        return default


def _s(request, key, default=""):
    return (request.POST.get(key) or default).strip()


def _today():
    return timezone.localdate().isoformat()


# ---------------------------------------------------------------- auth
# ---------------------------------------------------------------- PIN login
# Typing a user's 4-digit PIN on the login screen logs that user in, from any
# device. The site is public, so guesses are throttled for all PINs together:
# every 5 wrong PINs lock PIN login, 15 min the first time, doubling each time
# up to 24 h. A correct PIN or a password login clears the lock.
PIN_MAX_TRIES = 5
PIN_LOCK_MINUTES = 15
PIN_LOCK_CAP_MINUTES = 24 * 60


def _valid_pin(pin):
    return len(pin) == 4 and pin.isdigit()


def _active_pins():
    return list(models.LoginPin.objects.filter(user__is_active=True).select_related("user"))


def _pin_locked_minutes(rows, now):
    until = max((r.locked_until for r in rows if r.locked_until), default=None)
    if until and until > now:
        return max(1, int((until - now).total_seconds() // 60) + 1)
    return 0


def _set_pin_throttle(failed, strikes, locked_until):
    models.LoginPin.objects.update(failed=failed, strikes=strikes, locked_until=locked_until)


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    rows = _active_pins()
    mode = request.POST.get("mode") or request.GET.get("mode") or ("pin" if rows else "password")
    if mode not in ("pin", "password"):
        mode = "password"
    error = ""

    if request.method == "POST" and mode == "pin":
        entered = request.POST.get("pin", "").strip()
        now = timezone.now()
        locked = _pin_locked_minutes(rows, now)
        if not rows:
            error = "No PIN is set yet. Log in with your password."
        elif locked:
            error = f"Too many wrong PINs. Use your password, or try again in {locked} min."
        else:
            match = None
            if _valid_pin(entered):
                match = next((r for r in rows if check_password(entered, r.pin_hash)), None)
            if match:
                _set_pin_throttle(0, 0, None)
                dj_login(request, match.user, backend="django.contrib.auth.backends.ModelBackend")
                return redirect("dashboard")
            failed = max(r.failed for r in rows) + 1
            strikes = max(r.strikes for r in rows)
            if failed >= PIN_MAX_TRIES:
                strikes += 1
                mins = min(PIN_LOCK_MINUTES * 2 ** (strikes - 1), PIN_LOCK_CAP_MINUTES)
                _set_pin_throttle(0, strikes, now + timedelta(minutes=mins))
                error = f"Too many wrong PINs. Use your password, or try again in {mins} min."
            else:
                _set_pin_throttle(failed, strikes, None)
                left = PIN_MAX_TRIES - failed
                error = f"Wrong PIN. {left} tr{'y' if left == 1 else 'ies'} left."

    elif request.method == "POST":
        u = request.POST.get("email", "").strip()
        p = request.POST.get("password", "")
        user = authenticate(request, username=u, password=p)
        if user is None:  # allow login by email too
            match = User.objects.filter(email__iexact=u).first()
            if match:
                user = authenticate(request, username=match.username, password=p)
        if user:
            dj_login(request, user)
            _set_pin_throttle(0, 0, None)
            return redirect("dashboard")
        error = "Invalid email or password"

    return render(request, "login.html", {"error": error, "mode": mode, "has_pin": bool(rows)})


def logout_view(request):
    dj_logout(request)
    return redirect("login")


# ---------------------------------------------------------------- helpers
def stock_totals():
    add = models.StockHistory.objects.filter(type="ADD").aggregate(s=Sum("qty"))["s"] or 0
    out = models.StockHistory.objects.exclude(type="ADD").aggregate(s=Sum("qty"))["s"] or 0
    return add, out


def group_stock_by_date(qs):
    """Group stock-history rows by day (newest first) with IN/OUT totals,
    matching the original app's Stock History screen."""
    from collections import OrderedDict
    groups = OrderedDict()
    for r in qs:
        d = timezone.localtime(r.created_at).date() if r.created_at else None
        key = d.strftime("%d/%m/%Y") if d else "—"
        g = groups.setdefault(key, {"date": key, "rows": [], "add": 0, "out": 0})
        g["rows"].append(r)
        if r.type == "ADD":
            g["add"] += r.qty or 0
        else:
            g["out"] += r.qty or 0
    return list(groups.values())


def money(v):
    return v or 0


# ---------------------------------------------------------------- dashboard
def _local_date(value):
    """Date of a stored date string (form 'YYYY-MM-DD' or imported ISO, UTC)."""
    return to_local_date(value)


def month_purchases_total(today=None):
    today = today or timezone.localdate()
    total = 0
    for date_str, cost in models.Purchase.objects.values_list("date", "total_cost"):
        d = _local_date(date_str)
        if d and (d.year, d.month) == (today.year, today.month):
            total += cost or 0
    return total


@login_required
def dashboard(request):
    sales_total = models.Sale.objects.aggregate(s=Sum("total"))["s"] or 0
    # Business-expense/salary table drives the net balance (empty in this data).
    business_expenses = models.Expense.objects.aggregate(s=Sum("amount"))["s"] or 0
    # Dashboard "Expenses" tile shows personal expenditure; "Purchases" its own tile.
    expenses_total = models.PersonalExpense.objects.aggregate(s=Sum("amount"))["s"] or 0
    purchases_total = models.Purchase.objects.aggregate(s=Sum("total_cost"))["s"] or 0
    month_purchases = month_purchases_total()
    add, out = stock_totals()
    balance_stock = add - out
    current_balance = sales_total - business_expenses

    # The app's Today/Monthly Balance tiles show the running balance.
    today_total = current_balance
    month_total = current_balance

    tiles = [
        ("Total Stock", f"{add:g} Bags", "blue", "total_stock", "box"),
        ("Balance Stock", f"{balance_stock:g} Bags", "indigo", "balance_stock", "box"),
        ("Sales", f"\u20b9{inr(sales_total)}", "green", "sales_history", "cash"),
        ("Stock Sales History", f"{out:g} Bags", "green", "sales_history", "cash"),
        ("Stock History", f"{out:g} Bags", "red", "stock_history", "box"),
        ("Expenses", f"\u20b9{inr(expenses_total)}", "amber", "personal", "moneyoff"),
        ("Purchases", f"\u20b9{inr(purchases_total)}", "orange", "purchases", "cart"),
        ("Monthly Purchases", f"\u20b9{inr(month_purchases)}", "orange", "purchases", "cart"),
        ("Today Balance", f"\u20b9{inr(today_total)}", "teal", "today_summary", "wallet"),
        ("Monthly Balance", f"\u20b9{inr(month_total)}", "purple", "monthly_summary", "wallet"),
    ]
    ctx = {
        "sales_total": sales_total, "expenses_total": expenses_total,
        "stock_bags": add, "current_balance": current_balance,
        "today": date.today(), "tiles": tiles,
    }
    return render(request, "dashboard.html", ctx)


@login_required
def search(request):
    """Global search (same look as the app's Search screen), across sales,
    products, supplier ledger, purchases and expenses."""
    q = (request.GET.get("q") or "").strip()
    results = []
    if q:
        ql = q.lower()

        def has(*vals):
            return any(v is not None and ql in str(v).lower() for v in vals)

        def add(kind, title, amount, url):
            icon, color, chip = SEARCH_KINDS[kind]
            results.append({"title": title, "amount": f"\u20b9 {inr(amount)}",
                            "icon": icon, "color": color, "chip": chip, "url": url})

        for s in models.Sale.objects.all():
            item_names = " ".join(str(it.get("name", "")) for it in (s.items or []))
            if has(s.invoice_no, s.customer, s.mobile, s.payment_type, item_names):
                add("sale", s.customer or "Walk-in", s.total, "sales_history")
        for p in models.Product.objects.all():
            if has(p.name):
                add("product", p.name, p.rate_per_bag, "products")
        for r in models.SupplierLedger.objects.all():
            if has(r.product, r.payment_type, r.bill_date):
                add("supplier", r.product or "Supplier entry", r.amount, "supplier_ledger")
        for r in models.Purchase.objects.all():
            if has(r.company, r.product, r.driver_name, r.vehicle_number, r.date):
                title = f"{r.company or ''} {r.product or ''}".strip() or "Purchase"
                add("purchase", title, r.total_cost, "purchases")
        for r in models.PersonalExpense.objects.all():
            if has(r.title, r.note, r.date):
                add("personal", r.title or "Expense", r.amount, "personal")
        for r in models.Expense.objects.all():
            if has(r.title, r.staff_name, r.note, r.type, r.date):
                add("expense", r.title or r.type or "Expense", r.amount, "expenses")

    tpl = "_search_results.html" if request.GET.get("partial") else "search.html"
    return render(request, tpl, {"q": q, "results": results})


# kind -> (icon, colour class, chip label)
SEARCH_KINDS = {
    "sale": ("receipt", "green", "SALE"),
    "product": ("box", "blue", "PRODUCT"),
    "supplier": ("list", "purple", "SUPPLIER"),
    "purchase": ("cart", "orange", "PURCHASE"),
    "personal": ("moneyoff", "amber", "PERSONAL"),
    "expense": ("wallet", "red", "EXPENSE"),
}


# ---------------------------------------------------------------- lists
@login_required
def products(request):
    rows = models.Product.objects.all().order_by("name")
    return render(request, "products.html", {"rows": rows})


@login_required
def sales(request):
    rows = list(models.Sale.objects.all())
    total = sum(s.total or 0 for s in rows)
    cash_total = sum(s.cash_total for s in rows)
    online_total = sum(s.online_total for s in rows)
    methods = {"PhonePe": 0, "GPay": 0, "Paytm": 0, "Other": 0}
    for s in rows:
        for m, v in s.pay_breakdown:
            methods[m] = methods.get(m, 0) + v
    today = timezone.localdate()

    def _is_today(s):
        return s.date and timezone.localtime(s.date).date() == today
    todays = [s for s in rows if _is_today(s)]
    today_methods = {"PhonePe": 0, "GPay": 0, "Paytm": 0}
    for s in todays:
        for m, v in s.pay_breakdown:
            if m in today_methods:
                today_methods[m] = today_methods[m] + v
    today_cash = sum(s.cash_total for s in todays)
    ctx = {
        "rows": rows, "total": total,
        "cash_total": cash_total, "online_total": online_total,
        "methods": methods,
        "today_methods": today_methods,
        "today_total": sum(s.total or 0 for s in todays),
        "today_cash": today_cash,
        "today_online": sum(s.online_total for s in todays),
    }
    return render(request, "sales.html", ctx)


@login_required
def stock(request):
    add, out = stock_totals()
    rows = models.Product.objects.all().order_by("name")
    return render(request, "stock.html", {"rows": rows, "add": add, "out": out, "balance": add - out})


@login_required
def total_stock(request):
    add, _ = stock_totals()
    groups = group_stock_by_date(models.StockHistory.objects.filter(type="ADD"))
    return render(request, "stock_history.html",
                  {"groups": groups, "title": "Total Stock", "total": f"{add:g} Bags", "color": "blue"})


@login_required
def balance_stock(request):
    add, out = stock_totals()
    rows = models.Product.objects.all().order_by("name")
    return render(request, "stock.html",
                  {"rows": rows, "add": add, "out": out, "balance": add - out, "title": "Balance Stock"})


@login_required
def stock_history(request):
    add, out = stock_totals()
    groups = group_stock_by_date(models.StockHistory.objects.all())
    return render(request, "stock_history.html",
                  {"groups": groups, "title": "Stock History",
                   "total": f"{out:g} Bags", "color": "red", "add": add, "out": out})


@login_required
def stock_sales_history(request):
    _, out = stock_totals()
    groups = group_stock_by_date(models.StockHistory.objects.exclude(type="ADD"))
    return render(request, "stock_history.html",
                  {"groups": groups, "title": "Stock Sales History",
                   "total": f"{out:g} Bags", "color": "green"})


@login_required
def supplier_ledger(request):
    rows = list(models.SupplierLedger.objects.all())
    total_amount = sum(r.amount or 0 for r in rows)
    pending = sum(r.pending_amount or 0 for r in rows)
    closed = total_amount - pending
    bags = sum(r.bags or 0 for r in rows)
    kg = sum(r.kg or 0 for r in rows)
    cash = sum(r.cash_amount or 0 for r in rows)
    online = sum(r.online_amount or 0 for r in rows)
    today = timezone.localdate()
    monthly = 0
    for r in rows:
        d = timezone.localtime(r.created_at).date() if r.created_at else None
        if d and d.year == today.year and d.month == today.month:
            monthly += r.amount or 0

    # group by product
    groups = {}
    for r in rows:
        key = (r.product or "Other").strip()
        g = groups.setdefault(key, {"product": key, "entries": [], "bags": 0, "amount": 0})
        g["entries"].append(r)
        g["bags"] += r.bags or 0
        g["amount"] += r.amount or 0
    groups = sorted(groups.values(), key=lambda g: g["amount"], reverse=True)

    ctx = {
        "groups": groups,
        "total_amount": total_amount, "pending": pending, "closed": closed,
        "bags": bags, "kg": kg, "cash": cash, "online": online,
        "monthly": monthly, "today_label": f"{today.day}/{today.month}",
    }
    return render(request, "supplier_ledger.html", ctx)


@login_required
def purchases(request):
    rows = models.Purchase.objects.all()
    total = rows.aggregate(s=Sum("total_cost"))["s"] or 0
    return render(request, "purchases.html", {"rows": rows, "total": total})


@login_required
def personal(request):
    rows = models.PersonalExpense.objects.all()
    total = rows.aggregate(s=Sum("amount"))["s"] or 0
    return render(request, "personal.html", {"rows": rows, "total": total})


@login_required
def expenses(request):
    rows = models.Expense.objects.all()
    total = rows.aggregate(s=Sum("amount"))["s"] or 0
    return render(request, "expenses.html", {"rows": rows, "total": total})


@login_required
def transportation(request):
    rows = models.Transportation.objects.all()
    total = rows.aggregate(s=Sum("amount"))["s"] or 0
    return render(request, "transportation.html", {"rows": rows, "total": total})


@login_required
def packing_labour(request):
    rows = models.PackingLabour.objects.all()
    total = rows.aggregate(s=Sum("packing_cost"))["s"] or 0
    return render(request, "packing_labour.html", {"rows": rows, "total": total})


@login_required
def branch_transfer(request):
    rows = models.BranchTransfer.objects.all()
    return render(request, "branch_transfer.html", {"rows": rows})


def _balance_breakdown(period):
    """Return (today_entry, previous) grouped by day or month.
    period: 'day' or 'month'. Each entry: {key,label,sales,exp,bal}."""
    sales = models.Sale.objects.all()
    expenses = models.Expense.objects.all()
    buckets = {}

    def bucket(dt):
        d = timezone.localtime(dt).date() if dt else None
        if not d:
            return None, None
        if period == "day":
            return (d.year, d.month, d.day), d.strftime("%d/%m/%Y")
        return (d.year, d.month), d.strftime("%b %Y")

    for s in sales:
        k, lbl = bucket(s.date)
        if not k:
            continue
        b = buckets.setdefault(k, {"key": k, "label": lbl, "sales": 0, "exp": 0})
        b["sales"] += s.total or 0
    for e in expenses:
        k, lbl = bucket(e.created_at)
        if not k:
            continue
        b = buckets.setdefault(k, {"key": k, "label": lbl, "sales": 0, "exp": 0})
        b["exp"] += e.amount or 0
    for b in buckets.values():
        b["bal"] = b["sales"] - b["exp"]

    today = timezone.localdate()
    cur_key = (today.year, today.month, today.day) if period == "day" else (today.year, today.month)
    cur_label = today.strftime("%d/%m/%Y") if period == "day" else today.strftime("%b %Y")
    current = buckets.pop(cur_key, {"key": cur_key, "label": cur_label, "sales": 0, "exp": 0, "bal": 0})
    current["label"] = cur_label
    previous = sorted(buckets.values(), key=lambda b: b["key"], reverse=True)
    return current, previous


@login_required
def today_summary(request):
    current, previous = _balance_breakdown("day")
    return render(request, "summary.html",
                  {"title": "Today Balance", "cur_word": "Today",
                   "prev_word": "Previous Days", "current": current,
                   "previous": previous, "color": "teal"})


@login_required
def monthly_summary(request):
    current, previous = _balance_breakdown("month")
    return render(request, "summary.html",
                  {"title": "Monthly Balance", "cur_word": "This Month",
                   "prev_word": "Previous Months", "current": current,
                   "previous": previous, "color": "purple"})


def _polyline(values, w=100.0, h=40.0, pad=3.0):
    """Return an SVG points string for a line chart scaled into w x h."""
    n = len(values)
    if n == 0:
        return ""
    if n == 1:
        values = [values[0], values[0]]
        n = 2
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    inner_h = h - 2 * pad
    pts = []
    for i, v in enumerate(values):
        x = (i / (n - 1)) * w
        y = pad + (1 - (v - lo) / span) * inner_h
        pts.append(f"{x:.2f},{y:.2f}")
    return " ".join(pts)


@login_required
def reports(request):
    sales = list(models.Sale.objects.all())

    # chronological: each individual sale (matches the app's spiky daily line)
    dated = sorted((s for s in sales if s.date), key=lambda s: s.date)
    daily_vals = [s.total or 0 for s in dated]

    # monthly series (sum of sales per month, ordered by month)
    monthly = {}
    for s in dated:
        d = timezone.localtime(s.date).date()
        mk = (d.year, d.month)
        monthly[mk] = monthly.get(mk, 0) + (s.total or 0)
    monthly_vals = [monthly[k] for k in sorted(monthly)]

    ctx = {
        "daily_points": _polyline(daily_vals),
        "monthly_points": _polyline(monthly_vals),
        "daily_max": max(daily_vals) if daily_vals else 0,
        "monthly_max": max(monthly_vals) if monthly_vals else 0,
        "has_daily": bool(daily_vals),
        "has_monthly": bool(monthly_vals),
    }
    return render(request, "reports.html", ctx)


RESET_TARGETS = {
    "sales": (models.Sale, "Sales history cleared."),
    "expenses": (models.Expense, "Expense records removed."),
    "branch": (models.BranchTransfer, "Branch transfer data cleared."),
    "packing": (models.PackingLabour, "Packing labour records cleared."),
    "products": (models.Product, "Products cleared."),
    "stock": (models.StockHistory, "Stock history cleared."),
    "supplier": (models.SupplierLedger, "Supplier ledger cleared."),
    "purchases": (models.Purchase, "Purchase entries cleared."),
    "transportation": (models.Transportation, "Transportation records cleared."),
    "personal": (models.PersonalExpense, "Personal expenditure cleared."),
}


@login_required
def settings_view(request):
    if request.method == "POST":
        do = request.POST.get("do", "")
        if do == "set_pin":
            new = request.POST.get("new_pin", "").strip()
            confirm = request.POST.get("confirm_pin", "").strip()
            if not _valid_pin(new):
                messages.error(request, "PIN must be exactly 4 digits.")
            elif new != confirm:
                messages.error(request, "PINs do not match.")
            elif any(check_password(new, r.pin_hash) for r in
                     models.LoginPin.objects.exclude(user=request.user)):
                messages.error(request, "That PIN is taken by another user. Choose a different PIN.")
            else:
                models.LoginPin.objects.update_or_create(
                    user=request.user,
                    defaults={"pin_hash": make_password(new), "failed": 0, "strikes": 0,
                              "locked_until": None})
                messages.success(request, "Login PIN saved. Type it on the login screen to log in.")
            return redirect("settings")
        if do == "remove_pin":
            models.LoginPin.objects.filter(user=request.user).delete()
            messages.success(request, "Login PIN removed.")
            return redirect("settings")
        if do == "password":
            new = request.POST.get("new_password", "")
            confirm = request.POST.get("confirm_password", "")
            if len(new) < 4:
                messages.error(request, "Password must be at least 4 characters.")
            elif new != confirm:
                messages.error(request, "Passwords do not match.")
            else:
                request.user.set_password(new)
                request.user.save()
                update_session_auth_hash(request, request.user)
                messages.success(request, "Password updated.")
        elif do == "reset_all":
            for model, _ in RESET_TARGETS.values():
                model.objects.all().delete()
            messages.success(request, "All server data deleted.")
        elif do.startswith("reset_"):
            key = do[len("reset_"):]
            target = RESET_TARGETS.get(key)
            if target:
                target[0].objects.all().delete()
                messages.success(request, target[1])
        return redirect("settings")

    s = models.ShopSettings.get()
    reset_cards = [
        ("reset_all", "Reset All Data", "Delete all server data", "red", "trash"),
        ("reset_sales", "Reset Sales", "Clear sales history", "orange", "cart"),
        ("reset_expenses", "Reset Expenses", "Remove expense records", "amber", "moneyoff"),
        ("reset_branch", "Reset Branch Stock", "Clear branch transfer data", "teal", "swap"),
        ("reset_packing", "Reset Packing Labour", "Clear packing labour records", "indigo", "bag"),
        ("reset_products", "Reset Products", "Clear product list", "blue", "box"),
        ("reset_stock", "Reset Stock", "Clear stock history", "green", "box"),
        ("reset_supplier", "Reset Supplier Ledger", "Clear supplier ledger", "orange", "wallet"),
        ("reset_purchases", "Reset Purchases", "Clear purchase entries", "amber", "cart"),
        ("reset_transportation", "Reset Transportation", "Clear transportation records", "teal", "truck"),
        ("reset_personal", "Reset Personal", "Clear personal expenditure", "red", "wallet"),
    ]
    has_pin = models.LoginPin.objects.filter(user=request.user).exists()
    return render(request, "settings.html", {"s": s, "reset_cards": reset_cards, "has_pin": has_pin})


# ================================================================ create forms
@login_required
def product_add(request):
    if request.method == "POST":
        models.Product.objects.create(
            name=_s(request, "name"),
            unit=_s(request, "unit", "Bags") or "Bags",
            rate_per_bag=_f(request, "rate_per_bag"),
            rate_per_kg=_f(request, "rate_per_kg"),
            purchase_rate=_f(request, "purchase_rate"),
            stock=_f(request, "stock"),
        )
        messages.success(request, "Product added.")
        return redirect("products")
    return render(request, "form_product.html", {"title": "Add Product"})


@login_required
def product_edit(request, pk):
    """Correct a product's name, unit and prices. Stock is not edited here:
    it follows Stock History (use Add Stock / sales)."""
    from django.shortcuts import get_object_or_404
    prod = get_object_or_404(models.Product, pk=pk)
    if request.method == "POST":
        prod.name = _s(request, "name") or prod.name
        prod.unit = _s(request, "unit", "Bags") or "Bags"
        prod.rate_per_bag = _f(request, "rate_per_bag")
        prod.rate_per_kg = _f(request, "rate_per_kg")
        prod.purchase_rate = _f(request, "purchase_rate")
        prod.save()
        messages.success(request, f"{prod.name} updated.")
        return redirect("products")
    return render(request, "form_product.html", {"title": "Edit Product", "p": prod})


@login_required
def stock_add(request):
    products = models.Product.objects.order_by("name")
    if request.method == "POST":
        prod = models.Product.objects.filter(pk=request.POST.get("product")).first()
        qty = _f(request, "qty")
        if prod and qty:
            pid = prod.ext_id or prod.pk
            models.StockHistory.objects.create(
                product_id=pid, qty=qty, type="ADD", created_at=timezone.now())
            prod.stock = (prod.stock or 0) + qty
            prod.save(update_fields=["stock"])
            messages.success(request, f"Added {qty:g} to {prod.name}.")
        return redirect("stock_history")
    return render(request, "form_stock.html",
                  {"title": "Add Stock", "products": products})


@login_required
def new_sale(request):
    products = models.Product.objects.order_by("name")
    if request.method == "POST":
        pks = request.POST.getlist("item_product")
        qtys = request.POST.getlist("item_qty")
        rates = request.POST.getlist("item_rate")
        now = timezone.now()
        items, total = [], 0.0
        for pk, q, r in zip(pks, qtys, rates):
            if not pk:
                continue
            try:
                qf, rf = float(q or 0), float(r or 0)
            except (TypeError, ValueError):
                continue
            if qf <= 0:
                continue
            prod = models.Product.objects.filter(pk=pk).first()
            if not prod:
                continue
            line = qf * rf
            total += line
            pid = prod.ext_id or prod.pk
            items.append({"id": pid, "name": prod.name, "unit": prod.unit,
                          "price": rf, "qty": qf, "total": line})
            models.StockHistory.objects.create(
                product_id=pid, qty=qf, type="SALE", created_at=now)
            prod.stock = (prod.stock or 0) - qf
            prod.save(update_fields=["stock"])
        if items:
            maxn = 0
            for s in models.Sale.objects.exclude(invoice_no=""):
                m = re.search(r"(\d+)", s.invoice_no or "")
                if m:
                    maxn = max(maxn, int(m.group(1)))
            models.Sale.objects.create(
                invoice_no=str(maxn + 1), date=now,
                customer=_s(request, "customer", "Walk-in") or "Walk-in",
                mobile=_s(request, "mobile"),
                payment_type=_s(request, "payment_type", "Cash") or "Cash",
                total=total, items=items, created_at=now)
            messages.success(request, f"Bill saved \u2014 \u20b9{inr(total)}.")
        else:
            messages.error(request, "Add at least one item.")
            return redirect("sales")
        return redirect("sales_history")
    return render(request, "form_sale.html",
                  {"title": "Sales", "products": products})


@login_required
def expense_add(request):
    if request.method == "POST":
        models.Expense.objects.create(
            title=_s(request, "title"),
            type=_s(request, "type", "Expense") or "Expense",
            staff_name=_s(request, "staff_name"),
            amount=_f(request, "amount"),
            note=_s(request, "note"),
            date=_s(request, "date") or _today(),
        )
        messages.success(request, "Expense added.")
        return redirect("expenses")
    return render(request, "form_expense.html",
                  {"title": "Add Expense / Salary", "today": _today()})


@login_required
def personal_add(request):
    if request.method == "POST":
        models.PersonalExpense.objects.create(
            title=_s(request, "title"),
            amount=_f(request, "amount"),
            note=_s(request, "note"),
            date=_s(request, "date") or _today(),
        )
        messages.success(request, "Personal expense added.")
        return redirect("personal")
    return render(request, "form_personal.html",
                  {"title": "Add Personal Expense", "today": _today()})


@login_required
def supplier_ledger_add(request):
    if request.method == "POST":
        models.SupplierLedger.objects.create(
            bill_date=_s(request, "bill_date") or _today(),
            product=_s(request, "product"),
            bags=_f(request, "bags"),
            kg=_f(request, "kg"),
            rate_per_bag=_f(request, "rate_per_bag"),
            rate_per_kg=_f(request, "rate_per_kg"),
            amount=_f(request, "amount"),
            advance_paid=_f(request, "advance_paid"),
            payment_type=_s(request, "payment_type"),
            cash_amount=_f(request, "cash_amount"),
            online_amount=_f(request, "online_amount"),
            closing_date=_s(request, "closing_date"),
            closing_amount=_f(request, "closing_amount"),
            pending_amount=_f(request, "pending_amount"),
            created_at=timezone.now(),
        )
        messages.success(request, "Ledger entry added.")
        return redirect("supplier_ledger")
    return render(request, "form_supplier_ledger.html",
                  {"title": "Add Ledger Entry", "today": _today()})


@login_required
def purchase_add(request):
    if request.method == "POST":
        models.Purchase.objects.create(
            company=_s(request, "company"),
            product=_s(request, "product"),
            company_weight=_f(request, "company_weight"),
            received_weight=_f(request, "received_weight"),
            bags=_f(request, "bags"),
            driver_name=_s(request, "driver_name"),
            driver_number=_s(request, "driver_number"),
            vehicle_number=_s(request, "vehicle_number"),
            vehicle_payment=_f(request, "vehicle_payment"),
            brokerage=_f(request, "brokerage"),
            purchase_rate=_f(request, "purchase_rate"),
            rate_per_kg=_f(request, "rate_per_kg"),
            packing_cost=_f(request, "packing_cost"),
            total_cost=_f(request, "total_cost"),
            driver_tips=_f(request, "driver_tips"),
            empty_bags=_f(request, "empty_bags"),
            empty_bags_rate=_f(request, "empty_bags_rate"),
            petrol=_f(request, "petrol"),
            food=_f(request, "food"),
            others=_f(request, "others"),
            others_desc=_s(request, "others_desc"),
            date=_s(request, "date") or _today(),
        )
        messages.success(request, "Purchase added.")
        return redirect("purchases")
    return render(request, "form_purchase.html",
                  {"title": "Add Purchase", "today": _today()})


@login_required
def transportation_add(request):
    if request.method == "POST":
        models.Transportation.objects.create(
            vehicle_number=_s(request, "vehicle_number"),
            driver_name=_s(request, "driver_name"),
            driver_number=_s(request, "driver_number"),
            route_from=_s(request, "route_from"),
            total_km=_f(request, "total_km"),
            vehicle_payment=_f(request, "vehicle_payment"),
            driver_tips=_f(request, "driver_tips"),
            amount=_f(request, "amount"),
            date=_s(request, "date") or _today(),
        )
        messages.success(request, "Transportation added.")
        return redirect("transportation")
    return render(request, "form_transportation.html",
                  {"title": "Add Transportation", "today": _today()})


@login_required
def packing_labour_add(request):
    if request.method == "POST":
        models.PackingLabour.objects.create(
            bags=_f(request, "bags"),
            rate_per_bag=_f(request, "rate_per_bag"),
            packing_cost=_f(request, "packing_cost"),
            note=_s(request, "note"),
            date=_s(request, "date") or _today(),
        )
        messages.success(request, "Packing / labour added.")
        return redirect("packing_labour")
    return render(request, "form_packing_labour.html",
                  {"title": "Add Packing / Labour", "today": _today()})


@login_required
def branch_transfer_add(request):
    if request.method == "POST":
        models.BranchTransfer.objects.create(
            product=_s(request, "product"),
            bags=_f(request, "bags"),
            route_from=_s(request, "route_from"),
            route_to=_s(request, "route_to"),
            note=_s(request, "note"),
            date=_s(request, "date") or _today(),
        )
        messages.success(request, "Branch transfer added.")
        return redirect("branch_transfer")
    return render(request, "form_branch_transfer.html",
                  {"title": "Add Branch Transfer", "today": _today()})


# ---------------------------------------------------------------- owner /admin
# Private owner page (not linked anywhere): one switch for maintenance mode.
# How the PIN is checked lives only on the server (settings.ADMIN_PIN_CHECK,
# kept out of the repo); without it the page cannot be unlocked. Wrong
# guesses lock the page, for longer each time.
ADMIN_MAX_TRIES = 5


def _admin_pin_ok(pin, now):
    from django.conf import settings as dj_settings
    check = getattr(dj_settings, "ADMIN_PIN_CHECK", None)
    if not check or not (len(pin) == 4 and pin.isdigit()):
        return False
    return bool(check(pin, timezone.localtime(now)))


def _ago(delta):
    s = int(delta.total_seconds())
    if s < 60:
        return "just now"
    for size, word in ((86400, "day"), (3600, "hour"), (60, "min")):
        if s >= size:
            n = s // size
            return f"{n} {word}{'s' if n != 1 and word != 'min' else ''} ago"


ADMIN_LOG_PAGE = 10


def _event_page(request, events, sel):
    """10 activity entries; ?before=<id> gives the next 10 (lazy loaded).
    Paging by id keeps it right while new entries arrive at the top."""
    before = request.GET.get("before", "")
    page = 2 if before.isdigit() else 1
    if before.isdigit():
        events = events.filter(id__lt=int(before))
    rows = list(events[:ADMIN_LOG_PAGE + 1])
    shown = rows[:ADMIN_LOG_PAGE]
    nxt = (f"?before={shown[-1].id}&partial=1" + (f"&device={sel.pk}" if sel else "")) if shown else ""
    return {"events": shown, "page": page, "has_more": len(rows) > ADMIN_LOG_PAGE, "next_url": nxt,
            "top_id": shown[0].id if (shown and page == 1) else 0}


def _admin_audit(request):
    """Devices + activity log for the owner page."""
    from .devices import COOKIE as DEV_COOKIE
    now = timezone.now()
    devices = list(models.Device.objects.all())
    for d in devices:
        d.ago = _ago(now - d.last_seen)
    today = timezone.localdate()
    events = models.AuditLog.objects.select_related("device").order_by("-id")
    sel = None
    if request.GET.get("device", "").isdigit():
        sel = next((d for d in devices if d.pk == int(request.GET["device"])), None)
        if sel:
            events = events.filter(device=sel)
    return {
        "devices": devices,
        "dev_total": len(devices),
        "dev_today": sum(1 for d in devices if timezone.localtime(d.last_seen).date() == today),
        "dev_week": sum(1 for d in devices if d.last_seen >= now - timedelta(days=7)),
        "this_device": request.COOKIES.get(DEV_COOKIE, ""),
        "event_count": models.AuditLog.objects.count(),
        **_event_page(request, events, sel),
        "sel": sel,
    }


def _admin_poll(request, ctx):
    """Live refresh for the admin page: devices block, new activity, count."""
    from django.http import JsonResponse
    from django.template.loader import render_to_string
    if not ctx["authed"]:
        return JsonResponse({"error": "locked"}, status=403)
    after = request.GET.get("after", "")
    events = models.AuditLog.objects.select_related("device").order_by("-id")
    if ctx.get("sel"):
        events = events.filter(device=ctx["sel"])
    new = list(events.filter(id__gt=int(after))[:200]) if after.isdigit() else []
    n = ctx["event_count"]
    resp = JsonResponse({
        "live": render_to_string("_admin_live.html", ctx, request=request),
        "new": render_to_string("_admin_events.html", {"events": new, "page": 2, "fresh": True},
                                request=request) if new else "",
        "top": new[0].id if new else (int(after) if after.isdigit() else 0),
        "count": f"{n} entr{'y' if n == 1 else 'ies'}",
    })
    resp["Cache-Control"] = "no-store"
    return resp


def owner_admin(request):
    site = models.SiteSettings.get()
    error = ""
    if request.method == "POST":
        do = request.POST.get("do")
        if do == "logout":
            request.session.pop("owner_admin", None)
            return redirect("owner_admin")
        if request.session.get("owner_admin"):
            if do == "maintenance":
                site.maintenance = request.POST.get("on") == "1"
                site.save(update_fields=["maintenance", "updated_at"])
            elif do == "rename":
                models.Device.objects.filter(pk=request.POST.get("device")).update(
                    label=(request.POST.get("label") or "").strip()[:80])
            elif do == "delete_device":
                dev = models.Device.objects.filter(pk=request.POST.get("device")).first()
                if dev:
                    k = dev.kind
                    request._audit_detail = (dev.label or k["name"])[:200]
                    dev.delete()  # its activity stays, shown as "Deleted device"
            elif do == "audit_limit":
                from .devices import AUDIT_LIMIT_MIN, AUDIT_LIMIT_MAX, prune_audit
                try:
                    n = int(request.POST.get("limit", ""))
                except ValueError:
                    n = 0
                if AUDIT_LIMIT_MIN <= n <= AUDIT_LIMIT_MAX:
                    site.audit_limit = n
                    site.save(update_fields=["audit_limit", "updated_at"])
                    request._audit_detail = f"keep last {n:,}"
                    prune_audit(n)
            nxt = request.POST.get("next", "")
            return redirect("owner_admin") if not nxt.startswith("?") else redirect(f"/admin/{nxt}")
        # PIN attempt
        now = timezone.now()
        if site.locked_until and site.locked_until > now:
            mins = int((site.locked_until - now).total_seconds() // 60) + 1
            error = f"Too many wrong PINs. Try again in {mins} min."
        else:
            pin = request.POST.get("pin", "")
            if _admin_pin_ok(pin, now):
                site.failed = site.strikes = 0
                site.locked_until = None
                site.save(update_fields=["failed", "strikes", "locked_until", "updated_at"])
                request.session.cycle_key()
                request.session["owner_admin"] = True
                return redirect("owner_admin")
            site.failed += 1
            if site.failed >= ADMIN_MAX_TRIES:
                site.strikes += 1
                site.failed = 0
                site.locked_until = now + timedelta(
                    minutes=min(15 * 2 ** (site.strikes - 1), 24 * 60))
                error = "Too many wrong PINs. Locked for a while."
            else:
                error = "Wrong PIN."
            site.save(update_fields=["failed", "strikes", "locked_until", "updated_at"])
    ctx = {"site": site, "authed": bool(request.session.get("owner_admin")), "error": error}
    if ctx["authed"]:
        ctx.update(_admin_audit(request))
    if request.method == "GET" and request.GET.get("poll") == "1":
        return _admin_poll(request, ctx)
    partial = ctx["authed"] and request.method == "GET" and request.GET.get("partial") == "1"
    resp = render(request, "_admin_events.html" if partial else "owner_admin.html", ctx)
    resp["Cache-Control"] = "no-store"
    resp["X-Robots-Tag"] = "noindex, nofollow"
    return resp


# ---------------------------------------------------------------- language
def set_lang(request):
    """The EN / தமிழ் button: switch the language and come back to the page."""
    from django.utils.http import url_has_allowed_host_and_scheme
    from .i18n import COOKIE
    lang = request.GET.get("to")
    if lang not in ("en", "ta"):
        lang = "en" if request.COOKIES.get(COOKIE) == "ta" else "ta"
    nxt = request.GET.get("next") or "/"
    if not url_has_allowed_host_and_scheme(nxt, {request.get_host()}, request.is_secure()):
        nxt = "/"
    resp = redirect(nxt)
    resp.set_cookie(COOKIE, lang, max_age=5 * 365 * 24 * 3600, samesite="Lax",
                    secure=request.is_secure())
    return resp


# ---------------------------------------------------------------- live status
def site_status(request):
    """Tiny check every open page makes, so Maintenance Mode switches the
    screen on and off without anyone refreshing."""
    from django.http import JsonResponse
    resp = JsonResponse({"maintenance": models.SiteSettings.get().maintenance})
    resp["Cache-Control"] = "no-store"
    return resp
