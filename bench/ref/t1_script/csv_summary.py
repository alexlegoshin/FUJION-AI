import csv
import sys


def main(path):
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    hdr, data = rows[0], rows[1:]
    for i, h in enumerate(hdr):
        vals = [r[i] for r in data if i < len(r) and r[i] != ""]
        try:
            nums = [float(v) for v in vals]
        except ValueError:
            continue
        if nums:
            print(f"{h}: count={len(nums)} mean={sum(nums) / len(nums):.2f} min={min(nums):.2f} max={max(nums):.2f}")


if __name__ == "__main__":
    main(sys.argv[1])
