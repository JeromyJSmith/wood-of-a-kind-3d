#!/usr/bin/env python3
"""Download curated top studio pieces from woodofakind.com into pieces/<slug>/source/."""

import json
import urllib.request
from pathlib import Path

ROOT = Path("/Users/jero/tommy-wood-of-a-kind")
CATALOG = json.loads((ROOT / "catalog" / "catalog.json").read_text())
BY_SCOPE = {p["scope"]: p for p in CATALOG}

# Curated visually-verified top studio-shot pieces (excluding staged rooms / flatlays / crowds)
CURATED = [
    {
        "slug": "01-mushroom-vine-table",
        "title": "Mushroom Vine Side Table",
        "category": "Indoor Furnishings",
        "subtitle": "Braided natural vine legs, wood-slice mosaic top & carved wooden mushrooms",
        "scope": "1::img::66ca59b6b14f1d2296ff63cc_Wood%20of%20a%20Kind-128.jpg",
        "pipeline": "1024_cascade",
    },
    {
        "slug": "02-kings-throne",
        "title": "King's Throne",
        "category": "Indoor Furnishings",
        "subtitle": "Sculptural driftwood & live-edge slab throne chair",
        "scope": "1::added::0b71cf67-b8e7-48eb-9d63-8af5efba7249",
        "pipeline": "512",
    },
    {
        "slug": "03-mosaic-root-table",
        "title": "Wood-Slice Mosaic Coffee Table",
        "category": "Indoor Furnishings",
        "subtitle": "End-grain timber mosaic top resting on an organic root base",
        "scope": "1::added::aea9f6fb-d26d-40fb-a937-d00cdde6a708",
        "pipeline": "512",
    },
    {
        "slug": "04-scarab-console",
        "title": "Carved Scarab Console Bar",
        "category": "Indoor Furnishings",
        "subtitle": "Polychrome relief-carved scarab & cedar log-end console table",
        "scope": "1::added::1e45ae04-ce51-408f-8cd6-91251b0bb2ff",
        "pipeline": "512",
    },
    {
        "slug": "05-burl-bed-frame",
        "title": "Burl Headboard Bed Frame",
        "category": "Indoor Furnishings",
        "subtitle": "Hand-selected burl headboard & solid timber frame on round log feet",
        "scope": "1::added::1a5c21e2-fc00-40fb-9c25-fd0183303117",
        "pipeline": "512",
    },
    {
        "slug": "06-live-edge-bench-set",
        "title": "Live-Edge Bench & Side Table",
        "category": "Indoor Furnishings",
        "subtitle": "Hollowed log-base bench paired with a matching live-edge table",
        "scope": "1::added::b6debf56-79ea-4723-89b7-7046ec0160ea",
        "pipeline": "512",
    },
    {
        "slug": "07-branch-wall-shelf",
        "title": "Natural Branch Wall Shelf",
        "category": "Indoor Furnishings",
        "subtitle": "Multi-tier live-edge shelving supported by organic branching limbs",
        "scope": "1::added::35c83ae9-1c19-40a2-bc49-8c581cc2e342",
        "pipeline": "512",
    },
    {
        "slug": "08-burl-bowl-board",
        "title": "Serving Board & Burl Bowls",
        "category": "Indoor Furnishings",
        "subtitle": "Live-edge centerpiece board with hand-turned wood bowls",
        "scope": "1::added::23912a98-ced6-4022-a973-1ce989df0042",
        "pipeline": "512",
    },
    {
        "slug": "09-branch-floating-shelf",
        "title": "Branch-Pierced Floating Shelf",
        "category": "Indoor Furnishings",
        "subtitle": "Minimalist timber shelf pierced by a forked natural branch",
        "scope": "1::added::7f948c56-9736-4238-9f07-b81fbdc97e56",
        "pipeline": "512",
    },
    {
        "slug": "10-corner-display-desk",
        "title": "Corner Display Desk",
        "category": "Indoor Furnishings",
        "subtitle": "L-shaped rustic timber display table with recessed showcase trays",
        "scope": "1::added::212d4fea-b72a-4887-bcbd-765626741887",
        "pipeline": "512",
    },
    {
        "slug": "11-sacred-ring-box",
        "title": "Sacred-Geometry Ring Box",
        "category": "Carvings",
        "subtitle": "Handcrafted hardwood ring box with pinecone inlay & carved lattice",
        "scope": "5::added::a1f05eca-2dc6-4ec3-9985-53368c53717d",
        "pipeline": "512",
    },
    {
        "slug": "12-sunburst-medallion",
        "title": "Driftwood Sunburst Medallion",
        "category": "Indoor Furnishings",
        "subtitle": "Radiating driftwood wall sculpture with inlaid spiral center",
        "scope": "1::added::6ed93793-111a-48a8-832b-ab107ea29ece",
        "pipeline": "512",
    },
]


def main():
    manifest = []
    for item in CURATED:
        p = BY_SCOPE.get(item["scope"])
        if not p:
            print(f"[warn] Missing scope: {item['scope']}")
            continue
        main_path = p["main_images"][0]["storage_path"] if p["main_images"] else p["extra_images"][0]["storage_path"]
        src_dir = ROOT / "pieces" / item["slug"] / "source"
        src_dir.mkdir(parents=True, exist_ok=True)
        ext = Path(main_path).suffix or ".jpg"
        local_main = src_dir / f"01-main{ext}"
        if not local_main.exists():
            url = f"https://woodofakind.com/api/public/img/{main_path}?w=2000&q=95"
            print(f"Downloading {item['slug']} <- {main_path}", flush=True)
            urllib.request.urlretrieve(url, local_main)
        else:
            print(f"Exists: {item['slug']} ({local_main.name})", flush=True)
        entry = {
            **item,
            "main_storage_path": main_path,
            "local_main": str(local_main),
            "num_views": p["num_views"],
        }
        manifest.append(entry)

    out_path = ROOT / "catalog" / "curated_pieces.json"
    out_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {len(manifest)} curated pieces to {out_path}")


if __name__ == "__main__":
    main()
