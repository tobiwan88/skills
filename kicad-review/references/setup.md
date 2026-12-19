# KiCad review: setup and qualification

Install KiCad 10 (record `kicad-cli version`). Optional Monkey/Cruncher in an isolated venv from the project root:

```sh
uv venv --python 3.12 .venv-ecad
uv pip install --python .venv-ecad/bin/python -r <skill>/scripts/requirements.txt
python3 <skill>/scripts/review.py --doctor
```
Windows: `.venv-ecad/Scripts/python.exe`, `python`/`py` instead of `python3`. Upgrade pinned packages together, then rerun `--qualify`.

Environment: `KICAD_CLI` (default PATH), `KCR_CLI` (default `<project>/.venv-ecad`, then PATH), `ECAD_REVIEW_DIR` (default `<project>/.artifacts/ecad`, project = git top level of the schematic).

Output per run: fresh dir with one `.log` per command + `status.json` (PASS/FAIL/SKIP). Native: `erc.json`, `netlist.xml`, `bom.csv`, `schematics/*.svg` (+ `--layout` `drc.json`). Monkey: `monkey/` bundle with `source_documents/*_netlist.json`. Checks: `parity`, `intent`. Base dir contains a `.gitignore` of `*`.

Qualification (fixture `assets/fixtures/rdiv/`, 4 resistors + no-connect, `Device:R`, KiCad 10.0.7, monkey/cruncher 2026.12.4, 2026-12-04): ERC 0, parity PASS (4 nets), intent PASS; R3.1 moved MID->VIN passed ERC/parity but failed intent; empty board with `--layout` reported DRC exit 5 as FAIL. Not yet qualified: hierarchical sheets, buses, power symbols, PCB parity on a routed board — extend the fixture before using it as a release gate.

References: [Monkey install](https://wavenumber-eng.github.io/kicad_monkey/guides/install.html), [review command](https://wavenumber-eng.github.io/kicad_monkey/cli/commands/design.html), [kicad-cli](https://docs.kicad.org/10.0/en/cli/cli.html).
