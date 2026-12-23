# Reproducing the results

There are two different things you can reproduce, and they should not be
confused:

1. **Current `main`.** Run the simulation suites on today's source. This
   checks that the code works. It does *not* create new "measured results"
   to replace the recorded ones.
2. **The measured snapshots.** Rebuild the exact sources that produced the
   recorded Vivado results, and rerun those flows. The single-feature Vivado
   runs were made on a controller that `main` has since replaced, so this
   path uses an older commit.

The recorded evidence under `results/` is never meant to be overwritten. Every
command below either writes to `build/` or runs in a throw-away worktree.

## Requirements

| for | tools |
| --- | --- |
| everything open-source | Python 3.9 or newer, a C++ compiler, `make`, and Verilator 5. Use a recent release: tested with 5.054 on macOS, and CI uses Homebrew's current release. Ubuntu 24.04's packaged 5.020 runs the single-feature flows but rejects the four-feature testbench `sim/gnn4_tb.sv` with a BLKANDNBLK error |
| single-feature programs | RISC-V binutils: `brew install riscv64-elf-binutils` on macOS. On Debian/Ubuntu use `apt install binutils-riscv64-unknown-elf` and `export RISCV_PREFIX=riscv64-unknown-elf-` |
| figures | matplotlib (only `scripts/analyze.py`, `scripts/analyze_vivado.py`, `scripts/waveforms.py`) |
| Vivado flows | AMD Vivado 2025.1 (the recorded runs used 2025.1 on Linux; the runners refuse other versions where versions are compared) |

Verilator's `make` cannot build in a directory whose path contains a space.
The scripts then build in `~/.cache/cs391r1-redsum-build` instead, or in
`$SIM_BUILD_DIR` if you set it. The Vivado runners reject such paths outright.

## 1. Current `main` (no Vivado needed)

From a fresh clone:

```sh
git clone https://github.com/rinatrizvanov/riscv-32i-vector-add-aggregate-extension.git
cd riscv-32i-vector-add-aggregate-extension

python3 scripts/verify_baseline.py                          # SHA-256 + git blob of the pinned original CPU
python3 scripts/run_tests.py --out-dir build/check          # 660 single-feature regression runs (~1.5 min)
python3 scripts/run_bench.py --out build/check/bench.csv    # 1,980 benchmark runs (~20 s)
python3 scripts/compare_bench.py build/check/bench.csv      # identical to results/bench.csv except the commit column
python3 scripts/run_gnn4.py --set all                       # 597 four-feature cases in Verilator (~1.5 min)
python3 scripts/check_gnn4_vs_xsim.py                       # same cycles and counters as the recorded XSim run
python3 scripts/check_ip_tb_logic.py                        # real-IP testbench logic, with a behavioral stand-in for the IP
python3 scripts/build_site.py && python3 scripts/check_site.py   # project page: recompute and check every headline number
```

Use `python3 scripts/run_gnn4.py --set smoke` (9 cases) for a quicker check.
Its output, `results/gnn4/verilator_*`, is ignored by git.

Result on 2026-12-23 (commit `6c1c005`, macOS, Verilator 5.054, run in a fresh
clone): 660/660 regression runs pass; the 1,980 benchmark rows are identical
to the committed ones apart from the commit column; 597/597 four-feature cases
pass with cycles and all counters equal to `results/gnn4/xsim_all.csv`;
`audit_measurements.py` reports ALL PASS; `analyze_vivado.py` reports ALL
CONSISTENT. CI runs the same checks on every push, on Ubuntu 24.04 with
Homebrew's Verilator (`.github/workflows/ci.yml`). **Vivado does not run in
CI**: the Vivado results are only re-checked there for internal consistency.

Three scripts audit the committed evidence and then rewrite a summary file
under `results/`:

```sh
python3 scripts/audit_measurements.py   # re-derives counters from VCDs; rewrites results/measurement_audit.txt
python3 scripts/analyze_vivado.py       # cross-checks raw Vivado files; rewrites results/vivado_summary.{md,json}, figures
python3 scripts/analyze.py              # rewrites results/summary.{md,json} and figures from results/bench.csv
```

They read the committed data, so their content is unchanged. But
`measurement_audit.txt` records the commit it ran on, and figure files can
differ byte-for-byte between matplotlib versions. Check with `git diff`, then
restore with `git checkout -- results` rather than committing them.
Plain `python3 scripts/run_tests.py` without `--out-dir`, or `run_bench.py`
without `--out`, rewrites `results/tests.json` and `results/bench.csv` with the
current commit stamped in them. Don't commit those either.

## 2. Measured snapshots

| evidence | measured source | public snapshot to use |
| --- | --- | --- |
| Single-feature real-IP XSim, sets `smoke` and `bench` (24 cases) | `1afa7b2` (recorded in `results/vivado/MEASURED_SOURCE_VERSION`) | `3aeb40f` |
| Single-feature CPU-only OOC implementation (5 configurations) | `1afa7b2` | `3aeb40f` |
| Single-feature real-IP XSim, sets `c3264` and `full1024` (81 cases) | `3aeb40f` (recorded in `results/vivado/ip_{c3264,full1024}.SOURCE_VERSION`) | `3aeb40f` |
| Single-feature Verilator benchmark `results/bench.csv` | `a11c69d` (its commit column) | `3aeb40f` (same RTL) |
| Four-feature XSim and CPU+memory OOC (`results/gnn4/`) | committed with the source in `714d0e0` / `65be3a5`; no separate source stamp | `65be3a5`, or `main` |

