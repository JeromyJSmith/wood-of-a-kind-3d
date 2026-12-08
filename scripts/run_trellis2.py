#!/usr/bin/env python3
"""Run local TRELLIS.2-4B (MLX + DINOv3) image-to-3D with full PBR GLB export."""

import argparse
import os
import sys
import time
from pathlib import Path

TRELLIS_ROOT = Path("/Users/jero/Documents/Solomon-spruce-pilot/tools/trellis2-mlx")
sys.path.insert(0, str(TRELLIS_ROOT))

import numpy as np
import torch
import trimesh
from PIL import Image


def install_safe_rasterizer():
    """Wrap o_voxel._rasterize_uv_gpu so MPS index bugs fall back cleanly to CPU."""
    import o_voxel.postprocess_cpu as pp_cpu

    orig_raster = pp_cpu._rasterize_uv_gpu

    def safe_raster(vertices, faces, uvs, texture_size, device):
        try:
            return orig_raster(vertices, faces, uvs, texture_size, device)
        except Exception as e:
            print(f"[warn] GPU UV rasterization failed ({e}); retrying on CPU...", flush=True)
            return orig_raster(vertices, faces, uvs, texture_size, torch.device("cpu"))

    pp_cpu._rasterize_uv_gpu = safe_raster


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="Path to input image")
    parser.add_argument("--out-dir", required=True, help="Output directory for cutout and GLBs")
    parser.add_argument("--name", required=True, help="Base filename for outputs")
    parser.add_argument("--pipeline-type", default="1024_cascade", choices=["512", "1024_cascade", "1536_cascade"])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--decimation-target", type=int, default=150000)
    parser.add_argument("--texture-size", type=int, default=2048)
    parser.add_argument("--baking-mode", default="sparse_mps", choices=["dense_mps", "sparse_mps", "dense_cpu", "auto"])
    parser.add_argument("--mesh-repair", default="basic", choices=["basic", "fast", "watertight"])
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Ensure relative weights/TRELLIS.2-4B resolves cleanly
    os.chdir(TRELLIS_ROOT)

    import o_voxel
    from mlx_backend.pipeline import create_mlx_pipeline

    install_safe_rasterizer()

    t0 = time.time()
    print(f"[1/4] Loading TRELLIS.2-4B MLX + DINOv3 pipeline...", flush=True)
    pipe = create_mlx_pipeline(weights_path=str(TRELLIS_ROOT / "weights" / "TRELLIS.2-4B"))
    print(f"      Pipeline loaded in {time.time() - t0:.1f}s", flush=True)

    raw_img = Image.open(args.input)
    print(f"[2/4] Preprocessing image {args.input} ({raw_img.size}, {raw_img.mode})...", flush=True)
    t_pre = time.time()
    cutout = pipe.preprocess_image(raw_img)
    cutout_path = out_dir / f"{args.name}-cutout.png"
    cutout.save(cutout_path)
    print(f"      Saved cutout -> {cutout_path} ({cutout.size}, {cutout.mode}) in {time.time() - t_pre:.1f}s", flush=True)

    print(f"[3/4] Running TRELLIS.2 ({args.pipeline_type}, seed={args.seed})...", flush=True)
    t_gen = time.time()
    mesh = pipe.run(cutout, seed=args.seed, pipeline_type=args.pipeline_type, preprocess_image=False)[0]
    dt_gen = time.time() - t_gen
    print(f"      Generation complete in {dt_gen:.1f}s: {len(mesh.vertices)} verts, {len(mesh.faces)} faces", flush=True)

    # Save raw untextured mesh as immediate checkpoint
    raw_glb_path = out_dir / f"{args.name}-{args.pipeline_type}-seed{args.seed}-raw.glb"
    raw_tm = trimesh.Trimesh(
        vertices=mesh.vertices.detach().cpu().numpy(),
        faces=mesh.faces.detach().cpu().numpy(),
        process=False,
    )
    raw_tm.export(str(raw_glb_path))
    print(f"      Saved raw checkpoint -> {raw_glb_path}", flush=True)

    # Bake full PBR textured GLB
    baking_mode = "dense_mps" if args.pipeline_type == "512" else args.baking_mode
    print(
        f"[4/4] Baking PBR GLB (decimation={args.decimation_target}, tex={args.texture_size}, "
        f"baking={baking_mode}, repair={args.mesh_repair})...",
        flush=True,
    )
    t_bake = time.time()
    try:
        glb = o_voxel.postprocess.to_glb(
            vertices=mesh.vertices,
            faces=mesh.faces,
            attr_volume=mesh.attrs,
            coords=mesh.coords,
            attr_layout=mesh.layout,
            voxel_size=mesh.voxel_size,
            aabb=[[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
            decimation_target=args.decimation_target,
            texture_size=args.texture_size,
            texture_baking_mode=baking_mode,
            alpha_mode="OPAQUE",
            mesh_repair_mode=args.mesh_repair,
            verbose=True,
        )
    except Exception as e:
        print(f"[warn] Baking with {baking_mode} failed ({e}); retrying with dense_cpu...", flush=True)
        glb = o_voxel.postprocess.to_glb(
            vertices=mesh.vertices,
            faces=mesh.faces,
            attr_volume=mesh.attrs,
            coords=mesh.coords,
            attr_layout=mesh.layout,
            voxel_size=mesh.voxel_size,
            aabb=[[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
            decimation_target=args.decimation_target,
            texture_size=args.texture_size,
            texture_baking_mode="dense_cpu",
            alpha_mode="OPAQUE",
            mesh_repair_mode=args.mesh_repair,
            verbose=True,
        )

    out_glb_path = out_dir / f"{args.name}-{args.pipeline_type}-seed{args.seed}-pbr.glb"
    glb.export(str(out_glb_path))
    print(
        f"DONE: {out_glb_path} ({out_glb_path.stat().st_size / (1024*1024):.2f} MB) | "
        f"bake={time.time() - t_bake:.1f}s | total={time.time() - t0:.1f}s",
        flush=True,
    )


if __name__ == "__main__":
    main()
