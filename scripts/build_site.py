#!/usr/bin/env python3
"""Build the static project page (GitHub Pages) from the committed results.

Every number on the page is computed here from the raw result files and then
checked against the values published in the final report. If a result file
changes so that a published number no longer holds, the build fails instead of
silently showing a different number.

Inputs (read-only):
  results/vivado/ip_{smoke,bench,c3264,full1024}.csv  single-feature, Vivado XSim, AMD AXI BRAM IP
  results/vivado_summary.json                          CPU-only OOC numbers (parsed from raw reports
                                                       by scripts/analyze_vivado.py)
  results/bench.csv                                    single-feature, Verilator (cache hit rates)
  results/gnn4/xsim_all.csv, vivado_system.csv          four-feature, Vivado XSim / CPU+memory OOC
Output: build/site/ (index.html plus copied assets). Python standard library only.

Usage: python3 scripts/build_site.py [--out DIR]
"""
import argparse
import collections
import csv
import hashlib
import html
import json
import shutil
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/rinatrizvanov/riscv-32i-vector-add-aggregate-extension"
UPSTREAM = "https://github.com/rohitmandapati/riscv-32i-vector-add-aggregate-extension"
BLOB = REPO + "/blob/main/"
TREE = REPO + "/tree/main/"

ASSETS = {
    # served path                          : source in the repository
    "assets/report.pdf": "docs/submission/Final_Project_Report.pdf",
    "assets/slides.pdf": "docs/submission/CS391R1_Final_Presentation.pdf",
    "assets/wave_c16_xsim.png": "docs/figures/report_fig3_c16_xsim_waveform.png",
    "assets/wave_p4_xsim.png": "docs/figures/report_fig6_p4_xsim_waveform.png",
    "assets/wave_B_verilator.png": "results/waveforms/B_redsum_n8.png",
    "assets/wave_C16_verilator.png": "results/waveforms/C16_redsum_n8.png",
    "assets/share_single_feature.png": "docs/figures/share_single_feature.png",
    "assets/share_four_feature.png": "docs/figures/share_four_feature.png",
    "style.css": "site/style.css",
    "site.js": "site/site.js",
}


def rcsv(rel):
    with open(ROOT / rel, newline="") as f:
        return list(csv.DictReader(f))


def fmt(x, nd=0):
    return f"{x:,.{nd}f}"


def ratio(a, b):
    return f"{a / b:.2f}"


# --------------------------------------------------------------------------- data
def single_feature():
    rows = []
    for s in ("smoke", "bench", "c3264", "full1024"):
        rows += [dict(r, set=s) for r in rcsv(f"results/vivado/ip_{s}.csv")]
    assert len(rows) == 105, len(rows)
    assert all(r["pass"] == "1" for r in rows)
    assert {r["cycles_minus_behav"] for r in rows} == {"-1"}

    # pattern / N / seed are encoded in the case name, e.g. bench_C16_hub_1024,
    # full1024_orig_powerlaw_1024_s101, c3264_C32_uniform_256_s101
    def key(r):
        parts = r["name"].split("_")
        seed = parts[-1][1:] if parts[-1].startswith("s") else "101"
        core = parts[:-1] if parts[-1].startswith("s") else parts
        return core[1], core[2], int(core[3]), seed       # variant, pattern, n, seed

    n1024 = collections.defaultdict(list)
    for r in rows:
        v, p, n, seed = key(r)
        assert v == r["variant"]
        if n == 1024:
            n1024[(p, v)].append((seed, int(r["cycles"]), int(r["ar_fetch"])))
    means = {}
    for (p, v), lst in n1024.items():
        assert sorted(s for s, _, _ in lst) == ["101", "102", "103"], (p, v, lst)
        means[(p, v)] = statistics.mean(c for _, c, _ in lst)
    fetch = {v: n1024[("hub", v)][0][2] for v in ("orig", "B")}

    bench = rcsv("results/bench.csv")
    hits = {}
    for v in ("C16", "C32", "C64"):
        for p in ("hub", "powerlaw", "uniform"):
            sel = [r for r in bench if r["mem"] == "pg078ish" and r["n"] == "1024"
                   and r["seed_set"] == "heldout" and r["variant"] == v
                   and r["program"] == "B_redsum" and r["pattern"] == p]
            assert len(sel) == 3
            hits[(p, v)] = 100 * sum(int(r["cache_hits"]) for r in sel) / (3 * 1024)

    vs = json.loads((ROOT / "results/vivado_summary.json").read_text())
    ooc = {c: vs["ooc"][c] for c in ("orig", "B", "C16", "C32", "C64")}
    assert not vs["problems"]
    return dict(n_cases=len(rows), means=means, fetch=fetch, hits=hits, ooc=ooc,
                n_bench_rows=len(bench))


def four_feature():
    rows = rcsv("results/gnn4/xsim_all.csv")
    assert len(rows) == 597 and all(r["pass"] == "1" for r in rows)
    assert sum(int(r["violations"]) for r in rows) == 0
    bench = [r for r in rows if r["name"].startswith("bench_")]
    tests = [r for r in rows if not r["name"].startswith("bench_")]
    cyc = collections.defaultdict(set)
    for r in bench:
        cyc[(r["config"], int(r["delay"]), int(r["n"]))].add(int(r["cycles"]))
    # no cache, no content-dependent timing: one cycle count per (config, delay, N)
    assert all(len(s) == 1 for s in cyc.values())
    cyc = {k: s.pop() for k, s in cyc.items()}
    w = {r["name"].replace("_W4", ""): r for r in bench if r["config"] == "W4"}
    pairs = exact = 0
    for r in bench:
        if r["config"] == "P4":
            m = w[r["name"].replace("_P4", "")]
            pairs += 1
            exact += int(m["cycles"]) - int(r["cycles"]) == 4 * int(r["n"])
    reads = {}
    for c in ("A4", "S4", "W4", "P4"):
        r = next(r for r in bench if r["config"] == c and r["n"] == "1024" and r["delay"] == "0")
        reads[c] = {k: int(r[k]) for k in ("instrs", "idx_reads", "feature_reads",
                                            "wide_reads", "writes", "parallel_updates")}
    sysrows = {r["config"]: r for r in rcsv("results/gnn4/vivado_system.csv")}
    assert all(r["status"] == "timing_met" for r in sysrows.values())
    return dict(n_rows=len(rows), n_bench=len(bench), n_tests=len(tests), cyc=cyc,
                pairs=pairs, exact=exact, reads=reads, sys=sysrows)


