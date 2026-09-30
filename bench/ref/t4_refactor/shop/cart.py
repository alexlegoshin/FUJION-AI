from decimal import Decimal

from shop.money import format_rub


class Cart:
    def __init__(self):
        self.lines = []  # (name, unit_price, qty)

    def add(self, name, unit_price, qty=1):
        self.lines.append((name, Decimal(str(unit_price)), qty))

    def total(self):
        return sum((p * q for _, p, q in self.lines), Decimal("0"))

    def describe(self):
        return "\n".join(f"{name} x{q}: {format_rub(p * q)}" for name, p, q in self.lines)
