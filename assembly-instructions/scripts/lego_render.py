#!/usr/bin/env python3
"""Reusable Blender 5.x LEGO-style illustration renderer and mechanical primitives.

Import from a project render script inside Blender:
    blender --background --python your_manual_renderer.py

Run unit tests without Blender:
    python3 -I lego_render.py --selftest
"""

from __future__ import annotations

import argparse
import math
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import Any

DEFAULT_PALETTE: dict[str, str] = {
    "bg": "#F7F6F2",
    "ink": "#22182C",
    "active": "#FFB703",
    "secondary": "#00A859",
    "accent": "#FF5D8F",
    "arrow": "#0077E6",
    "cable": "#00A6FB",
    "plastic": "#B9B4AC",
    "shell": "#F2EEE5",
    "dark": "#3B4051",
    "pcb": "#1D7A4C",
    "metal_light": "#DCE7EC",
    "metal_mid": "#A6B7C7",
    "metal_dark": "#75889E",
    "brass": "#E5BB63",
}

METALS: set[str] = {
    "#DCE7EC",
    "#A6B7C7",
    "#75889E",
    "#9DAEC1",
    "#C5CFD8",
    "#C9CED3",
    "#E5BB63",
}
GLOSSY: set[str] = {"#0B0D12", "#243848"}


def _bpy():
    return import_module("bpy")


def _bmesh():
    return import_module("bmesh")


def _mathutils():
    return import_module("mathutils")


def srgb_to_lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def lin_to_srgb(c: float) -> float:
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1.0 / 2.4) - 0.055


def hex_rgba(color: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    h = color.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"Expected 6-digit hex color, got {color!r}")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    return (srgb_to_lin(r), srgb_to_lin(g), srgb_to_lin(b), alpha)


def rgba_to_hex(rgba: tuple[float, ...]) -> str:
    channels = (max(0.0, min(1.0, lin_to_srgb(c))) for c in rgba[:3])
    return "#" + "".join(f"{round(c * 255):02X}" for c in channels)


def mm(p: tuple[float, float, float] | Any):
    """Convert millimetre coordinates to Blender world metres."""
    return _mathutils().Vector(p) * 0.001


def finish(
    mat: Any,
    color: str,
    *,
    metals: set[str] = METALS,
    glossy: set[str] = GLOSSY,
) -> None:
    """Assign matte plastic by default, metallic or glossy by color set."""
    upper = color.upper()
    shader = mat.node_tree.nodes["Principled BSDF"].inputs
    mat.diffuse_color = shader["Base Color"].default_value = hex_rgba(upper)
    shader["Metallic"].default_value = 1.0 if upper in metals else 0.0
    shader["Roughness"].default_value = (
        0.32 if upper in metals else 0.12 if upper in glossy else 0.5
    )


def material(color: str) -> Any:
    bpy = _bpy()
    upper = color.upper()
    name = f"lego_finish_{upper}"
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        finish(mat, upper)
    return mat


def smooth(mesh: Any, degrees: float = 32.0) -> None:
    """Shade curved faces smooth while keeping sharp mechanical edges crisp."""
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=math.radians(degrees))