# The numbers as published in the final report and slides. The build fails if
# the committed data no longer reproduce them.
PUBLISHED = {
    "A": "19,886", "B": "4,128", "A_B": "4.82", "hub_C16": "2,958", "hub_C32": "2,578",
    "hub_C64": "2,467.3", "A_hubC64": "8.06", "A_hubC32": "7.71", "A_hubC16": "6.72",
    "A_plC64": "5.71", "hit_hub_C16": "57.1", "hit_hub_C32": "75.7", "hit_hub_C64": "81.1",
    "A4": "44,497", "S4": "10,289", "W4": "8,241", "P4": "4,145", "A4_P4": "10.74",
    "S4_P4": "2.48", "W4_P4": "1.99", "W4_P4_d2": "1.50", "A4_P4_d2": "9.38", "S4_P4_d2": "2.49",
    "lut_B": "+13.9", "lut_C16": "+21.4", "lut_C32": "+23.3", "lut_C64": "+28.4",
    "P4_W4_luts": "235", "P4_W4_lutpct": "10.55", "A4_P4_luts": "885",
}


def headline(sf, ff):
    m, c = sf["means"], ff["cyc"]
    A, B = m[("hub", "orig")], m[("hub", "B")]
    assert all(m[(p, "orig")] == A and m[(p, "B")] == B
               for p in ("hub", "powerlaw", "uniform", "nonrepeat", "contiguous"))
    luts = {k: v["area"]["luts"] for k, v in sf["ooc"].items()}
    sl = {k: int(v["luts"]) for k, v in ff["sys"].items()}
    h = {
        "A": fmt(A), "B": fmt(B), "A_B": ratio(A, B),
        "hub_C16": fmt(m[("hub", "C16")]), "hub_C32": fmt(m[("hub", "C32")]),
        "hub_C64": fmt(m[("hub", "C64")], 1),
        "A_hubC64": ratio(A, m[("hub", "C64")]), "A_hubC32": ratio(A, m[("hub", "C32")]),
        "A_hubC16": ratio(A, m[("hub", "C16")]), "A_plC64": ratio(A, m[("powerlaw", "C64")]),
        "hit_hub_C16": f"{sf['hits'][('hub', 'C16')]:.1f}",
        "hit_hub_C32": f"{sf['hits'][('hub', 'C32')]:.1f}",
        "hit_hub_C64": f"{sf['hits'][('hub', 'C64')]:.1f}",
        "A4": fmt(c[("A4", 0, 1024)]), "S4": fmt(c[("S4", 0, 1024)]),
        "W4": fmt(c[("W4", 0, 1024)]), "P4": fmt(c[("P4", 0, 1024)]),
        "A4_P4": ratio(c[("A4", 0, 1024)], c[("P4", 0, 1024)]),
        "S4_P4": ratio(c[("S4", 0, 1024)], c[("P4", 0, 1024)]),
        "W4_P4": ratio(c[("W4", 0, 1024)], c[("P4", 0, 1024)]),
        "W4_P4_d2": ratio(c[("W4", 2, 1024)], c[("P4", 2, 1024)]),
        "A4_P4_d2": ratio(c[("A4", 2, 1024)], c[("P4", 2, 1024)]),
        "S4_P4_d2": ratio(c[("S4", 2, 1024)], c[("P4", 2, 1024)]),
        "P4_W4_luts": str(sl["P4"] - sl["W4"]),
        "P4_W4_lutpct": f"{100 * (sl['P4'] - sl['W4']) / sl['W4']:.2f}",
        "A4_P4_luts": str(sl["P4"] - sl["A4"]),
    }
    for k in ("B", "C16", "C32", "C64"):
        h[f"lut_{k}"] = f"{100 * (luts[k] - luts['orig']) / luts['orig']:+.1f}"
    bad = {k: (h[k], v) for k, v in PUBLISHED.items() if h[k] != v}
    assert not bad, f"computed vs published differ: {bad}"
    assert ff["pairs"] == 90 and ff["exact"] == 90
    for n in (64, 256, 1024):
        assert c[("W4", 0, n)] == 8 * n + 49 and c[("P4", 0, n)] == 4 * n + 49
        assert c[("W4", 2, n)] == 12 * n + 73 and c[("P4", 2, n)] == 8 * n + 73
    return h