`1afa7b2` is not on GitHub. It sits on a local branch. `3aeb40f` is public and
has the same RTL, original-CPU baseline, testbenches (`sim/`,
`vivado/tb_ip_top.sv`), programs (`sw/`), IP configuration, OOC script and
constraints, and smoke/bench case files. The other differences are the
IP-simulation runner (`vivado/run_ip_sim.tcl`), the new C32/C64 case sets and
their driver, the analysis and import scripts, the Vivado results imported
after `1afa7b2` ran, and the docs. This was checked with
`git diff 1afa7b2 3aeb40f`. The controller in both is git blob
`3c2d93b` (`control_unit.sv`). On `main` it is blob `bc12c40`, the merged
four-feature version.

The four-feature files on `main` (`control_unit.sv`, `gnn_banked_memory.sv`,
`sim/gnn4_tb.sv`, `sw/gnn4_programs.py`, `scripts/run_gnn4.py`,
`vivado/gnn4_system_top.sv`) are byte-identical to `65be3a5`.
`vivado/run_gnn4.tcl` differs only in a corrected header comment.

### 2a. Single-feature snapshot (`3aeb40f`)

```sh
git clone https://github.com/rinatrizvanov/riscv-32i-vector-add-aggregate-extension.git redsum
cd redsum
git worktree add --detach ../measured-3aeb40f 3aeb40f
cd ../measured-3aeb40f

python3 scripts/verify_baseline.py
python3 scripts/run_tests.py                                # 660/660 (writes into this worktree only)
python3 scripts/run_bench.py --out build/bench_rerun.csv
git rev-parse HEAD:riscv-extension.srcs/sources_1/new/control_unit.sv   # 3c2d93b8...
shasum -a 256 -c vivado/cases/c3264.inputs.sha256           # Linux: sha256sum -c
shasum -a 256 -c vivado/cases/full1024.inputs.sha256
```

To compare `build/bench_rerun.csv` with `results/bench.csv`, run
`python3 ../redsum/scripts/compare_bench.py build/bench_rerun.csv` (the
helper is newer than `3aeb40f`). Inside a worktree, `run_tests.py` reports
the commit as `unknown`. This was tested on 2026-12-23: 660/660 pass, the
1,980 rows are identical apart from the commit column, and both checksum
manifests verify.

**Vivado 2025.1**, on Linux in a path without spaces (the recorded runs used
a BU lab machine):

```sh
source <Vivado 2025.1>/settings64.sh
bash vivado/run_ip_cache_sizes.sh            # c3264: C32 + C64, 16 cases
bash vivado/run_ip_cache_sizes.sh full1024   # 65 cases: N = 1,024, five patterns, seeds 101-103
```

The driver checks the tool version and every input's SHA-256 against
`vivado/cases/<set>.inputs.sha256`. It refuses to run if a result of that set
already exists, and afterwards verifies that no earlier result file changed.
At `3aeb40f` those two sets have no recorded results yet, so they run. To
compare with the recorded results, which were imported later in `aa04d77`,
use `results/vivado/ip_c3264.csv` and `ip_full1024.csv` from `main`.

The `smoke` and `bench` sets and the OOC implementation:

```sh
mkdir -p build/recorded && mv results/vivado/ip_smoke.csv results/vivado/ip_bench.csv build/recorded/
vivado -mode batch -nojournal -source vivado/run_ip_sim.tcl -tclargs smoke   # orig, B, C16
vivado -mode batch -nojournal -source vivado/run_ip_sim.tcl -tclargs bench   # 21 cases
vivado -mode batch -nojournal -source vivado/synth_ooc.tcl                   # orig, B, C16, C32, C64
```

`run_ip_sim.tcl` will not overwrite an existing `ip_<set>.csv` (hence the
`mv`). `synth_ooc.tcl` writes `results/vivado/ooc/` and `ooc_summary.csv`, so in this worktree
compare its output against the recorded copy with `git diff`.
`python3 scripts/analyze_vivado.py` then re-checks every counter against the
case list and `results/bench.csv`.

These checksums are why the Vivado reruns use `3aeb40f`. On `main`, the
manifests do not match the merged `control_unit.sv`, so
`run_ip_cache_sizes.sh` refuses to start there. That is intended. It
prevents a run of different RTL from being filed as a rerun of the measured
design.

### 2b. Four-feature snapshot (`65be3a5` or `main`)

`vivado/run_gnn4.tcl` writes its CSVs straight into `results/gnn4/`,
overwriting the recorded files. Run it in a separate worktree:

```sh
git worktree add --detach ../gnn4-65be3a5 65be3a5
cd ../gnn4-65be3a5
python3 scripts/run_gnn4.py --export --set all        # case images and manifests, no simulator needed
source <Vivado 2025.1>/settings64.sh
vivado -mode batch -source vivado/run_gnn4.tcl -tclargs smoke        # 9 cases; stop if any fails
vivado -mode batch -source vivado/run_gnn4.tcl -tclargs all          # 597 cases -> results/gnn4/xsim_all.csv
vivado -mode batch -source vivado/run_gnn4.tcl -tclargs synth        # CPU + banked memory, OOC -> vivado_system.csv
git diff --stat results/gnn4                                         # compare with the recorded results
```

Other modes: `tests` (237 directed cases), `bench` (28 representative cases),
and `bench_full` (360 benchmark cases).

## Flows without a recorded result

`vivado/synth_system.tcl` (CPU + 1 MiB AXI BRAM IP, also the last stage of
`vivado/run_all_vivado.sh`) has never produced a result. A BRAM-capacity
problem is expected, but no run has shown it. Treat that flow as unvalidated.
No flow targets a physical board.
