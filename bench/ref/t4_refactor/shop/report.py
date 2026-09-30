from decimal import Decimal

from shop.money import format_rub


def daily_report(sales):
    """sales: list of (day, amount). One line per day, then the grand total."""
    lines = []
    grand = Decimal("0")
    for day, amount in sales:
        amount = Decimal(str(amount))
        grand += amount
        lines.append(f"{day}: {format_rub(amount)}")
    lines.append(f"Всего: {format_rub(grand)}")
    return "\n".join(lines)
