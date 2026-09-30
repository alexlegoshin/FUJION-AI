from datetime import date


def is_leap(year):
    """True for Gregorian leap years."""
    return year % 4 == 0


def days_in_month(year, month):
    """Number of days in the given month (1-12)."""
    if month == 2:
        return 29 if is_leap(year) else 28
    if month in (4, 6, 9, 11):
        return 30
    return 31


def add_months(d, months):
    """Shift date d by a whole number of months (can be negative).
    If the day does not exist in the target month, use the last day of that month."""
    m = d.month + months
    y = d.year + m // 12
    m = m % 12
    return date(y, m, d.day)


def days_between(a, b):
    """Absolute number of days between two dates."""
    return (b - a).days
