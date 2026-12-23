#!/usr/bin/env python3
"""Compare a Verilator four-feature run with the committed Vivado XSim results.

Run `python3 scripts/run_gnn4.py --set all` (or --set smoke) first. It writes
results/gnn4/verilator_<set>.json. This script checks that every case in that
file passed and that its cycle count and transaction counters are identical to
the same case in results/gnn4/xsim_all.csv (Rohit Mandapati's Vivado 2025.1 XSim
run, committed in 714d0e0). It only reads files.

Usage: python3 scripts/check_gnn4_vs_xsim.py [results/gnn4/verilator_all.json]
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("pass", "cycles", "instrs", "idx_reads", "feature_reads", "wide_reads",
        "writes", "parallel_updates", "violations")


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results/gnn4/verilator_all.json"
    run = json.loads(path.read_text())["results"]
    with open(ROOT / "results/gnn4/xsim_all.csv", newline="") as f:
        xsim = {r["name"]: r for r in csv.DictReader(f)}
    bad = []
    for r in run:
        x = xsim.get(r["name"])
        if x is None:
            bad.append((r["name"], "not in xsim_all.csv"))
            continue
        bad += [(r["name"], f"{k}: verilator {r.get(k)} vs xsim {x[k]}")
                for k in KEYS if str(r.get(k)) != x[k]]
    failed = [r["name"] for r in run if r.get("pass") != 1]
    print(f"{len(run)} Verilator cases compared with xsim_all.csv: "
          f"{len(failed)} failed, {len(bad)} differences")
    for b in bad[:20]:
        print("  DIFF", *b)
    sys.exit(1 if bad or failed or not run else 0)


if __name__ == "__main__":
    main()
