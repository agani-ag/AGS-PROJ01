"""Indian rupee number formatting: 1,92,700 / 12,34,567.50."""
from django import template

register = template.Library()


def inr(value, places=None):
    """Group digits the Indian way (last 3, then pairs).

    places=None keeps up to 2 decimals and drops them for whole numbers;
    an int gives exactly that many decimals (like floatformat)."""
    try:
        n = float(value or 0)
    except (TypeError, ValueError):
        return value
    if places is None:
        n = round(n, 2)
        places = 0 if n == int(n) else 2
    places = int(places)
    text = f"{abs(n):.{places}f}"
    whole, _, frac = text.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        pairs = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        if head:
            pairs.insert(0, head)
        whole = ",".join(pairs + [tail])
    sign = "-" if n < 0 and float(text) != 0 else ""
    return sign + whole + ("." + frac if frac else "")


register.filter("inr", inr)


# ---------------------------------------------------------------- dates
import re
from datetime import date, datetime, timedelta, timezone as dt_timezone

from django.utils import timezone

_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[T ](\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?)?"
                  r"\s*(Z|[+-]\d{2}:?\d{2})?$")
_DMY = re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$")


def to_local_date(value):
    """The calendar date (India time) of any stored date value: a date or
    datetime, 'YYYY-MM-DD' from the forms, a full ISO timestamp from the
    imported data (UTC, any fraction length), or 'D/M/YYYY'. None if unknown."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return timezone.localtime(value).date() if timezone.is_aware(value) else value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    m = _ISO.match(text)
    try:
        if m:
            y, mo, d, hh, mm, ss, tz = m.groups()
            if hh is None:
                return date(int(y), int(mo), int(d))
            dt = datetime(int(y), int(mo), int(d), int(hh), int(mm), int(ss or 0))
            if tz:
                if tz == "Z":
                    offset = timedelta(0)
                else:
                    sign = -1 if tz[0] == "-" else 1
                    digits = tz[1:].replace(":", "")
                    offset = sign * timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))
                dt = dt.replace(tzinfo=dt_timezone(offset))
                return timezone.localtime(dt).date()
            return dt.date()
        m = _DMY.match(text)
        if m:
            d, mo, y = m.groups()
            return date(int(y), int(mo), int(d))
    except ValueError:
        return None
    return None


def dmy(value):
    """Show any stored date as DD/MM/YYYY (India time); '—' when empty."""
    d = to_local_date(value)
    if d:
        return d.strftime("%d/%m/%Y")
    return value if value not in (None, "") else "—"


register.filter("dmy", dmy)
