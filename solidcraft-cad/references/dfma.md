# Design for manufacture & assembly (DFMA)

General rules for FDM-printed electromechanical assemblies (0.4 mm nozzle baseline). Exact clearances, fastener sizes, material properties, and BOM schemas live in the project's config — never hardcode project values here.

## Fit-first & vendor truth
- **Vendor CAD + measured reality:** Never print structural parts from guessed off-the-shelf dimensions. Import manufacturer STEP/drawings first; mark only genuinely unverified dimensions on a single sketch for caliper measurement.
- **Fit coupons before full plates:** Every new press-fit, bearing seat, heat-set insert, snap-fit, or connector pocket gets a small (~10–30 min), notched/labeled test coupon printed with the same walls, seam, and spool before releasing large structural plates.
- **Quarantine superseded plates:** Remove or clearly mark obsolete `.3mf`/STL plates after geometry changes so old parts are never printed by mistake.

## FDM geometry & tolerancing
- **Crush ribs over plain interference bores:** Size bearing/pin bores slightly oversize (`+0.10–0.20 mm`) with 3 axial crush ribs at 120° (`0.15–0.25 mm` protrusion, `0.40–0.60 mm` base, `0.3–0.5 mm × 45°` lead-in, bore axis in Z, ≥ 3–4 perimeters). Absorbs spool/printer variance without cracking bosses.
- **Support-free features:** Use a 1-layer (`0.20 mm`) sacrificial bridge (or slicer *Bridge Counterbore Hole*) under counterbores; teardrop (45° apex) horizontal holes; `0.3–0.5 mm × 45°` bottom chamfers on all bed-contact mating edges (plus elephant-foot compensation); corner mouse-ears instead of full brims on mating faces.
- **Kinematic datums (no over-constraint):** Mate multi-part frames with **one round locating pin/hole + one elongated slot** along the pin-to-pin axis to absorb FDM shrinkage without binding.
- **Debossed markings & Poka-Yoke:** Deboss part IDs and L/R marks `0.4–0.8 mm` deep on flat XY faces (`≥ 4–6 mm` sans-serif bold, `≥ 0.42 mm` stroke, `≥ 0.5 mm` spacing, Arachne enabled). Never rely on labels alone for mirror/front-back parts — add **exaggerated asymmetry** (offset pin, D-cut, or keyed notch) so backwards assembly is physically impossible.

## Part reduction, joints & fasteners
- **Boothroyd-Dewhurst screen:** Challenge every separate bracket, spacer, or washer: does it move relative to neighbors, require a different material, or enable assembly access? If all three are no, consolidate it — and check whether vendor-included hardware (e.g. servo discs/screws) eliminates custom bearings or spacers.
- **Top-down Z-axis assembly:** Anchor the build on one rigid base datum so parts and screws load from `+Z` without flipping the assembly mid-build.
- **Fastener discipline:** Enforce a **single-driver rule** where possible and keep distinct screw lengths **≥ 4–6 mm apart** (equalize boss heights instead of mixing near-identical lengths).
- **Match joint to load & service:**
  - *Captive square/hex nuts* (`0.1–0.2 mm` AF clearance, side-entry trap): high-shock structural joints.
  - *Heat-set inserts* (`≥ 1.6 mm` radial wall, blind depth = insert + `1.0 mm`, ≥ 4 perimeters): repeatable serviceable joints and PCBA mounts.
  - *Snap-fits / dovetails / bayonets* (PETG preferred over brittle PLA; **print bending arms flat in XY**, never across Z layers; `L/t ≥ 5:1`, 50% tip taper, root fillet `R ≥ 0.5 t`, strain `ε = 1.5 t y / L² ≤ 2.1%` reusable PETG / `1.2%` PLA): shells, hatches, and cable covers.

## Hard checks & build jigs
- **Fail, do not warn:** Promote geometry checks that break physical assembly to **FAIL**: multi-pose Boolean collision sweeps (not neutral pose only), **180° wrong-orientation Poka-Yoke rejection** (asymmetric parts must collide before pins/screws engage; flipped hole-pattern delta `> hole_diameter`), ordered insertion-vector sweeps (proving build order is physically possible), fastener clamp-length & blind-hole depth ray checks against vendor CAD, minimum wall thickness around inserts/holes after parameter edits, straight tool-access tunnels above every screw head (e.g. M2 ≥ 4.5 mm, M3 ≥ 6.5 mm), and zero buried fasteners behind PCBs/batteries/actuators. Use `scripts/dfa_checks.py` for reusable Poka-Yoke, fastener-discipline, sweep, and tool-access checks.
- **Structural sanity:** Run a quick load/deflection check (FEM or beam estimate) on load-bearing links; state solid-vs-infill and filament-variant assumptions explicitly.
- **Printable assembly jigs:** For repeated precision ops, ship tiny project jigs alongside test coupons (actuator zeroing/horn jig, PETG/ABS THT soldering jig, wire-cutting gauge, outer-race bearing press, negative-space build stand).
