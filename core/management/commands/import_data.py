"""Load the real JK Traders data (pulled from the old Supabase) into SQLite."""
import json
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils.dateparse import parse_datetime
from core import models


def dt(v):
    return parse_datetime(v) if v else None


class Command(BaseCommand):
    help = "Import data/old_data.json into the local database"

    def handle(self, *args, **opts):
        path = Path(settings.BASE_DIR) / "data" / "old_data.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        t = data["tables"]

        # wipe (idempotent)
        for M in (models.Sale, models.StockHistory, models.SupplierLedger,
                  models.Purchase, models.PersonalExpense, models.Expense,
                  models.Transportation, models.PackingLabour,
                  models.BranchTransfer, models.Product):
            M.objects.all().delete()

        # sales
        sales = t.get("sales", [])
        for s in sales:
            models.Sale.objects.create(
                invoice_no=str(s.get("invoice_no") or ""),
                date=dt(s.get("date")),
                customer=s.get("customer") or "Walk-in",
                mobile=s.get("mobile") or "",
                payment_type=s.get("payment_type") or "Cash",
                total=s.get("total") or 0,
                items=s.get("items") or [],
                created_at=dt(s.get("created_at")),
            )

        # products derived from sale line-items (latest price wins)
        prod = {}
        for s in sales:
            for it in (s.get("items") or []):
                pid = it.get("id")
                prod[pid] = {
                    "ext_id": pid,
                    "name": (it.get("name") or "").strip(),
                    "unit": it.get("unit") or "Bags",
                    "rate_per_bag": it.get("price") or 0,
                }
        for p in prod.values():
            models.Product.objects.create(**p)

        # stock history
        for r in t.get("stock_history", []):
            models.StockHistory.objects.create(
                product_id=r.get("product_id"),
                qty=r.get("qty") or 0,
                type=r.get("type") or "ADD",
                created_at=dt(r.get("created_at")),
            )
        # update product stock = ADD - SALE
        for p in models.Product.objects.all():
            add = sum(h.qty for h in models.StockHistory.objects.filter(product_id=p.ext_id, type="ADD"))
            out = sum(h.qty for h in models.StockHistory.objects.filter(product_id=p.ext_id).exclude(type="ADD"))
            p.stock = add - out
            p.save(update_fields=["stock"])

        # supplier ledger
        for r in t.get("supplier_ledger", []):
            models.SupplierLedger.objects.create(
                bill_date=r.get("bill_date") or "", product=r.get("product") or "",
                bags=r.get("bags") or 0, kg=r.get("kg") or 0,
                rate_per_bag=r.get("rate_per_bag") or 0, rate_per_kg=r.get("rate_per_kg") or 0,
                amount=r.get("amount") or 0, advance_paid=r.get("advance_paid") or 0,
                payment_type=r.get("payment_type") or "", cash_amount=r.get("cash_amount") or 0,
                online_amount=r.get("online_amount") or 0, closing_date=r.get("closing_date") or "",
                closing_amount=r.get("closing_amount") or 0, pending_amount=r.get("pending_amount") or 0,
                created_at=dt(r.get("created_at")),
            )

        # purchases
        for r in t.get("purchases", []):
            models.Purchase.objects.create(**{
                f: r.get(f) or (0 if "weight" in f or "rate" in f or "cost" in f or f in
                   ("bags","vehicle_payment","brokerage","driver_tips","empty_bags",
                    "empty_bags_rate","petrol","food","others") else "")
                for f in ["company","product","company_weight","received_weight","bags",
                          "driver_name","driver_number","vehicle_number","vehicle_payment",
                          "brokerage","purchase_rate","rate_per_kg","packing_cost","total_cost",
                          "driver_tips","empty_bags","empty_bags_rate","petrol","food",
                          "others","others_desc","date"]
            })

        # personal expenditure
        for r in t.get("personal_expenditure", []):
            models.PersonalExpense.objects.create(
                title=r.get("title") or "", amount=r.get("amount") or 0,
                note=r.get("note") or "", date=r.get("date") or "",
            )

        models.ShopSettings.get()
        self.stdout.write(self.style.SUCCESS(
            f"Imported: {models.Sale.objects.count()} sales, "
            f"{models.Product.objects.count()} products, "
            f"{models.StockHistory.objects.count()} stock moves, "
            f"{models.SupplierLedger.objects.count()} ledger, "
            f"{models.Purchase.objects.count()} purchases, "
            f"{models.PersonalExpense.objects.count()} personal expenses"))
