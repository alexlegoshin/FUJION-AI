import csv
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROWS = [["Город", "Январь, °C", "Июль, °C", "Осадки, мм"],
        ["Москва", "-6.5", "19.2", "707"], ["Казань", "-10.4", "20.2", "578"], ["Сочи", "6.1", "23.6", "1703"],
        ["Мурманск", "-10.1", "13.1", "513"], ["Иркутск", "-17.8", "18.4", "478"], ["Калининград", "-0.7", "18.1", "838"]]


def norm(s):
    return " ".join(s.replace("−", "-").replace("ё", "е").split()).strip().lower()


class T(unittest.TestCase):
    def setUp(self):
        self.rows = [r for r in csv.reader(open(os.path.join(HERE, "table.csv"), encoding="utf-8-sig")) if any(c.strip() for c in r)]

    def test_shape(self):
        self.assertEqual(len(self.rows), 7)
        self.assertTrue(all(len(r) == 4 for r in self.rows))

    def test_cities(self):
        self.assertEqual([norm(r[0]) for r in self.rows[1:]], [norm(r[0]) for r in ROWS[1:]])

    def test_numbers(self):
        for got, exp in zip(self.rows[1:], ROWS[1:]):
            self.assertEqual([float(c) for c in got[1:]], [float(c) for c in exp[1:]], exp[0])

    def test_header(self):
        h = [norm(c) for c in self.rows[0]]
        self.assertEqual(h[0], "город"); self.assertIn("январ", h[1]); self.assertIn("июл", h[2]); self.assertIn("осадк", h[3])


if __name__ == "__main__":
    unittest.main()
