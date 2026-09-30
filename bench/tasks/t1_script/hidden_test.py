import subprocess, sys, unittest, csv, os, tempfile

ROWS = [["id", "name", "score", "temp", "mixed", "empty", "big"],
        ["1", "alpha", "3.5", "-2", "5", "", "1e3"],
        ["2", "beta", "", "4.25", "n/a", "", "2500"],
        ["3", "gamma", "7", "1", "7", "", "-0.5"],
        ["4", "delta", "10.125", "-3.75", "", "", "0"]]


def ref(rows):
    hdr, data = rows[0], rows[1:]
    out = []
    for i, h in enumerate(hdr):
        vals = [r[i] for r in data if r[i] != ""]
        try:
            nums = [float(v) for v in vals]
        except ValueError:
            continue
        if not nums:
            continue
        out.append(f"{h}: count={len(nums)} mean={sum(nums)/len(nums):.2f} min={min(nums):.2f} max={max(nums):.2f}")
    return out


class T(unittest.TestCase):
    def run_on(self, rows):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "t.csv")
        with open(p, "w", newline="") as f:
            csv.writer(f).writerows(rows)
        r = subprocess.run([sys.executable, "csv_summary.py", p], capture_output=True, text=True, timeout=30)
        return [l.strip() for l in r.stdout.strip().splitlines() if l.strip()]

    def test_full(self):
        self.assertEqual(self.run_on(ROWS), ref(ROWS))

    def test_first_line(self):
        self.assertEqual(self.run_on(ROWS)[:1], ref(ROWS)[:1])

    def test_skips_mixed(self):
        self.assertFalse(any(l.startswith("mixed:") for l in self.run_on(ROWS)))

    def test_skips_empty(self):
        self.assertFalse(any(l.startswith("empty:") for l in self.run_on(ROWS)))

    def test_single_row(self):
        rows = [["a", "b"], ["2", "x"]]
        self.assertEqual(self.run_on(rows), ref(rows))


if __name__ == "__main__":
    unittest.main()