# --------------------------------------------------------------------------- charts
def hbar_panel(title, rows, vmax, ticks, width=560, left=132):
    """Horizontal bar panel. rows: (label, sublabel, value, kind). Returns SVG."""
    right, top, bar, gap = 62, 30, 20, 12
    plot = width - left - right
    height = top + len(rows) * (bar + gap) + 26
    out = [f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" '
           f'aria-label="{html.escape(title)}" preserveAspectRatio="xMinYMin meet">',
           f'<text class="ct" x="0" y="16">{html.escape(title)}</text>']
    for t in ticks:
        x = left + plot * t / vmax
        out.append(f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="{top - 4}" '
                   f'y2="{height - 22}"/>')
        out.append(f'<text class="tick" x="{x:.1f}" y="{height - 6}" '
                   f'text-anchor="middle">{t // 1000}k</text>')
    for i, (lab, sub, val, kind) in enumerate(rows):
        y = top + i * (bar + gap)
        wbar = max(plot * val / vmax, 2)
        r = min(4, wbar / 2)
        # square at the baseline, 4px rounded data end
        path = (f"M{left},{y} H{left + wbar - r:.1f} Q{left + wbar:.1f},{y} {left + wbar:.1f},{y + r} "
                f"V{y + bar - r} Q{left + wbar:.1f},{y + bar} {left + wbar - r:.1f},{y + bar} H{left} Z")
        nd = 1 if val != int(val) else 0
        out.append(f'<g class="bar {kind}"><title>{html.escape(lab)} {html.escape(sub)}: '
                   f'{fmt(val, nd)} cycles</title>'
                   f'<rect class="hit" x="0" y="{y - gap / 2}" width="{width}" height="{bar + gap}"/>'
                   f'<path d="{path}"/>'
                   f'<text class="lab" x="{left - 10}" y="{y + 14}" text-anchor="end">'
                   f'<tspan class="lab-b">{html.escape(lab)}</tspan>'
                   f'<tspan class="lab-s" dx="6">{html.escape(sub)}</tspan></text>'
                   f'<text class="val" x="{left + wbar + 6:.1f}" y="{y + 14}">{fmt(val, nd)}</text></g>')
    out.append(f'<line class="axis" x1="{left}" x2="{left}" y1="{top - 4}" y2="{height - 22}"/>')
    out.append("</svg>")
    return "".join(out)


# --------------------------------------------------------------------------- page
def figure(src, alt, caption, scope):
    return (f'<figure class="wave"><a class="zoom" href="{src}" aria-label="Enlarge: {html.escape(alt)}">'
            f'<img src="{src}" alt="{html.escape(alt)}" loading="lazy"></a>'
            f'<figcaption>{caption}<span class="scope">{scope}</span></figcaption></figure>')


