import unittest
from datetime import date
from dates_util import is_leap, days_in_month, add_months, days_between


class TestDates(unittest.TestCase):
    def test_leap(self):
        self.assertTrue(is_leap(2024))
        self.assertFalse(is_leap(1900))

    def test_add_months_clamp(self):
        self.assertEqual(add_months(date(2023, 1, 31), 1), date(2023, 2, 28))

    def test_days_between(self):
        self.assertEqual(days_between(date(2024, 3, 10), date(2024, 3, 1)), 9)


if __name__ == "__main__":
    unittest.main()
