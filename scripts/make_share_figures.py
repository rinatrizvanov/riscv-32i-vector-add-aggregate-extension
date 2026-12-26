#!/usr/bin/env python3
"""Two stand-alone summary figures (4:5 portrait PNGs) for sharing the results.

  share_single_feature.png  A / B / C16 / C32 / C64, hub-heavy inputs, N = 1,024,
                            mean of seeds 101-103, Vivado XSim with the AMD AXI BRAM IP
  share_four_feature.png    A4 / S4 / W4 / P4, N = 1,024, READ_DELAY = 0,
                            Vivado XSim with the custom banked memory

Every value comes from scripts/build_site.py, which reads the committed raw
result files and fails if they no longer reproduce the published numbers. The
two experiments use different memories and workloads, so they are drawn as two
separate figures and never on a shared axis.

Usage: python3 scripts/make_share_figures.py [--out-dir DIR]   (default docs/figures)
Requires matplotlib.
"""
import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_site as bs  # noqa: E402

TEXT, MUTED, LINE, BG = "#1b1f24", "#555e69", "#d7dde3", "#ffffff"
BASE, EXT = "#7c8491", "#257de0"          # same roles and colors as the project page
FOOTER = "Simulation results; no physical FPGA measurement."
SOURCE = "github.com/rinatrizvanov/riscv-32i-vector-add-aggregate-extension"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "svg.fonttype": "none",
})

W, H, DPI = 10.8, 13.5, 200                 # 2160 x 2700 px, 4:5


def num(s):
    return float(s.replace(",", ""))