def table(head, body, cls=""):
    th = "".join(f"<th scope=\"col\">{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(
        (f"<th scope=\"row\">{c}</th>" if j == 0 else f"<td>{c}</td>") for j, c in enumerate(r)) + "</tr>"
        for r in body)
    return f'<div class="tw"><table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def build_page(sf, ff, h, links):
    m, c = sf["means"], ff["cyc"]
    a = lambda path, text: f'<a href="{BLOB}{path}">{text}</a>'
    t = lambda path, text: f'<a href="{TREE}{path}">{text}</a>'

    # single-feature small multiples, shared scale
    names = [("orig", "A", "software"), ("B", "B", "redsum"), ("C16", "C16", "cache 16"),
             ("C32", "C32", "cache 32"), ("C64", "C64", "cache 64")]
    sf_panels = "".join(
        f'<div class="panel">{hbar_panel(title, [(lab, sub, m[(p, v)], "base" if v == "orig" else "ext") for v, lab, sub in names], 20000, [0, 10000, 20000], width=380, left=104)}</div>'
        for p, title in (("hub", "Hub-heavy indices"), ("powerlaw", "Power-law indices"),
                         ("uniform", "Uniform random indices")))
    sf_rows = [[lab] + [fmt(m[(p, v)], 1 if m[(p, v)] != int(m[(p, v)]) else 0)
                        for p in ("hub", "powerlaw", "uniform", "nonrepeat", "contiguous")]
               for v, lab, _ in names]
    sf_table = table(["config", "hub-heavy", "power-law", "uniform", "non-repeating", "contiguous"], sf_rows)

    names4 = [("A4", "software"), ("S4", "scalar reads"), ("W4", "wide, serial add"),
              ("P4", "wide, parallel add")]
    ff_panels = "".join(
        f'<div class="panel">{hbar_panel(title, [(k, sub, c[(k, d, 1024)], "base" if k == "A4" else "ext") for k, sub in names4], 80000, [0, 20000, 40000, 60000, 80000], width=400, left=128)}</div>'
        for d, title in ((0, "READ_DELAY = 0 (nominal)"), (2, "READ_DELAY = 2 (two extra cycles per read)")))
    ff_table = table(["config", "READ_DELAY = 0", "READ_DELAY = 2", "instructions", "feature reads / neighbor"],
                     [[k, fmt(c[(k, 0, 1024)]), fmt(c[(k, 2, 1024)]), fmt(ff["reads"][k]["instrs"]),
                       "4 × 32-bit" if ff["reads"][k]["feature_reads"] else "1 × 128-bit"] for k, _ in names4])

    c0 = {k: c[(k, 0, 1024)] for k in ("A4", "S4", "W4", "P4")}
    steps = (f'<ol class="chain" aria-label="Step-by-step cycle ratios, N = 1024, READ_DELAY = 0">'
             f'<li><b>A4</b><span>{fmt(c0["A4"])}</span></li>'
             f'<li class="op"><b>×{c0["A4"] / c0["S4"]:.2f}</b><span>fused instruction</span></li>'
             f'<li><b>S4</b><span>{fmt(c0["S4"])}</span></li>'
             f'<li class="op"><b>×{c0["S4"] / c0["W4"]:.2f}</b><span>one 128-bit read</span></li>'
             f'<li><b>W4</b><span>{fmt(c0["W4"])}</span></li>'
             f'<li class="op"><b>×{c0["W4"] / c0["P4"]:.2f}</b><span>parallel accumulate</span></li>'
             f'<li><b>P4</b><span>{fmt(c0["P4"])}</span></li></ol>')

    o = sf["ooc"]
    ooc_rows = [[lab, fmt(o[k]["area"]["luts"]), fmt(o[k]["area"]["regs"]), str(o[k]["area"]["lut_mem"]),
                 ("—" if k == "orig" else f"{100 * (o[k]['area']['luts'] - o['orig']['area']['luts']) / o['orig']['area']['luts']:+.1f}%"),
                 f"{o[k]['timing']['wns']:.3f}", f"{o[k]['timing']['whs']:.3f}"]
                for k, lab in (("orig", "A (original CPU)"), ("B", "B"), ("C16", "C16"), ("C32", "C32"), ("C64", "C64"))]
    ooc_table = table(["config", "LUTs", "registers", "LUTRAM", "LUTs vs A", "setup WNS (ns)", "hold WHS (ns)"], ooc_rows)
    s = ff["sys"]
    sys_rows = [[k, fmt(int(s[k]["luts"])), fmt(int(s[k]["registers"])), s[k]["bram_tiles"],
                 ("—" if k == "A4" else f"{100 * (int(s[k]['luts']) - int(s['A4']['luts'])) / int(s['A4']['luts']):+.1f}%"),
                 s[k]["wns_ns"], s[k]["whs_ns"]] for k in ("A4", "S4", "W4", "P4")]
    sys_table = table(["config", "LUTs", "registers", "BRAM tiles", "LUTs vs A4", "setup WNS (ns)", "hold WHS (ns)"], sys_rows)

    hit_table = table(["pattern", "C16", "C32", "C64"],
                      [[p_lab] + [f"{sf['hits'][(p, v)]:.1f}%" for v in ("C16", "C32", "C64")]
                       for p, p_lab in (("hub", "hub-heavy"), ("powerlaw", "power-law"), ("uniform", "uniform"))])

    waves = "".join([
        figure("assets/wave_c16_xsim.png",
               "Vivado XSim waveform of the C16 design showing a cache hit",
               "<b>C16 cache hit, Vivado XSim.</b> On a miss the controller walks states 8 → 9 → a → b "
               "(read index, then read the table value). At 328,665 ns the hit counter <code>c_hit</code> "
               "goes from 0 to 1 while the table-read counter <code>ar_tab</code> stays at 15: the controller "
               "returns from state 9 straight to state 8 and skips the table read (two cycles saved at this "
               "memory timing).",
               "Single-feature · AMD AXI BRAM Controller IP · report Figure 3"),
        figure("assets/wave_p4_xsim.png",
               "Vivado XSim waveform of the P4 design showing four accumulators updating together",
               "<b>P4 parallel accumulation, Vivado XSim.</b> Every node in this directed test has features "
               "[1, 10, 100, 1000]. Each accepted 128-bit response (<code>vec_rvalid</code> and "
               "<code>vec_rready</code> high at a rising edge) updates all four accumulators on the same edge; "
               "after three neighbors the sums are [3, 30, 300, 3000].",
               "Four-feature · custom banked memory · report Figure 6"),
        figure("assets/wave_B_verilator.png",
               "Rendered waveform of configuration B for eight elements",
               "<b>B (redsum, no cache), eight elements.</b> After the setup instructions, a single "
               "<code>redsum</code> issues alternating index and table reads with no instruction fetches "
               "in between.",
               "Single-feature · Verilator with the behavioral AXI4-Lite model · rendered from a committed VCD"),
        figure("assets/wave_C16_verilator.png",
               "Rendered waveform of configuration C16 for eight elements",
               "<b>C16, indices [5, 900, 5, 5, 17, 900, 5, 4000].</b> The four repeated indices hit "
               "(<code>cache_hit</code> pulses): the controller goes from the index read (IDX_W) straight to "
               "the next index (IDX_A) without the TAB_A/TAB_W table read, and the result matches the reference.",
               "Single-feature · Verilator with the behavioral AXI4-Lite model · rendered from a committed VCD"),
    ])

    def card(big, label, scope):
        return f'<div class="card"><p class="big">{big}</p><p class="cl">{label}</p><p class="scope">{scope}</p></div>'

    cards = "".join([
        card(f'{h["A_B"]}×', "fewer cycles from one fused instruction (A → B)",
             f'Single-feature, N = 1,024, all five index patterns. {h["A"]} → {h["B"]} cycles. '
             'Vivado XSim with AMD AXI BRAM Controller IP; mean of seeds 101–103. Baseline: '
             'unrolled-16 software on the unmodified CPU.'),
        card(f'{h["A_hubC64"]}×', "with a 64-entry table-value cache (A → C64)",
             f'Hub-heavy indices only ({h["A"]} → {h["hub_C64"]} cycles). Power-law: {h["A_plC64"]}×. '
             'Uniform, non-repeating and contiguous indices get little or no additional gain from the cache over uncached '
             'redsum, which is still 4.82× faster than A. Same simulator, memory and seeds.'),
        card(f'{h["A4_P4"]}×', "for the complete four-feature design (A4 → P4)",
             f'{h["A4"]} → {h["P4"]} cycles, N = 1,024, READ_DELAY = 0. Vivado XSim with a custom 128 KiB '
             'four-bank memory (not the AMD IP). Includes instruction fusion, the wide read and parallel adds.'),
        card(f'{h["W4_P4"]}×', "from parallel accumulation alone (W4 → P4)",
             f'{h["W4"]} → {h["P4"]} cycles; same wide memory path in both. P4 saves exactly 4 cycles per '
             f'neighbor in all {ff["pairs"]} matched pairs. Falls to {h["W4_P4_d2"]}× with READ_DELAY = 2.'),
    ])

    loc = {k: v for k, v in locals().items() if k != "links"}
    return TEMPLATE.format(**loc, **links, **{f"h_{k}": v for k, v in h.items()},
                           REPO=REPO, UPSTREAM=UPSTREAM, BLOB=BLOB, TREE=TREE,
                           ARCH=ARCH_SVG, n_ip=sf["n_cases"], n_bench_rows=sf["n_bench_rows"],
                           n_ff=ff["n_rows"], n_ff_bench=ff["n_bench"], n_ff_tests=ff["n_tests"],
                           fetchA=fmt(sf["fetch"]["orig"]), fetchB=sf["fetch"]["B"],
                           ff_instrA=fmt(ff["reads"]["A4"]["instrs"]))


