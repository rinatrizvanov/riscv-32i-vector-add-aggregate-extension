#!/usr/bin/env python3
"""Compare a regenerated benchmark CSV with the committed results/bench.csv.

The committed file was produced at commit a11c69d (its `commit` column). A rerun
stamps the commit it ran on, so that column is ignored; every other column of
every row must be identical. Only reads files.

Usage: python3 scripts/compare_bench.py build/check/bench.csv [results/bench.csv]
"""
import csv
import sys

new_path = sys.argv[1]
old_path = sys.argv[2] if len(sys.argv) > 2 else "results/bench.csv"
with open(old_path, newline="") as f:
    old = list(csv.reader(f))
with open(new_path, newline="") as f:
    new = list(csv.reader(f))
assert old[0] == new[0] and old[0][0] == "commit", "header differs"
diff = [i for i, (a, b) in enumerate(zip(old, new)) if a[1:] != b[1:]]
same = len(old) == len(new) and not diff
print(f"{len(new) - 1} rows (committed: {len(old) - 1}); recorded at {sorted({r[0] for r in old[1:]})}, "
      f"rerun at {sorted({r[0] for r in new[1:]})}: "
      + ("identical apart from the commit column" if same else f"{len(diff)} rows differ, e.g. row {diff[:5]}"))
sys.exit(0 if same else 1)
