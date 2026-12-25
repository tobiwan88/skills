# PCBA DFM & electromechanical DFA checklist

General manufacturing and mechanical-integration traps to check when reviewing a KiCad design for fab/PCBA readiness. Project-specific part numbers, stackups, and fab accounts live in the project. This reference informs reviews only; follow `SKILL.md` boundaries on fabrication output and purchasing.

## Fab capability & cost gate (before freezing layout)
- **Assembly tier triggers:** Check early which parts force Standard PCBA / X-ray inspection (RF modules, QFN/LGA/BGA, double-sided assembly) so layer-count or BOM trade-offs are based on real cost drivers, not assumptions.
- **Process constraints:** Verify layer count, via-in-pad (POFV), impedance control, and silkscreen/soldermask options against the target fab's actual capability matrix before designing around them.
- **Small-board panelization:** Boards below the fab's minimum assembly size need a customer-defined snap-off panel frame with mouse-bites/tooling holes/fiducials positioned clear of edge connectors, antennas, and pads — never rely on a fab "remark" field to protect critical edges.

## Placement, stock & DNP/THT handoff
- **Automated CPL verification:** Verify pick-and-place rotations and centroids programmatically by projecting supplier pad/Pin-1 footprints onto KiCad pads, backed by a negative self-test (a deliberate 90° rotation must fail) — never rely on visual inspection alone.
- **Live stock + attrition:** Check live supplier stock against `order_qty + attrition` across all boards sharing a BOM; zero spare stock is a release blocker, not a footnote.
- **DNP / THT split:** Every DNP or through-hole part omitted from PCBA assembly must appear in a separate, verified hand-solder procurement list (MPN, qty, supplier). Document expected fab upload warnings (e.g. DNP designators absent from CPL) in the project's handoff notes.
- **Board traceability:** If a git commit hash is printed on silkscreen, merge release branches with a merge commit (never squash) so the printed hash remains resolvable in history.

## Electromechanical & harness DFA (ECAD–MCAD)
- **Shared datum:** Sync board outline, mounting holes, and connector faces with MCAD via STEP/IDX from one shared origin. Use NPTH mounting holes by default (unless chassis ground is intentional) and avoid over-constraining > 3 tight holes against FDM bosses.
- **Keep-out zones (3D):** Enforce `3–5 mm` radial tool/head clearance around mounting holes, `2–3 mm` component-free margin around pluggable connectors, and 3D mating volumes covering plugged-in housings, unlatching finger travel, and cable bend radius (static `≥ 3–5×` OD; dynamic `≥ 10–15×` OD; FFC static `≥ 6–10×` thickness).
- **Connector Poka-Yoke:** Assign a distinct connector family or pin count to each electrical domain (power, bus, display, sensors) so cross-mating is physically impossible. Prefer positive-latch connectors (e.g. JST-GH, Micro-Fit) on vibrating/moving assemblies; avoid friction-only micro headers on moving joints.
- **Actuator bus & blind-mate:** Feed high-current actuator power in a star topology from the power hub while daisy-chaining data; derate connector current `30–50%` in tight bundles. For pogo-pin / blind-mate docks, require rigid mechanical guide pins to engage before electrical contacts (0 lateral shear on plungers, 30–50% mid-stroke compression).
- **PCB retention:** Use screws + heat-set inserts for primary/power boards subjected to plug-in forces; limit plastic snap-tabs to light secondary boards with explicit copper keep-outs at latch contact areas.
