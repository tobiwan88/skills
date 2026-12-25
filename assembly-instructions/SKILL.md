---
name: assembly-instructions
description: Build printable, interactive LEGO-style visual assembly instructions from a project BOM, CAD meshes, and optional KiCad PCBs. Use when creating or updating assembly manuals, step illustrations, fit-check guides, or parts inventories.
compatibility: Python 3.11+ (stdlib); Blender 5.x for 3D renders; optional KiCad 10 kicad-cli for PCB stages
---

# LEGO-style assembly instructions

Generate a picture-first manual (`index.html`) plus a linked parts & BOM sheet (`parts.html`), driven by one machine-readable BOM and Blender/KiCad renders. Project parts, poses, branding, language, and BOM schema live in the project, not in this skill.

## Scripts (`scripts/`, importable or CLI `--selftest`)
| Script | Job |
|---|---|
| `lego_render.py` | Blender 5.x 3-pass LEGO renderer (`illustrate`, `frame_and_render`), materials, fasteners/arrows/cables/bearings, KiCad PCB GLB alignment & progressive THT renders |
| `manual_kit.py` | HTML/CSS/JS manual + `parts.html` builder (A4 print-per-step, zoom lightbox, `localStorage` progress), word-count & BOM fastener linter, `--check` gate |

## Core rules
- **Pictures over prose:** Each step has 1–5 numbered frames. Frame captions are **<= 6 words** (imperative, concrete). Warnings and stop banners are **<= 8 words**. No paragraphs.
- **Single source of truth & BOM completeness:** Parts boxes, quantities, fastener callouts, and `parts.html` come from one machine-readable project BOM (immutable part IDs, MPN, supplier link, price, pack size vs. required qty, vendor-included hardware like servo screws/cables, and status *fab-assembled / owned / open*). Never duplicate counts by hand; surface under-ordered packs and unpriced/open items explicitly.
- **Physical build order & kid-proof ergonomics:** Respect access and clearance — heat-set inserts before mating, sleeves before joints, cables plugged before sliding into pockets, bearings seated from outside after joining, hidden brackets before covers. Structure stages so sub-assemblies (power/PCBA tray, limbs/actuators, head/display) are zeroed and bench-tested before closing cosmetic shells. Group parts into **stage kitting bags** ("Bag 1", "Bag 2") on chapter banners and `parts.html`, include a **1:1 printable screw-length gauge** (with a 50 mm verification bar), and avoid steps that require a "third hand", flipping half-built assemblies, or switching drivers mid-step.
- **Honest stops:** Unverified fits, open hardware choices, or electrical hazards get a red stop banner on the step **and** a jump link on the cover page. Never present blocked steps as buildable.
- **Separate concerns:** Keep procurement, MPNs, prices, supplier links, pinouts, and the expandable BOM tree on `parts.html`. Keep fit-check coupons in a separate guide (`fit-check.html`/`.pdf`), never mixed into the build manual.

## Rendering recipe (Blender)
- **Orthographic 3/4 views (`ORTHO`)** on white paper with **real materials + LEGO ink lines on top** (`lego_render.illustrate`):
  1. `BLENDER_EEVEE` beauty pass (soft two-sun studio light, transparent background, matte plastic / metallic / glossy finishes).
  2. `BLENDER_WORKBENCH` at 200% (`FLAT`, `OBJECT`, AA off) encoding part/group IDs for silhouette outlines.
  3. `BLENDER_WORKBENCH` at 200% (`MATCAP`, `check_normal+y.exr`, AA off) for crease lines (set `obj["quiet"] = True` on dense bolts/PCBs so creases do not turn black).
  4. Composite onto white paper and downsample 2x for anti-aliased ink lines.
- **Semantic colors (overridable via `PALETTE`):** neutral real materials for already-built parts; primary signal color (`#FFB703`) for the new/active part and floating screw heads; cobalt blue (`#0077E6`) for 3D motion arrows; sky blue (`#00A6FB`) for routed cables.
- **Fasteners & cables:** Match the actual screw drive (cross/Phillips vs. hex socket) floating off the hole with an insertion arrow. Always draw cables that must be routed before closing a part.
- **KiCad PCBs:** Align imported GLBs to the **substrate plane** (densest vertex slab along thickness), never the component bounding-box center (tall parts sink the PCB into bosses). For THT steps, strip unmounted 3D models stage-by-stage while keeping pads and silkscreen, and pair top-down views with a horizontally flipped solder-side SVG.

## Verification & review
- The project generator must support `--check` and fail on: caption > 6 words, warning/stop > 8 words, BOM-vs-frame fastener mismatch (accounting for mirrored/repeated steps), duplicate HTML IDs, missing images, dead `#anchor` links, or outdated HTML on disk.
- Visually inspect rendered frames for occluded holes, wrong bearing/screw side, floating parts, and bad camera angles. Run an independent reviewer pass on major revisions for build order, missing cables/inserts, BOM parity, and DFA traps (near-identical screw lengths `< 4 mm` apart, mixed drivers, unkeyed L/R or front/back parts, buried fasteners).
