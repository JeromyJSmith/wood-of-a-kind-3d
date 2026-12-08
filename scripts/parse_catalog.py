#!/usr/bin/env python3
"""Parse woodofakind.com/works SSR HTML into a clean JSON catalog and rank 3D candidates."""

import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path("/Users/jero/tommy-wood-of-a-kind")
HTML_PATH = ROOT / "catalog" / "works.html"
OUT_JSON = ROOT / "catalog" / "catalog.json"

CATEGORY_NAMES = {
    "1": "Indoor Furnishings",
    "2": "Outdoor Furniture",
    "3": "Festival Stages & Entrances",
    "4": "Sculptures",
    "5": "Carvings",
    "6": "Pinecone Jewelry",
    "9": "P2 BURLS",
}


def unquote(val: str):
    if val == "null":
        return None
    try:
        return json.loads(val)
    except json.JSONDecodeError:
        return val.strip('"')


def main():
    html = HTML_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        r'\{id:"([^"]+)",kind:"([^"]+)",scope:"([^"]*)",position:(\d+),storage_path:("(?:[^"\\]|\\.)*"|null),title:("(?:[^"\\]|\\.)*"|null)'
    )
    entries = []
    for m in pattern.finditer(html):
        entries.append(
            {
                "id": m.group(1),
                "kind": m.group(2),
                "scope": m.group(3),
                "position": int(m.group(4)),
                "storage_path": unquote(m.group(5)),
                "title": unquote(m.group(6)),
            }
        )

    # Also grab ordered main images from HTML DOM so we know the display order on the page
    dom_imgs = re.findall(r'src="/api/public/img/([^"?]+)', html)

    hidden_scopes = {e["scope"] for e in entries if e["kind"] == "piece_hidden"}
    hidden_extras = {e["scope"].replace("hidden:", "") for e in entries if e["kind"] == "piece_extra_hidden"}

    pieces = defaultdict(
        lambda: {
            "scope": None,
            "category_id": None,
            "category_name": None,
            "title": None,
            "main_images": [],
            "extra_images": [],
            "dom_order": None,
        }
    )

    for e in entries:
        kind = e["kind"]
        scope = e["scope"]
        if kind in ("piece_main", "piece_extra"):
            if scope in hidden_scopes:
                continue
            if kind == "piece_extra" and e["id"] in hidden_extras:
                continue
            cat_id = scope.split("::")[0] if "::" in scope else None
            p = pieces[scope]
            p["scope"] = scope
            p["category_id"] = cat_id
            p["category_name"] = CATEGORY_NAMES.get(cat_id, f"Category {cat_id}")
            if e["title"] and e["title"].strip():
                p["title"] = e["title"].strip()
            if e["storage_path"]:
                rec = {"id": e["id"], "position": e["position"], "storage_path": e["storage_path"]}
                if kind == "piece_main":
                    p["main_images"].append(rec)
                else:
                    p["extra_images"].append(rec)
        elif kind == "piece_title":
            if scope in pieces or "::" in scope:
                pieces[scope]["title"] = (e["title"] or "").strip() or None

    # Sort images and compute conversion suitability score
    catalog_list = []
    for scope, p in pieces.items():
        if not p["main_images"] and not p["extra_images"]:
            continue
        p["main_images"].sort(key=lambda x: x["position"])
        p["extra_images"].sort(key=lambda x: x["position"])

        all_paths = [x["storage_path"] for x in p["main_images"] + p["extra_images"]]
        for path in all_paths:
            if path in dom_imgs:
                idx = dom_imgs.index(path)
                if p["dom_order"] is None or idx < p["dom_order"]:
                    p["dom_order"] = idx

        has_studio = any("/studio/" in x or "/creamy/" in x or "/nostool/" in x for x in all_paths)
        num_views = len(all_paths)
        cat = p["category_id"]

        # Heuristic suitability for single/multi-image -> 3D conversion
        score = 0
        reasons = []
        if has_studio:
            score += 40
            reasons.append("clean studio/cutout shot")
        if cat in ("1", "4", "5", "9"):
            score += 25
            reasons.append(f"standalone object category ({p['category_name']})")
        elif cat == "2":
            score += 10
            reasons.append("outdoor furniture (may have outdoor bg)")
        elif cat == "6":
            score += 15
            reasons.append("small jewelry piece")
        elif cat == "3":
            score -= 30
            reasons.append("large architectural stage (poor single-image 3D)")

        if num_views >= 2:
            score += min(25, 10 + num_views * 3)
            reasons.append(f"{num_views} total photos/angles")
        else:
            reasons.append("1 photo")

        if p["dom_order"] is not None and p["dom_order"] < 15:
            score += 10
            reasons.append(f"featured near top (#{p['dom_order'] + 1})")

        p["has_studio"] = has_studio
        p["num_views"] = num_views
        p["suitability_score"] = score
        p["suitability_reasons"] = reasons
        catalog_list.append(p)

    catalog_list.sort(key=lambda x: (-x["suitability_score"], x["dom_order"] if x["dom_order"] is not None else 9999))

    OUT_JSON.write_text(json.dumps(catalog_list, indent=2), encoding="utf-8")
    print(f"Wrote {len(catalog_list)} pieces to {OUT_JSON}")

    print("\n--- FIRST PIECE (Mushroom Vine Table) ---")
    for p in catalog_list:
        if any("0d3ade65-dc75-48c9-981d-cbd80c90667c" in x["storage_path"] for x in p["main_images"]):
            print(json.dumps(p, indent=2))

    print("\n--- TOP 15 CANDIDATES FOR 3D CONVERSION ---")
    for i, p in enumerate(catalog_list[:15], 1):
        main_p = p["main_images"][0]["storage_path"] if p["main_images"] else p["extra_images"][0]["storage_path"]
        print(
            f"{i:2d}. [score={p['suitability_score']}] ({p['category_name']}) "
            f"views={p['num_views']} studio={p['has_studio']} dom={p['dom_order']} "
            f"title={p['title']!r} main={main_p}"
        )


if __name__ == "__main__":
    main()
