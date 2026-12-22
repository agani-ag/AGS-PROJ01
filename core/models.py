"""Data model for JK Traders — mirrors the mobile app's Supabase tables."""
from django.db import models


class Product(models.Model):
    # Seeded from sale line-items (the app stores product id/name/price on each sale).
    ext_id = models.IntegerField(null=True, blank=True, db_index=True)  # original product id
    name = models.CharField(max_length=200)
    unit = models.CharField(max_length=20, default="Bags")
    rate_per_bag = models.FloatField(default=0)
    rate_per_kg = models.FloatField(default=0)
    purchase_rate = models.FloatField(default=0)
    stock = models.FloatField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Sale(models.Model):
    invoice_no = models.CharField(max_length=40, blank=True, default="")
    date = models.DateTimeField()
    customer = models.CharField(max_length=120, blank=True, default="Walk-in")
    mobile = models.CharField(max_length=20, blank=True, default="")
    payment_type = models.CharField(max_length=20, blank=True, default="Cash")
    total = models.FloatField(default=0)
    items = models.JSONField(default=list)  # [{id,name,unit,price,qty,total}]
    created_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-date"]

    @property
    def bags(self):
        return sum((i.get("qty") or 0) for i in (self.items or []))


class StockHistory(models.Model):
    product_id = models.IntegerField(null=True, blank=True)
    qty = models.FloatField(default=0)
    type = models.CharField(max_length=20, default="ADD")  # ADD / SALE
    created_at = models.DateTimeField()

    class Meta:
        ordering = ["-created_at"]


class SupplierLedger(models.Model):
    bill_date = models.CharField(max_length=20, blank=True, default="")
    product = models.CharField(max_length=200, blank=True, default="")
    bags = models.FloatField(default=0)
    kg = models.FloatField(default=0)
    rate_per_bag = models.FloatField(default=0)
    rate_per_kg = models.FloatField(default=0)
    amount = models.FloatField(default=0)
    advance_paid = models.FloatField(default=0)
    payment_type = models.CharField(max_length=20, blank=True, default="")
    cash_amount = models.FloatField(default=0)
    online_amount = models.FloatField(default=0)
    closing_date = models.CharField(max_length=20, blank=True, default="")
    closing_amount = models.FloatField(default=0)
    pending_amount = models.FloatField(default=0)
    created_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class Purchase(models.Model):
    company = models.CharField(max_length=200, blank=True, default="")
    product = models.CharField(max_length=200, blank=True, default="")
    company_weight = models.FloatField(default=0)
    received_weight = models.FloatField(default=0)
    bags = models.FloatField(default=0)
    driver_name = models.CharField(max_length=120, blank=True, default="")
    driver_number = models.CharField(max_length=20, blank=True, default="")
    vehicle_number = models.CharField(max_length=40, blank=True, default="")
    vehicle_payment = models.FloatField(default=0)
    brokerage = models.FloatField(default=0)
    purchase_rate = models.FloatField(default=0)
    rate_per_kg = models.FloatField(default=0)
    packing_cost = models.FloatField(default=0)
    total_cost = models.FloatField(default=0)
    driver_tips = models.FloatField(default=0)
    empty_bags = models.FloatField(default=0)
    empty_bags_rate = models.FloatField(default=0)
    petrol = models.FloatField(default=0)
    food = models.FloatField(default=0)
    others = models.FloatField(default=0)
    others_desc = models.CharField(max_length=200, blank=True, default="")
    date = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        ordering = ["-id"]


class PersonalExpense(models.Model):
    title = models.CharField(max_length=200, blank=True, default="")
    amount = models.FloatField(default=0)
    note = models.CharField(max_length=300, blank=True, default="")
    date = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        ordering = ["-id"]


class Expense(models.Model):
    title = models.CharField(max_length=200, blank=True, default="")
    type = models.CharField(max_length=40, blank=True, default="Expense")  # Expense / Salary
    staff_name = models.CharField(max_length=120, blank=True, default="")
    amount = models.FloatField(default=0)
    note = models.CharField(max_length=300, blank=True, default="")
    date = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        ordering = ["-id"]


class Transportation(models.Model):
    vehicle_number = models.CharField(max_length=40, blank=True, default="")
    driver_name = models.CharField(max_length=120, blank=True, default="")
    driver_number = models.CharField(max_length=20, blank=True, default="")
    route_from = models.CharField(max_length=120, blank=True, default="")
    total_km = models.FloatField(default=0)
    vehicle_payment = models.FloatField(default=0)
    driver_tips = models.FloatField(default=0)
    amount = models.FloatField(default=0)
    date = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        ordering = ["-id"]


class PackingLabour(models.Model):
    bags = models.FloatField(default=0)
    rate_per_bag = models.FloatField(default=0)
    packing_cost = models.FloatField(default=0)
    note = models.CharField(max_length=300, blank=True, default="")
    date = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        ordering = ["-id"]


class BranchTransfer(models.Model):
    product = models.CharField(max_length=200, blank=True, default="")
    bags = models.FloatField(default=0)
    route_from = models.CharField(max_length=120, blank=True, default="")
    route_to = models.CharField(max_length=120, blank=True, default="")
    note = models.CharField(max_length=300, blank=True, default="")
    date = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        ordering = ["-id"]


class ShopSettings(models.Model):
    company = models.CharField(max_length=200, default="JK Traders")
    phone = models.CharField(max_length=40, blank=True, default="")
    address = models.CharField(max_length=300, blank=True, default="")

    @classmethod
    def get(cls):
        return cls.objects.first() or cls.objects.create()
