import unittest

from inventory import Inventory, Item


class T(unittest.TestCase):
    def test_tags_isolated_add(self):
        inv = Inventory()
        inv.add("bolt", 1, ["metal"])
        inv.add("glue", 1)
        inv.add("nut", 1, ["metal", "small"])
        self.assertEqual(inv.items["glue"].tags, [])
        self.assertEqual(inv.with_tag("metal"), ["bolt", "nut"])
        self.assertEqual(inv.with_tag("small"), ["nut"])

    def test_tags_isolated_item(self):
        a, b = Item("a", 1), Item("b", 1)
        a.tag("x")
        self.assertEqual(b.tags, [])

    def test_caller_list_not_aliased(self):
        inv = Inventory()
        tags = ["red"]
        inv.add("cup", 1, tags)
        inv.items["cup"].tag("blue")
        self.assertEqual(tags, ["red"])

    def test_paging_complete(self):
        inv = Inventory()
        for n in "gfedcba":
            inv.add(n)
        pages = [inv.page(i, 3) for i in range(1, inv.pages(3) + 1)]
        self.assertEqual(pages, [["a", "b", "c"], ["d", "e", "f"], ["g"]])
        self.assertEqual(inv.page(4, 3), [])
        self.assertEqual(inv.page(1, 10), list("abcdefg"))

    def test_qty(self):
        inv = Inventory()
        inv.add("bolt", 5); inv.add("bolt", 2)
        self.assertEqual(inv.items["bolt"].qty, 7)


if __name__ == "__main__":
    unittest.main()
