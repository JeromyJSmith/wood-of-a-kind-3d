#!/usr/bin/env python3
"""Clean TRELLIS.2 PBR GLB: inpaint missed-voxel black texels, fix wood PBR channels, and clean mesh/normals in Blender."""

import argparse
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import trimesh
from PIL import Image


def inpaint_textures(in_glb: Path, mid_glb: Path, is_wood: bool = True):
    scene = trimesh.load(str(in_glb))
    for name, geom in scene.geometry.items():
        mat = geom.visual.material
        if not hasattr(mat, "baseColorTexture") or mat.baseColorTexture is None:
            continue

        bc = np.array(mat.baseColorTexture.convert("RGBA"))
        rgb = bc[..., :3]
        alpha = bc[..., 3]

        # Detect missed-voxel / zero-sampled texels
        bad_mask = (alpha < 128) | ((rgb[..., 0] < 10) & (rgb[..., 1] < 10) & (rgb[..., 2] < 10))
        bad_pct = bad_mask.mean() * 100
        print(f"[{name}] Inpainting {bad_pct:.2f}% missed/black texels in baseColorTexture...", flush=True)

        mask_u8 = (bad_mask.astype(np.uint8)) * 255
        # Dilate by 1px to catch dark halo edges around missed texels
        kernel = np.ones((3, 3), np.uint8)
        mask_dil = cv2.dilate(mask_u8, kernel, iterations=1)

        rgb_bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        inpainted_bgr = cv2.inpaint(rgb_bgr, mask_dil, inpaintRadius=5, flags=cv2.INPAINT_TELEA)
        inpainted_rgb = cv2.cvtColor(inpainted_bgr, cv2.COLOR_BGR2RGB)
        mat.baseColorTexture = Image.fromarray(inpainted_rgb, mode="RGB")

        if hasattr(mat, "metallicRoughnessTexture") and mat.metallicRoughnessTexture is not None:
            mr = np.array(mat.metallicRoughnessTexture.convert("RGB"))
            # Inpaint roughness (G) and metallic (B) where baseColor missed or roughness==0
            mr_bad = mask_dil | ((mr[..., 1] < 15).astype(np.uint8) * 255)
            mr_bgr = cv2.cvtColor(mr, cv2.COLOR_RGB2BGR)
            mr_inp = cv2.cvtColor(cv2.inpaint(mr_bgr, mr_bad, inpaintRadius=5, flags=cv2.INPAINT_TELEA), cv2.COLOR_BGR2RGB)
            if is_wood:
                # Natural wood is non-metallic; suppress occasional voxel-noise metallic spikes
                mr_inp[..., 2] = np.clip(mr_inp[..., 2], 0, 12)
                mr_inp[..., 1] = np.clip(mr_inp[..., 1], 95, 235)
            mat.metallicRoughnessTexture = Image.fromarray(mr_inp, mode="RGB")

        mat.alphaMode = "OPAQUE"
        mat.doubleSided = True

    scene.export(str(mid_glb))
    print(f"Saved texture-cleaned intermediate -> {mid_glb}", flush=True)


BLENDER_CLEAN_SCRIPT = """
import sys, bpy, bmesh
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
in_path, out_path = argv[0], argv[1]

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.gltf(filepath=in_path)

objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
for o in objs:
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.dissolve_degenerate(threshold=1e-5)
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.shade_smooth()
    o.select_set(False)

# Ground object cleanly on Z=0 (which exports as Y=0 in glTF Y-up) and center X/Y
pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
min_x = min(v.x for v in pts); max_x = max(v.x for v in pts)
min_y = min(v.y for v in pts); max_y = max(v.y for v in pts)
min_z = min(v.z for v in pts)
shift = Vector((-(min_x + max_x) / 2.0, -(min_y + max_y) / 2.0, -min_z))
for o in objs:
    o.location += shift

bpy.ops.export_scene.gltf(
    filepath=out_path,
    export_format="GLB",
    export_texcoords=True,
    export_normals=True,
    export_materials="EXPORT",
    export_yup=True,
)
print("Blender cleaned & exported ->", out_path, flush=True)
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--non-wood", action="store_true")
    args = ap.parse_args()

    in_glb = Path(args.input)
    out_glb = Path(args.output)
    mid_glb = out_glb.with_name(out_glb.stem + "-texinpaint.glb")
    blender_py = out_glb.parent / "_blender_clean_mesh.py"

    inpaint_textures(in_glb, mid_glb, is_wood=not args.non_wood)
    blender_py.write_text(BLENDER_CLEAN_SCRIPT, encoding="utf-8")
    subprocess.run(
        ["blender", "--background", "--python", str(blender_py), "--", str(mid_glb), str(out_glb)],
        check=True,
    )
    mid_glb.unlink(missing_ok=True)
    blender_py.unlink(missing_ok=True)
    print(f"FINAL CLEAN GLB: {out_glb} ({out_glb.stat().st_size / (1024*1024):.2f} MB)", flush=True)


if __name__ == "__main__":
    main()