ARCH_SVG = """
<svg class="arch" viewBox="0 0 900 430" role="img" aria-labelledby="arch-t arch-d">
<title id="arch-t">System architecture</title>
<desc id="arch-d">A multicycle RV32I-subset CPU with three added sequencers shares one AXI4-Lite memory
interface. The single-feature study connects it to the AMD AXI BRAM Controller IP; the four-feature study
connects it to a custom four-bank memory that also has a native 128-bit read port.</desc>
<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="ahead"/></marker></defs>
<rect class="box outer" x="10" y="10" width="420" height="410" rx="10"/>
<text class="bt" x="30" y="40">CPU: multicycle RV32I subset</text>
<text class="bs" x="30" y="60">fetch · decode · execute · register file · ALU</text>
<rect class="box base" x="30" y="78" width="380" height="64" rx="6"/>
<text class="bl" x="46" y="104">Original control unit (Rohit Mandapati)</text>
<text class="bs" x="46" y="126">one AXI4-Lite port for instructions and data</text>
<rect class="box ext" x="30" y="158" width="380" height="76" rx="6"/>
<text class="bl" x="46" y="184">cfgtab / redsum sequencer</text>
<text class="bs" x="46" y="204">reads index, reads table value, adds, repeats</text>
<text class="bs" x="46" y="222">configs B, C16, C32, C64</text>
<rect class="box ext2" x="30" y="248" width="380" height="64" rx="6"/>
<text class="bl" x="46" y="274">Table-value cache, 16/32/64 entries</text>
<text class="bs" x="46" y="294">direct-mapped; a hit skips the table read</text>
<rect class="box ext" x="30" y="326" width="380" height="78" rx="6"/>
<text class="bl" x="46" y="352">cfgout / redsum4 sequencer (VECTOR_EN)</text>
<text class="bs" x="46" y="372">four accumulators; S4 / W4 / P4 schedules</text>
<text class="bs" x="46" y="390">stores four sums, returns lane 0</text>
<rect class="box mem" x="560" y="30" width="330" height="140" rx="8"/>
<text class="bt" x="578" y="60">Single-feature study</text>
<text class="bl" x="578" y="86">AMD AXI BRAM Controller IP</text>
<text class="bs" x="578" y="108">1 MiB, AXI4-Lite, 32-bit</text>
<text class="bs" x="578" y="128">Vivado XSim (functional simulation)</text>
<text class="bs" x="578" y="148">configs A, B, C16, C32, C64</text>
<rect class="box mem" x="560" y="200" width="330" height="200" rx="8"/>
<text class="bt" x="578" y="230">Four-feature study</text>
<text class="bl" x="578" y="256">Custom banked memory, 128 KiB</text>
<g class="banks"><rect x="578" y="272" width="68" height="40" rx="4"/><rect x="652" y="272" width="68" height="40" rx="4"/><rect x="726" y="272" width="68" height="40" rx="4"/><rect x="800" y="272" width="68" height="40" rx="4"/></g>
<text class="bk" x="612" y="297" text-anchor="middle">bank 0</text><text class="bk" x="686" y="297" text-anchor="middle">bank 1</text><text class="bk" x="760" y="297" text-anchor="middle">bank 2</text><text class="bk" x="834" y="297" text-anchor="middle">bank 3</text>
<text class="bs" x="578" y="336">feature k of every node lives in bank k</text>
<text class="bs" x="578" y="356">scalar AXI4-Lite + native 128-bit read</text>
<text class="bs" x="578" y="376">configs A4, S4, W4, P4</text>
<line class="link" x1="432" y1="110" x2="556" y2="100" marker-end="url(#ah)" marker-start="url(#ah)"/>
<text class="ll" x="446" y="92">AXI4-Lite</text>
<line class="link" x1="432" y1="300" x2="556" y2="300" marker-end="url(#ah)" marker-start="url(#ah)"/>
<text class="ll" x="446" y="290">AXI4-Lite</text>
<line class="link wide" x1="436" y1="360" x2="552" y2="360" marker-end="url(#ah)" marker-start="url(#ah)"/>
<text class="ll" x="446" y="384">128-bit read</text>
</svg>"""


TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Accelerating Graph Aggregation on a RISC-V Subset Processor</title>
<meta name="description" content="Custom indexed-reduction instructions, a table-value cache and four-feature parallel accumulation on a multicycle RV32I-subset CPU, evaluated in RTL simulation and Vivado out-of-context implementation.">
<link rel="stylesheet" href="style.css?v={css_v}">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="hero">
<div class="wrap">
<p class="kicker">CS391R1 Computer &amp; Memory Architectures · final project · December 2026</p>
<h1>Accelerating Graph Aggregation on a RISC-V Subset Processor</h1>
<p class="lede">Custom instructions, a table-value cache and four-feature parallel accumulation for a
multicycle RV32I-subset CPU, measured in cycle-accurate RTL simulation and Vivado
out-of-context implementation.</p>
<p class="byline">Rinat Rizvanov and Rohit Mandapati</p>
<nav class="links" aria-label="Project links">
<a href="{REPO}">Source code</a>
<a href="assets/report.pdf">Final report (PDF)</a>
<a href="assets/slides.pdf">Slides (PDF)</a>
<a href="#reproduce">Reproduce</a>
<a href="{TREE}results">Raw results</a>
</nav>
<p class="status"><strong>Evidence status.</strong> All results come from RTL simulation (Verilator and Vivado
XSim) and out-of-context Vivado implementation. The design has <strong>not</strong> been run on a physical
FPGA board, and no maximum clock frequency is claimed.</p>
</div>
</header>

<main id="main">
<section class="wrap" aria-labelledby="k">
<h2 id="k">Selected results</h2>
<p class="note">All speedups are simulated cycle-count ratios for the complete program, from reset
release to EBREAK, including setup and the result stores. Each figure's simulator, memory and baseline are
listed with it.</p>
<div class="cards">{cards}</div>
<p class="small">Summary figures for sharing (PNG): <a href="assets/share_single_feature.png">single-feature</a> · <a href="assets/share_four_feature.png">four-feature</a>.</p>
</section>

