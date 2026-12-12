# Prepare for 3D printing

Use the project's print configuration, build command and plate generator. For a review, inspect the files the user actually opened before changing them. For a rebuild, regenerate from source and keep known-good projects until the replacements pass. A request to prepare files ends before sending a job to a printer.

## Match the print

- Confirm the machine, nozzle, bed and exact spool variant against the project or the user. Ask if a material conflict remains. HF, Matte and Basic presets may differ in flow, temperature and cooling. Check the installed preset's compatible printers even when its name refers to another model. Keep the compatibility check intact.
- Use the saved project's process and filament for print estimates. The per-part mass fit in `slice_mass.py` has independent defaults. Separate finished part mass from total filament including supports and brim.
- Compare the plate contents with the assembly quantities, including mirrored hands and spares. A mirrored part must keep the intended contact face and valid mesh winding. Check transformed geometry and first-layer contact for each instance. Match objects by ID or name with multiplicity, since archive order can change.

## Choose a printable orientation

- Compare bearing faces, layer strength, stable contact area, unsupported spans, support access and visible finish. Prefer mounting feet and mating faces directly on the bed when practical. Keep proven orientations unless evidence warrants a change.
- Inspect the first layer, the first extrusion under each critical ledge, and the layer below it in preview or G-code. Check support interface coverage at the configured gap across the actual footprint. Support volume or the presence of a support feature alone cannot establish coverage.
- For broad flat roofs or mounting pads, compare continuous normal supports (e.g. Snug) with tree tips. Check whether bed-only supports can reach past lower walls. Allow supports on the model where accessible and removable. Avoid trapping them in closed cavities. Flag remaining bridges and inspect fit surfaces after a trial.
- Keep placement fixed during slicing and verification. Check full-height outlines, brims, supports, bed exclusions and margins. Split crowded plates. Choose support gaps, contact density, wall and bridge speeds from the material and tested results. Avoid copying a single print's values to unrelated parts.

## Preserve Bambu Studio settings

Build from the installed system process. Compare the final process with the unmodified preset. For CLI export from STLs, supply the changed process keys as a semicolon-separated string in the first entry of `different_settings_to_system` in the input process JSON. Keep machine, filament and plate selection separate. Check the exported metadata for those keys. A plain reslice can succeed even when a later system preset refresh silently resets walls, infill, speed or supports.

Run from the project root on saved projects. Substitute the actual output path. Group by filament when supplying an expected preset.

```sh
python3 -I .agents/skills/solidcraft-cad/scripts/check_3mf.py path/to/plates/*.3mf
```

- The checker uses the installed macOS Bambu Studio and BBL system profiles. It expects one sliced plate and one filament per file. Use `--machine` and `--filament` with full expected preset names to test the intended setup. Otherwise it checks internal consistency only.
- It refreshes presets with `--uptodate`, reslices in a temporary directory, compares saved settings and object lists, and checks diagnostics, cached results and support use. Investigate reported differences, including profile revisions. For custom presets or multi-plate projects, verify the corresponding settings and every plate in Studio.
- If the user reports lost settings, open the rebuilt 3MF **as a project** in Studio. Check Global process, Strength, Support and advanced fields against the intended values. Report separately what was checked in the UI, by CLI and on hardware.

## Hand off

List each file, included parts, copies to print, material or color changes, support removal and any unresolved fit risks. Mark physical success only when confirmed by the user or inspected. A completed job can have poor surfaces. For loose strands under ledges, compare the failed area with toolpaths before attributing the cause to the filament. Prefer a small representative retry before repeating a long batch. Remove obsolete outputs only within the requested scope.
