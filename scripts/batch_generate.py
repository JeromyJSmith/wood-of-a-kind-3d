#!/usr/bin/env python3
"""Fast batch TRELLIS.2-4B MLX generator with pre-decimation, PBR cleanup, web GLB export, and immediate git push per piece."""

import argparse
import gc
import json
import os
import subprocess
import sys
import time
from pathlib import Path

TRELLIS_ROOT = Path("/Users/jero/Documents/Solomon-spruce-pilot/tools/trellis2-mlx")
ROOT = Path("/Users/jero/tommy-wood-of-a-kind")
VENV_PY = str(TRELLIS_ROOT / ".venv/bin/python")

sys.path.insert(0, str(TRELLIS_ROOT))

import numpy as np
import torch
import trimesh
from PIL import Image, ImageDraw


def install_safe_rasterizer():
    """Replace o_voxel._rasterize_uv_gpu with a bounds-clamped, size-bucketed rasterizer
    that NEVER hits out-of-bounds UV indices (e.g. 1028 > 1024) and NEVER OOMs on large UV triangles."""
    import o_voxel.postprocess_cpu as pp_cpu

    def safe_raster(vertices, faces, uvs, texture_size, device=None):
        if device is None:
            device = pp_cpu._get_device()
        H = W = int(texture_size)

        verts = vertices.float().to(device)
        faces_t = faces.long().to(device)
        uv = uvs.float().to(device).clamp(0.0, 1.0)

        face_uvs = uv[faces_t]       # (F, 3, 2)
        face_verts = verts[faces_t]  # (F, 3, 3)

        face_uvs_px = face_uvs.clone()
        face_uvs_px[..., 0] *= (W - 1)
        face_uvs_px[..., 1] *= (H - 1)

        all_min_x = face_uvs_px[..., 0].min(dim=1).values.floor().clamp(0, W - 1).int()
        all_max_x = face_uvs_px[..., 0].max(dim=1).values.ceil().clamp(0, W - 1).int()
        all_min_y = face_uvs_px[..., 1].min(dim=1).values.floor().clamp(0, H - 1).int()
        all_max_y = face_uvs_px[..., 1].max(dim=1).values.ceil().clamp(0, H - 1).int()

        bw = (all_max_x - all_min_x + 1).clamp(min=1)
        bh = (all_max_y - all_min_y + 1).clamp(min=1)
        max_dim = torch.maximum(bw, bh)

        # Bucket triangles by bbox size so grid memory ALWAYS stays under ~120 MB!
        buckets = [
            (max_dim <= 16, 16384),
            ((max_dim > 16) & (max_dim <= 48), 2048),
            ((max_dim > 48) & (max_dim <= 128), 256),
            (max_dim > 128, 16),
        ]

        pos_buf = torch.zeros(H, W, 3, device=device)
        mask_buf = torch.zeros(H, W, dtype=torch.bool, device=device)

        for mask_b, chunk_size in buckets:
            idxs = torch.nonzero(mask_b, as_tuple=False).squeeze(-1)
            if idxs.numel() == 0:
                continue
            for start in range(0, idxs.numel(), chunk_size):
                sel = idxs[start : start + chunk_size]
                chunk_uvs = face_uvs_px[sel]
                chunk_verts = face_verts[sel]
                bb_min_x = all_min_x[sel]
                bb_max_x = all_max_x[sel]
                bb_min_y = all_min_y[sel]
                bb_max_y = all_max_y[sel]
                C = sel.numel()

                max_w = int((bb_max_x - bb_min_x + 1).max().item())
                max_h = int((bb_max_y - bb_min_y + 1).max().item())
                if max_w <= 0 or max_h <= 0:
                    continue

                local_y = torch.arange(max_h, device=device, dtype=torch.float32)
                local_x = torch.arange(max_w, device=device, dtype=torch.float32)
                gy, gx = torch.meshgrid(local_y, local_x, indexing="ij")
                grid = torch.stack([gx, gy], dim=-1).unsqueeze(0).expand(C, -1, -1, -1).clone()
                grid[..., 0] += bb_min_x.float().view(C, 1, 1)
                grid[..., 1] += bb_min_y.float().view(C, 1, 1)

                valid = (
                    (grid[..., 0] <= bb_max_x.float().view(C, 1, 1))
                    & (grid[..., 1] <= bb_max_y.float().view(C, 1, 1))
                    & (grid[..., 0] >= 0)
                    & (grid[..., 0] < W)
                    & (grid[..., 1] >= 0)
                    & (grid[..., 1] < H)
                )

                uv0 = chunk_uvs[:, 0, :]
                v0 = chunk_uvs[:, 1, :] - uv0
                v1 = chunk_uvs[:, 2, :] - uv0
                v2 = grid - uv0.view(C, 1, 1, 2)

                dot00 = (v0 * v0).sum(dim=1)
                dot01 = (v0 * v1).sum(dim=1)
                dot11 = (v1 * v1).sum(dim=1)
                dot02 = (v2 * v0.view(C, 1, 1, 2)).sum(dim=-1)
                dot12 = (v2 * v1.view(C, 1, 1, 2)).sum(dim=-1)

                denom = dot00 * dot11 - dot01 * dot01
                non_degen = denom.abs() > 1e-10
                inv_denom = torch.where(
                    non_degen,
                    1.0 / torch.where(non_degen, denom, torch.ones_like(denom)),
                    torch.zeros_like(denom),
                )

                u = (dot11.view(C, 1, 1) * dot02 - dot01.view(C, 1, 1) * dot12) * inv_denom.view(C, 1, 1)
                v = (dot00.view(C, 1, 1) * dot12 - dot01.view(C, 1, 1) * dot02) * inv_denom.view(C, 1, 1)
                w = 1.0 - u - v

                eps = -1e-4
                inside = (u >= eps) & (v >= eps) & ((u + v) <= 1.0 - eps) & valid & non_degen.view(C, 1, 1)
                inside_flat = inside.reshape(-1)
                if not inside_flat.any():
                    continue

                interp_pos = (
                    w.unsqueeze(-1) * chunk_verts[:, 0:1, :].unsqueeze(2)
                    + u.unsqueeze(-1) * chunk_verts[:, 1:2, :].unsqueeze(2)
                    + v.unsqueeze(-1) * chunk_verts[:, 2:3, :].unsqueeze(2)
                )
                abs_x_flat = grid[..., 0].long().reshape(-1)[inside_flat].clamp(0, W - 1)
                abs_y_flat = grid[..., 1].long().reshape(-1)[inside_flat].clamp(0, H - 1)
                pos_flat = interp_pos.reshape(-1, 3)[inside_flat]

                pos_buf[abs_y_flat, abs_x_flat] = pos_flat
                mask_buf[abs_y_flat, abs_x_flat] = True

        return pos_buf.cpu().numpy(), mask_buf.cpu().numpy()

    pp_cpu._rasterize_uv_gpu = safe_raster


