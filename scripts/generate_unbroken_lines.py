#!/usr/bin/env python3
"""Run the exact Pedersen & Singh (2006) Unbroken Line growth from notebook.html on Wood of a Kind pieces."""

import argparse
import json
import re
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path("/Users/jero/tommy-wood-of-a-kind")
EXTRACTED = ROOT / "catalog" / "marimo_extracted.py"
CORE_OUT = ROOT / "scripts" / "_unbroken_core.py"


def build_core_module():
    """Extract the pure-algorithm functions & classes (lines 845..1806) from marimo_extracted.py."""
    src = EXTRACTED.read_text(encoding="utf-8")
    lines = src.splitlines()
    # Keep from @app.class_definition (Growth) onward, removing @app.* decorators
    start = next(i for i, l in enumerate(lines) if "class Growth:" in l) - 2
    body = []
    for l in lines[start:]:
        if l.strip() in ("@app.class_definition", "@app.function"):
            continue
        body.append(l)

    header = """import math, os, tomllib, urllib.request
from dataclasses import asdict, dataclass, replace
from io import BytesIO
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree
import numba
from numba import njit, prange

THREADS = min(8, numba.config.NUMBA_NUM_THREADS)
numba.set_num_threads(THREADS)
HAVE_NUMBA = True
NUMBA_CACHE = True
PUBLIC = Path("/Users/jero/tommy-wood-of-a-kind/docs/photos")
PAPER = dict(bg="#f9f6f0", ink="#3a180d")
NIGHT = dict(bg="#1d140e", ink="#f9f6f0")
INK = 0.55
PACKING = 0.93
"""
    CORE_OUT.write_text(header + "\n" + "\n".join(body) + "\n", encoding="utf-8")


def generate_piece(core, slug: str, photo_path: Path, out_json: Path, preview_png: Path, width=420, steps=5500):
    t0 = time.time()
    grey = core.load_grey(str(photo_path))
    g = core.Growth(
        width=width,
        r_min=2.4,
        r_max=12.5,
        gamma=1.8,
        local=0.8,
        flatten=0.2,
        flatten_size=1.0,
        settle=450,
        settle_tol=0.0008,
    )
    R = core.spacing_field(grey, g)
    H, W = R.shape

    # Seed center at darkest centroid of subject
    dark = np.maximum(0.0, g.r_max - R)
    yy, xx = np.mgrid[0:H, 0:W]
    wsum = float(dark.sum())
    if wsum > 1e-6:
        cx = float((xx * dark).sum() / wsum) / (W - 1)
        cy = float((yy * dark).sum() / wsum) / (H - 1)
    else:
        cx, cy = 0.5, 0.5

    print(f"[{slug}] Growing Unbroken Line ({W}x{H}, steps={steps}, seed=({cx:.2f},{cy:.2f}))...", flush=True)
    snaps = core.grow(R, g, steps=steps, every=40, seed=42, center=(cx, cy))
    print(f"[{slug}] Done in {time.time() - t0:.1f}s -> {len(snaps)} snaps, final={len(snaps[-1])} pts", flush=True)

    # Polish final & pick ~20 evenly-spaced keyframes (always including seed and polished final)
    n_snaps = len(snaps)
    if n_snaps <= 20:
        idxs = list(range(n_snaps))
    else:
        idxs = sorted(set([0] + [round(i * (n_snaps - 1) / 19) for i in range(1, 19)] + [n_snaps - 1]))

    frames = []
    scale_q = 4.0  # 0.25px quantization keeps JSON compact even for 20k+ point curves
    for idx in idxs:
        P = core.polish(snaps[idx], g) if idx == n_snaps - 1 else snaps[idx]
        # Keep full detail on final frame up to 18k pts; lighter on intermediate animation frames
        max_pts = 18000 if idx == n_snaps - 1 else 9000
        if len(P) > max_pts:
            step_k = len(P) / float(max_pts)
            P = P[np.floor(np.arange(max_pts) * step_k).astype(int)]
        q = np.round(P * scale_q).astype(int).reshape(-1).tolist()
        frames.append(q)

    payload = {
        "slug": slug,
        "width": W,
        "height": H,
        "scale": scale_q,
        "rMin": g.r_min,
        "inkWidth": round(core.INK * g.r_min, 3),
        "finalPoints": len(frames[-1]) // 2,
        "frames": frames,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(f"[{slug}] Saved {out_json} ({out_json.stat().st_size / 1024:.1f} KB)", flush=True)

    # Render crisp PNG preview for visual QA
    from PIL import ImageDraw
    S = 900
    sc = min((S - 40) / W, (S - 40) / H)
    ox = (S - W * sc) / 2
    oy = (S - H * sc) / 2
    im = Image.new("RGB", (S, S), (249, 246, 240))
    dr = ImageDraw.Draw(im)
    P_fin = core.polish(snaps[-1], g)
    pts = [(ox + float(x) * sc, oy + float(y) * sc) for x, y in P_fin]
    pts.append(pts[0])
    dr.line(pts, fill=(58, 24, 13), width=max(1, round(core.INK * g.r_min * sc)))
    preview_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(preview_png)
    print(f"[{slug}] Preview -> {preview_png}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slugs", nargs="+", required=True)
    ap.add_argument("--width", type=int, default=360)
    ap.add_argument("--steps", type=int, default=900)
    args = ap.parse_args()

    build_core_module()
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import _unbroken_core as core

    for slug in args.slugs:
        photo = ROOT / "docs" / "photos" / f"{slug}.webp"
        out_json = ROOT / "docs" / "grain" / f"{slug}.json"
        preview_png = ROOT / "pieces" / slug / "renders_clean" / "unbroken_line_preview.png"
        generate_piece(core, slug, photo, out_json, preview_png, width=args.width, steps=args.steps)


if __name__ == "__main__":
    main()
