#!/usr/bin/env bash
# Make an isolated capture workspace: a copy of one project and a clean config.
#
# Usage: setup_capture.sh <work dir> [project-slug]
#
# Presets, textures, models, and themes are symlinked from the real data
# folder; the project's YAML is copied, so captures never touch the user's
# project. The config keeps first-run steps done and the user's preferences,
# but drops panel sizes, sides, theme, and UI scale so shots show the
# defaults, sets an 1800 x 1080 window, and turns off the animated splash.
set -euo pipefail

WORK=${1:?work dir}
SLUG=${2:-buttercup-24}
SRC=${CLEAVE_SOURCE_DATA:-$HOME/.local/share/cleave}
PY=/home/fernpa/anaconda3/envs/cleave/bin/python
P=$SRC/projects/$SLUG
D=$WORK/data/projects/$SLUG

[ -d "$P" ] || { echo "no project $P" >&2; exit 1; }
mkdir -p "$D" "$WORK/config/cleave" "$WORK/out"
for d in presets textures models themes; do
  [ -e "$SRC/$d" ] && ln -sfn "$SRC/$d" "$WORK/data/$d"
done
cp "$SRC"/cleave.db "$WORK/data/"
ln -sfn "$P/stems" "$D/stems"
for f in "$P"/*.wav "$P"/*.mp3 "$P"/*.flac "$P"/*.m4a "$P"/*.ogg; do
  [ -e "$f" ] && ln -sfn "$f" "$D/$(basename "$f")"
done
cp "$P/project.yaml" "$P/cleave-viz.yaml" "$P/signals.json" "$D/"
mkdir -p "$D/renders" "$D/captures"
for d in presets textures; do
  [ -d "$P/$d" ] && cp -r "$P/$d" "$D/"
done

"$PY" - "$HOME/.config/cleave/config.yaml" "$WORK/config/cleave/config.yaml" <<'EOF'
import sys
import yaml

src, dst = sys.argv[1:]
cfg = yaml.safe_load(open(src)) or {}
editor = cfg.setdefault("editor", {})
for key in ("inspector_width", "help_width", "navigator_height", "timeline_height",
            "navigator_side", "help_side", "theme", "ui_scale"):
    editor.pop(key, None)
editor["animated_splash"] = False
editor["crash_log"] = False
editor["hold_splash"] = False
cfg.setdefault("first_run", {}).update(
    welcome_done=True, latency_setup_done=True, preview_quality_detected=True)
cfg["window"] = {"width": 1800, "height": 1080, "maximised": False}
yaml.safe_dump(cfg, open(dst, "w"), sort_keys=False)
EOF
echo "capture workspace ready: $WORK ($SLUG)"
