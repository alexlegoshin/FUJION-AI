from decimal import Decimal

from shop.cart import Cart
from shop.money import format_rub


def invoice_total_line(cart: Cart, discount_percent=0):
    total = cart.total() * (Decimal(100) - Decimal(discount_percent)) / Decimal(100)
    return f"ИТОГО: {format_rub(total)}"
