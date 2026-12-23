"""Data model for JK Traders — mirrors the mobile app's Supabase tables."""
import json
from django.conf import settings
from django.db import models

from .templatetags.money import inr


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

    # payment_type holds "Cash", "Online", or a JSON online breakdown like
    # {"type":"Online","phonepe":0,"gpay":150,"paytm":0,"other":1000}.
    PAY_LABELS = {"phonepe": "PhonePe", "gpay": "GPay", "paytm": "Paytm",
                  "other": "Other", "cash": "Cash"}

    def _pay_json(self):
        pt = (self.payment_type or "").strip()
        if pt.startswith("{"):
            try:
                return json.loads(pt)
            except (ValueError, TypeError):
                return None
        return None

    @property
    def is_online(self):
        pt = (self.payment_type or "").strip().lower()
        return pt.startswith("{") or pt == "online"

    @property
    def pay_mode(self):
        """Short clean label: 'Cash' or 'Online' (never raw JSON)."""
        if self._pay_json() is not None:
            return "Online"
        return (self.payment_type or "Cash").strip() or "Cash"

    @property
    def pay_breakdown(self):
        """List of (method, amount) for the online split, non-zero only."""
        d = self._pay_json() or {}
        return [(self.PAY_LABELS.get(k, k.title()), v)
                for k, v in d.items() if k != "type" and v]

    @property
    def pay_label(self):
        """Readable payment summary, e.g. 'Online · GPay ₹150, Other ₹1000'."""
        parts = self.pay_breakdown
        if parts:
            return "Online · " + ", ".join(f"{m} \u20b9{inr(v)}" for m, v in parts)
        return self.pay_mode

    @property
    def online_total(self):
        d = self._pay_json()
        if d is not None:
            return sum(v for k, v in d.items()
                       if k != "type" and isinstance(v, (int, float)))
        return self.total if self.pay_mode.lower() == "online" else 0

    @property
    def cash_total(self):
        return 0 if self.is_online else (self.total or 0)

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


class LoginPin(models.Model):
    """Optional 4-digit PIN: typing it on the login screen logs this user in.
    Only a hash is stored. Wrong guesses lock PIN login for everyone, for
    longer each time (password login keeps working)."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="login_pin")
    pin_hash = models.CharField(max_length=128)
    failed = models.PositiveSmallIntegerField(default=0)
    strikes = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class SiteSettings(models.Model):
    """Owner-only switches (see /admin). One row."""
    maintenance = models.BooleanField(default=False)
    audit_limit = models.PositiveIntegerField(default=100)  # activity entries to keep
    failed = models.PositiveSmallIntegerField(default=0)
    strikes = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get(cls):
        return cls.objects.first() or cls.objects.create()


class Device(models.Model):
    """A phone or browser that used the app (random id kept in a cookie)."""
    key = models.CharField(max_length=40, unique=True)
    label = models.CharField(max_length=80, blank=True, default="")  # owner's own name for it
    user_agent = models.CharField(max_length=400, blank=True, default="")
    username = models.CharField(max_length=150, blank=True, default="")
    ip = models.CharField(max_length=64, blank=True, default="")
    hits = models.PositiveIntegerField(default=0)
    first_seen = models.DateTimeField()
    last_seen = models.DateTimeField()

    class Meta:
        ordering = ["-last_seen"]

    @property
    def kind(self):
        from .devices import describe
        return describe(self.user_agent)


class AuditLog(models.Model):
    """What happened, when, on which device (shown on the owner's /admin page)."""
    at = models.DateTimeField(db_index=True)
    device = models.ForeignKey(Device, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="events")
    username = models.CharField(max_length=150, blank=True, default="")
    action = models.CharField(max_length=120)
    detail = models.CharField(max_length=200, blank=True, default="")
    ok = models.BooleanField(default=True)
    ip = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        ordering = ["-at"]
