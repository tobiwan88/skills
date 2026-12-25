#!/usr/bin/env python3
"""Kid-proof DFA geometry & fastener checks for SolidCraft projects (PASS | WARN | FAIL).

Pure-math checks (stdlib only):
- check_hole_pattern_poka_yoke: verifies flipped 2D hole pattern cannot align (delta > hole_diameter)
- check_fastener_discipline: enforces single-driver rule and >= 4 mm length delta per thread size

Optional mesh checks (requires trimesh + numpy):
- check_poka_yoke_flip_mesh: rotates an asymmetric part 180 deg and asserts intentional collision
- check_assembly_sweep: steps a part along its insertion vector and asserts collision-free entry
- check_tool_access: sweeps a straight driver cylinder from a screw head and asserts clear access

Run `python3 -I dfa_checks.py --selftest` to verify with synthetic positive/negative fixtures.
"""
from __future__ import annotations

import math
import sys
import unittest
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verdict as V  # noqa: E402

DRIVER_ACCESS_MM = {
    "M2": 4.5,
    "M2.5": 5.5,
    "M3": 6.5,
    "M4": 8.5,
}


def check_hole_pattern_poka_yoke(
    name: str,
    holes_xy: list[tuple[float, float]],
    hole_diameter: float,
    flip_axis: str = "x",
) -> dict:
    """Assert that flipping a 2D fastener pattern creates mismatch > hole_diameter."""
    if not holes_xy:
        return V.verdict(f"{name}: hole-pattern poka-yoke", V.FAIL, detail="empty hole list")
    cx = sum(x for x, _ in holes_xy) / len(holes_xy)
    cy = sum(y for _, y in holes_xy) / len(holes_xy)
    flipped = []
    for x, y in holes_xy:
        dx, dy = x - cx, y - cy
        if flip_axis == "x":
            flipped.append((cx + dx, cy - dy))
        elif flip_axis == "y":
            flipped.append((cx - dx, cy + dy))
        elif flip_axis == "z":
            flipped.append((cx - dx, cy - dy))
        else:
            return V.verdict(f"{name}: hole-pattern poka-yoke", V.FAIL, detail=f"unknown flip_axis {flip_axis}")

    max_mismatch = max(
        min(math.hypot(fx - ox, fy - oy) for ox, oy in holes_xy)
        for fx, fy in flipped
    )
    ok = max_mismatch > hole_diameter
    return V.judge(
        f"{name}: hole-pattern poka-yoke ({flip_axis})",
        ok,
        round(max_mismatch, 3),
        f"> {hole_diameter:.2f} mm",
        "2D flipped hole delta",
    )


def check_fastener_discipline(
    fasteners: list[dict],
    max_drives: int = 1,
    min_length_delta_mm: float = 4.0,
) -> list[dict]:
    """Audit fastener list [{thread, length_mm, drive}] for single-driver and length-delta rules."""
    drives = sorted({str(f["drive"]).strip() for f in fasteners if f.get("drive")})
    out = [
        V.judge(
            "fasteners: single-driver",
            len(drives) <= max_drives,
            len(drives),
            f"<= {max_drives} drives ({', '.join(drives)})",
            "fastener discipline",
        )
    ]

    by_thread: dict[str, set[float]] = defaultdict(set)
    for f in fasteners:
        by_thread[str(f["thread"]).strip()].add(float(f["length_mm"]))

    for thread, lengths in sorted(by_thread.items()):
        s = sorted(lengths)
        if len(s) < 2:
            out.append(V.verdict(f"fasteners: {thread} length delta", V.PASS, s, f">= {min_length_delta_mm} mm", "fastener discipline"))
            continue
        deltas = [round(b - a, 3) for a, b in zip(s, s[1:])]
        worst = min(deltas)
        out.append(
            V.judge(
                f"fasteners: {thread} length delta",
                worst >= min_length_delta_mm - 1e-6,
                worst,
                f">= {min_length_delta_mm:.1f} mm (lengths {s})",
                "fastener discipline",
            )
        )
    return out


