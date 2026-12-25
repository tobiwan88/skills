---
name: solidcraft-cad
description: Design and check parametric printed parts with SolidCraft MCP and CLI. Use for mechanical CAD, STL checks, slicer mass, or requests to prepare for 3D printing, review Bambu Studio 3MF plates, diagnose failed prints or recover lost print settings.
---

# SolidCraft parametric CAD

Project layout/values live in the project: `track-a-cad/project.json` names config, work dir and recipes (override `$CAD_PROJECT`; root = git top level or `$PROJECT_ROOT`). Rules live in `project.json` + recipes, not in prose docs.

## Prepare for 3D printing & DFMA
- Read [the print workflow](references/printing.md) for print preparation, plate review, failed prints or lost settings. Use the project's plate generator; verify saved projects after preset refresh. A print-only review can start from existing files.
- Read [DFMA guidelines](references/dfma.md) when designing or reviewing joints, fits, fasteners, snap-fits, part consolidation, or printable jigs.

## Tools: use the product first
- **SolidCraft MCP** (`mcp__solidcraft__*`) is the default for design/debug: read `solidcraft-modeling` first, then `batch` (dry_run/expect), `measure`, `body_topology`, `check_parameters`, `inspect_design`, `screenshot`.
- **solidcraft-cli** (`run --params-file`, `eval`, `snapshot`, `check`) rebuilds headless with the same command lists.
- Our scripts only add what the product lacks (config -> parameters, PASS/WARN/FAIL gate, slicer mass); do not rewrap a CLI feature.

## Scripts (`scripts/`, run from anywhere in the repo)
| Script | Job |
|---|---|
| `sc_params.py <part> [--table]` | recipe config keys -> SolidCraft parameters |
| `sc_build.py [part ...] [--no-export] [--no-checks]` | build + export STEP/STL, write `cad_gate.json`; `--selftest` |
| `sc_checks.py` | keep-out, gap, radius, probe, assembly limit checks |
| `dfa_checks.py` | kid-proof DFA checks: 180° Poka-Yoke flip, asymmetric hole delta, fastener discipline, insertion sweep, tool access (`--selftest`) |
| `stl_check.py` | STL watertight, one body, volume within 1 % of SolidCraft (trimesh) |
| `slice_mass.py [--fit --write]` | Bambu Studio slicer mass per part; refit the config mass model |
| `check_3mf.py <projects...>` | Bambu preset refresh + reslice check (single-plate/single-filament) |
| `verdict.py` | PASS/WARN/FAIL rows; `--selftest` |

## Rules
- Every size comes from config; a literal in a generator is a bug (commented cosmetic fillets excepted). A recipe lists its keys under `params`; each becomes a parameter (`foot.length` -> `foot_length`, unitless params need `unit: ""` in `sc_params`).
- Generators in `project.json` write the long recipes (`sc_build.py` runs them first). Edit generators/hand-written recipes, never generated recipes, `.sc` or `out/*`.
- A check fails or warns; a known deviation is a WARN with a decision id, no pins. Never downgrade real collisions, missing clearances, blind-hole bottoming, or under-spec insert walls to WARN — a fit/collision bug becomes one hard-failing recipe check that fails on the old geometry. Keep checks few.
- Kernel upgrades move volumes by tenths of a percent: thresholds, never exact volumes.
- Pitfalls: thin-part mass needs slicer mass or the config model (volume x density ignores walls); a pick snaps to the nearest edge, so pass an edge midpoint from `body_topology`.
