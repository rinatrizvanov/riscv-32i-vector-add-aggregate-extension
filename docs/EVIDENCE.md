# Evidence map

Every headline number, where it comes from, and what it does and does not
cover. The numbers on the project page are recomputed from these files by
`scripts/build_site.py`. The build fails if any of them no longer matches the
value published in the final report.

There are three evidence classes, and they are never mixed in one ratio:

* **Vivado XSim functional simulation.** The single-feature runs use the
  real AMD AXI BRAM Controller IP. The four-feature runs use the custom
  banked memory.
* **Verilator RTL simulation** with a behavioral AXI4-Lite memory model
  (single-feature) or the synthesizable banked memory (four-feature).
* **Vivado out-of-context (OOC) implementation**, routed, with a 10 ns
  constraint and assumed I/O delays.

Nothing here comes from a physical FPGA board.

All cycle counts cover the complete program, from the first cycle after
reset release through EBREAK. That includes setup instructions, the kernel
and the result store(s) with their write responses. It excludes the
testbench's own readout.

## Single-feature study (A, B, C16, C32, C64)

Workload: `sum = Σ table[idx[i]] mod 2^32`, 4,096-entry table, N = 1,024
indices unless noted. The inputs are synthetic, graph-inspired index streams
(not real graph datasets) with five patterns: hub-heavy, power-law, uniform,
non-repeating, contiguous (`sw/datagen.py`). Held-out seeds 101–103 were
used for reporting. Seeds 1–3 were used only to choose A's unroll factor.
Baseline A is unrolled-16 scalar software on the unmodified CPU
(`baseline/rohit_13661534`).

| claim | value | simulator / memory | source file | measured source |
| --- | --- | --- | --- | --- |
| A → B | 19,886 → 4,128 cycles, **4.82×**, every pattern | XSim, AMD AXI BRAM Controller IP | `results/vivado/ip_{bench,c3264,full1024}.csv` | `1afa7b2` (bench), `3aeb40f` (full1024) |
| A → C16 / C32 / C64, hub-heavy | 2,958 / 2,578 / 2,467.3 cycles; **6.72× / 7.71× / 8.06×** | same | same | same |
| A → C64, power-law | 3,480 cycles, **5.71×** | same | same | same |
| uniform, non-repeating, contiguous | little or no additional gain from the cache: B → C64 ≤ 1.01× (A → C64 still 4.82–4.85×) | same | same | same |
| instruction fetches A vs B | 5,262 vs 9 (same 1,024 index + 1,024 table reads) | same, and Verilator | same, `results/bench.csv` | as above |
| hub-heavy hit rate C16 / C32 / C64 | 57.1% / 75.7% / 81.1% | Verilator, behavioral model (`pg078ish`) | `results/bench.csv` | `a11c69d` |
| real-IP vs behavioral | all 105 cases: cycles = behavioral − 1, every other counter identical | XSim vs Verilator | `results/vivado_summary.md` | — |
| CPU area, A / B / C16 / C32 / C64 | 1,311 / 1,493 / 1,592 / 1,616 / 1,683 LUTs (+13.9% … +28.4% vs A) | Vivado 2025.1 OOC, `control_unit` only, xck26 | `results/vivado/ooc/*_util_route.rpt` | `1afa7b2` |
| timing | all five met 10 ns; routed WNS 2.926–3.717 ns, WHS 0.038–0.107 ns | same | `results/vivado/ooc/*_timing_route.rpt` | `1afa7b2` |

Behavioral-model equivalents (Verilator, one cycle more than XSim in every
case) are in `results/summary.md`. That file also has the `slow`
memory-timing sensitivity check, where A → B is 4.06×.

**Scope limits.** The OOC numbers cover the CPU core only: no AXI IP, no
block RAM, no board I/O. Ports use an assumed 2 ns input/output delay (the
same value for min and max), `HD.CLK_SRC` is not set, and no Fmax is claimed.
No CPU + 1 MiB IP implementation was completed.

