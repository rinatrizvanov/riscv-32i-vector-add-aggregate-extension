# Submitted report and slides (archival copies)

These files are kept byte-for-byte as submitted for CS391R1 in December 2026.
They are not edited. Corrections and clarifications appear below and on the
project page instead.

| file | what it is | original file name | SHA-256 |
| --- | --- | --- | --- |
| `Final_Project_Report.pdf` | final report, 14 pages | `Final Project Report.pdf` | `fdf2ceed74680880bc66e6d7eee93fa8f7cc36b360369c1d4b1547254f1757e4` |
| `CS391R1_Final_Presentation.pdf` | presentation slides, 16 pages | `CS391R1_Final.pdf` | `f583047d915eae6fc261a872b2afef752859dfc92fd7124917c02d8f352129e7` |

Check with `shasum -a 256 docs/submission/*.pdf` (Linux: `sha256sum`).

## Notes on the slides

* Slide 8 ("Instruction fusion delivers the big gain") shows the **hub-heavy**
  means at N = 1,024 (Vivado XSim, AMD AXI BRAM IP, seeds 101–103). The slide
  does not name the pattern. A → B (4.82×) holds for every pattern; A → C64
  (8.06×) holds for hub-heavy only.
* Slide 16, "Test ib FPGA board", should read "Test on FPGA board". As
  everywhere else, no board run has taken place.
* The slides name the two presenters. The report's author line is kept as
  submitted; current project credit is given in the top-level README.

The headline numbers of the report and slides (30 values: cycle counts,
speedups, hit rates and area deltas) match the committed result files.
`scripts/build_site.py` recomputes them and fails if any of them differs.

## Figures extracted from the report

`docs/figures/report_fig3_c16_xsim_waveform.png` and
`docs/figures/report_fig6_p4_xsim_waveform.png` are the Vivado XSim waveform
screenshots that appear as Figures 3 and 6 of the report. They were extracted
from the PDF unchanged with `pdfimages -png`. The screenshots themselves were
never committed, and the report does not name the exact case shown in Figure 3.