def _meshes_collide(mesh_a, mesh_b) -> bool:
    """Broad-phase AABB + vertex/sample containment check (works with plain trimesh + numpy)."""
    import numpy as np

    lo_a, hi_a = mesh_a.bounds
    lo_b, hi_b = mesh_b.bounds
    if np.any(hi_a <= lo_b + 1e-4) or np.any(hi_b <= lo_a + 1e-4):
        return False

    # Try exact boolean intersection when a backend (e.g. manifold3d) is installed
    try:
        inter = mesh_a.intersection(mesh_b)
        if inter is not None and getattr(inter, "volume", 0.0) > 1e-3:
            return True
        if inter is not None and len(getattr(inter, "faces", ())) == 0:
            return False
    except Exception:
        pass

    # Fallback: sample points on both surfaces + interiors inside the shared AABB overlap
    pts_a = np.vstack([mesh_a.vertices, mesh_a.sample(256)])
    pts_b = np.vstack([mesh_b.vertices, mesh_b.sample(256)])
    return bool(np.any(mesh_b.contains(pts_a)) or np.any(mesh_a.contains(pts_b)))


def check_poka_yoke_flip_mesh(name: str, part_mesh, mate_mesh, axes: tuple[str, ...] = ("z",)) -> list[dict]:
    """Rotate part_mesh 180 deg around its bbox center on each axis and assert intentional collision."""
    import trimesh

    axis_vec = {"x": [1, 0, 0], "y": [0, 1, 0], "z": [0, 0, 1]}
    center = (part_mesh.bounds[0] + part_mesh.bounds[1]) / 2.0
    out = []
    for ax in axes:
        rot = trimesh.transformations.rotation_matrix(math.pi, axis_vec[ax], center)
        flipped = part_mesh.copy()
        flipped.apply_transform(rot)
        hits = _meshes_collide(flipped, mate_mesh)
        out.append(
            V.judge(
                f"{name}: poka-yoke flip 180 {ax}",
                hits,
                "blocked" if hits else "fits-backwards",
                "blocked (collision > 0)",
                "180-deg mesh flip",
            )
        )
    return out


def check_assembly_sweep(
    name: str,
    part_mesh,
    obstacles: list,
    direction: tuple[float, float, float],
    distance_mm: float,
    step_mm: float = 1.0,
) -> dict:
    """Step part_mesh from distance_mm down to 0 along direction; fail if any step collides."""
    import numpy as np

    d = np.array(direction, dtype=float)
    d = d / np.linalg.norm(d)
    steps = max(1, int(math.ceil(distance_mm / step_mm)))
    for i in range(steps, 0, -1):
        offset = d * (distance_mm * i / steps)
        moved = part_mesh.copy()
        moved.apply_translation(offset)
        for obs in obstacles:
            if _meshes_collide(moved, obs):
                return V.verdict(
                    f"{name}: assembly sweep",
                    V.FAIL,
                    round(float(distance_mm * i / steps), 2),
                    "collision-free",
                    "discrete sweep",
                    f"blocked at {distance_mm * i / steps:.1f} mm along {tuple(round(x, 2) for x in d)}",
                )
    return V.verdict(f"{name}: assembly sweep", V.PASS, f"{steps} steps clear", "collision-free", "discrete sweep")


def check_tool_access(
    name: str,
    screw_origin: tuple[float, float, float],
    axis: tuple[float, float, float],
    obstacles: list,
    screw_size: str = "M3",
    length_mm: float = 40.0,
) -> dict:
    """Sweep a straight driver cylinder outward from screw_origin along axis and assert clearance."""
    import numpy as np
    import trimesh

    dia = DRIVER_ACCESS_MM[screw_size]
    d = np.array(axis, dtype=float)
    d = d / np.linalg.norm(d)
    cyl = trimesh.creation.cylinder(radius=dia / 2.0, height=length_mm, sections=24)
    cyl.apply_translation([0, 0, length_mm / 2.0 + 0.2])
    rot = trimesh.geometry.align_vectors([0, 0, 1], d)
    cyl.apply_transform(rot)
    cyl.apply_translation(screw_origin)

    blocked = any(_meshes_collide(cyl, obs) for obs in obstacles)
    return V.judge(
        f"{name}: tool access ({screw_size})",
        not blocked,
        "blocked" if blocked else "clear",
        f"clear cylinder dia {dia} mm x {length_mm} mm",
        "driver cylinder",
    )


