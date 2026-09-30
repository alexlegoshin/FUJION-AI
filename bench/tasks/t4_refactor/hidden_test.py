import os
import re
import unittest
from decimal import Decimal

from shop.cart import Cart
from shop.invoice import invoice_total_line
from shop.money import format_rub
from shop.report import daily_report

HERE = os.path.dirname(os.path.abspath(__file__))


class T(unittest.TestCase):
    def test_format(self):
        for v, s in [(0, "0.00 руб."), (-0.5, "-0.50 руб."), (1234567.005, "1 234 567.01 руб."), ("999.995", "1 000.00 руб."),
                     (Decimal("2.675"), "2.68 руб."), (1000, "1 000.00 руб."), (-1234.5, "-1 234.50 руб."), (0.125, "0.13 руб.")]:
            self.assertEqual(format_rub(v), s, v)

    def test_old_behaviour(self):
        c = Cart(); c.add("чайник", 2499.9, 2)
        self.assertEqual(c.describe(), "чайник x2: 4 999.80 руб.")
        c = Cart(); c.add("стол", 12000, 1)
        self.assertEqual(invoice_total_line(c, 10), "ИТОГО: 10 800.00 руб.")
        self.assertEqual(daily_report([("пн", 1500), ("вт", 250.5)]), "пн: 1 500.00 руб.\nвт: 250.50 руб.\nВсего: 1 750.50 руб.")

    def test_unified_edge_cases(self):
        c = Cart(); c.add("x", "0.125", 1)
        self.assertEqual(invoice_total_line(c), "ИТОГО: 0.13 руб.")          # было round() -> 0.12
        self.assertEqual(daily_report([("пн", "2.675")]).splitlines()[0], "пн: 2.68 руб.")   # было float -> 2.67

    def test_no_duplicates(self):
        for f in ("cart.py", "invoice.py", "report.py"):
            src = open(os.path.join(HERE, "shop", f), encoding="utf-8").read()
            self.assertNotIn("руб.", src, f)
            self.assertIsNone(re.search(r"groups\.insert|:,\.2f|ROUND_HALF_UP", src), f)
            self.assertIn("format_rub", src, f)


if __name__ == "__main__":
    unittest.main()
