# Four-feature GNN aggregation extension

Author of the extension and of its evaluation: Rohit Mandapati.

**Status: implemented and measured in simulation and out-of-context
implementation.** Vivado 2025.1 XSim passed all 597 cases (237 directed tests,
360 benchmark runs) with zero recorded protocol violations, and CPU + banked
memory out-of-context implementation met a 10 ns constraint for all four
configurations. The results are in `results/gnn4/`. Nothing has been run on a
physical FPGA board. (An earlier version of this file, written before the
first build, said "UNVALIDATED". That no longer applies.)

## Goal

For a 4096-node table with four unsigned 32-bit features per node:

    result[k] = sum(table[indices[i]][k] for i in range(N)) mod 2^32,  k = 0..3

This is feature-parallel aggregation. Neighbors are still processed
sequentially; there is no multi-neighbor parallel gather or scalar adder tree.

The single-feature study (`cfgtab`/`redsum` with the optional cache, A/B/C16/C32/C64)
is a separate experiment on a different memory (the AMD AXI BRAM Controller
IP). The four-feature comparison uses the same four-feature input, addresses
and banked memory in all of its configurations. Its numbers are not compared
with the single-feature ones, and the banked memory is not the AMD IP.

## Files

`control_unit.sv` gained the four-feature sequencer (enabled by the
`VECTOR_EN` parameter, default 0). Added files:

- `riscv-extension.srcs/sources_1/new/gnn_banked_memory.sv`: unified 128 KiB, four-bank storage.
- `vivado/gnn4_system_top.sv`: CPU plus banked memory.
- `sim/gnn4_tb.sv`: self-checking harness.
- `sw/gnn4_programs.py`: scalar and custom programs, small assembler, Python reference.
- `scripts/run_gnn4.py`: exports test and benchmark images; Verilator runner.
- `vivado/run_gnn4.tcl`, `vivado/gnn4_system.xdc`: Vivado simulation and implementation.

The original `.xpr`, the pinned baseline and the single-feature scripts were
not changed.

## Instruction semantics

Existing cfgtab rs1 sets TABBASE and invalidates the old scalar cache.
cfgout rs1 sets OUTBASE.
redsum4 rd,rs1,rs2 latches index-list pointer/count, clears four accumulators,
reads each neighbor's four features, stores four result words to OUTBASE,
then writes lane 0 to rd and advances PC.

Encoding: custom-0 opcode 0x0b, funct7=0.
cfgtab funct3=0; cfgout funct3=2 with rd=rs2=x0; redsum4 funct3=3.
GNU assembly:
    .insn r 0x0b,0,0,x0,s0,x0
    .insn r 0x0b,2,0,x0,s1,x0
    .insn r 0x0b,3,0,a0,a1,a2

VECTOR_EN defaults to 0, keeping cfgout/redsum4 illegal unless enabled.
VECTOR_EN also depends on REDSUM_EN being enabled.
N=0 still writes four zeros and returns zero.
TABBASE must be 16-byte aligned; index and output pointers 4-byte aligned.
Node IDs must be <4096. Misalignment/invalid ID/read errors halt with error
and leave rd unwritten. Output write errors can leave partially stored output;
rd is written only after all four responses succeed. No rollback is promised.
rd may overlap rs1/rs2 because operands are latched. rd=x0 discards the
register result but still stores all four words.
Reset clears configuration/accumulators/sequencer, not RAM. CPU and memory
transaction logic are reset together. The reset test checks restart after
abandoning a reduction, not every reset phase or CPU-only reset.
No vector cache is implemented. A scalar cache parameter may coexist but
is disabled in all four-feature comparisons.

## Memory and actual parallelism

Memory layout:
- code below 0x2000
- indices at 0x2000, at most 1024 words in the benchmarks
- output at 0x8000, four words with guard words around it
- table at 0x10000, 4096 rows x16 bytes
- mapped memory: 0x00000..0x1ffff (128 KiB)

The CPU bus still truncates addresses to 20 bits. The new memory returns
SLVERR when those 20-bit addresses lie outside the mapped 128-KiB region.
The memory is intentionally smaller than the old 1-MiB IP. It must not
replace that IP in the old scalar experiment or tests that require 1 MiB.

bank = address[3:2]; row = address[16:4].
Feature k of node j is at TABLE+16*j+4*k and therefore in bank k.
All banks have 8192 32-bit words and synchronous read ports.
A scalar load selects one word. A native read accesses all four banks at
the same row. Both paths access the same underlying arrays: there is no
duplicated feature-table copy. Ordinary scalar stores update the data
seen by native reads. Cross-port write/read collisions are outside the
blocking CPU's contract.

P4 uses four simultaneous additions on the native response edge:
    for k in 0..3: acc[k] <= acc[k] + feature[k]
The testbench checks all four updates at the following falling edge.

Each native feature read moves 16 bytes; each scalar read moves 4 bytes.
Both approaches move the same feature bytes. The optimization increases
available feature bandwidth and reduces transaction/control overhead.

## Comparisons

A4: pinned ORIGINAL CPU, unrolled-16 four-feature scalar software.
S4: new instruction, four sequential scalar feature reads per neighbor.
W4: native 128-bit read, buffer then accumulate one lane/cycle.
P4: native 128-bit read, four simultaneous accumulator updates.

