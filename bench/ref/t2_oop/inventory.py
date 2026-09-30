class Item:
    def __init__(self, name, price, qty):
        if not name:
            raise ValueError("empty name")
        if price < 0:
            raise ValueError("negative price")
        if not isinstance(qty, int) or isinstance(qty, bool) or qty < 0:
            raise ValueError("bad qty")
        self.name, self.price, self.qty = name, price, qty

    @property
    def total(self):
        return self.price * self.qty


class Inventory:
    def __init__(self):
        self._items = {}

    def add(self, item):
        cur = self._items.get(item.name)
        if cur is None:
            self._items[item.name] = item
        elif cur.price == item.price:
            cur.qty += item.qty
        else:
            raise ValueError("price differs")

    def remove(self, name, qty):
        if name not in self._items:
            raise KeyError(name)
        cur = self._items[name]
        if qty > cur.qty:
            raise ValueError("not enough")
        cur.qty -= qty
        if cur.qty == 0:
            del self._items[name]

    def total_value(self):
        return float(sum(i.total for i in self._items.values()))

    def most_valuable(self):
        return max(self._items.values(), key=lambda i: i.total, default=None)

    def __len__(self):
        return len(self._items)

    def __contains__(self, name):
        return name in self._items
