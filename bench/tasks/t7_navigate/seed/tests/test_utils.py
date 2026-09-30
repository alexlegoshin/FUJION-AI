import unittest

from weatherapp.utils.text import title
from weatherapp.utils.units import c_to_f


class T(unittest.TestCase):
    def test_title(self):
        self.assertEqual(title("new york"), "New York")

    def test_units(self):
        self.assertEqual(c_to_f(100), 212)
