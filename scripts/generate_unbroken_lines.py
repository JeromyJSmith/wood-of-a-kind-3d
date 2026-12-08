#!/usr/bin/env python3
"""Run Pedersen & Singh (2006) Unbroken Line constrained strictly to the ACTUAL PRODUCT silhouette."""

import argparse
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_closing, binary_dilation, binary_fill_holes, distance_transform_edt, gaussian_filter, label

ROOT = Path("/Users/jero/tommy-wood-of-a-kind")
EXTRACTED = ROOT / "catalog" / "marimo_extracted.py"
CORE_OUT = ROOT / "scripts" / "_unbroken_core.py"


def build_core_module():
    src = EXTRACTED.read_text(encoding="utf-8")
    lines = src.splitlines()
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


def build_product_mask_and_wall(photo_path: Path, width: int, r_min: float):
    """Extract clean foreground mask of the actual product and an inward silhouette wall force."""
    im = Image.open(photo_path).convert("RGB")
    h = round(im.height * width / im.width)
    im_r = im.resize((width, h), Image.Resampling.LANCZOS)
    rgb = np.asarray(im_r, dtype=np.float64) / 255.0
    grey = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]

    # Studio background is bright & low-saturation (near white/cream); product is darker or warmer wood tone
    sat = rgb.max(axis=-1) - rgb.min(axis=-1)
    fg = (grey < 0.91) | (sat > 0.08)
    fg = binary_closing(fg, iterations=2)
    # Keep largest connected component(s) > 1% of image area so thin wood limbs stay connected
    labeled, ncomp = label(fg)
    if ncomp > 0:
        counts = np.bincount(labeled.ravel())
        counts[0] = 0
        thresh = max(60, int(0.008 * fg.size))
        keep = counts >= thresh
        if keep.any():
            fg = keep[labeled]
    # Small dilation so silhouette hugs the bark cleanly without clipping thin branches
    fg = binary_dilation(fg, iterations=2)

    # Distance outside the product (0 inside product, positive px outside)
    dist_out = distance_transform_edt(~fg)
    dist_smooth = gaussian_filter(dist_out, sigma=1.2)
    gy, gx = np.gradient(dist_smooth)  # points outward; -grad pushes cleanly back INSIDE product!

    # Also find the deepest interior point (safest seed center inside the actual product!)
    dist_in = distance_transform_edt(fg)
    sy, sx = np.unravel_index(np.argmax(dist_in), dist_in.shape)
    seed_center = (float(sx) / (width - 1), float(sy) / (h - 1))

    return grey, fg, dist_smooth, gx, gy, seed_center


def generate_piece(core, slug: str, photo_path: Path, out_json: Path, preview_png: Path, width=420, steps=4200):
    t0 = time.time()
    # High-contrast tonal mapping strictly INSIDE the product silhouette
    g = core.Growth(
        width=width,
        r_min=2.1,
        r_max=8.2,
        gamma=1.55,
        local=0.95,
        flatten=0.0,
        settle=320,
        settle_tol=0.0008,
    )
    grey, fg, dist_out, gx, gy, seed_center = build_product_mask_and_wall(photo_path, width, g.r_min)
    H, W = grey.shape

    # Normalize tones strictly across foreground pixels so the product has full dynamic range!
    t = gaussian_filter(grey, g.blur * g.r_min)
    t = t + g.local * (t - gaussian_filter(t, g.local_size * g.r_max))
    fg_vals = t[fg]
    lo, hi = np.percentile(fg_vals, [2.0, 96.0]) if fg_vals.size > 100 else (0.0, 1.0)
    t_norm = np.clip((t - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    R = g.r_min + (g.r_max - g.r_min) * (t_norm ** g.gamma)
    # Outside product: slightly looser spacing so wall force smoothly keeps curve inside
    R = np.where(fg, R, g.r_max * 1.15)

    # Silhouette boundary wall drift: 0 inside product, strong inward spring at silhouette edge
    def silhouette_wall(P):
        d = core.sample(dist_out, P)
        active = d > 0.25
        F = np.zeros_like(P)
        if np.any(active):
            px_g = core.sample(gx, P[active])
            py_g = core.sample(gy, P[active])
            mag = np.hypot(px_g, py_g) + 1e-8
            strength = np.minimum(2.8, (d[active] - 0.25) * 0.55)
            F[active, 0] = -(px_g / mag) * strength
            F[active, 1] = -(py_g / mag) * strength
        return F

    print(f"[{slug}] Growing product-silhouette Unbroken Line ({W}x{H}, seed=({seed_center[0]:.2f},{seed_center[1]:.2f}))...", flush=True)
    rng = np.random.default_rng(42)
    c = np.array([seed_center[0] * (W - 1), seed_center[1] * (H - 1)])
    P = core.seed_ring(g, c, core.sample(R, c[None])[0])
    snaps = [P.copy()]
    counts = [len(P)]
    for s in range(1, steps + 1):
        P = core.step(P, R, g, rng, drift=silhouette_wall)
        counts.append(len(P))
        settled = (
            s >= g.settle
            and counts[-1] - counts[-1 - g.settle] <= g.settle_tol * max(1, counts[-1])
        )
        if s % 45 == 0 or s == steps or settled:
            snaps.append(P.copy())
        if settled:
            break

    print(f"[{slug}] Done in {time.time() - t0:.1f}s -> {len(snaps)} snaps, final={len(snaps[-1])} pts", flush=True)

    # Pick ~18 clean keyframes
    n_snaps = len(snaps)
    idxs = list(range(n_snaps)) if n_snaps <= 18 else sorted(set([0] + [round(i * (n_snaps - 1) / 17) for i in range(1, 17)] + [n_snaps - 1]))
    frames = []
    scale_q = 4.0
    for idx in idxs:
        Q = core.polish(snaps[idx], g) if idx == n_snaps - 1 else snaps[idx]
        max_pts = 20000 if idx == n_snaps - 1 else 9000
        if len(Q) > max_pts:
            step_k = len(Q) / float(max_pts)
            Q = Q[np.floor(np.arange(max_pts) * step_k).astype(int)]
        frames.append(np.round(Q * scale_q).astype(int).reshape(-1).tolist())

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

    # Render crisp PNG preview for visual QA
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
    print(f"[{slug}] Saved {out_json.name} ({out_json.stat().st_size / 1024:.1f} KB) + preview", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slugs", nargs="+", required=True)
    ap.add_argument("--width", type=int, default=420)
    ap.add_argument("--steps", type=int, default=4200)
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
