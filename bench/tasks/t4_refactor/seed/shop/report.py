from decimal import Decimal


def daily_report(sales):
    """sales: list of (day, amount). One line per day, then the grand total."""
    lines = []
    grand = Decimal("0")
    for day, amount in sales:
        amount = Decimal(str(amount))
        grand += amount
        a = float(amount)
        lines.append(f"{day}: {a:,.2f} руб.".replace(",", " "))
    g = float(grand)
    lines.append(f"Всего: {g:,.2f} руб.".replace(",", " "))
    return "\n".join(lines)
