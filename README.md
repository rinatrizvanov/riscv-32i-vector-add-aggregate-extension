# Accelerating Graph Aggregation on a RISC-V Subset Processor

Custom instructions, a table-value cache and four-feature parallel
accumulation for a multicycle RV32I-subset CPU. This is a CS391R1 (Computer &
Memory Architectures) project by Rinat Rizvanov and Rohit Mandapati,
December 2026.

**Project page:** <https://rinatrizvanov.github.io/riscv-32i-vector-add-aggregate-extension/>
· [Final report (PDF)](docs/submission/Final_Project_Report.pdf)
· [Slides (PDF)](docs/submission/CS391R1_Final_Presentation.pdf)
· [Evidence map](docs/EVIDENCE.md)
· [Reproducing](docs/REPRODUCING.md)
· Summary figures: [single-feature](docs/figures/share_single_feature.png), [four-feature](docs/figures/share_four_feature.png)
· Original team repository: [rohitmandapati/riscv-32i-vector-add-aggregate-extension](https://github.com/rohitmandapati/riscv-32i-vector-add-aggregate-extension)

> **Evidence status.** All results come from RTL simulation (Verilator and
> Vivado 2025.1 XSim) and out-of-context Vivado implementation. Nothing has
> run on a physical FPGA board, and no maximum clock frequency is claimed.
> Every speedup is a simulated cycle-count ratio for the complete program,
> from reset release to EBREAK.

## The problem

Graph neural networks update each node from its neighbors. The core step is
indexed aggregation, `sum = Σ table[indices[i]]`: read a neighbor ID, look
up that neighbor's feature, add it. On the original multicycle CPU every
neighbor costs five instructions, and every instruction fetch shares the one
AXI4-Lite port with the data reads. For 1,024 neighbors, the best software
loop issues 5,262 instruction fetches to make 2,048 data reads.

The workloads are **synthetic, graph-inspired aggregation inputs**: index
streams generated with hub-heavy, power-law, uniform, non-repeating and
contiguous patterns (`sw/datagen.py`). They are not real graph datasets, and
the project does not implement a complete GNN application.

## What was built

Both extensions use the custom-0 opcode (`0x0B`) and live in one
`control_unit.sv`:

| study | instructions | configurations | memory | docs |
| --- | --- | --- | --- | --- |
| Single-feature indexed reduction + optional cache | `cfgtab`, `redsum` | **A** (software on the original CPU), **B** (`redsum`), **C16/C32/C64** (+ 16/32/64-entry direct-mapped table-value cache) | AMD AXI BRAM Controller IP, 1 MiB | [ISA spec](docs/ISA_EXTENSION.md) |
| Four-feature aggregation (`VECTOR_EN=1`) | `cfgtab`, `cfgout`, `redsum4` | **A4** (software), **S4** (scalar reads), **W4** (128-bit read, serial adds), **P4** (128-bit read, parallel adds) | custom 128 KiB four-bank memory with a native 128-bit read port | [design notes](docs/GNN4_EXTENSION.md) |

The two studies use different memories and different workloads (one sum vs
four). Their numbers are compared only within each study.

## Results at a glance

| claim | workload | simulator and memory | baseline | value |
| --- | --- | --- | --- | --- |
| instruction fusion, A → B | N = 1,024 synthetic indices, any of 5 patterns, seeds 101–103 | Vivado XSim, AMD AXI BRAM IP | unrolled-16 software, original CPU | 19,886 → 4,128 cycles, **4.82×** |
| + 64-entry cache, A → C64 | same, **hub-heavy indices** | same | same | 2,467.3 cycles, **8.06×** (power-law 5.71×; uniform 4.85×) |
| complete four-feature design, A4 → P4 | N = 1,024 synthetic indices × 4 features, READ_DELAY = 0 | Vivado XSim, custom banked memory | unrolled-16 software, original CPU | 44,497 → 4,145 cycles, **10.74×** |
| parallel accumulation only, W4 → P4 | same | same | W4: same wide read, serial adds | 8,241 → 4,145 cycles, **1.99×** (1.50× at READ_DELAY = 2) |

**10.74× vs 1.99×.** A4 → P4 includes everything: 11,415 instructions
become 12, four 32-bit reads per neighbor become one 128-bit read, and the
four additions happen together. Measured step by step: A4 → S4 is 4.32× (fused
instruction), S4 → W4 is 1.25× (wide read), and W4 → P4 is 1.99× (parallel
accumulation). Only the last step isolates the accumulation schedule. P4
saves exactly 4 cycles per neighbor in all 90 matched benchmark pairs.

**Hardware cost.** Vivado 2025.1 out-of-context, xck26, 10 ns constraint,
routed:

| single-feature (CPU only) | A | B | C16 | C32 | C64 |
| --- | --- | --- | --- | --- | --- |
| CLB LUTs | 1,311 | 1,493 (+13.9%) | 1,592 (+21.4%) | 1,616 (+23.3%) | 1,683 (+28.4%) |
| routed setup WNS | 3.695 ns | 2.926 ns | 3.540 ns | 3.717 ns | 3.668 ns |

| four-feature (CPU + banked memory) | A4 | S4 | W4 | P4 |
| --- | --- | --- | --- | --- |
| LUTs | 1,578 | 2,221 | 2,228 | 2,463 |
| BRAM tiles | 32 | 32 | 32 | 32 |
| routed setup WNS | 2.578 ns | 2.342 ns | 2.425 ns | 2.162 ns |

Every implementation met timing with positive setup and hold slack. These are
out-of-context runs with an **assumed 2 ns I/O delay** and no top-level clock
source, so they establish neither a maximum frequency nor full-system timing.
The two tables measure different scopes and must not be compared with each
other. No full-system build with the 1 MiB AMD IP was completed.

Every number above is recomputed from the raw result files, and checked, by
`scripts/build_site.py`. The source file for each one is listed in
[docs/EVIDENCE.md](docs/EVIDENCE.md).

## Single-feature results in detail

Three evidence classes, kept separate: (1) Verilator with a behavioral
AXI4-Lite memory model, (2) Vivado XSim with the real AMD
`axi_bram_ctrl_0`, (3) CPU-only OOC implementation.

**Vivado XSim with the AMD IP.** 105/105 cases pass with the correct sum:
8 seed-101 cases per configuration, plus N = 1,024 for all five patterns and
seeds 101–103. In every case the real-IP cycle count is exactly one below the
behavioral run of the same case. The real-IP testbench has no start-up cycle,
so this is a measurement-window difference. Fetches, index reads, table
reads, hits and misses are identical. Mean cycles at N = 1,024, seeds 101–103:

| pattern | A | B | C16 | C32 | C64 | A→C64 |
| --- | --- | --- | --- | --- | --- | --- |
| hub-heavy | 19,886 | 4,128 | 2,958 | 2,578 | 2,467 | 8.06× |
| power-law | 19,886 | 4,128 | 3,794 | 3,667 | 3,480 | 5.71× |
| uniform | 19,886 | 4,128 | 4,124 | 4,118 | 4,103 | 4.85× |
| nonrepeating, contiguous | 19,886 | 4,128 | 4,128 | 4,128 | 4,128 | 4.82× |

**Verilator, behavioral memory model** (`pg078ish` timing, held-out seeds
101–103, N = 1,024; checked against `results/summary.json` by
`scripts/audit_measurements.py`):

| pattern | A | B | C16 | A→B | B→C16 | B→C64 |
| --- | --- | --- | --- | --- | --- | --- |
| hub-heavy | 19,887 | 4,129 | 2,959 | 4.82× | 1.40× | 1.67× |
| power-law | 19,887 | 4,129 | 3,795 | 4.82× | 1.09× | 1.19× |
| uniform | 19,887 | 4,129 | 4,125 | 4.82× | 1.00× | 1.01× |
| nonrepeating | 19,887 | 4,129 | 4,129 | 4.82× | 1.00× | 1.00× |
| contiguous | 19,887 | 4,129 | 4,129 | 4.82× | 1.00× | 1.00× |

On uniform, non-repeating and contiguous indices the cache gives little or no
**additional** gain over uncached `redsum` (B → C64 at most 1.01×). The custom
instruction still improves on the software baseline for every pattern: A → B
is 4.82×, and A → C64 is 4.82–4.85×.

Hub-heavy hit rates are 57.1% (C16), 75.7% (C32) and 81.1% (C64). Only 16 hub
nodes exist, but in a direct-mapped cache they collide in the same sets. A
miss costs no extra cycle, because the lookup happens on the index read; a hit
saves the table read. Full tables, including the `slow` memory-timing check:
[results/summary.md](results/summary.md),
[results/vivado_summary.md](results/vivado_summary.md). Protocol, failures and
fixes: [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md).

**Which RTL was measured.** The single-feature Vivado results were measured
on the pre-merge controller (`control_unit.sv` blob `3c2d93b`, commits
`1afa7b2` and `3aeb40f`). `main` contains the merged four-feature controller
(blob `bc12c40`). With `VECTOR_EN=0` it is equivalent in Verilator: 660/660
regression runs, and all 1,980 benchmark rows identical. That was checked
in a trial merge and again on `main` (EXPERIMENT_LOG E11, E12), but it was
not re-implemented in Vivado.

## Four-feature results in detail

Vivado 2025.1 XSim, 597/597 cases pass (237 directed tests, 360 benchmark
runs: five patterns, N = 64/256/1,024, seeds 101–103, READ_DELAY 0 and 2),
with zero protocol violations. Every pattern and seed gives the same cycle
count. At N = 1,024:

| config | READ_DELAY = 0 | READ_DELAY = 2 | vs A4 (delay 0) |
| --- | --- | --- | --- |
| A4 | 44,497 | 77,567 | — |
| S4 | 10,289 | 20,553 | 4.32× |
| W4 | 8,241 | 12,361 | 5.40× |
| P4 | 4,145 | 8,265 | 10.74× |

Rohit Mandapati's results are in [results/gnn4/](results/gnn4/), and the
design is described in [docs/GNN4_EXTENSION.md](docs/GNN4_EXTENSION.md). On
2026-12-23, a Verilator run of all 597 cases on `main` reproduced every cycle
count and counter (`scripts/check_gnn4_vs_xsim.py`).

## Quick start (current `main`, no Vivado)

Needs a recent Verilator 5 release (tested with 5.054; Ubuntu 24.04's 5.020
rejects the four-feature testbench), a C++ compiler, RISC-V binutils
(`brew install verilator riscv64-elf-binutils`; on Ubuntu
`apt install binutils-riscv64-unknown-elf` and
`export RISCV_PREFIX=riscv64-unknown-elf-`) and Python 3.

```sh
git clone https://github.com/rinatrizvanov/riscv-32i-vector-add-aggregate-extension.git
cd riscv-32i-vector-add-aggregate-extension
python3 scripts/verify_baseline.py                          # checksum of the pinned original CPU
python3 scripts/run_tests.py --out-dir build/check          # 660 single-feature regression runs
python3 scripts/run_bench.py --out build/check/bench.csv    # 1,980 benchmark runs
python3 scripts/compare_bench.py build/check/bench.csv      # equal to the committed results/bench.csv
python3 scripts/run_gnn4.py --set all                       # 597 four-feature cases
python3 scripts/check_gnn4_vs_xsim.py                       # equal to the recorded XSim results
```

These commands write only under `build/` and to git-ignored files. To
reproduce the **measured snapshots**, or to rerun the Vivado flows, follow
[docs/REPRODUCING.md](docs/REPRODUCING.md). Those flows check input
checksums and refuse to overwrite recorded evidence. CI
([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs the open-source
suites on every push. **Vivado does not run in CI.**

## Repository layout

```
riscv-extension.srcs/sources_1/new/  RTL: control_unit.sv (both extensions), redsum_cache.sv,
                                     gnn_banked_memory.sv, alu.sv, register_file.sv
baseline/rohit_13661534/             pinned original CPU (hardware for A and A4), with SHA-256 sums
sim/, sw/                            Verilator testbenches, behavioral AXI4-Lite model, programs, tests
scripts/                             runners, analysis, audits, site build
vivado/                              real-IP testbench, Tcl flows, exported cases, input checksums
results/                             recorded evidence: bench.csv, tests.json, summaries, figures,
                                     waveforms, vivado/ (raw Vivado CSVs, logs, reports), gnn4/
docs/                                ISA spec, four-feature notes, evidence map, reproduction guide,
                                     literature, submission/ (report and slides), archive/
site/                                project page stylesheet and script (built by scripts/build_site.py)
EXPERIMENT_LOG.md                    frozen protocol, experiments E0–E12, failures and fixes
```

## Team and contributions

* **Rohit Mandapati** wrote the baseline multicycle RV32I-subset CPU (initial
  commit `1366153`). He designed and evaluated the four-feature extension:
  `cfgout`/`redsum4`, the custom banked memory, the A4/S4/W4/P4 comparison,
  its Vivado simulation matrix and the CPU-plus-memory implementation runs.
* **Rinat Rizvanov** designed and implemented the single-feature extension:
  `cfgtab`/`redsum` and the direct-mapped table-value cache (C16/C32/C64).
  Rinat also built the Verilator testbench and behavioral memory model, the
  benchmark programs and generators, the regression and mutation tests and the
  measurement audit. Rinat ran all 105 Vivado XSim cases with the AMD AXI BRAM
  Controller IP and the CPU-only implementation runs, and analyzed the
  performance and area trade-offs.
These descriptions follow the final report's contribution statements and the
git history, which is preserved. This repository is Rinat Rizvanov's fork of
the original team repository.

## Limitations

* Synthetic graph-inspired aggregation inputs, not real graph datasets or a
  complete GNN application.
* Simulation and out-of-context implementation only: no board execution, no
  Fmax, no full-system build with the 1 MiB AMD IP
  (`vivado/synth_system.tcl` has never produced a result).
* The CPU lacks JAL/JALR/AUIPC/SLT*/LBU/LHU/BLTU/BGEU, so the programs are
  hand-written assembly. The course's Lab 3/4 binaries are not in the
  repository, so a separate ISA-subset regression replaces them.
* Single-feature Vivado results apply to the pre-merge controller.
* Reset is tested in one scenario per extension. The cache is direct-mapped
  only.

## Next steps

* A full-system build with real clocking and pin constraints, then a run on a
  KV260 board.
* Re-implementing the merged controller in Vivado.
* A set-associative or hashed-index cache to reduce hub conflicts.
* Combining the cache with four-feature reads.

## Archive

* [docs/submission/](docs/submission/): the final report and slides exactly as
  submitted (byte-identical archival copies, with SHA-256 sums).
* [docs/archive/](docs/archive/): the pre-submission audit, checklist and
  report draft.

## License and notices

No open-source license has been granted for this repository. Copyright in
each contribution remains with its author. GitHub's Terms of Service allow
viewing and forking public repositories, but any other reuse needs the
authors' permission.

`riscv-extension.srcs/sources_1/ip/axi_bram_ctrl_0/axi_bram_ctrl_0.xci` is a
Vivado configuration file for AMD's AXI BRAM Controller IP. The IP itself is
not included and comes with Vivado under AMD's license. The logs and reports
in `results/vivado/` are unmodified Vivado tool output and keep AMD's
copyright banners. AMD, Vivado and Xilinx are trademarks of Advanced Micro
Devices, Inc.
