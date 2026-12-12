"""Reopen single-plate, single-filament Bambu projects with installed system presets."""

import argparse
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import slice_mass as bs


def read_project(path):
    with zipfile.ZipFile(path) as archive:
        config = json.loads(archive.read("Metadata/project_settings.config"))
        (plate,) = ElementTree.fromstring(
            archive.read("Metadata/slice_info.config")
        ).findall("plate")
        if plate.find("metadata[@key='outside']").get("value") != "false":
            raise ValueError("outside the build area")
        objects = json.loads(archive.read("Metadata/plate_1.json"))["bbox_objects"]
        if not objects or not archive.getinfo("Metadata/plate_1.gcode").file_size:
            raise ValueError("missing first layer or toolpaths")
        return config, sorted(obj["name"] for obj in objects)


def check(path, work, args):
    saved, names = read_project(path)
    machine = saved["printer_settings_id"]
    (filament,) = saved["filament_settings_id"]
    if args.machine and machine != args.machine:
        raise ValueError(f"unexpected printer: {machine}")
    if args.filament and args.filament != filament:
        raise ValueError(f"unexpected filament: {filament}")
    for kind, name in (
        ("machine", machine),
        ("process", saved["print_settings_id"]),
        ("filament", filament),
    ):
        if not name or Path(name).name != name:
            raise ValueError(f"invalid {kind} preset name")
        preset = bs.flatten(kind, name)
        if (
            kind == "filament"
            and preset.get("compatible_printers")
            and machine not in preset["compatible_printers"]
        ):
            raise ValueError(f"{name} incompatible with {machine}")
        (work / f"{kind}.json").write_text(json.dumps(preset))

    result = subprocess.run(
        [
            bs.BIN,
            "--arrange",
            "0",
            "--orient",
            "0",
            "--slice",
            "0",
            "--uptodate",
            "--uptodate-settings",
            "machine.json;process.json",
            "--uptodate-filaments",
            "filament.json",
            "--outputdir",
            str(work),
            "--export-3mf",
            "reopened.3mf",
            str(path.resolve()),
        ],
        check=False,
        cwd=work,
        capture_output=True,
        text=True,
        timeout=1800,
    )
    log = result.stdout + result.stderr
    if result.returncode:
        raise ValueError(f"Studio exit {result.returncode}: {log[-500:]}")
    report = json.loads((work / "result.json").read_text())
    if report["return_code"]:
        raise ValueError(report["error_string"])
    (plate,) = report["sliced_plates"]
    if plate["obj_cached_cnt"] or plate["times"]["sliced_time"] <= 0:
        raise ValueError("no fresh slice")
    reopened, new_names = read_project(work / "reopened.3mf")
    changed = sorted(
        k for k in saved.keys() | reopened.keys() if saved.get(k) != reopened.get(k)
    )
    if changed:
        raise ValueError(f"preset refresh changed {', '.join(changed)}")
    if names != new_names or names != sorted(obj["name"] for obj in plate["objects"]):
        raise ValueError("object list changed or missing first-layer objects")
    if (saved["enable_support"] == "1") != (
        plate["feature_type_times"].get("Support", 0) > 0
    ):
        raise ValueError("support setting and toolpaths disagree")
    messages = [
        line
        for line in log.splitlines()
        if re.search(r"\b(error|warn|warning|fatal)\b", line, re.IGNORECASE)
    ]
    if plate["warning_message"] or messages:
        raise ValueError(plate["warning_message"] or messages[0])
    print(f"PASS {path.name} | {machine} | {filament} | {', '.join(names)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("projects", nargs="+", type=Path)
    parser.add_argument("--machine", help="expected full Studio printer preset name")
    parser.add_argument("--filament", help="expected full Studio filament preset name")
    args = parser.parse_args()
    failed = False
    for path in args.projects:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                check(path, Path(tmp), args)
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            ElementTree.ParseError,
            zipfile.BadZipFile,
            subprocess.TimeoutExpired,
        ) as exc:
            print(f"FAIL {path.name} | {exc}", flush=True)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
