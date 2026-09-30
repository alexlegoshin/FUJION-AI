import unittest

from shop.cart import Cart
from shop.invoice import invoice_total_line
from shop.report import daily_report


class T(unittest.TestCase):
    def test_cart(self):
        c = Cart(); c.add("чайник", 2499.9, 2)
        self.assertEqual(c.describe(), "чайник x2: 4 999.80 руб.")

    def test_invoice(self):
        c = Cart(); c.add("стол", 12000, 1)
        self.assertEqual(invoice_total_line(c, 10), "ИТОГО: 10 800.00 руб.")

    def test_report(self):
        self.assertEqual(daily_report([("пн", 1500), ("вт", 250.5)]), "пн: 1 500.00 руб.\nвт: 250.50 руб.\nВсего: 1 750.50 руб.")


if __name__ == "__main__":
    unittest.main()
