from decimal import Decimal, ROUND_HALF_UP


class Cart:
    def __init__(self):
        self.lines = []  # (name, unit_price, qty)

    def add(self, name, unit_price, qty=1):
        self.lines.append((name, Decimal(str(unit_price)), qty))

    def total(self):
        return sum((p * q for _, p, q in self.lines), Decimal("0"))

    def describe(self):
        out = []
        for name, p, q in self.lines:
            amount = (p * q).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            sign = "-" if amount < 0 else ""
            whole, frac = f"{abs(amount):.2f}".split(".")
            groups = []
            while len(whole) > 3:
                groups.insert(0, whole[-3:])
                whole = whole[:-3]
            groups.insert(0, whole)
            out.append(f"{name} x{q}: {sign}{' '.join(groups)}.{frac} руб.")
        return "\n".join(out)
