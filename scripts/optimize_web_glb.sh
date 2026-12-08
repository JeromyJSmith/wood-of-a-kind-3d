#!/usr/bin/env bash
set -euo pipefail

# Optimize a clean master GLB for fast web delivery (<model-viewer> / Three.js)
# Preserves original master; outputs Draco + WebP (1024px) GLB and validates it.
# Usage: optimize_web_glb.sh <input.glb> <output.web.glb> [tex_size=1024]

IN="$1"
OUT="$2"
TEX_SIZE="${3:-1024}"

if [[ ! -f "$IN" ]]; then
  echo "Input not found: $IN" >&2
  exit 1
fi

OUT_DIR="$(dirname "$OUT")"
BASE="$(basename "$OUT" .glb)"
WORK_DIR="$OUT_DIR/.opt_${BASE}"
mkdir -p "$WORK_DIR"

trap 'rm -rf "$WORK_DIR"' EXIT

npx -y @gltf-transform/cli dedup "$IN" "$WORK_DIR/s1.glb" >/dev/null
npx -y @gltf-transform/cli prune "$WORK_DIR/s1.glb" "$WORK_DIR/s2.glb" >/dev/null
npx -y @gltf-transform/cli weld "$WORK_DIR/s2.glb" "$WORK_DIR/s3.glb" >/dev/null
npx -y @gltf-transform/cli resize "$WORK_DIR/s3.glb" "$WORK_DIR/s4.glb" --width "$TEX_SIZE" --height "$TEX_SIZE" >/dev/null
npx -y @gltf-transform/cli webp "$WORK_DIR/s4.glb" "$WORK_DIR/s5.glb" --quality 86 >/dev/null
npx -y @gltf-transform/cli draco "$WORK_DIR/s5.glb" "$OUT" --method edgebreaker >/dev/null

BEFORE=$(stat -f%z "$IN")
AFTER=$(stat -f%z "$OUT")
PCT=$(python3 -c "print(f'{(1 - $AFTER / $BEFORE) * 100:.1f}%')")
echo "Optimized: $(basename "$IN") ($((BEFORE/1024)) KB) -> $(basename "$OUT") ($((AFTER/1024)) KB, -${PCT})"
npx -y @gltf-transform/cli validate "$OUT" | grep -E "error|warning|No errors" || true