**Measured RTL.** All single-feature Vivado results were measured on
`control_unit.sv` blob `3c2d93b` (commits `1afa7b2` and `3aeb40f`). The
`control_unit.sv` on `main` is the merged four-feature version (blob
`bc12c40`). In Verilator with `VECTOR_EN=0` it gives identical results: 660/660
regression runs, 1,980 benchmark rows identical apart from the commit column,
and 81/81 IP case files through the real-IP testbench with a behavioral
stand-in. This was checked in a trial merge (EXPERIMENT_LOG E11) and again on
`main` at `6c1c005` (E12). It has **not** been re-run in Vivado.

## Four-feature study (A4, S4, W4, P4)

Workload: four 32-bit features per node, `result[k] = Σ table[idx[i]][k]`,
4,096 nodes, the same five index patterns, N = 64 / 256 / 1,024, seeds
101–103, `READ_DELAY` 0 and 2. All four configurations use the custom 128 KiB
banked memory (`gnn_banked_memory.sv`), not the AMD IP. The cache is
disabled. Baseline A4 is unrolled-16 scalar software on the unmodified CPU.
At fixed configuration, length and delay, every pattern and seed gives the
same cycle count.

| claim | value | simulator / memory | source file |
| --- | --- | --- | --- |
| A4 / S4 / W4 / P4, N = 1,024, READ_DELAY = 0 | 44,497 / 10,289 / 8,241 / 4,145 cycles | Vivado 2025.1 XSim, banked memory | `results/gnn4/xsim_all.csv` |
| A4 → P4, complete design | **10.74×** | same | same |
| W4 → P4, accumulation schedule only | **1.99×**; W4 − P4 = 4N in all 90 matched pairs | same | same |
| S4 → P4 | 2.48× | same | same |
| READ_DELAY = 2 | W4 → P4 1.50×, A4 → P4 9.38×, S4 → P4 2.49× | same | same |
| cycle formulas | READ_DELAY 0: W4 = 8N + 49, P4 = 4N + 49; READ_DELAY 2: 12N + 73, 8N + 73 | same | same |
| instructions | A4 11,415; S4/W4/P4 12 | same | same |
| correctness | 597/597 cases (237 directed, 360 benchmark), zero protocol violations | same | same |
| system area | A4 1,578, S4 2,221, W4 2,228, P4 2,463 LUTs; 32 BRAM tiles each | Vivado 2025.1 OOC, CPU + banked memory, xck26 | `results/gnn4/vivado_system.csv` |
| P4 vs W4 cost | +235 LUTs (+10.55%), +2 registers | same | same |
| timing | all four met 10 ns; P4 WNS 2.162 ns, WHS 0.055 ns | same | same |
| Verilator agreement | 597/597 pass with identical cycles and counters (2026-12-23, `main` `6c1c005`) | Verilator 5.054 | `scripts/check_gnn4_vs_xsim.py` (EXPERIMENT_LOG E12) |

**How to read 10.74× and 1.99×.** A4 → P4 is the whole design change:
11,415 instructions become 12, four scalar reads per neighbor become one
128-bit read, and the four additions happen together. The three measured
steps multiply to it: A4 → S4 4.32× (fused instruction), S4 → W4 1.25× (one
wide read; accumulation still serial), W4 → P4 1.99× (parallel accumulation).
Only the last step isolates parallel arithmetic, and W4 is a deliberately
serialized ablation, not an optimized sequential design.

**Provenance.** Rohit Mandapati ran the XSim matrix and the implementation
runs. The CSVs were committed with the source in `714d0e0` (XSim) and
`65be3a5` (implementation) on branch `parallel-gnn-aggregation`. No separate
source-version file or raw Vivado logs were committed for this study. The
four-feature RTL, harness and programs on `main` are byte-identical to
`65be3a5`.

**Scope limits.** The OOC area includes the CPU and its custom memory, so it
must not be compared with the single-feature CPU-only area. Same 10 ns /
assumed 2 ns I/O / no clock source qualifications. No Fmax, no board run.

## Not demonstrated

* Execution on any physical FPGA board (KV260 or other).
* Maximum clock frequency.
* Full-system implementation with the 1 MiB AMD AXI BRAM IP.
* Vivado results for the merged controller in the single-feature
  configurations.
* Real graph datasets or complete GNN applications. The inputs are synthetic,
  graph-inspired aggregation inputs.
