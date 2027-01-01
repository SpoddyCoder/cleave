#!/usr/bin/env bash
# Make an isolated capture workspace: a copy of one project and a clean config.
#
# Usage: setup_capture.sh <work dir> [project-slug]
#
# Presets, textures, models, and themes are symlinked from the real data
# folder; the project's YAML is copied, so captures never touch the user's
# project. The config keeps first-run steps done and the user's preferences,
# but drops panel sizes, sides, navigator choices, theme, and UI scale so shots
# show the defaults, sets an 1800 x 1080 window, and turns off the animated splash.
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
# Favourites and tags are the user's own: without them the browser shows the
# packs, and Generate timeline picks from the whole library, as on a new install.
"$PY" - "$WORK/data/cleave.db" <<'EOF'
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as db:
    for table in ("favourite_tags", "tags", "favourites"):
        db.execute(f"DELETE FROM {table}")
EOF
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
            "navigator_side", "help_side", "navigator_sections", "navigator_expand_click",
            "preview_quality", "theme", "ui_scale"):
    editor.pop(key, None)
editor["show_fps"] = False
editor["animated_splash"] = False
editor["crash_log"] = False
editor["hold_splash"] = False
cfg.setdefault("first_run", {}).update(
    welcome_done=True, latency_setup_done=True, preview_quality_detected=True)
cfg["window"] = {"width": 1800, "height": 1080, "maximised": False}
yaml.safe_dump(cfg, open(dst, "w"), sort_keys=False)
EOF
# The guide shows a stack of the four stems, each following its stem until a
# script generates a timeline, and a marked-up song, whatever state the project
# was left in.
# Only the copy changes.
"$PY" - "$D/project.yaml" "$D/cleave-viz.yaml" <<'EOF'
import sys
import yaml

project, viz = sys.argv[1:]
data = yaml.safe_load(open(viz))
data["render"]["layout"]["mode"] = "stack"
data.setdefault("mixer", {})["audio_line"] = False
data["layers"] = [layer for layer in data["layers"] if layer.get("stem") != "full_mix"]
visualizers = sorted(
    (layer for layer in data["layers"] if layer["type"] == "visualizer"), key=lambda layer: layer["id"])
# In slot order, and after the text and the Post-FX line: VIZ 1 to 4 are layer_1 to layer_4.
data["layers"] = [layer for layer in data["layers"] if layer["type"] != "visualizer"] + visualizers
for layer, opacity in zip(visualizers, (0.5, 0.6, 0.7, 1.0)):
    layer["opacity"] = opacity
    layer["follow_stem"] = True
    for key in ("baseline", "cues", "in_split", "placed", "placement", "preset_folder", "name", "colour", "effects"):
        layer.pop(key, None)
    layer.update(enabled=True, locked=False, blend_mode="colour",
                 preset="presets-milkdrop-original/Geiss - Inkblot.milk")
    # A timer plays the list the same way on every run; projectM does not.
    layer.update(preset_switching="on", preset_switching_trigger="timer")
# The credits as a new project has them, near enough.
for layer in data["layers"]:
    if layer["type"] == "text" and layer["clips"]:
        layer["clips"][0].update(start=5.0, end=35.0)
        for clip in layer["clips"]:
            clip["look"]["animation"]["duration"] = 0.8
yaml.safe_dump(data, open(viz, "w"), sort_keys=False)
data = yaml.safe_load(open(project))
data["song-markers"] = [
    {"time": time, "type": kind, "intensity": intensity}
    for time, kind, intensity in (
        (0.0, "intro", "calm"),
        (38.5, "verse", "normal"),
        (77.0, "build", "normal"),
        (96.2, "chorus", "intense"),
        (134.7, "verse", "normal"),
        (173.2, "build", "intense"),
        (192.4, "drop", "very intense"),
        (211.7, "breakdown", "calm"),
        (240.5, "outro", "calm"),
    )
]
yaml.safe_dump(data, open(project, "w"), sort_keys=False)
EOF
echo "capture workspace ready: $WORK ($SLUG)"
