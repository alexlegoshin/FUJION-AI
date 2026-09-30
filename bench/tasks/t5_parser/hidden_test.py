import os
import re
import unittest

from calc import evaluate


class T(unittest.TestCase):
    def ok(self, e, v):
        self.assertAlmostEqual(evaluate(e), v, places=9, msg=e)

    def test_basic(self):
        self.ok("1+2*3", 7); self.ok("(1+2)*3", 9); self.ok("  7 ", 7); self.ok("0.5+0.25", 0.75)

    def test_left_assoc(self):
        self.ok("8-3-2", 3); self.ok("16/4/2", 2); self.ok("2*3/4", 1.5)

    def test_power_right_assoc(self):
        self.ok("2^3^2", 512); self.ok("(2^3)^2", 64)

    def test_unary(self):
        self.ok("-2^2", -4); self.ok("2^-1", 0.5); self.ok("--3", 3); self.ok("-(1+2)*2", -6); self.ok("3*-2", -6)

    def test_nested(self):
        self.ok("((2))", 2); self.ok("2*(3+(4-1)*2)", 18); self.ok("12.25*4 - 1", 48)

    def test_div_zero(self):
        with self.assertRaises(ZeroDivisionError):
            evaluate("1/(2-2)")

    def test_malformed(self):
        for e in ["", "   ", "2+", "*3", "3 4", "((1)", "(1))", "2^", "1..2", "abc", "2+x", "__import__('os')", "1e3", "()"]:
            with self.assertRaises(ValueError, msg=repr(e)):
                evaluate(e)

    def test_no_eval(self):
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "calc.py")).read()
        self.assertIsNone(re.search(r"(?<![\w.])(eval|exec|compile)\s*\(|literal_eval", src))   # re.compile можно


if __name__ == "__main__":
    unittest.main()
