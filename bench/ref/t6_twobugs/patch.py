"""Эталон t6: общий изменяемый список по умолчанию + потеря последнего элемента страницы."""
p = "inventory.py"
s = open(p).read()
s = s.replace("def __init__(self, name, qty, tags=[]):", "def __init__(self, name, qty, tags=None):")
s = s.replace("self.tags = tags\n", "self.tags = list(tags) if tags else []\n")
s = s.replace("def add(self, name, qty=1, tags=[]):", "def add(self, name, qty=1, tags=()):")
s = s.replace("return names[start:start + size - 1]", "return names[start:start + size]")
open(p, "w").write(s)
