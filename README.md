# skills

Reusable agent skills for hardware + robotics projects. Each folder is one skill (`SKILL.md` + its own scripts).
They hold rules and commands, not project facts: a project supplies its layout and values (config, `project.json`, code).

| Skill | Use |
|---|---|
| [`solidcraft-cad`](solidcraft-cad/SKILL.md) | Config-driven parametric CAD with SolidCraft, PASS/WARN/FAIL gate, STL check, slicer mass, 3D print preparation and Bambu 3MF checks |
| [`kicad-review`](kicad-review/SKILL.md) | KiCad ERC/DRC, netlist, BOM, optional KiCad Monkey review bundle |
| [`esp32-firmware`](esp32-firmware/SKILL.md) | ESP-IDF firmware as portable C libraries, host unit tests |
| [`mujoco-rl`](mujoco-rl/SKILL.md) | MuJoCo sim, RL training, ONNX export on a Mac |

## Use in a project

As a git submodule, the skills then live at `.agents/skills/<name>`:

```bash
git submodule add https://github.com/tobiwan88/skills.git .agents/skills
```

Claude Code finds skills in `.claude/skills/<name>`; link them:

```bash
mkdir -p .claude/skills && for s in solidcraft-cad kicad-review esp32-firmware mujoco-rl; do ln -sfn ../../.agents/skills/$s .claude/skills/$s; done
```

After a fresh clone of the project: `git submodule update --init`.

## Project contract

- `solidcraft-cad`: reads `track-a-cad/project.json` (override: `$CAD_PROJECT`) for config, work dir and recipes. Root is the git top level of the
  current directory, or `$PROJECT_ROOT`. Run scripts from inside the project repo.
- `kicad-review`: takes the KiCad project path as argument; see its `references/setup.md`.
- `esp32-firmware`, `mujoco-rl`: pins, protocol and observation layout live in the project's code/config (headers, pin-intent JSON, env code), not in prose docs. No new markdown docs by default.

## Change a skill

Edit inside the project's `.agents/skills`, commit and push there (it is the skills repo), then commit the new submodule pointer in the project.
