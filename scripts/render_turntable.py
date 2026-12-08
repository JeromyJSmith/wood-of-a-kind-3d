#!/usr/bin/env python3
"""Render a 6-angle PBR turnaround contact sheet of a GLB model using Blender Cycles."""

import sys
import math
from pathlib import Path
import bpy
from mathutils import Vector

# Parse args after '--'
argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
if len(argv) < 2:
    raise SystemExit("Usage: blender --background --python render_turntable.py -- <input.glb> <output_dir>")

glb_path = Path(argv[0])
out_dir = Path(argv[1])
out_dir.mkdir(parents=True, exist_ok=True)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

bpy.ops.import_scene.gltf(filepath=str(glb_path))
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
if not objs:
    raise RuntimeError(f"No mesh objects found in {glb_path}")

pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
lo = Vector([min(v[i] for v in pts) for i in range(3)])
hi = Vector([max(v[i] for v in pts) for i in range(3)])
center = (lo + hi) / 2.0
extents = hi - lo
size = max(extents)

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 32
scene.cycles.use_denoising = True
scene.render.resolution_x = 640
scene.render.resolution_y = 640
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "AgX"

# Neutral bright studio world lighting
world = scene.world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (0.92, 0.91, 0.89, 1.0)
    bg.inputs[1].default_value = 0.85

# Three-point soft studio lights
for name, offset, energy in [
    ("Key", Vector((size * 2.2, -size * 2.5, size * 2.5)), 220 * size * size),
    ("Fill", Vector((-size * 2.5, -size * 1.5, size * 1.5)), 110 * size * size),
    ("Rim", Vector((0.0, size * 2.8, size * 2.2)), 140 * size * size),
]:
    bpy.ops.object.light_add(type="AREA", location=center + offset)
    lt = bpy.context.object
    lt.name = name
    lt.data.energy = energy
    lt.data.shape = "DISK"
    lt.data.size = size * 2.5
    lt.rotation_euler = (center - lt.location).to_track_quat("-Z", "Y").to_euler()

bpy.ops.object.camera_add()
cam = bpy.context.object
scene.camera = cam
cam.data.lens = 50.0

dist = size * 2.35
views = [
    ("01_front_34", (0.55, -1.0, 0.35)),
    ("02_front", (0.0, -1.0, 0.25)),
    ("03_right", (1.0, 0.0, 0.25)),
    ("04_back", (0.0, 1.0, 0.25)),
    ("05_left", (-1.0, 0.0, 0.25)),
    ("06_top_34", (0.35, -0.75, 1.05)),
]

for label, direction in views:
    cam.location = center + Vector(direction).normalized() * dist
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(out_dir / f"{label}.png")
    bpy.ops.render.render(write_still=True)

print(f"Rendered {len(views)} views to {out_dir} | bbox={tuple(round(x, 3) for x in extents)}", flush=True)
