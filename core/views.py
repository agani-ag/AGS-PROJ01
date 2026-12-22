"""Views for the JK Traders web app."""
from datetime import date
from django.contrib.auth import authenticate, login as dj_login, logout as dj_logout
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import render, redirect
from django.utils import timezone
from . import models


# ---------------------------------------------------------------- auth
def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    error = ""
    if request.method == "POST":
        u = request.POST.get("email", "").strip()
        p = request.POST.get("password", "")
        user = authenticate(request, username=u, password=p)
        if user is None:  # allow login by email too
            from django.contrib.auth.models import User
            match = User.objects.filter(email__iexact=u).first()
            if match:
                user = authenticate(request, username=match.username, password=p)
        if user:
            dj_login(request, user)
            return redirect("dashboard")
        error = "Invalid email or password"
    return render(request, "login.html", {"error": error})


def logout_view(request):
    dj_logout(request)
    return redirect("login")


# ---------------------------------------------------------------- helpers
def stock_totals():
    add = models.StockHistory.objects.filter(type="ADD").aggregate(s=Sum("qty"))["s"] or 0
    out = models.StockHistory.objects.exclude(type="ADD").aggregate(s=Sum("qty"))["s"] or 0
    return add, out


def money(v):
    return v or 0


# ---------------------------------------------------------------- dashboard
@login_required
def dashboard(request):
    sales_total = models.Sale.objects.aggregate(s=Sum("total"))["s"] or 0
    expenses_total = models.Expense.objects.aggregate(s=Sum("amount"))["s"] or 0
    add, out = stock_totals()
    balance_stock = add - out
    current_balance = sales_total - expenses_total

    # The app's Today/Monthly Balance tiles show the running balance.
    today_total = current_balance
    month_total = current_balance

    tiles = [
        ("Total Stock", f"{add:g} Bags", "blue", "total_stock"),
        ("Balance Stock", f"{balance_stock:g} Bags", "indigo", "balance_stock"),
        ("Sales", f"\u20b9{sales_total:g}", "green", "sales_history"),
        ("Stock Sales History", f"{out:g} Bags", "green", "stock_sales_history"),
        ("Stock History", f"{out:g} Bags", "red", "stock_history"),
        ("Expenses", f"\u20b9{expenses_total:g}", "amber", "expenses"),
        ("Today Balance", f"\u20b9{today_total:.2f}", "teal", "today_summary"),
        ("Monthly Balance", f"\u20b9{month_total:.2f}", "purple", "monthly_summary"),
    ]
    ctx = {
        "sales_total": sales_total, "expenses_total": expenses_total,
        "stock_bags": balance_stock, "current_balance": current_balance,
        "today": date.today(), "tiles": tiles,
    }
    return render(request, "dashboard.html", ctx)


# ---------------------------------------------------------------- lists
@login_required
def products(request):
    rows = models.Product.objects.all().order_by("name")
    return render(request, "products.html", {"rows": rows})


@login_required
def sales(request):
    rows = models.Sale.objects.all()
    total = rows.aggregate(s=Sum("total"))["s"] or 0
    return render(request, "sales.html", {"rows": rows, "total": total})


@login_required
def stock(request):
    add, out = stock_totals()
    rows = models.Product.objects.all().order_by("name")
    return render(request, "stock.html", {"rows": rows, "add": add, "out": out, "balance": add - out})


@login_required
def total_stock(request):
    add, _ = stock_totals()
    rows = models.StockHistory.objects.filter(type="ADD")
    return render(request, "stock_history.html",
                  {"rows": rows, "title": "Total Stock", "total": f"{add:g} Bags", "color": "blue"})


@login_required
def balance_stock(request):
    add, out = stock_totals()
    rows = models.Product.objects.all().order_by("name")
    return render(request, "stock.html",
                  {"rows": rows, "add": add, "out": out, "balance": add - out, "title": "Balance Stock"})


@login_required
def stock_history(request):
    rows = models.StockHistory.objects.all()
    _, out = stock_totals()
    return render(request, "stock_history.html",
                  {"rows": rows, "title": "Stock History", "total": f"{out:g} Bags", "color": "red"})


@login_required
def stock_sales_history(request):
    rows = models.StockHistory.objects.exclude(type="ADD")
    _, out = stock_totals()
    return render(request, "stock_history.html",
                  {"rows": rows, "title": "Stock Sales History", "total": f"{out:g} Bags", "color": "green"})


@login_required
def supplier_ledger(request):
    rows = models.SupplierLedger.objects.all()
    pending = rows.aggregate(s=Sum("pending_amount"))["s"] or 0
    amount = rows.aggregate(s=Sum("amount"))["s"] or 0
    return render(request, "supplier_ledger.html",
                  {"rows": rows, "pending": pending, "amount": amount})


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


@login_required
def today_summary(request):
    today = timezone.localdate()
    rows = models.Sale.objects.filter(date__date=today)
    total = rows.aggregate(s=Sum("total"))["s"] or 0
    return render(request, "summary.html",
                  {"rows": rows, "title": "Today's Summary", "total": total, "color": "teal"})


@login_required
def monthly_summary(request):
    today = timezone.localdate()
    rows = models.Sale.objects.filter(date__year=today.year, date__month=today.month)
    total = rows.aggregate(s=Sum("total"))["s"] or 0
    return render(request, "summary.html",
                  {"rows": rows, "title": "Monthly Summary", "total": total, "color": "purple"})


@login_required
def reports(request):
    sales_total = models.Sale.objects.aggregate(s=Sum("total"))["s"] or 0
    add, out = stock_totals()
    # product-wise
    pw = {}
    for s in models.Sale.objects.all():
        for it in (s.items or []):
            nm = (it.get("name") or "?").strip()
            pw[nm] = pw.get(nm, 0) + (it.get("total") or 0)
    pw = sorted(pw.items(), key=lambda kv: kv[1], reverse=True)
    ctx = {"sales_total": sales_total, "add": add, "out": out,
           "balance": add - out, "productwise": pw,
           "purchases_total": models.Purchase.objects.aggregate(s=Sum("total_cost"))["s"] or 0,
           "pending": models.SupplierLedger.objects.aggregate(s=Sum("pending_amount"))["s"] or 0}
    return render(request, "reports.html", ctx)


@login_required
def settings_view(request):
    s = models.ShopSettings.get()
    if request.method == "POST":
        s.company = request.POST.get("company", s.company)
        s.phone = request.POST.get("phone", s.phone)
        s.address = request.POST.get("address", s.address)
        s.save()
        return redirect("settings")
    return render(request, "settings.html", {"s": s})
