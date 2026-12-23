"""Which devices use the app, and an activity log, for the owner's /admin page.

Every visitor gets a random device id in a long-lived cookie. A device is
recorded once someone logs in on it (or tries to). Logins, logouts and every
saved change are written to the activity log. PINs and passwords are never
stored here.
"""
import logging
import re
import secrets

from django.urls import resolve, Resolver404
from django.utils import timezone

log = logging.getLogger(__name__)

COOKIE = "jkdev"
_KEY_OK = re.compile(r"^[A-Za-z0-9_-]{20,40}$")
SKIP = ("/static/", "/sw.js", "/favicon", "/django-admin", "/status.json")


# ---------------------------------------------------------------- device names
def describe(ua):
    """{'name': 'Pixel 7', 'os': 'Android 14', 'via': 'JK Traders app', 'app': True}"""
    ua = ua or ""
    app = "; wv)" in ua or " wv)" in ua
    os_ = ""
    m = re.search(r"Android ([\d.]+)(?:; ([^;)]+))?", ua)
    if m:
        os_ = f"Android {m[1]}"
        name = (m[2] or "").split(" Build/")[0].strip()
        if name in ("", "K", "wv", "Mobile"):
            name = "Android phone"
    elif "iPhone" in ua:
        name, os_ = "iPhone", "iOS"
    elif "iPad" in ua:
        name, os_ = "iPad", "iPadOS"
    elif "Windows" in ua:
        name, os_ = "Windows PC", "Windows"
    elif "Macintosh" in ua:
        name, os_ = "Mac", "macOS"
    elif "Linux" in ua:
        name, os_ = "Linux PC", "Linux"
    else:
        name = "Unknown device"
    if app:
        via = "JK Traders app"
    else:
        via = "Browser"
        for token, label in (("Edg/", "Edge"), ("OPR/", "Opera"), ("SamsungBrowser/", "Samsung Internet"),
                             ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("Safari/", "Safari")):
            if token in ua:
                via = label
                break
    return {"name": name, "os": os_, "via": via, "app": app}


def client_ip(request):
    ip = request.META.get("HTTP_X_REAL_IP") or ""
    if not ip:
        fwd = request.META.get("HTTP_X_FORWARDED_FOR", "")
        ip = fwd.split(",")[0].strip() if fwd else request.META.get("REMOTE_ADDR", "")
    return ip[:64]


# ---------------------------------------------------------------- audit actions
ADD_ACTIONS = {
    "sales": "Sale saved",
    "product_add": "Product added",
    "product_edit": "Product edited",
    "stock_add": "Stock added",
    "supplier_ledger_add": "Supplier ledger entry added",
    "purchase_add": "Purchase added",
    "personal_add": "Personal expense added",
    "expense_add": "Expense / salary added",
    "transportation_add": "Transportation added",
    "packing_labour_add": "Packing / labour added",
    "branch_transfer_add": "Branch transfer added",
}
# form fields that make a short, readable detail (never PIN / password fields)
DETAIL_FIELDS = ("customer", "name", "title", "company", "staff_name", "product_name",
                 "route_from", "driver_name", "type")
AMOUNT_FIELDS = ("amount", "total_amount", "total_cost", "qty")


def _detail(post):
    from .templatetags.money import inr
    parts = []
    for f in DETAIL_FIELDS:
        v = (post.get(f) or "").strip()
        if v:
            parts.append(v[:60])
            break
    if "item_product" in post:
        n = len(post.getlist("item_product"))
        parts.append(f"{n} item{'s' if n != 1 else ''}")
    for f in AMOUNT_FIELDS:
        v = (post.get(f) or "").strip()
        try:
            if v and float(v):
                parts.append(f"₹{inr(float(v))}" if f != "qty" else f"qty {v}")
                break
        except ValueError:
            pass
    return " · ".join(parts)[:200]


def _settings_action(do):
    if do == "password":
        return "Password changed"
    if do == "set_pin":
        return "Login PIN set / changed"
    if do == "remove_pin":
        return "Login PIN removed"
    if do == "reset_all":
        return "ALL DATA RESET"
    if do and do.startswith("reset_"):
        return "Reset: " + do[len("reset_"):].replace("_", " ")
    return "Settings changed"