def fast_pre_simplify(vertices_t: torch.Tensor, faces_t: torch.Tensor, target_faces: int, work_dir: Path):
    """Decimate BEFORE o_voxel.to_glb; if non-manifold edges block decimation above 1.25x target,
    run fast Blender OpenVDB Voxel Remesh (0.0028) so xatlas finishes in ~6s with 100% solid geometry."""
    import o_voxel.postprocess_cpu as pp_cpu

    v_np = vertices_t.detach().cpu().numpy().astype(np.float32)
    f_np = faces_t.detach().cpu().numpy().astype(np.int64)
    tm = trimesh.Trimesh(vertices=v_np, faces=f_np, process=False)

    t0 = time.time()
    if len(tm.faces) > max(target_faces * 2, 250000):
        tm = pp_cpu._simplify_mesh(tm, max(target_faces * 2, 160000))
    if len(tm.faces) > target_faces:
        tm = pp_cpu._simplify_mesh(tm, target_faces)
    print(
        f"  Pre-simplified {len(f_np):,} -> {len(tm.faces):,} faces ({len(tm.vertices):,} verts) in {time.time() - t0:.1f}s",
        flush=True,
    )

    if len(tm.faces) > int(target_faces * 1.25):
        t_rm = time.time()
        in_ply = work_dir / "_remesh_in.ply"
        out_ply = work_dir / "_remesh_out.ply"
        tm.export(str(in_ply))
        subprocess.run(
            [
                "blender",
                "--background",
                "--python",
                str(ROOT / "scripts/remesh_watertight.py"),
                "--",
                str(in_ply),
                str(out_ply),
                "0.0028",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        rm = trimesh.load(str(out_ply), force="mesh")
        in_ply.unlink(missing_ok=True)
        out_ply.unlink(missing_ok=True)
        tm = pp_cpu._simplify_mesh(rm, target_faces)
        print(
            f"  OpenVDB remesh + simplify -> {len(tm.faces):,} clean manifold faces ({len(tm.vertices):,} verts) in {time.time() - t_rm:.1f}s",
            flush=True,
        )

    return (
        torch.from_numpy(np.asarray(tm.vertices, dtype=np.float32)),
        torch.from_numpy(np.asarray(tm.faces, dtype=np.int64)),
    )


def stitch_turnaround(render_dir: Path):
    files = sorted(render_dir.glob("0*.png"))
    if not files:
        return
    cols, rows, cw, ch, hh = 3, 2, 520, 520, 30
    sheet = Image.new("RGB", (cols * cw, rows * (ch + hh)), (240, 238, 234))
    draw = ImageDraw.Draw(sheet)
    for i, f in enumerate(files[:6]):
        r, c = divmod(i, cols)
        x0, y0 = c * cw, r * (ch + hh)
        sheet.paste(Image.open(f).convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS), (x0, y0 + hh))
        draw.rectangle([x0, y0, x0 + cw - 1, y0 + hh - 1], fill=(40, 30, 22))
        draw.text((x0 + 10, y0 + 8), f.stem, fill=(250, 246, 240))
    sheet.save(render_dir / "turntable_clean_sheet.png")


def push_piece_live(slug: str, title: str):
    """Rebuild manifest, commit newly finished GLB, push main, and trigger GitHub Pages refresh."""
    subprocess.run([VENV_PY, str(ROOT / "scripts/build_site_manifest.py")], check=True, cwd=str(ROOT))
    subprocess.run(["git", "add", f"docs/models/{slug}.glb", "docs/pieces.json"], check=True, cwd=str(ROOT))
    diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=str(ROOT))
    if diff.returncode != 0:
        ready_count = len(list((ROOT / "docs/models").glob("*.glb")))
        msg = f"Add interactive 3D model: {title} ({ready_count}/12 live)"
        subprocess.run(["git", "commit", "-m", msg], check=True, cwd=str(ROOT))
        # Pull rebase cleanly in case another edit pushed while generating
        subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", "main"], check=True, cwd=str(ROOT))
        subprocess.run(["git", "push", "origin", "main"], check=True, cwd=str(ROOT))
        subprocess.run(
            ["gh", "api", "-X", "POST", "repos/JeromyJSmith/wood-of-a-kind-3d/pages/builds"],
            cwd=str(ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(f"  [LIVE] Pushed {slug}.glb ({ready_count}/12) -> https://jeromyjsmith.github.io/wood-of-a-kind-3d/", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slugs", nargs="*", help="Optional subset of slugs to process")
    ap.add_argument("--pipeline-type", default=None, choices=["512", "1024_cascade"])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--decimation-target", type=int, default=42000)
    ap.add_argument("--texture-size", type=int, default=1024)
    ap.add_argument("--web-tex-size", type=int, default=1024)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    curated = json.loads((ROOT / "catalog/curated_pieces.json").read_text())
    if args.slugs:
        by_slug = {c["slug"]: c for c in curated}
        curated = [by_slug[s] for s in args.slugs if s in by_slug]

    site_models = ROOT / "docs/models"
    site_models.mkdir(parents=True, exist_ok=True)

    todo = []
    for item in curated:
        slug = item["slug"]
        ptype = args.pipeline_type or item.get("pipeline", "512")
        out_dir = ROOT / "pieces" / slug / "output"
        existing_cleans = sorted(out_dir.glob("*-clean.glb")) if out_dir.exists() else []
        if not args.force and existing_cleans:
            print(f"[skip] {slug} already has {existing_cleans[0].name}", flush=True)
            web_glb = site_models / f"{slug}.glb"
            if not web_glb.exists():
                subprocess.run(
                    [str(ROOT / "scripts/optimize_web_glb.sh"), str(existing_cleans[0]), str(web_glb), str(args.web_tex_size)],
                    check=True,
                )
                push_piece_live(slug, item["title"])
            continue
        todo.append((item, ptype))

    if not todo:
        print("All requested pieces already complete!", flush=True)
        return

    os.chdir(TRELLIS_ROOT)
    import o_voxel
    from mlx_backend.pipeline import create_mlx_pipeline

    install_safe_rasterizer()

    t_load = time.time()
    print(f"Loading TRELLIS.2-4B MLX + DINOv3 once for {len(todo)} pieces...", flush=True)
    pipe = create_mlx_pipeline(weights_path=str(TRELLIS_ROOT / "weights" / "TRELLIS.2-4B"))
    print(f"Pipeline ready in {time.time() - t_load:.1f}s", flush=True)

    for idx, (item, ptype) in enumerate(todo, 1):
        slug = item["slug"]
        t0 = time.time()
        print(f"\n========== [{idx}/{len(todo)}] {slug} ({ptype}) ==========", flush=True)
        out_dir = ROOT / "pieces" / slug / "output"
        out_dir.mkdir(parents=True, exist_ok=True)
        render_dir = ROOT / "pieces" / slug / "renders_clean"

        raw_img = Image.open(item["local_main"])
        cutout = pipe.preprocess_image(raw_img)
        cutout_path = out_dir / f"{slug}-cutout.png"
        cutout.save(cutout_path)
        print(f"  Cutout saved -> {cutout_path.name} ({cutout.size})", flush=True)

        t_gen = time.time()
        mesh = pipe.run(cutout, seed=args.seed, pipeline_type=ptype, preprocess_image=False)[0]
        print(f"  Generated in {time.time() - t_gen:.1f}s: {len(mesh.vertices):,} verts, {len(mesh.faces):,} faces", flush=True)

        # Pre-simplify + automatic OpenVDB remesh if non-manifold soup exceeded 1.25x target,
        # so o_voxel.to_glb always gets <= 65k clean manifold faces and finishes UV+bake in ~15s!
        sim_verts, sim_faces = fast_pre_simplify(mesh.vertices, mesh.faces, args.decimation_target, out_dir)
        repair_mode = "basic"

        baking_mode = "dense_mps" if ptype == "512" else "sparse_mps"
        t_bake = time.time()
        try:
            glb = o_voxel.postprocess.to_glb(
                vertices=sim_verts,
                faces=sim_faces,
                attr_volume=mesh.attrs,
                coords=mesh.coords,
                attr_layout=mesh.layout,
                voxel_size=mesh.voxel_size,
                aabb=[[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
                decimation_target=args.decimation_target,
                texture_size=args.texture_size,
                texture_baking_mode=baking_mode,
                alpha_mode="OPAQUE",
                mesh_repair_mode=repair_mode,
                verbose=True,
            )
        except Exception as e:
            print(f"  [warn] {baking_mode} failed ({e}); retrying dense_cpu...", flush=True)
            glb = o_voxel.postprocess.to_glb(
                vertices=sim_verts,
                faces=sim_faces,
                attr_volume=mesh.attrs,
                coords=mesh.coords,
                attr_layout=mesh.layout,
                voxel_size=mesh.voxel_size,
                aabb=[[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
                decimation_target=args.decimation_target,
                texture_size=args.texture_size,
                texture_baking_mode="dense_cpu",
                alpha_mode="OPAQUE",
                mesh_repair_mode=repair_mode,
                verbose=True,
            )

        pbr_glb = out_dir / f"{slug}-{ptype}-seed{args.seed}-pbr.glb"
        glb.export(str(pbr_glb))
        print(f"  Baked PBR GLB in {time.time() - t_bake:.1f}s -> {pbr_glb.name}", flush=True)

        del mesh, glb, sim_verts, sim_faces
        gc.collect()
        if torch.backends.mps.is_available():
            torch.mps.empty_cache()

        # Clean textures & normals
        clean_glb = out_dir / f"{slug}-{ptype}-seed{args.seed}-clean.glb"
        subprocess.run(
            [VENV_PY, str(ROOT / "scripts/clean_glb.py"), "--input", str(pbr_glb), "--output", str(clean_glb)],
            check=True,
        )

        # Optimize for web
        web_glb = site_models / f"{slug}.glb"
        subprocess.run(
            [str(ROOT / "scripts/optimize_web_glb.sh"), str(clean_glb), str(web_glb), str(args.web_tex_size)],
            check=True,
        )

        # Render 6-angle turnaround for QA
        subprocess.run(
            ["blender", "--background", "--python", str(ROOT / "scripts/render_turntable.py"), "--", str(clean_glb), str(render_dir)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        stitch_turnaround(render_dir)

        # IMMEDIATELY commit & push this piece live to GitHub Pages!
        push_piece_live(slug, item["title"])
        print(f"  COMPLETE {slug} in {time.time() - t0:.1f}s | web={web_glb.stat().st_size / 1024:.0f} KB", flush=True)


if __name__ == "__main__":
    main()
