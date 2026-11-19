"""Short-lived agent-window leases. Never store keyboard data or restart models on a heartbeat."""
import time


def family(model):
    return model[:-2] if model and model.endswith("x2") else model


class Leases:
    def __init__(self, ttl=75, clock=time.monotonic):
        self.ttl = ttl
        self.clock = clock
        self.items = {}

    def active(self):
        now = self.clock()
        for addr in [a for a, v in self.items.items() if now - v["seen"] >= self.ttl]:
            self.items.pop(addr, None)
        return self.items

    def touch(self, addr, selected, current=None):
        self.active()
        if addr not in self.items and len(self.items) >= 128:
            oldest = min(self.items, key=lambda a: self.items[a]["seen"])
            self.items.pop(oldest)
        self.items[addr] = {"selected": selected, "current": current, "seen": self.clock()}

    def close(self, addr):
        self.items.pop(addr, None)

    def owns(self, model, except_addr=None):
        return any(addr != except_addr and family(model) in {family(v["selected"]), family(v["current"])}
                   for addr, v in self.active().items())

    def snapshot(self):
        now = self.clock()
        return [{"addr": a, "model": v["selected"], "current": v["current"], "age_s": round(now - v["seen"], 1)}
                for a, v in self.active().items()]