def setup_scene(
    res_x: int = 1280,
    res_y: int = 800,
    *,
    ink_hex: str = DEFAULT_PALETTE["ink"],
    eevee_samples: int = 32,
) -> Any:
    bpy = _bpy()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.studio_light = "studio.sl"
    sh.color_type = "OBJECT"
    sh.show_object_outline = True
    sh.object_outline_color = hex_rgba(ink_hex)[:3]
    sh.show_cavity = True
    sh.cavity_type = "BOTH"
    sh.cavity_ridge_factor = 1.25
    sh.cavity_valley_factor = 1.45
    sh.curvature_ridge_factor = 1.25
    sh.curvature_valley_factor = 1.45
    sh.show_shadows = True
    sh.shadow_intensity = 0.24
    scene.display.light_direction = (0.48, -0.42, 0.77)

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.compression = 95
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"

    world = bpy.data.worlds.new("LegoWorld")
    scene.world = world
    world.use_nodes = True
    sky = world.node_tree.nodes["Background"].inputs
    sky["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    sky["Strength"].default_value = 0.55
    scene.eevee.taa_render_samples = eevee_samples
    return scene


def load_stl_dir(mesh_dir: Path) -> dict[str, Any]:
    """Import all STLs in `mesh_dir` into a reusable mesh cache."""
    bpy = _bpy()
    cache: dict[str, Any] = {}
    for stl in sorted(mesh_dir.glob("*.stl")):
        bpy.ops.wm.stl_import(filepath=str(stl))
        obj = bpy.context.active_object
        mesh = obj.data
        mesh.name = f"m_{mesh_dir.name}_{stl.stem}"
        mesh.use_fake_user = True
        smooth(mesh)
        cache[stl.stem] = mesh
        bpy.data.objects.remove(obj, do_unlink=True)
    return cache


def clear_scene_objects(scene: Any) -> None:
    bpy = _bpy()
    for obj in list(scene.collection.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def add_mesh_obj(
    scene: Any,
    mesh: Any,
    name: str,
    color_hex: str,
    offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Any:
    bpy = _bpy()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.location = _mathutils().Vector(offset)
    obj.color = hex_rgba(color_hex)
    return obj


def dress(obj: Any) -> None:
    """Assign a Principled BSDF material matching `obj.color` if unshaded."""
    slots = obj.material_slots
    if len(slots) > 1 or (slots and slots[0].material):
        return
    if not slots:
        obj.data.materials.append(None)
    slots[0].link = "OBJECT"
    slots[0].material = material(rgba_to_hex(obj.color))
    if obj.type == "MESH" and obj.data.users == 1:
        smooth(obj.data)


def _load_pixels(path: Path):
    import numpy as np

    bpy = _bpy()
    image = bpy.data.images.load(str(path))
    image.colorspace_settings.name = "Non-Color"
    w, h = image.size
    data = np.empty(w * h * 4, dtype=np.float32)
    image.pixels.foreach_get(data)
    bpy.data.images.remove(image)
    return data.reshape(h, w, 4)


def illustrate(
    scene: Any,
    out_path: Path,
    targets: list[Any],
    rotation: Any,
    *,
    ink_hex: str = DEFAULT_PALETTE["ink"],
) -> None:
    """3-pass LEGO render: Eevee studio beauty + 2x Workbench ID & normal ink lines."""
    import numpy as np

    bpy = _bpy()
    Vector = _mathutils().Vector
    render, shading = scene.render, scene.display.shading

    lamps = []
    for direction, energy, angle in (
        ((-0.45, 0.75, 0.9), 2.6, 0.35),
        ((0.9, 0.15, 0.5), 0.9, 0.8),
    ):
        lamp = bpy.data.lights.new("sun", "SUN")
        lamp.energy, lamp.angle = energy, angle
        obj = bpy.data.objects.new("sun", lamp)
        obj.rotation_euler = (
            (rotation @ Vector(direction)).to_track_quat("Z", "Y").to_euler()
        )
        scene.collection.objects.link(obj)
        lamps.append(obj)

    colors = [obj.color[:] for obj in targets]
    for i, obj in enumerate(targets):
        quiet = obj.get("quiet") or len(obj.material_slots) > 6
        group = i if not obj.get("group") else hash(obj["group"]) % 3600
        obj.color = (
            1.0 if quiet else 0.2,
            (group % 60) / 60.0,
            (group // 60 % 60) / 60.0,
            1.0,
        )

    with tempfile.TemporaryDirectory() as tmp:
        layers = {
            name: Path(tmp) / f"{name}.png" for name in ("beauty", "id", "normal")
        }
        render.engine, render.film_transparent = "BLENDER_EEVEE", True
        render.filepath = str(layers["beauty"])
        bpy.ops.render.render(write_still=True)

        render.engine, render.resolution_percentage = "BLENDER_WORKBENCH", 200
        scene.display.render_aa = "OFF"
        shading.show_object_outline = shading.show_cavity = shading.show_shadows = False
        for name, light, color_type in (
            ("id", "FLAT", "OBJECT"),
            ("normal", "MATCAP", "SINGLE"),
        ):
            shading.light, shading.color_type = light, color_type
            if light == "MATCAP":
                shading.studio_light = "check_normal+y.exr"
                shading.single_color = (1.0, 1.0, 1.0)
            render.filepath = str(layers[name])
            bpy.ops.render.render(write_still=True)
        render.resolution_percentage = 100
        beauty, ident, normal = (
            _load_pixels(layers[k]) for k in ("beauty", "id", "normal")
        )

    for obj, color in zip(targets, colors, strict=True):
        obj.color = color
    for lamp in lamps:
        bpy.data.objects.remove(lamp, do_unlink=True)

    solid = ident[..., 3:] > 0.5
    ident = np.where(solid, ident, 0.0)
    quiet_mask = ident[..., 0] > 0.8
    outline = np.zeros(quiet_mask.shape, bool)
    crease = np.zeros(quiet_mask.shape, bool)
    for axis in (0, 1):
        ahead = np.roll(ident, -1, axis)
        outline |= np.abs(ident - ahead).max(-1) > 0.008
        turn = np.linalg.norm(
            normal[..., :3] - np.roll(normal, -1, axis)[..., :3], axis=-1
        )
        crease |= turn > 0.13
    crease &= ~quiet_mask & solid[..., 0]
    for mask in (outline, crease):
        mask[-2:] = mask[:, -2:] = False

    small = render.resolution_x < 700

    def widen(mask, steps: int):
        for _ in range(steps):
            mask = (
                mask
                | np.roll(mask, 1, 0)
                | np.roll(mask, -1, 0)
                | np.roll(mask, 1, 1)
                | np.roll(mask, -1, 1)
            )
        return mask

    def half(mask):
        h, w = mask.shape
        return mask.reshape(h // 2, 2, w // 2, 2).mean((1, 3))

    ink = np.maximum(half(widen(outline, 0 if small else 1)), 0.62 * half(crease))[
        ..., None
    ]
    alpha = beauty[..., 3:]
    paper = beauty[..., :3] * alpha + 1.0 - alpha
    h_ink = ink_hex.lstrip("#")
    dark = np.array([int(h_ink[i : i + 2], 16) / 255.0 for i in (0, 2, 4)])
    result = np.ones_like(beauty)
    result[..., :3] = paper * (1.0 - ink) + dark * ink

    height, width = quiet_mask.shape[0] // 2, quiet_mask.shape[1] // 2
    image = bpy.data.images.new("lego_out", width, height)
    image.pixels.foreach_set(result.astype(np.float32).ravel())
    image.file_format = "PNG"
    image.filepath_raw = str(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save()
    bpy.data.images.remove(image)


def frame_and_render(
    scene: Any,
    out_path: Path,
    az_deg: float = 36.0,
    el_deg: float = 24.0,
    margin: float = 1.18,
    *,
    focus: Any = None,
    width: float | None = None,
    ink_hex: str = DEFAULT_PALETTE["ink"],
) -> None:
    """Auto-frame all mesh/curve objects with an orthographic camera and render."""
    bpy = _bpy()
    Vector = _mathutils().Vector
    bpy.context.view_layer.update()
    targets = [o for o in scene.collection.objects if o.type in ("MESH", "CURVE")]
    if not targets:
        raise ValueError("Cannot render an empty scene")
    for obj in targets:
        dress(obj)

    corners = [obj.matrix_world @ Vector(c) for obj in targets for c in obj.bound_box]
    az, el = math.radians(az_deg), math.radians(el_deg)
    cam_dir = Vector(
        (math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
    )
    rot_q = (-cam_dir).to_track_quat("-Z", "Y")
    rot_m = rot_q.to_matrix()
    right = rot_m @ Vector((1, 0, 0))
    up = rot_m @ Vector((0, 1, 0))

    xs = [p.dot(right) for p in corners]
    ys = [p.dot(up) for p in corners]
    zs = [p.dot(cam_dir) for p in corners]
    center = (
        right * (0.5 * (min(xs) + max(xs)))
        + up * (0.5 * (min(ys) + max(ys)))
        + cam_dir * (0.5 * (min(zs) + max(zs)))
    )
    if focus is not None:
        center = Vector(focus)

    w = max(max(xs) - min(xs), 1e-3)
    h = max(max(ys) - min(ys), 1e-3)
    aspect = scene.render.resolution_x / scene.render.resolution_y
    ortho_scale = max(w, h * aspect) * margin

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.type = "ORTHO"
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.ortho_scale = width or ortho_scale
    cam_data.clip_start = 0.001
    cam_data.clip_end = 20.0
    cam_obj = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    cam_obj.location = center + cam_dir * 2.0
    cam_obj.rotation_euler = rot_q.to_euler()

    if scene.get("plain"):
        scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        return
    illustrate(scene, out_path, targets, rot_m, ink_hex=ink_hex)


def add_arrow(
    scene: Any,
    p_start_mm: tuple[float, float, float],
    p_end_mm: tuple[float, float, float],
    *,
    color_hex: str = DEFAULT_PALETTE["arrow"],
    radius_mm: float = 1.6,
) -> list[Any]:
    """3D shaft + cone motion arrow in millimetres."""
    bpy = _bpy()
    v0, v1 = mm(p_start_mm), mm(p_end_mm)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return []
    radius = radius_mm / 1000.0
    head_len = min(length * 0.42, radius * 5.0)
    shaft_len = max(length - head_len, 0.001)
    direction = dv.normalized()
    quat = direction.to_track_quat("Z", "Y")

    bpy.ops.mesh.primitive_cylinder_add(vertices=36, radius=radius, depth=shaft_len)
    shaft = bpy.context.active_object
    shaft.location = v0 + direction * (shaft_len / 2.0)
    shaft.rotation_euler = quat.to_euler()
    shaft.color = hex_rgba(color_hex)

    bpy.ops.mesh.primitive_cone_add(
        vertices=36, radius1=radius * 2.35, radius2=0.0, depth=head_len
    )
    cone = bpy.context.active_object
    cone.location = v0 + direction * (shaft_len + head_len / 2.0)
    cone.rotation_euler = quat.to_euler()
    cone.color = hex_rgba(color_hex)
    return [shaft, cone]


def add_cable(
    scene: Any,
    points_mm: list[tuple[float, float, float]],
    *,
    color_hex: str = DEFAULT_PALETTE["cable"],
    radius_mm: float = 1.0,
) -> Any:
    """3D NURBS cable curve in millimetres."""
    bpy = _bpy()
    curve_data = bpy.data.curves.new("CableCurve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = radius_mm / 1000.0
    curve_data.bevel_resolution = 10
    spline = curve_data.splines.new("NURBS")
    spline.resolution_u = 24
    spline.points.add(len(points_mm) - 1)
    for i, p in enumerate(points_mm):
        v = mm(p)
        spline.points[i].co = (v.x, v.y, v.z, 1.0)
    spline.use_endpoint_u = True
    spline.order_u = min(4, len(points_mm))
    obj = bpy.data.objects.new("Cable", curve_data)
    scene.collection.objects.link(obj)
    obj.color = hex_rgba(color_hex)
    return obj


def ribbon_wire(
    scene: Any,
    points_mm: list[tuple[float, float, float]],
    *,
    spread_axis: int = 0,
    pitch_mm: float = 1.25,
    radius_mm: float = 0.57,
    colors: tuple[str, ...] = ("#007DBA", "#36CFFF", "#009EE6"),
) -> list[Any]:
    """Multi-conductor parallel ribbon cable (e.g. 3-wire servo bus)."""
    Vector = _mathutils().Vector
    mid = (len(colors) - 1) / 2.0
    out = []
    for idx, col in enumerate(colors):
        shift = (idx - mid) * pitch_mm
        shifted = []
        for p in points_mm:
            v = Vector(p)
            v[spread_axis] += shift
            shifted.append((v.x, v.y, v.z))
        out.append(add_cable(scene, shifted, color_hex=col, radius_mm=radius_mm))
    return out


def add_cylinder(
    scene: Any,
    pos_mm: tuple[float, float, float],
    axis: tuple[float, float, float],
    radius_mm: float,
    depth_mm: float,
    color_hex: str,
    sides: int = 36,
) -> Any:
    bpy = _bpy()
    Vector = _mathutils().Vector
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=sides, radius=radius_mm / 1000.0, depth=depth_mm / 1000.0
    )
    obj = bpy.context.active_object
    obj.location = mm(pos_mm)
    obj.rotation_euler = Vector(axis).normalized().to_track_quat("Z", "Y").to_euler()
    obj.color = hex_rgba(color_hex)
    return obj


def ring(
    scene: Any,
    pos_mm: tuple[float, float, float],
    axis: tuple[float, float, float],
    r1_mm: float,
    r2_mm: float,
    depth_mm: float,
    color_hex: str,
    sides: int = 64,
) -> Any:
    """Annulus mesh (for bearings, spacers, horns) in millimetres."""
    bpy = _bpy()
    Vector = _mathutils().Vector
    verts = [
        (r * math.cos(i * math.tau / sides), r * math.sin(i * math.tau / sides), h)
        for r, h in (
            (r1_mm, -depth_mm / 2.0),
            (r2_mm, -depth_mm / 2.0),
            (r2_mm, depth_mm / 2.0),
            (r1_mm, depth_mm / 2.0),
        )
        for i in range(sides)
    ]
    faces = [
        tuple(
            (j + b) % 4 * sides + (i + a) % sides
            for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))
        )
        for j in range(4)
        for i in range(sides)
    ]
    mesh = bpy.data.meshes.new("ring")
    mesh.from_pydata([mm(v) for v in verts], [], faces)
    obj = add_mesh_obj(scene, mesh, "ring", color_hex, mm(pos_mm))
    obj.rotation_euler = Vector(axis).normalized().to_track_quat("Z", "Y").to_euler()
    return obj


def flanged_bearing(
    scene: Any,
    pos_mm: tuple[float, float, float],
    axis: tuple[float, float, float],
    *,
    bore_mm: float,
    od_mm: float,
    width_mm: float,
    flange_d_mm: float,
    flange_t_mm: float,
    color_hex: str = DEFAULT_PALETTE["active"],
) -> None:
    """Flanged ball bearing with inner race, shield, outer race, and flange."""
    Vector = _mathutils().Vector
    inner_r = bore_mm / 2.0
    outer_r = od_mm / 2.0
    mid1 = inner_r + (outer_r - inner_r) * 0.35
    mid2 = inner_r + (outer_r - inner_r) * 0.72
    ring(scene, pos_mm, axis, inner_r, mid1, width_mm, DEFAULT_PALETTE["metal_light"])
    ring(scene, pos_mm, axis, mid1, mid2, max(0.2, width_mm - 0.4), "#82E2BA")
    ring(scene, pos_mm, axis, mid2, outer_r, width_mm, color_hex)
    flange_center = Vector(pos_mm) + Vector(axis).normalized() * (
        (width_mm - flange_t_mm) / 2.0
    )
    ring(
        scene,
        (flange_center.x, flange_center.y, flange_center.z),
        axis,
        outer_r,
        flange_d_mm / 2.0,
        flange_t_mm,
        color_hex,
    )


def bolt(
    scene: Any,
    pos_mm: tuple[float, float, float],
    axis: tuple[float, float, float],
    *,
    d_mm: float = 3.0,
    length_mm: float = 8.0,
    head_color: str = DEFAULT_PALETTE["active"],
    drive: str = "hex",
    ink_hex: str = DEFAULT_PALETTE["ink"],
) -> None:
    """Fastener with threaded shank and hex-socket or Phillips-cross head.

    All sub-objects share one outline group and set `quiet=True` so fine threads
    never turn solid black in the crease pass.
    """
    Vector = _mathutils().Vector
    p = Vector(pos_mm)
    ax = Vector(axis).normalized()
    tag = f"bolt_{len(scene.collection.objects)}"

    def cyl(dist: float, r: float, h: float, col: str, sides: int = 36) -> None:
        c = p + ax * dist
        obj = add_cylinder(scene, (c.x, c.y, c.z), (ax.x, ax.y, ax.z), r, h, col, sides)
        obj["group"], obj["quiet"] = tag, True

    cyl(-length_mm / 2.0, d_mm * 0.46, length_mm, DEFAULT_PALETTE["metal_mid"])
    for i in range(1, max(2, int(length_mm * 2))):
        cyl(-i / 2.0, d_mm / 2.0, 0.22, DEFAULT_PALETTE["metal_dark"])

    if drive == "cross":
        cyl(d_mm * 0.4, d_mm * 0.93, d_mm * 0.8, head_color)
        u = ax.orthogonal().normalized()
        for arm in (u, ax.cross(u)):
            for side in (-1, 1):
                dot = p + ax * (d_mm * 0.8) + arm * (side * d_mm * 0.24)
                slot = add_cylinder(
                    scene,
                    (dot.x, dot.y, dot.z),
                    (arm.x, arm.y, arm.z),
                    d_mm * 0.13,
                    d_mm * 0.52,
                    ink_hex,
                    12,
                )
                slot["group"], slot["quiet"] = tag, True
    else:
        cyl(d_mm / 2.0, d_mm * 0.9, d_mm, head_color)
        cyl(d_mm, d_mm * 0.46, 0.08, ink_hex, 6)


def drive(
    scene: Any,
    pos_mm: tuple[float, float, float],
    axis: tuple[float, float, float],
    *,
    d_mm: float = 3.0,
    length_mm: float = 8.0,
    gap_mm: float = 14.0,
    arrow_r_mm: float = 0.9,
    drive_type: str = "hex",
    head_color: str = DEFAULT_PALETTE["active"],
    arrow_color: str = DEFAULT_PALETTE["arrow"],
) -> None:
    """Floating screw held off its hole with a blue insertion arrow."""
    Vector = _mathutils().Vector
    p = Vector(pos_mm)
    ax = Vector(axis).normalized()
    head_pos = p + ax * (gap_mm + length_mm)
    bolt(
        scene,
        (head_pos.x, head_pos.y, head_pos.z),
        (ax.x, ax.y, ax.z),
        d_mm=d_mm,
        length_mm=length_mm,
        head_color=head_color,
        drive=drive_type,
    )
    a0 = p + ax * (gap_mm - 1.0)
    a1 = p + ax * 1.0
    add_arrow(
        scene,
        (a0.x, a0.y, a0.z),
        (a1.x, a1.y, a1.z),
        color_hex=arrow_color,
        radius_mm=arrow_r_mm,
    )


def trimmed(
    mesh: Any,
    keep: Callable[[Any], bool],
    cuts: tuple[tuple[Any, Any], ...] = (),
) -> Any:
    """Copy a mesh, optionally bisect along planes (mm), and keep matching faces."""
    bmesh = _bmesh()
    copy = mesh.copy()
    bm = bmesh.new()
    bm.from_mesh(copy)
    for point_mm, normal in cuts:
        bmesh.ops.bisect_plane(
            bm,
            geom=[*bm.verts, *bm.edges, *bm.faces],
            plane_co=mm(point_mm),
            plane_no=normal,
        )
    bmesh.ops.delete(
        bm,
        geom=[f for f in bm.faces if not keep(f.calc_center_median() * 1000.0)],
        context="FACES",
    )
    bm.to_mesh(copy)
    bm.free()
    return copy


def _mesh_bounds(mesh: Any):
    import numpy as np

    Vector = _mathutils().Vector
    n = len(mesh.vertices)
    arr = np.empty(n * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", arr)
    arr = arr.reshape(n, 3)
    return Vector(arr.min(axis=0)), Vector(arr.max(axis=0))


def aligned_pcb_mesh(
    glb_path: Path,
    placeholder_mesh: Any,
    *,
    board_signs: tuple[int, int, int] = (-1, -1, 1),
    name: str = "pcb_kicad",
) -> Any | None:
    """Import a KiCad GLB and align its substrate plane onto a placeholder slab.

    Uses a 0.5 mm vertex histogram along the thickness axis so tall components
    do not sink the PCB substrate into mounting bosses.
    """
    import numpy as np

    bpy = _bpy()
    Vector = _mathutils().Vector
    Matrix = _mathutils().Matrix

    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    bpy.context.view_layer.update()
    objs = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    if not objs:
        return None

    k_min = Vector((math.inf, math.inf, math.inf))
    k_max = Vector((-math.inf, -math.inf, -math.inf))
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            k_min = Vector(map(min, k_min, w))
            k_max = Vector(map(max, k_max, w))
    p_min, p_max = _mesh_bounds(placeholder_mesh)
    k_ext, p_ext = k_max - k_min, p_max - p_min
    k_ord = sorted(range(3), key=lambda i: k_ext[i])
    p_ord = sorted(range(3), key=lambda i: p_ext[i])

    rot = Matrix.Identity(3)
    for t in range(3):
        rot[p_ord[t]][k_ord[t]] = board_signs[k_ord[t]]
    if rot.determinant() < 0:
        rot[p_ord[0]][k_ord[0]] *= -1

    thick = k_ord[0]
    samples: list[float] = []
    for o in objs:
        vs = o.data.vertices
        if not vs:
            continue
        step = max(1, len(vs) // 500)
        mw = o.matrix_world
        samples.extend((mw @ vs[i].co)[thick] for i in range(0, len(vs), step))
    arr = np.array(samples)
    hist, edges = np.histogram(
        arr, bins=np.arange(arr.min(), arr.max() + 0.0005, 0.0005)
    )
    win = 3
    best = int(np.argmax(np.convolve(hist, np.ones(win), mode="valid")))
    k_target = Vector((k_min + k_max) / 2.0)
    k_target[thick] = 0.5 * (edges[best] + edges[best + win])

    align = (
        Matrix.Translation((p_min + p_max) / 2.0)
        @ rot.to_4x4()
        @ Matrix.Translation(-k_target)
    )
    for o in objs:
        if o.data.users > 1:
            o.data = o.data.copy()
        o.data.transform(align @ o.matrix_world)
        o.matrix_world = Matrix.Identity(4)

    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    data = joined.data
    data.name = name
    data.use_fake_user = True
    bpy.data.objects.remove(joined, do_unlink=True)
    return data


def render_kicad_tht_stages(
    board_path: Path,
    groups: list[tuple[str, ...]],
    out_dir: Path,
    *,
    width: int = 1000,
    height: int = 1400,
    kicad_cli: str | None = None,
) -> list[Path]:
    """Render progressive KiCad PCB top views by stripping unmounted 3D models.

    Pads and silkscreen remain visible even before a component is mounted.
    Writes `tht_pcba.png` (bare SMD) plus `tht_<first_ref>.png` per group.
    """
    cli = (
        kicad_cli
        or shutil.which("kicad-cli")
        or "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
    )
    if not Path(cli).is_file():
        raise FileNotFoundError(f"kicad-cli not found at {cli}")

    out_dir.mkdir(parents=True, exist_ok=True)
    pending = {ref for group in groups for ref in group}
    blocks = board_path.read_text(encoding="utf-8").split("\n\t(footprint ")
    written: list[Path] = []
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / board_path.name
        for group in [("pcba",), *groups]:
            pending.difference_update(group)
            stage = blocks.copy()
            for i, blk in enumerate(blocks[1:], 1):
                if '(property "Reference" "' not in blk:
                    continue
                ref = blk.split('(property "Reference" "')[1].split('"')[0]
                if ref in pending:
                    stage[i], count = re.subn(
                        r"\n\t\t\(model .*?\n\t\t\)", "", blk, flags=re.DOTALL
                    )
                    if count < 1:
                        raise ValueError(f"Expected a KiCad 3D model block for {ref}")
            copy.write_text("\n\t(footprint ".join(stage), encoding="utf-8")
            dest = out_dir / f"tht_{group[0]}.png"
            subprocess.run(
                [
                    cli,
                    "pcb",
                    "render",
                    "--width",
                    str(width),
                    "--height",
                    str(height),
                    "-o",
                    str(dest),
                    str(copy),
                ],
                check=True,
            )
            written.append(dest)
    return written


def _selftest() -> None:
    assert srgb_to_lin(0.0) == 0.0
    assert math.isclose(srgb_to_lin(1.0), 1.0, rel_tol=1e-6)
    for hx in ("#000000", "#FFFFFF", "#FFB703", "#0077E6", "#22182C"):
        assert rgba_to_hex(hex_rgba(hx)) == hx
    try:
        hex_rgba("#123")
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError for short hex color")
    print("lego_render selftest: PASS")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true", help="run pure-Python tests")
    args = parser.parse_args(argv)
    if args.selftest:
        _selftest()
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
