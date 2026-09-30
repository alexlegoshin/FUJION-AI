"""Эталон t5: рекурсивный спуск. expr := term (('+'|'-') term)*; term := unary (('*'|'/') unary)*;
unary := '-' unary | power; power := atom ('^' unary)?; atom := number | '(' expr ')'."""
import re

TOK = re.compile(r"\s*(?:(\d+(?:\.\d+)?)|(.))")


def _tokens(s):
    out, pos = [], 0
    s = s.rstrip()
    while pos < len(s):
        m = TOK.match(s, pos)
        num, op = m.group(1), m.group(2)
        if num is not None:
            out.append(("n", float(num)))
        elif op in "+-*/^()":
            out.append(("o", op))
        else:
            raise ValueError(f"unexpected {op!r}")
        pos = m.end()
    return out


def evaluate(expr: str) -> float:
    t = _tokens(expr)
    i = 0

    def peek():
        return t[i] if i < len(t) else (None, None)

    def take(op=None):
        nonlocal i
        k, v = peek()
        if k is None or (op and v != op):
            raise ValueError("unexpected end" if k is None else f"expected {op}")
        i += 1
        return k, v

    def expr_():
        v = term()
        while peek()[1] in ("+", "-") and peek()[0] == "o":
            op = take()[1]; r = term(); v = v + r if op == "+" else v - r
        return v

    def term():
        v = unary()
        while peek()[0] == "o" and peek()[1] in ("*", "/"):
            op = take()[1]; r = unary()
            if op == "/":
                if r == 0:
                    raise ZeroDivisionError("division by zero")
                v = v / r
            else:
                v = v * r
        return v

    def unary():
        if peek() == ("o", "-"):
            take(); return -unary()
        return power()

    def power():
        b = atom()
        if peek() == ("o", "^"):
            take(); return b ** unary()
        return b

    def atom():
        k, v = take()
        if k == "n":
            return v
        if v == "(":
            r = expr_(); take(")"); return r
        raise ValueError(f"unexpected {v}")

    if not t:
        raise ValueError("empty")
    r = expr_()
    if i != len(t):
        raise ValueError("trailing tokens")
    return float(r)
