import unittest

from inventory import Inventory


class T(unittest.TestCase):
    def test_add_and_qty(self):
        inv = Inventory()
        inv.add("bolt", 5)
        inv.add("bolt", 2)
        self.assertEqual(inv.items["bolt"].qty, 7)

    def test_pages_count(self):
        inv = Inventory()
        for n in "abcdefg":
            inv.add(n)
        self.assertEqual(inv.pages(3), 3)


if __name__ == "__main__":
    unittest.main()
