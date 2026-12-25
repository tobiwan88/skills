# skills

Reusable agent skills for hardware + robotics projects. Each folder is one skill (`SKILL.md` + its own scripts) holding rules and commands, not project facts — a project supplies layout and values (config, `project.json`, code).

- [`solidcraft-cad`](solidcraft-cad/SKILL.md) — parametric CAD, DFMA/fit-first rules, slicer mass, 3MF print checks
- [`kicad-review`](kicad-review/SKILL.md) — ERC/DRC, netlist parity, pin-intent & PCBA DFM/DFA checks
- [`esp32-firmware`](esp32-firmware/SKILL.md) — ESP-IDF 6 traps (NimBLE, FreeRTOS, UART, PIE), host-testable libraries
- [`mujoco-rl`](mujoco-rl/SKILL.md) — MuJoCo sim, RL training, ONNX export
- [`assembly-instructions`](assembly-instructions/SKILL.md) — LEGO-style visual assembly manuals (Blender 3-pass ink renders, BOM-linked HTML/A4 print, kitting & DFA review)

## Use in a project

```bash
git submodule add https://github.com/tobiwan88/skills.git .agents/skills   # after a fresh clone: git submodule update --init
mkdir -p .claude/skills && for s in solidcraft-cad kicad-review esp32-firmware mujoco-rl assembly-instructions; do ln -sfn ../../.agents/skills/$s .claude/skills/$s; done
```

## Project contract

- `solidcraft-cad`: reads `track-a-cad/project.json` (override `$CAD_PROJECT`); root = git top level or `$PROJECT_ROOT`. Run scripts inside the project repo.
- `kicad-review`: KiCad project path as argument; see its `references/setup.md`.
- `esp32-firmware`, `mujoco-rl`: pins, protocol and observation layout live in the project's code/config, not in prose docs. No new markdown docs by default.

Edit inside the project's `.agents/skills`, commit and push there, then commit the new submodule pointer in the project.
