#!/usr/bin/env python3
"""Generate docs/pieces.json with 3D model availability, Unbroken Line data, and headless commerce metadata."""

import json
from pathlib import Path

ROOT = Path("/Users/jero/tommy-wood-of-a-kind")
CURATED = json.loads((ROOT / "catalog/curated_pieces.json").read_text())
SITE_MODELS = ROOT / "docs/models"
SITE_GRAIN = ROOT / "docs/grain"

COMMERCE_META = {
    "01-mushroom-vine-table": {
        "sku": "WOAK-001",
        "price": 3850,
        "status": "One of One · Available",
        "species": ["Oriental Bittersweet Vine", "Paper Birch", "Northern White Cedar"],
        "dimensions": '24" W × 21" D × 28" H',
        "shipping": "White-Glove Blanket Wrap · MDI / Nationwide",
    },
    "02-kings-throne": {
        "sku": "WOAK-002",
        "price": 4600,
        "status": "One of One · Available",
        "species": ["Coastal Driftwood", "Yellow Birch", "Northern Red Oak"],
        "dimensions": '31" W × 28" D × 58" H',
        "shipping": "White-Glove Blanket Wrap · MDI / Nationwide",
    },
    "03-mosaic-root-table": {
        "sku": "WOAK-003",
        "price": 3400,
        "status": "One of One · Available",
        "species": ["Paper Birch", "Northern White Cedar", "Yellow Birch Root"],
        "dimensions": '36" W × 30" D × 19" H',
        "shipping": "White-Glove Blanket Wrap · MDI / Nationwide",
    },
    "04-scarab-console": {
        "sku": "WOAK-004",
        "price": 6200,
        "status": "Collector Piece · Inquire",
        "species": ["Northern White Cedar", "Eastern White Pine"],
        "dimensions": '64" W × 22" D × 36" H',
        "shipping": "Custom Crate Freight · MDI Studio",
    },
    "05-burl-bed-frame": {
        "sku": "WOAK-005",
        "price": 7800,
        "status": "Commission Reference",
        "species": ["Sugar Maple Burl", "Eastern White Pine"],
        "dimensions": 'Queen / King Custom · Solid Joinery',
        "shipping": "Custom Freight & Installation Quote",
    },
    "06-live-edge-bench-set": {
        "sku": "WOAK-006",
        "price": 2950,
        "status": "One of One · Available",
        "species": ["Eastern Hemlock", "Northern White Cedar"],
        "dimensions": '68" W × 18" D × 18" H',
        "shipping": "White-Glove Blanket Wrap",
    },
    "07-branch-wall-shelf": {
        "sku": "WOAK-007",
        "price": 1850,
        "status": "One of One · Available",
        "species": ["Yellow Birch", "Eastern White Pine"],
        "dimensions": '54" W × 11" D × 38" H',
        "shipping": "Insured Parcel / Freight",
    },
    "08-burl-bowl-board": {
        "sku": "WOAK-008",
        "price": 1250,
        "status": "One of One · Available",
        "species": ["Sugar Maple Burl", "Yellow Birch"],
        "dimensions": '38" W × 12" D × 6" H',
        "shipping": "Insured Studio Parcel",
    },
    "09-branch-floating-shelf": {
        "sku": "WOAK-009",
        "price": 1100,
        "status": "One of One · Available",
        "species": ["Eastern White Pine", "Yellow Birch"],
        "dimensions": '32" W × 10" D × 22" H',
        "shipping": "Insured Studio Parcel",
    },
    "10-corner-display-desk": {
        "sku": "WOAK-010",
        "price": 4200,
        "status": "Collector Piece · Inquire",
        "species": ["Eastern White Pine", "Red Spruce"],
        "dimensions": '60" × 54" L-Corner × 31" H',
        "shipping": "White-Glove Blanket Wrap",
    },
    "11-sacred-ring-box": {
        "sku": "WOAK-011",
        "price": 480,
        "status": "One of One · Available",
        "species": ["Black Walnut", "Pitch Pine Cone Inlay"],
        "dimensions": '3.5" W × 3.5" D × 3" H',
        "shipping": "Insured Express Parcel",
    },
    "12-sunburst-medallion": {
        "sku": "WOAK-012",
        "price": 1450,
        "status": "One of One · Available",
        "species": ["Coastal Driftwood", "Northern White Cedar"],
        "dimensions": '34" Diameter × 4" D',
        "shipping": "Insured Studio Crate",
    },
}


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

        meta = COMMERCE_META.get(slug, {})
        out.append(
            {
                "slug": slug,
                "sku": meta.get("sku", slug.upper()),
                "title": item["title"],
                "category": item["category"],
                "subtitle": item["subtitle"],
                "price": meta.get("price", 2400),
                "status": meta.get("status", "One of One · Inquire"),
                "species": meta.get("species", ["Acadian Mixed Timber"]),
                "dimensions": meta.get("dimensions", "Studio Original"),
                "shipping": meta.get("shipping", "White-Glove Freight"),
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