<section class="wrap two" aria-labelledby="what">
<div>
<h2 id="what">What is indexed aggregation?</h2>
<p>A graph neural network updates each node using its neighbors. The core step, <em>aggregation</em>,
is simple: given a list of neighbor IDs, look up each neighbor's feature value in a table and add the
values together.</p>
<p>This project studies that kernel on <b>synthetic, graph-inspired inputs</b>: index lists generated with
hub-heavy, power-law, uniform, non-repeating and contiguous patterns. They are not real graph datasets,
and the project is not a complete GNN application.</p>
<pre class="code"><code>sum = 0
for i in range(N):
    sum += table[indices[i]]     # 32-bit wrap-around</code></pre>
<p>The arithmetic is trivial. The cost is in the bookkeeping. On the original processor every neighbor
needs five instructions (load the index, scale it, add the table base, load the value, add), and every
instruction fetch uses the same single memory port as the data. For 1,024 neighbors, the best software
loop issues {fetchA} instruction fetches to make 2,048 data reads.</p>
</div>
<div>
<h2>The idea</h2>
<ol class="ideas">
<li><b>Fuse the loop into one instruction.</b> <code>cfgtab</code> sets the table base, and a single
<code>redsum</code> walks the index list in hardware, so the instruction fetches drop from {fetchA} to {fetchB}.</li>
<li><b>Skip repeated table reads.</b> A small direct-mapped cache of table values lets a repeated neighbor
skip its table read.</li>
<li><b>Aggregate four features at once.</b> <code>redsum4</code> reads a 128-bit row of four features from
a banked memory and updates four sums on the same clock edge.</li>
</ol>
</div>
</section>

<section class="wrap" aria-labelledby="arch">
<h2 id="arch">Architecture</h2>
<figure class="diagram">{ARCH}
<figcaption>The two studies share one control unit (<code>control_unit.sv</code>) but use different
memories, so their cycle counts and areas are compared only within each study, never across.</figcaption>
</figure>
<div class="tw"><table class="glance">
<thead><tr><th scope="col"></th><th scope="col">Single-feature study</th><th scope="col">Four-feature study</th></tr></thead>
<tbody>
<tr><th scope="row">Computes</th><td>one sum, Σ table[idx[i]]</td><td>four sums, one per feature</td></tr>
<tr><th scope="row">Configurations</th><td>A (software), B (<code>redsum</code>), C16/C32/C64 (+ cache)</td><td>A4 (software), S4, W4, P4 (<code>redsum4</code>)</td></tr>
<tr><th scope="row">Memory</th><td>AMD AXI BRAM Controller IP, 1 MiB</td><td>custom 128 KiB four-bank memory</td></tr>
<tr><th scope="row">Cycle results</th><td>Vivado 2025.1 XSim, {n_ip}/{n_ip} cases pass; cross-checked against Verilator</td><td>Vivado 2025.1 XSim, {n_ff}/{n_ff} cases pass</td></tr>
<tr><th scope="row">Hardware results</th><td>CPU only, out-of-context, routed</td><td>CPU + banked memory, out-of-context, routed</td></tr>
<tr><th scope="row">Measured RTL</th><td>single-feature <code>control_unit.sv</code> before the merge (commits <code>1afa7b2</code> / <code>3aeb40f</code>)</td><td>merged <code>control_unit.sv</code> as on <code>main</code> (commit <code>65be3a5</code>)</td></tr>
<tr><th scope="row">FPGA board run</th><td>not done</td><td>not done</td></tr>
</tbody></table></div>
</section>

<section class="wrap" aria-labelledby="sf">
<h2 id="sf">Single-feature results: A / B / C16 / C32 / C64</h2>
<p class="scope-line">Vivado 2025.1 XSim · AMD AXI BRAM Controller IP · synthetic graph-inspired inputs,
N = 1,024 neighbors, 4,096-entry table · mean of held-out seeds 101–103 · baseline A = unrolled-16 software on the unmodified CPU · complete
program cycles</p>
<div class="panels">{sf_panels}</div>
<p class="legend"><span class="sw base"></span> software baseline on the original CPU
<span class="sw ext"></span> custom-instruction hardware</p>
<div class="two">
<div>
<p><b>Most of the gain comes from instruction fusion.</b> A and B make the same 1,024 index reads and
1,024 table reads; B simply stops fetching instructions ({fetchA} → {fetchB}). That alone gives
{h_A_B}× at a cost of {h_lut_B}% CPU LUTs.</p>
<p><b>The cache helps only when neighbors repeat.</b> On hub-heavy indices C16, C32 and C64 reach
{h_A_hubC16}×, {h_A_hubC32}× and {h_A_hubC64}× over A. On uniform, non-repeating and contiguous indices the
cache adds little or no <em>additional</em> gain over uncached <code>redsum</code> (B → C64 at most 1.01×),
although every configuration is still about {h_A_B}× faster than the software baseline. Even with only 16 hub nodes, a 16-entry direct-mapped cache hits just
{h_hit_hub_C16}% of the time because hub IDs collide in the same sets. The lookup happens on the
index read, so a miss costs nothing extra and a hit saves the table read.</p>
</div>
<div>
<h3>Cache hit rate, N = 1,024</h3>
{hit_table}
<p class="small">Verilator with the behavioral memory model, held-out seeds (<code>results/bench.csv</code>).
The real-IP runs recorded the same hit and miss counts for every matching case.</p>
</div>
</div>
<details><summary>Data table: mean real-IP cycles, all five patterns</summary>{sf_table}
<p class="small">Source: {sf_src}. Every real-IP cycle count is exactly one less than the Verilator run of the
same case because the measurement windows differ by one start-up cycle; all other counters match.</p></details>
</section>

