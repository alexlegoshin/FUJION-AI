from decimal import Decimal, ROUND_HALF_UP


def format_rub(amount) -> str:
    d = amount if isinstance(amount, Decimal) else Decimal(str(amount))
    d = d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = "-" if d < 0 else ""
    whole, frac = f"{abs(d):.2f}".split(".")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return f"{sign}{' '.join(groups)}.{frac} руб."
