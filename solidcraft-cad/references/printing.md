# Prepare for 3D printing

Use the project's print config, build command and plate generator. For a review inspect the files the user actually opened; for a rebuild regenerate from source and keep known-good projects until replacements pass. Preparing files ends before sending a job to the printer.

## Match the print
- Confirm machine, nozzle, bed and exact spool variant against project/user (HF/Matte/Basic presets differ in flow, temperature, cooling; check the preset's compatible printers even when its name refers to another model). Ask on material conflicts.
- Estimates: use the saved project's process/filament (`slice_mass.py` has independent defaults); report finished-part mass separately from total filament incl. supports/brim.
- Compare plate contents with assembly quantities incl. mirrored hands/spares; mirrored parts need the intended contact face and valid winding. Check transformed geometry and first layer per instance; match objects by ID/name with multiplicity (archive order can change).

## Orientation and supports
- Compare bearing faces, layer strength, contact area, unsupported spans, support access/removability and visible finish. Prefer mounting/mating faces on the bed; keep proven orientations unless evidence warrants a change.
- Inspect first layer, first extrusion under each ledge and the layer below (preview/G-code). Support interface coverage at the configured gap decides — support volume or presence alone proves nothing.
- Flat roofs/pads: compare continuous normal supports (e.g. Snug) with tree tips; check whether bed-only supports can reach past walls; never trap supports in closed cavities. Keep placement fixed while slicing/verifying, check outlines/brims/margins, split crowded plates, and choose gaps/speeds from tested results, not one print's values.

## Preserve Bambu Studio settings
Build from the installed system process and compare the final process with the unmodified preset. For CLI export from STLs, put changed keys as a semicolon-separated string in the first entry of `different_settings_to_system` of the input process JSON; keep machine/filament/plate selection separate and check the exported metadata — a plain reslice can succeed while a preset refresh silently resets walls/infill/speed/supports.

```sh
python3 -I .agents/skills/solidcraft-cad/scripts/check_3mf.py path/to/plates/*.3mf
```
(Group by filament for an expected preset. The checker expects one plate/one filament per file, uses the installed macOS Bambu/BBL profiles, refreshes with `--uptodate`, reslices in a temp dir and compares settings, object lists, diagnostics and support use; `--machine`/`--filament` with full expected names test the intended setup, otherwise internal consistency only. Investigate reported differences incl. profile revisions; verify custom/multi-plate projects in Studio per plate.)
- Lost settings: open the rebuilt 3MF **as a project** in Studio, check Global process/Strength/Support/advanced fields against intent, and report what was checked in UI vs CLI vs on hardware.

## Hand off
List each file, parts/copies to print, material/color changes, support removal and unresolved fit risks. Mark physical success only when user-confirmed or inspected (a completed job can have poor surfaces). For loose strands compare the failed area with toolpaths first; prefer a small representative retry; remove obsolete outputs only within the requested scope.
