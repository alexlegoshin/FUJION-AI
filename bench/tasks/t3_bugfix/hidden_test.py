import unittest
from datetime import date
from dates_util import is_leap, days_in_month, add_months, days_between


class T(unittest.TestCase):
    def test_leap_rules(self):
        for y, v in ((2024, True), (2023, False), (1900, False), (2000, True), (2100, False), (2400, True)):
            self.assertEqual(is_leap(y), v, y)

    def test_days_in_month(self):
        self.assertEqual(days_in_month(1900, 2), 28)
        self.assertEqual(days_in_month(2000, 2), 29)
        self.assertEqual(days_in_month(2023, 4), 30)

    def test_add_dec_forward(self):
        self.assertEqual(add_months(date(2023, 12, 15), 1), date(2024, 1, 15))

    def test_add_to_december(self):
        self.assertEqual(add_months(date(2023, 11, 30), 1), date(2023, 12, 30))

    def test_add_backward(self):
        self.assertEqual(add_months(date(2024, 1, 15), -1), date(2023, 12, 15))

    def test_add_back_13(self):
        self.assertEqual(add_months(date(2024, 1, 31), -13), date(2022, 12, 31))

    def test_clamp_leap(self):
        self.assertEqual(add_months(date(2024, 3, 31), -1), date(2024, 2, 29))

    def test_clamp_nonleap(self):
        self.assertEqual(add_months(date(2023, 1, 31), 1), date(2023, 2, 28))

    def test_big(self):
        self.assertEqual(add_months(date(2020, 5, 31), 25), date(2022, 6, 30))

    def test_between(self):
        self.assertEqual(days_between(date(2024, 3, 10), date(2024, 3, 1)), 9)
        self.assertEqual(days_between(date(2024, 3, 1), date(2024, 3, 10)), 9)


if __name__ == "__main__":
    unittest.main()
