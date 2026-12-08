#!/usr/bin/env python3
"""Generate site/pieces.json from curated_pieces.json for all built web GLBs."""

import json
from pathlib import Path

ROOT = Path("/Users/jero/tommy-wood-of-a-kind")
CURATED = json.loads((ROOT / "catalog/curated_pieces.json").read_text())
SITE_MODELS = ROOT / "docs/models"


def main():
    out = []
    for item in CURATED:
        slug = item["slug"]
        glb = SITE_MODELS / f"{slug}.glb"
        if not glb.exists():
            continue
        size_mb = glb.stat().st_size / (1024 * 1024)
        size_label = f"{size_mb:.1f} MB" if size_mb >= 1.0 else f"{glb.stat().st_size // 1024} KB"
        # Detect actual pipeline used from output folder
        out_dir = ROOT / "pieces" / slug / "output"
        if list(out_dir.glob("*1024_cascade*clean.glb")):
            pipe_label = "TRELLIS.2 1024 · PBR"
        else:
            pipe_label = "TRELLIS.2 512 · PBR"
        out.append(
            {
                "slug": slug,
                "title": item["title"],
                "category": item["category"],
                "subtitle": item["subtitle"],
                "model": f"./models/{slug}.glb",
                "photo": f"./photos/{slug}.webp",
                "sizeBytes": glb.stat().st_size,
                "sizeLabel": size_label,
                "pipelineLabel": pipe_label,
            }
        )
    dest = ROOT / "docs/pieces.json"
    dest.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {len(out)} ready 3D pieces to {dest}")


if __name__ == "__main__":
    main()
