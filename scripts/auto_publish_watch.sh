#!/usr/bin/env bash
set -euo pipefail

ROOT="/Users/jero/tommy-wood-of-a-kind"
VENV_PY="/Users/jero/Documents/Solomon-spruce-pilot/tools/trellis2-mlx/.venv/bin/python"
cd "$ROOT"

echo "[auto-publish] Watching $ROOT/docs/models for new GLBs (target: 12)..."

while true; do
  COUNT=$(ls -1 docs/models/*.glb 2>/dev/null | wc -l | tr -d ' ')
  UNTRACKED=$(git status --porcelain docs/models/ docs/pieces.json | wc -l | tr -d ' ')
  if [[ "$UNTRACKED" -gt 0 ]]; then
    "$VENV_PY" "$ROOT/scripts/build_site_manifest.py"
    git add docs/models/ docs/pieces.json
    if ! git diff --cached --quiet; then
      git commit -m "Progressive publish: ${COUNT}/12 interactive 3D models live"
      git push origin main
      gh api -X POST repos/JeromyJSmith/wood-of-a-kind-3d/pages/builds >/dev/null 2>&1 || true
      echo "[auto-publish] Pushed ${COUNT}/12 models live to GitHub Pages!"
    fi
  fi
  if [[ "$COUNT" -ge 12 ]]; then
    echo "[auto-publish] All 12/12 models published. Exiting cleanly."
    exit 0
  fi
  sleep 25
done
