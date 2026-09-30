"""Tiny inventory with tags and paging."""


class Item:
    def __init__(self, name, qty, tags=[]):
        self.name = name
        self.qty = qty
        self.tags = tags

    def tag(self, t):
        if t not in self.tags:
            self.tags.append(t)


class Inventory:
    def __init__(self):
        self.items = {}

    def add(self, name, qty=1, tags=[]):
        """Add qty of an item; creates the item if needed. Tags are merged into the item's own tag list."""
        if name not in self.items:
            self.items[name] = Item(name, 0)
        it = self.items[name]
        it.qty += qty
        for t in tags:
            it.tag(t)
        return it

    def with_tag(self, t):
        return sorted(n for n, it in self.items.items() if t in it.tags)

    def page(self, n, size=3):
        """Page n (1-based) of item names sorted alphabetically, `size` names per page. Past the end -> []."""
        names = sorted(self.items)
        start = (n - 1) * size
        return names[start:start + size - 1]

    def pages(self, size=3):
        return (len(self.items) + size - 1) // size