def draw(path, kicker, title, scope, bars, baseline, explain, extra, data_note):
    """bars: (name, cycles_str, speedup_str_or_None, is_baseline)."""
    fig = plt.figure(figsize=(W, H), dpi=DPI, facecolor=BG)
    L = 0.075                                       # left margin (figure fraction)

    fig.text(L, 0.955, kicker.upper(), fontsize=17, color=EXT, weight="bold", va="top")
    fig.text(L, 0.925, title, fontsize=33, color=TEXT, weight="bold", va="top")
    fig.text(L, 0.832, scope, fontsize=17, color=MUTED, va="top", linespacing=1.45)

    # ---- bars
    ax = fig.add_axes([0.20, 0.445, 0.56, 0.29])
    n = len(bars)
    vmax = max(num(c) for _, c, _, _ in bars)
    for i, (name, cyc, sp, is_base) in enumerate(bars):
        y = n - 1 - i
        v = num(cyc)
        ax.barh(y, v, height=0.62, color=BASE if is_base else EXT, lw=0)
        ax.text(-0.025 * vmax, y, name, ha="right", va="center", fontsize=27,
                weight="bold", color=TEXT)
        label = f"{cyc} cycles"
        ax.text(v + 0.02 * vmax, y + 0.13, label, ha="left", va="center",
                fontsize=19, color=TEXT)
        ax.text(v + 0.02 * vmax, y - 0.2, f"{sp}× vs {baseline}" if sp else "baseline",
                ha="left", va="center", fontsize=19,
                weight="bold" if sp else "normal", color=TEXT if sp else MUTED)
    ax.set_xlim(0, vmax)
    ax.set_ylim(-0.6, n - 0.4)
    ax.axis("off")
    ax.axvline(0, color=LINE, lw=1.5)

    # ---- legend (color meaning)
    ly = 0.418
    for x, col, lab in ((L, BASE, "software on the original CPU"),
                        (0.47, EXT, "custom-instruction hardware")):
        fig.patches.append(FancyBboxPatch((x, ly - 0.006), 0.022, 0.016,
                                          boxstyle="round,pad=0,rounding_size=0.003",
                                          transform=fig.transFigure, color=col, lw=0))
        fig.text(x + 0.032, ly + 0.002, lab, fontsize=16, color=MUTED, va="center")

    # ---- plain-English configuration key
    y = 0.372
    fig.add_artist(plt.Line2D([L, 1 - L], [y + 0.018] * 2, color=LINE, lw=1.5))
    for name, desc in explain:
        fig.text(L, y, name, fontsize=19, color=TEXT, weight="bold", va="top")
        fig.text(L + 0.14, y, desc, fontsize=19, color=TEXT, va="top", linespacing=1.3)
        y -= 0.0235 * (desc.count("\n") + 1) + 0.016

    y -= 0.008
    for line in extra:
        fig.text(L, y, line, fontsize=17, color=TEXT, va="top", linespacing=1.4)
        y -= 0.025 * (line.count("\n") + 1) + 0.010

    # ---- footer
    fig.add_artist(plt.Line2D([L, 1 - L], [0.058] * 2, color=LINE, lw=1.5))
    fig.text(L, 0.040, FOOTER, fontsize=14, color=TEXT, weight="bold", va="center")
    fig.text(L, 0.018, f"{data_note} · {SOURCE}", fontsize=11.5, color=MUTED, va="center")
    fig.savefig(path, dpi=DPI, facecolor=BG)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(bs.ROOT / "docs/figures"))
    out = Path(ap.parse_args().out_dir)
    out.mkdir(parents=True, exist_ok=True)

    sf, ff = bs.single_feature(), bs.four_feature()
    h = bs.headline(sf, ff)                 # asserts the published values still hold
    m, c = sf["means"], ff["cyc"]
    A = m[("hub", "orig")]

    draw(out / "share_single_feature.png",
         "Single-feature study",
         "Indexed aggregation:\nsimulated cycles to finish",
         "Synthetic graph-inspired inputs, hub-heavy pattern · N = 1,024 neighbors\n"
         "Mean of seeds 101–103 · Vivado 2025.1 XSim with the AMD AXI BRAM\n"
         "Controller IP · whole program, fewer cycles is better",
         [("A", h["A"], None, True),
          ("B", h["B"], h["A_B"], False),
          ("C16", h["hub_C16"], h["A_hubC16"], False),
          ("C32", h["hub_C32"], h["A_hubC32"], False),
          ("C64", h["hub_C64"], h["A_hubC64"], False)],
         "A",
         [("A", "Software loop on the original CPU (baseline)"),
          ("B", "One custom instruction (redsum) walks the\nneighbor list in hardware"),
          ("C16–C64", "B plus a small cache of table values\n(16, 32 or 64 entries)")],
         ["Speedup = A cycles ÷ configuration cycles\n(simulated cycle-count ratio, baseline A).",
          f"The cache helps here because hub-heavy inputs repeat neighbors. On uniform\n"
          f"inputs it adds little beyond B: A → C64 {bs.ratio(A, m[('uniform', 'C64')])}× "
          f"vs A → B {h['A_B']}×."],
         "Data: results/vivado/ip_*.csv (105/105 cases pass)")

    draw(out / "share_four_feature.png",
         "Four-feature study (separate experiment)",
         "Four-feature aggregation:\nsimulated cycles to finish",
         "Synthetic graph-inspired inputs · N = 1,024 neighbors × 4 features\n"
         "No added memory response delay (READ_DELAY = 0) · Vivado 2025.1 XSim\n"
         "with a custom 128 KiB four-bank memory · fewer cycles is better",
         [("A4", h["A4"], None, True),
          ("S4", h["S4"], bs.ratio(c[("A4", 0, 1024)], c[("S4", 0, 1024)]), False),
          ("W4", h["W4"], bs.ratio(c[("A4", 0, 1024)], c[("W4", 0, 1024)]), False),
          ("P4", h["P4"], h["A4_P4"], False)],
         "A4",
         [("A4", "Software loop on the original CPU (baseline)"),
          ("S4", "Custom instruction; four 32-bit reads per neighbor"),
          ("W4", "One 128-bit read per neighbor; four adds\none after another"),
          ("P4", "One 128-bit read per neighbor; four adds at once")],
         ["Speedup = A4 cycles ÷ configuration cycles\n(simulated cycle-count ratio, baseline A4).",
          f"Parallel accumulation alone, W4 → P4: {h['W4_P4']}× (baseline W4).\n"
          f"With two extra cycles per memory read (READ_DELAY = 2) it falls to {h['W4_P4_d2']}×."],
         "Data: results/gnn4/xsim_all.csv (597/597 cases pass)")
    print(f"wrote {out / 'share_single_feature.png'} and {out / 'share_four_feature.png'}")


if __name__ == "__main__":
    main()