<section class="wrap" aria-labelledby="ff">
<h2 id="ff">Four-feature results: A4 / S4 / W4 / P4</h2>
<p class="scope-line">Vivado 2025.1 XSim · custom 128 KiB banked memory (all four configs) · synthetic
graph-inspired inputs, N = 1,024 neighbors, four 32-bit features each · cache disabled · every pattern and seed gives identical cycles ·
complete program cycles</p>
<div class="panels two-p">{ff_panels}</div>
<p class="legend"><span class="sw base"></span> software baseline on the original CPU
<span class="sw ext"></span> custom-instruction hardware</p>
<h3>Why both 10.74× and 1.99× are correct</h3>
<p>They answer different questions. Because all four configurations run the same workload on the same
memory, the full improvement splits into three measured steps:</p>
{steps}
<div class="two">
<div>
<p><b>{h_A4_P4}× (A4 → P4) is the whole design change:</b> {ff_instrA} instructions become 12, four scalar
reads per neighbor become one 128-bit read, and the four additions happen together. It cannot be credited to
parallel arithmetic alone.</p>
<p><b>{h_W4_P4}× (W4 → P4) isolates the accumulation schedule.</b> W4 and P4 use the same wide read and
differ only in whether the four sums update one per cycle or together. W4 is a deliberately serialized
ablation, not an optimized sequential design.</p>
</div>
<div>
<p><b>Memory latency limits the gain.</b> P4 saves exactly 4 cycles per neighbor (W4 − P4 = 4N) in all
{pairs} matched benchmark pairs. With two extra cycles per read, that saving is unchanged, but the other
costs grow, so W4 → P4 falls to {h_W4_P4_d2}× and A4 → P4 to {h_A4_P4_d2}×.</p>
<p class="small">At READ_DELAY = 0, W4 = 8N + 49 and P4 = 4N + 49 cycles for every tested length. At
READ_DELAY = 2 they become 12N + 73 and 8N + 73.</p>
</div>
</div>
<details><summary>Data table: cycles at N = 1,024</summary>{ff_table}
<p class="small">Source: {ff_src} ({n_ff_tests} directed tests and {n_ff_bench} benchmark runs: five patterns,
N = 64/256/1,024, seeds 101–103, two delay settings).</p></details>
</section>

<section class="wrap" aria-labelledby="hw">
<h2 id="hw">Hardware cost and timing</h2>
<div>
<div>
<h3>Single-feature: CPU only</h3>
{ooc_table}
<p class="small">Vivado 2025.1, xck26-sfvc784-2LV-c, <code>control_unit</code> alone, synthesized, placed and
routed out of context. No AXI IP, block RAM or board I/O. Source: {ooc_src}.</p>
</div>
<div>
<h3>Four-feature: CPU + banked memory</h3>
{sys_table}
<p class="small">Same tool and part; the CPU together with its 128 KiB banked memory, out of context.
P4 adds {h_P4_W4_luts} LUTs ({h_P4_W4_lutpct}%) and two registers over W4, and {h_A4_P4_luts} LUTs over A4.
Source: {sys_src}.</p>
</div>
</div>
<div class="caveat">
<h3>How to read these numbers</h3>
<ul>
<li>All nine implementations met a <b>10 ns constraint</b> with positive setup and hold slack. This is
<b>not a maximum frequency</b>. Input and output ports use an <b>assumed 2 ns delay</b>, and no top-level
clock source is set, so clock delay and skew are not estimated from a real clock buffer.</li>
<li>The two tables measure <b>different things</b> (CPU only vs CPU + memory), so their LUT counts must not
be compared with each other.</li>
<li>The single-feature numbers were measured on the controller <b>before</b> the four-feature merge. The
merged controller on <code>main</code> was checked for identical behavior in Verilator but was not
re-implemented in Vivado.</li>
<li>No full-system build with the 1 MiB AMD BRAM IP was completed, and nothing ran on a board.</li>
</ul>
</div>
</section>

<section class="wrap" aria-labelledby="wv">
<h2 id="wv">Waveforms</h2>
<p class="note">Select an image to enlarge it.</p>
<div class="waves">{waves}</div>
</section>

<section class="wrap" aria-labelledby="ev">
<h2 id="ev">How the results were checked</h2>
<div class="two">
<ul class="checks">
<li><b>{n_ip} real-IP XSim cases</b> (A, B, C16, C32, C64): each checks the returned and stored sum against
a Python reference and classifies every accepted memory read.</li>
<li><b>Cross-simulator agreement:</b> instruction fetches, index and table reads, cache hits and misses
are identical between XSim and Verilator for the same case.</li>
<li><b>660 regression runs and a {n_bench_rows}-run benchmark</b> in Verilator, including backpressure,
error responses, cache conflicts, misaligned access and reset during <code>redsum</code>.</li>
</ul>
<ul class="checks">
<li><b>Measurement audit:</b> counters re-derived from raw waveforms; an exact cycle model fits all benchmark
rows; cache hits match an independent Python cache model.</li>
<li><b>Mutation tests:</b> seven deliberate RTL bugs, each caught by the test suite.</li>
<li><b>{n_ff} four-feature XSim cases:</b> four reference sums, output guards, error paths, transaction counts
and simultaneous P4 updates, with zero protocol violations.</li>
</ul>
</div>
<p>Details: {log_link}, {evidence_link}, {vsum_link}.</p>
</section>

