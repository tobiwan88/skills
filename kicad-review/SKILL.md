---
name: kicad-review
description: Reviews and checks native KiCad projects (.kicad_pro, .kicad_sch, .kicad_pcb) with kicad-cli ERC/DRC, XML netlist, BOM and SVG exports, an optional KiCad Monkey/Cruncher review bundle, tool-to-tool netlist parity and comparison against an approved pin-level intent file. Use when reviewing, editing or qualifying a KiCad schematic or board, checking connectivity, or preparing ECAD evidence for a design review. Not for choosing parts or making circuit decisions.
license: Unlicense
compatibility: KiCad 10 kicad-cli; Python 3.11+ (standard library); optional kicad-monkey/kicad-cruncher in an isolated venv (scripts/requirements.txt)
metadata:
  version: "1.0"
---

# KiCad review

Native KiCad files are the design source; the script gathers evidence, people decide. Plain `kicad-cli sch erc` / `pcb drc` and Monkey `kcr` need no wrapper; `scripts/review.py` only adds the qualification record, native-vs-Monkey `parity` and the `intent` check.

## Run
`scripts/review.py` (run it, do not read it unless it fails; paths relative to this skill):
1. `--doctor` finds `kicad-cli`/`kcr`; `--selftest` runs unit tests. `--qualify` must PASS before relying on results, and after any tool upgrade.
2. `review.py <root>.kicad_sch [--layout] [--expect intent.json] [--native-only] [--out-dir DIR]` — `--layout` adds DRC + parity on the same-name `.kicad_pcb`, `--expect` the intent check.
3. `scripts/pcba_gate.py` (`--selftest`, `--report`, `--xml`/`--cpl`, `--paste`, `--pcb --profile`) adds lean S+ PCBA checks: anti-silencing on ERC/DRC reports, Schematic/BOM/CPL parity & MPN/SKU hygiene, Gerber X2 paste attribution (`%TO.C,`), offline JLCPCB DFM screen (`assets/dfm_jlcpcb.json`), and copper IR/thermal checks.
4. Read `status.json` in the printed dir, then `erc.json`/`drc.json`, `netlist.xml`, `schematics/*.svg`; large designs: `monkey/review_summary.json`, then `compilation.json`, `design_review_report.json`.

Setup/env/output/qualification record: [references/setup.md](references/setup.md). PCBA DFM & electromechanical DFA review traps: [references/dfm-pcba.md](references/dfm-pcba.md). Intent format: [assets/fixtures/rdiv/rdiv.expected.json](assets/fixtures/rdiv/rdiv.expected.json) (every terminal as `REF.PIN`).

## Rules
- Native ERC/DRC + schematic parity + `--check-zones` are the authority; Monkey is secondary. `parity` PASS only means the tools agree — a wrong connection passes ERC and parity and fails `intent`; connectivity is accepted only against an approved intent file.
- A missing tool/board/report, a failed command, an unexpected ignored/excluded rule, or a skipped step is not a PASS; report it as FAIL or BLOCKED. ERC/DRC at all severities; never bypass or downgrade a violation without the owner's OK.
- **Schematic readability & power-state gate:** Keep left-to-right signal flow and clean orthogonal wires; visually inspect exported SVGs (page + zoom); trace power-off, startup, reset, shutdown, and backfeed paths on major reviews.
- **Independent review:** On major revisions or before fabrication, run a fresh-agent review with prior findings withheld so confirmation bias does not hide real faults.
- Edit in native KiCad or qualified libraries, in a branch; inspect the semantic diff, rerun the review, and check symbols/pins/footprints against datasheets, not tool output. No silent library/settings rewrites, no remote IPC.
- Evidence stays local (git-ignored output dir); never commit absolute paths or confidential designs. No fabrication output, order or purchase from this skill.
