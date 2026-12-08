#!/usr/bin/env python3
"""Generate docs/pieces.json for all curated pieces, marking ready 3D models vs in-progress ones."""

import json
from pathlib import Path

ROOT = Path("/Users/jero/tommy-wood-of-a-kind")
CURATED = json.loads((ROOT / "catalog/curated_pieces.json").read_text())
SITE_MODELS = ROOT / "docs/models"
SITE_GRAIN = ROOT / "docs/grain"


def main():
    out = []
    ready_3d = 0
    for item in CURATED:
        slug = item["slug"]
        glb = SITE_MODELS / f"{slug}.glb"
        grain = SITE_GRAIN / f"{slug}.json"
        has_3d = glb.exists()
        if has_3d:
            ready_3d += 1
            size_mb = glb.stat().st_size / (1024 * 1024)
            size_label = f"{size_mb:.1f} MB" if size_mb >= 1.0 else f"{glb.stat().st_size // 1024} KB"
            out_dir = ROOT / "pieces" / slug / "output"
            if list(out_dir.glob("*1024_cascade*clean.glb")):
                pipe_label = "TRELLIS.2 1024 · PBR"
            else:
                pipe_label = "TRELLIS.2 512 · PBR"
        else:
            size_label = "Carving 3D…"
            pipe_label = "Unbroken Line Ready"

        out.append(
            {
                "slug": slug,
                "title": item["title"],
                "category": item["category"],
                "subtitle": item["subtitle"],
                "has3d": has_3d,
                "hasGrain": grain.exists(),
                "model": f"./models/{slug}.glb" if has_3d else None,
                "photo": f"./photos/{slug}.webp",
                "sizeBytes": glb.stat().st_size if has_3d else 0,
                "sizeLabel": size_label,
                "pipelineLabel": pipe_label,
            }
        )
    dest = ROOT / "docs/pieces.json"
    dest.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {len(out)} pieces ({ready_3d} with 3D GLB ready) -> {dest}")


if __name__ == "__main__":
    main()
