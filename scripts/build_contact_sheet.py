#!/usr/bin/env python3
"""Download previews for top 3D-conversion candidates and build a labeled contact sheet."""

import json
import urllib.request
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path("/Users/jero/tommy-wood-of-a-kind")
CATALOG = json.loads((ROOT / "catalog" / "catalog.json").read_text())
PREV_DIR = ROOT / "catalog" / "previews"
PREV_DIR.mkdir(parents=True, exist_ok=True)


def main():
    picks = []
    seen = set()

    # Include piece #1 first, then top studio pieces across Indoor, Sculptures, Carvings, P2 BURLS, Jewelry
    by_cat_counts = {}
    cat_limits = {"1": 7, "4": 3, "5": 3, "9": 2, "6": 1}

    # First ensure piece #1 (dom_order == 0) is first
    for p in CATALOG:
        if p.get("dom_order") == 0:
            main_p = p["main_images"][0]["storage_path"]
            picks.append((p, main_p))
            seen.add(main_p)
            by_cat_counts[p["category_id"]] = 1
            break

    for p in CATALOG:
        cat = p["category_id"]
        if cat not in cat_limits:
            continue
        if by_cat_counts.get(cat, 0) >= cat_limits[cat]:
            continue
        main_p = p["main_images"][0]["storage_path"] if p["main_images"] else p["extra_images"][0]["storage_path"]
        if main_p in seen:
            continue
        seen.add(main_p)
        picks.append((p, main_p))
        by_cat_counts[cat] = by_cat_counts.get(cat, 0) + 1
        if len(picks) >= 16:
            break

    manifest = []
    thumbs = []
    for idx, (p, main_p) in enumerate(picks, 1):
        url = f"https://woodofakind.com/api/public/img/{main_p}?w=480&q=85"
        out = PREV_DIR / f"{idx:02d}_cat{p['category_id']}_v{p['num_views']}.jpg"
        if not out.exists():
            urllib.request.urlretrieve(url, out)
        label = f"#{idx:02d} {p['category_name']} ({p['num_views']}v)"
        if p["title"]:
            label += f" - {p['title']}"
        manifest.append(
            {
                "index": idx,
                "category": p["category_name"],
                "title": p["title"],
                "num_views": p["num_views"],
                "has_studio": p["has_studio"],
                "score": p["suitability_score"],
                "scope": p["scope"],
                "main_path": main_p,
                "preview": str(out),
            }
        )
        thumbs.append((label, out))

    (ROOT / "catalog" / "candidates_manifest.json").write_text(json.dumps(manifest, indent=2))

    # Build 4x4 contact sheet
    cols, rows = 4, (len(thumbs) + 3) // 4
    cell_w, cell_h, hdr_h = 340, 340, 28
    sheet = Image.new("RGB", (cols * cell_w, rows * (cell_h + hdr_h)), (245, 243, 238))
    draw = ImageDraw.Draw(sheet)

    for i, (label, path) in enumerate(thumbs):
        r, c = divmod(i, cols)
        x0, y0 = c * cell_w, r * (cell_h + hdr_h)
        im = Image.open(path).convert("RGB")
        im.thumbnail((cell_w - 16, cell_h - 16))
        px = x0 + (cell_w - im.width) // 2
        py = y0 + hdr_h + (cell_h - im.height) // 2
        sheet.paste(im, (px, py))
        draw.rectangle([x0, y0, x0 + cell_w - 1, y0 + hdr_h - 1], fill=(50, 35, 22))
        draw.text((x0 + 8, y0 + 7), label[:42], fill=(250, 246, 240))

    sheet_path = ROOT / "catalog" / "candidates_sheet.png"
    sheet.save(sheet_path)
    print(f"Saved contact sheet ({len(thumbs)} items) -> {sheet_path}")
    for m in manifest:
        print(f"#{m['index']:02d} [{m['category']}] views={m['num_views']} studio={m['has_studio']} title={m['title']} path={m['main_path']}")


if __name__ == "__main__":
    main()