<section class="wrap" aria-labelledby="reproduce">
<h2 id="reproduce">Reproduce</h2>
<p>The open-source flow needs Verilator ≥ 5, RISC-V binutils and Python 3 (matplotlib only for figures).
Vivado 2025.1 is needed only for the XSim and implementation flows.</p>
<pre class="code"><code>git clone {REPO}.git
cd riscv-32i-vector-add-aggregate-extension
python3 scripts/verify_baseline.py                         # checksum of the pinned original CPU
python3 scripts/run_tests.py --out-dir build/check         # 660 single-feature regression runs
python3 scripts/run_bench.py --out build/check/bench.csv   # 1,980 benchmark runs
python3 scripts/compare_bench.py build/check/bench.csv     # equal to the recorded benchmark
python3 scripts/run_gnn4.py --set all                      # 597 four-feature cases (Verilator)
python3 scripts/check_gnn4_vs_xsim.py                      # equal to the recorded XSim results</code></pre>
<p>This runs the current <code>main</code> and writes only under <code>build/</code>; CI runs the same checks
on every push (Vivado does not run in CI). To reproduce the <em>measured</em> single-feature snapshot,
or to rerun the Vivado flows, follow {repro_link}. Those flows check input checksums and refuse to
overwrite committed evidence.</p>
</section>

<section class="wrap two" aria-labelledby="team">
<div>
<h2 id="team">Team and contributions</h2>
<dl class="team">
<dt>Rohit Mandapati</dt>
<dd>Wrote the baseline multicycle RV32I-subset CPU. Designed and evaluated the four-feature extension:
<code>cfgout</code>/<code>redsum4</code>, the custom banked memory, the A4/S4/W4/P4 comparison, its Vivado
simulation matrix and the CPU-plus-memory implementation runs.</dd>
<dt>Rinat Rizvanov</dt>
<dd>Designed and implemented the single-feature extension: the <code>cfgtab</code> and <code>redsum</code>
instructions and the direct-mapped table-value cache (C16/C32/C64). Built the Verilator testbench and
behavioral memory model, the benchmark programs and generators, the regression and mutation tests and the
measurement audit. Ran all {n_ip} Vivado XSim cases with the AMD AXI BRAM Controller IP and the CPU-only
implementation runs for all five configurations, and analyzed the performance and area trade-offs.</dd>
</dl>
<p class="small">Contributions as stated in the final report and the repository history. This page is
maintained in Rinat Rizvanov's fork of the {upstream_link}.</p>
</div>
<div>
<h2 id="limits">Limitations</h2>
<ul>
<li>Synthetic graph-inspired aggregation inputs, not real graph datasets or a complete GNN application.</li>
<li>Simulation and out-of-context implementation only: no board execution, no Fmax, no full-system build
with the 1 MiB AMD BRAM IP.</li>
<li>Hand-written assembly; the CPU lacks JAL/JALR and several other RV32I instructions.</li>
<li>Single-feature Vivado results apply to the pre-merge controller; the merged controller was checked
only in Verilator.</li>
<li>Reset is tested in one scenario per extension; the cache is direct-mapped only.</li>
</ul>
<h2>Next steps</h2>
<ul>
<li>Build the full system with real clocking and pin constraints, then run it on a KV260 board.</li>
<li>Re-implement the merged controller in Vivado.</li>
<li>Try a set-associative or hashed-index cache to reduce hub conflicts.</li>
<li>Combine the cache with four-feature reads.</li>
</ul>
</div>
</section>
</main>

<footer class="wrap foot">
<p>{REPO_link} · {report_link} · {slides_link} · {upstream_link2}</p>
<p class="small">The submitted report and slides are kept unchanged as archival copies. No open-source
license has been granted for this repository; see the README.</p>
</footer>

<dialog id="lightbox" aria-label="Enlarged figure">
<form method="dialog"><button class="close" aria-label="Close">Close ✕</button></form>
<img alt=""><p class="lb-cap"></p>
</dialog>
<script src="site.js?v={js_v}" defer></script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "build/site"))
    a = ap.parse_args()
    sf, ff = single_feature(), four_feature()
    h = headline(sf, ff)
    out = Path(a.out)
    if out.exists():
        shutil.rmtree(out)
    (out / "assets").mkdir(parents=True)
    for dst, src in ASSETS.items():
        shutil.copyfile(ROOT / src, out / dst)
    links = dict(
        sf_src=f'<a href="{TREE}results/vivado">results/vivado/ip_*.csv</a>',
        ff_src=f'<a href="{BLOB}results/gnn4/xsim_all.csv">results/gnn4/xsim_all.csv</a>',
        ooc_src=f'<a href="{BLOB}results/vivado_summary.md">results/vivado_summary.md</a> (raw reports in <a href="{TREE}results/vivado/ooc">results/vivado/ooc</a>)',
        sys_src=f'<a href="{BLOB}results/gnn4/vivado_system.csv">results/gnn4/vivado_system.csv</a>',
        log_link=f'<a href="{BLOB}EXPERIMENT_LOG.md">experiment log</a>',
        evidence_link=f'<a href="{BLOB}docs/EVIDENCE.md">evidence map</a>',
        vsum_link=f'<a href="{BLOB}results/vivado_summary.md">Vivado cross-checks</a>',
        repro_link=f'<a href="{BLOB}docs/REPRODUCING.md">docs/REPRODUCING.md</a>',
        upstream_link=f'<a href="{UPSTREAM}">original team repository</a>',
        upstream_link2=f'<a href="{UPSTREAM}">Original repository</a>',
        REPO_link=f'<a href="{REPO}">Source on GitHub</a>',
        report_link='<a href="assets/report.pdf">Report (PDF)</a>',
        slides_link='<a href="assets/slides.pdf">Slides (PDF)</a>',
        pairs=ff["pairs"],
        css_v=hashlib.sha256((ROOT / "site/style.css").read_bytes()).hexdigest()[:10],
        js_v=hashlib.sha256((ROOT / "site/site.js").read_bytes()).hexdigest()[:10],
    )
    page = build_page(sf, ff, h, links)
    (out / "index.html").write_text(page)
    (out / ".nojekyll").write_text("")
    print(f"site written to {out} ({len(page):,} bytes); {len(PUBLISHED)} published numbers verified")


if __name__ == "__main__":
    main()
