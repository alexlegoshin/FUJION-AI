from decimal import Decimal

from shop.cart import Cart


def invoice_total_line(cart: Cart, discount_percent=0):
    total = cart.total() * (Decimal(100) - Decimal(discount_percent)) / Decimal(100)
    # money formatting (copied from cart.py and slightly changed at some point)
    amount = round(total, 2)
    sign = "-" if amount < 0 else ""
    whole, frac = f"{abs(amount):.2f}".split(".")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return f"ИТОГО: {sign}{' '.join(groups)}.{frac} руб."