A4->S4 measures the fused instruction against software.
S4->P4 combines bandwidth, native-interface/control changes and parallel math.
W4->P4 keeps wide memory fixed and measures the accumulation implementation.
W4 intentionally serializes accumulation; it is an ablation, not a claimed
optimal alternative. Without stalls it was predicted to take 4*N more cycles
than P4. The recorded results confirm this exactly (see Results).

Patterns are Rinat's hub/powerlaw/uniform/nonrepeat/contiguous generators.
Lengths are 64/256/1024; benchmark seeds 101/102/103.
Without a cache or content-dependent controller timing, cycle counts are
independent of the pattern at a fixed length and memory delay (confirmed in
the results).
Primary metric: reset release through EBREAK, including setup and ALL FOUR
result-store responses. Testbench readout is outside the window.

## Results (recorded)

Source: `results/gnn4/xsim_all.csv` (XSim, committed with the source in
`714d0e0`) and `results/gnn4/vivado_system.csv` (implementation, `65be3a5`).
The four-feature files on `main` are byte-identical to `65be3a5`, apart from a
corrected header comment in `vivado/run_gnn4.tcl`.

Complete-program cycles at N = 1,024. Every pattern and seed gives the same
count:

| config | READ_DELAY = 0 | READ_DELAY = 2 | instructions | feature reads per neighbor |
| --- | --- | --- | --- | --- |
| A4 | 44,497 | 77,567 | 11,415 | 4 × 32-bit |
| S4 | 10,289 | 20,553 | 12 | 4 × 32-bit |
| W4 | 8,241 | 12,361 | 12 | 1 × 128-bit |
| P4 | 4,145 | 8,265 | 12 | 1 × 128-bit |

* A4 → P4: 10.74× (READ_DELAY = 0), 9.38× (READ_DELAY = 2). This is the
  whole design change, not parallel arithmetic alone.
* W4 → P4: 1.99× and 1.50×. P4 saves exactly 4 cycles per neighbor in all 90
  matched benchmark pairs. At READ_DELAY = 0, W4 = 8N + 49 and P4 = 4N + 49;
  at READ_DELAY = 2, 12N + 73 and 8N + 73.
* S4 → P4: 2.48× and 2.49×.

The prediction in the earlier draft, that W4 takes 4N more cycles than P4
without stalls, holds exactly.

CPU + banked memory, Vivado 2025.1 out-of-context on xck26-sfvc784-2LV-c,
10 ns constraint, assumed 2 ns I/O delays, no board clock source or pins:

| config | LUTs | registers | BRAM tiles | WNS (ns) | WHS (ns) |
| --- | --- | --- | --- | --- | --- |
| A4 | 1,578 | 1,152 | 32 | 2.578 | 0.101 |
| S4 | 2,221 | 1,675 | 32 | 2.342 | 0.055 |
| W4 | 2,228 | 1,677 | 32 | 2.425 | 0.064 |
| P4 | 2,463 | 1,679 | 32 | 2.162 | 0.055 |

Positive slack against the 10 ns constraint is not a maximum frequency and
not a board result.

**Verilator cross-check (2026-12-23).** On `main` (`6c1c005`), Verilator
5.054 ran all 597 cases with `python3 scripts/run_gnn4.py --set all`. All
pass, and `scripts/check_gnn4_vs_xsim.py` finds the same cycle count and
transaction counters as the XSim results for every case.

## Running it

See `docs/REPRODUCING.md` §2b for the full procedure. In short:

    python3 scripts/run_gnn4.py --set smoke           # Verilator, 9 cases
    python3 scripts/run_gnn4.py --set all             # Verilator, 597 cases
    python3 scripts/check_gnn4_vs_xsim.py             # compare with the recorded XSim results

    python3 scripts/run_gnn4.py --export --set all    # images and manifests for Vivado
    vivado -mode batch -source vivado/run_gnn4.tcl -tclargs smoke|tests|bench|bench_full|all|synth

`vivado/run_gnn4.tcl` writes `results/gnn4/xsim_<mode>.csv` (and
`vivado_system.csv` in `synth` mode) and overwrites the recorded files. Run
it in a separate worktree or clone, in a path without spaces. Mode `bench`
is a 28-case representative subset (seed 101, delay 0, five patterns at
N = 256, and hub/uniform at N = 1,024, on all four configurations).
`bench_full` is the 360-case matrix. The recorded `xsim_all.csv` comes from
mode `all`.

## What the harness checks

All four stored results and x10, output guards, error paths, bus stability,
request/response counts, per-mode read counts and simultaneous P4 updates.
Directed cases include N = 0/1/2/3/7/64/257/1024, repeats, last row, lane
order, overflow, rd aliases and x0, malformed encoding, alignment,
mapped-memory faults, back-to-back reductions, store visibility and reset
during execution. Backpressure uses a deterministic request-pause signal. That
is not exhaustive independent-AXI-channel or external-master stress testing.

The single-feature regression (`python3 scripts/run_tests.py`, 660 runs) also
passes on the merged controller with `VECTOR_EN=0`. That was checked in a
trial merge (EXPERIMENT_LOG E11) and again on `main` (E12), in Verilator only.