def audit_event(request, response, user_before):
    """(action, detail, ok) for this request, or None when nothing to log."""
    try:
        name = resolve(request.path_info).url_name
    except Resolver404:
        return None
    post = request.POST if request.method == "POST" else None
    redirected = response.status_code in (301, 302, 303)
    if name == "login" and post is not None:
        how = "PIN" if post.get("mode") == "pin" else "password"
        if redirected:
            return (f"Login ({how})", "", True)
        return (f"Wrong {how}", "", False)
    if name == "logout":
        return ("Logout", "", True) if user_before else None
    if name == "owner_admin" and post is not None:
        do = post.get("do")
        if do == "maintenance":
            return (f"Maintenance mode {'ON' if post.get('on') == '1' else 'OFF'}", "", True)
        if do == "rename":
            return ("Device renamed", (post.get("label") or "")[:80], True)
        if do == "delete_device":
            return ("Device deleted", getattr(request, "_audit_detail", ""), True)
        if do == "audit_limit":
            return ("Activity limit set", getattr(request, "_audit_detail", ""), True)
        if do == "logout":
            return ("Admin logout", "", True)
        if do is None:
            return ("Admin login", "", True) if redirected else ("Admin: wrong PIN", "", False)
        return None
    if post is None or not redirected:
        return None
    if name == "settings":
        return (_settings_action(post.get("do")), "", True)
    if name in ADD_ACTIONS:
        return (ADD_ACTIONS[name], _detail(post), True)
    return None


AUDIT_LIMIT_MIN, AUDIT_LIMIT_MAX = 10, 100000


def prune_audit(limit=None):
    """Keep only the newest `limit` activity entries (set on the admin page)."""
    from .models import AuditLog, SiteSettings
    if limit is None:
        limit = SiteSettings.get().audit_limit
    cut = list(AuditLog.objects.order_by("-id").values_list("id", flat=True)[limit - 1:limit])
    if cut:
        AuditLog.objects.filter(id__lt=cut[0]).delete()


# ---------------------------------------------------------------- middleware
class DeviceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(SKIP):
            return self.get_response(request)
        key = request.COOKIES.get(COOKIE, "")
        new_key = None
        if not _KEY_OK.match(key):
            key = new_key = secrets.token_urlsafe(18)
        user_before = request.user.username if request.user.is_authenticated else ""
        response = self.get_response(request)
        try:
            self._record(request, response, key, user_before)
        except Exception:  # tracking must never break the app
            log.exception("device/audit tracking failed")
        if new_key:
            response.set_cookie(COOKIE, new_key, max_age=10 * 365 * 24 * 3600, httponly=True,
                                samesite="Lax", secure=request.is_secure())
        return response

    def _record(self, request, response, key, user_before):
        from .models import AuditLog, Device
        now = timezone.now()
        user_after = request.user.username if request.user.is_authenticated else ""
        event = audit_event(request, response, user_before)
        is_admin = request.path.startswith("/admin")
        dev = Device.objects.filter(key=key).first()
        # a device is recorded once it is logged in (or someone tries to log in on it)
        if not is_admin and (user_after or event):
            ua = request.META.get("HTTP_USER_AGENT", "")[:400]
            if dev is None:
                dev = Device.objects.create(key=key, user_agent=ua, username=user_after,
                                            ip=client_ip(request), hits=1,
                                            first_seen=now, last_seen=now)
            else:
                dev.user_agent = ua or dev.user_agent
                dev.username = user_after or dev.username
                dev.ip = client_ip(request)
                dev.hits += 1
                dev.last_seen = now
                dev.save(update_fields=["user_agent", "username", "ip", "hits", "last_seen"])
        if event:
            action, detail, ok = event
            who = "Owner (admin)" if is_admin else (user_after or user_before)
            AuditLog.objects.create(at=now, device=dev, username=who,
                                    action=action, detail=detail, ok=ok, ip=client_ip(request))
            prune_audit()