class _Selftest(unittest.TestCase):
    def test_hole_pattern_poka_yoke(self):
        sym = [(0, 0), (20, 0), (20, 10), (0, 10)]
        asym = [(0, 0), (20, 0), (20, 10), (8, 10)]
        self.assertEqual(check_hole_pattern_poka_yoke("sym", sym, 3.2, "x")["status"], V.FAIL)
        self.assertEqual(check_hole_pattern_poka_yoke("asym", asym, 3.2, "y")["status"], V.PASS)

    def test_fastener_discipline(self):
        good = [
            {"thread": "M3", "length_mm": 8, "drive": "H2.5"},
            {"thread": "M3", "length_mm": 16, "drive": "H2.5"},
        ]
        self.assertFalse(V.failed(check_fastener_discipline(good)))

        bad = [
            {"thread": "M3", "length_mm": 8, "drive": "H2.5"},
            {"thread": "M3", "length_mm": 10, "drive": "PH1"},
        ]
        res = check_fastener_discipline(bad)
        self.assertTrue(V.failed(res))
        self.assertEqual(res[0]["status"], V.FAIL)  # mixed drives
        self.assertEqual(res[1]["status"], V.FAIL)  # 2 mm delta < 4 mm

    def test_mesh_checks_when_trimesh_available(self):
        try:
            import trimesh
        except ImportError:
            self.skipTest("trimesh not installed")

        # Asymmetric L-shaped part + mating stop in the empty corner (-8, +7)
        # Normal pose: main arm y in [-3, +3], tab x in [+6, +10], y in [+3, +9] -> (-8, +7) is clear
        # Flipped 180 around Z (bbox center y=+3): main arm moves to y in [+3, +9] -> hits stop at (-8, +7)
        part = trimesh.creation.box(extents=[20, 6, 4])
        key_post = trimesh.creation.box(extents=[4, 6, 4])
        key_post.apply_translation([8, 6, 0])
        part = trimesh.util.concatenate([part, key_post])

        mate_wall = trimesh.creation.box(extents=[4, 4, 6])
        mate_wall.apply_translation([-8, 7, 0])
        self.assertFalse(_meshes_collide(part, mate_wall))  # normal pose is clear
        res = check_poka_yoke_flip_mesh("keyed", part, mate_wall, axes=("z",))
        self.assertEqual(res[0]["status"], V.PASS)

        # Assembly sweep: clear along +Z, blocked along +Y (slides into mate_wall)
        self.assertEqual(check_assembly_sweep("drop-in", part, [mate_wall], (0, 0, 1), 15.0, 2.0)["status"], V.PASS)
        self.assertEqual(check_assembly_sweep("side-hit", part, [mate_wall], (0, 1, 0), 15.0, 2.0)["status"], V.FAIL)

        # Tool access: clear along +Z, blocked if overhang sits above screw
        overhang = trimesh.creation.box(extents=[10, 10, 4])
        overhang.apply_translation([0, 0, 15])
        self.assertEqual(check_tool_access("open", (0, 0, 0), (0, 0, 1), [mate_wall], "M3", 30.0)["status"], V.PASS)
        self.assertEqual(check_tool_access("buried", (0, 0, 0), (0, 0, 1), [overhang], "M3", 30.0)["status"], V.FAIL)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(_Selftest)
        ok = unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful()
        print("dfa_checks selftest:", "PASS" if ok else "FAIL")
        sys.exit(0 if ok else 1)
    print(__doc__)
