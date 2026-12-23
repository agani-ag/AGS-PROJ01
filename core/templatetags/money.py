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
