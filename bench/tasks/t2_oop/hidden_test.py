import unittest
from inventory import Item, Inventory


class T(unittest.TestCase):
    def test_item_ok(self):
        self.assertEqual(Item("a", 2.5, 4).total, 10.0)

    def test_item_bad_name(self):
        with self.assertRaises(ValueError):
            Item("", 1, 1)

    def test_item_bad_price(self):
        with self.assertRaises(ValueError):
            Item("a", -1, 1)

    def test_item_bad_qty(self):
        for q in (-1, 1.5, "3"):
            with self.assertRaises(ValueError):
                Item("a", 1, q)

    def test_total_readonly(self):
        with self.assertRaises(AttributeError):
            Item("a", 1, 1).total = 5

    def test_add_merge(self):
        inv = Inventory()
        inv.add(Item("a", 2, 1))
        inv.add(Item("a", 2, 3))
        self.assertEqual(len(inv), 1)
        self.assertEqual(inv.total_value(), 8)

    def test_add_conflict(self):
        inv = Inventory()
        inv.add(Item("a", 2, 1))
        with self.assertRaises(ValueError):
            inv.add(Item("a", 3, 1))

    def test_remove(self):
        inv = Inventory()
        inv.add(Item("a", 2, 3))
        inv.remove("a", 1)
        self.assertEqual(inv.total_value(), 4)
        inv.remove("a", 2)
        self.assertEqual(len(inv), 0)
        self.assertNotIn("a", inv)

    def test_remove_errors(self):
        inv = Inventory()
        inv.add(Item("a", 2, 3))
        with self.assertRaises(KeyError):
            inv.remove("b", 1)
        with self.assertRaises(ValueError):
            inv.remove("a", 4)

    def test_most_valuable(self):
        inv = Inventory()
        self.assertIsNone(inv.most_valuable())
        inv.add(Item("a", 2, 3))
        inv.add(Item("b", 10, 1))
        inv.add(Item("c", 1, 1))
        self.assertEqual(inv.most_valuable().name, "b")

    def test_contains(self):
        inv = Inventory()
        inv.add(Item("x", 1, 1))
        self.assertIn("x", inv)
        self.assertNotIn("y", inv)


if __name__ == "__main__":
    unittest.main()
