#!/usr/bin/env bash
# Make an isolated capture workspace: two projects of one song, and a clean config.
# "buttercup" is a full mix project made fresh from the song, which most shots
# use; the other has the stems of the project named, for the stem shots.
#
# Usage: setup_capture.sh <work dir> [project-slug]
#
# Presets, textures, models, and themes are symlinked from the real data
# folder; the stems are linked and everything else is copied or made new, so
# captures never touch the user's project. The config keeps first-run steps done
# and the user's preferences, but drops panel sizes, sides, navigator choices, theme, and UI scale so shots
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
cp "$P/project.yaml" "$P/signals.json" "$D/"
mkdir -p "$D/renders" "$D/captures"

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
# The stem project starts as a new one does, from the template: four visualizers in
# a split screen, each following its stem. The user's own layers are left out.
(cd "$(dirname "$0")/../../../.." && "$PY" - "$D" <<'EOF'
import sys
from pathlib import Path

from cleave.separate import _create_viz_config

_create_viz_config(Path(sys.argv[1]), 4, None)
EOF
)
# Both projects get the same song markers.
cat > "$WORK/markers.py" <<'EOF'
"""Mark up the song in the project.yaml given."""
import sys
import yaml

path = sys.argv[1]
data = yaml.safe_load(open(path))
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
yaml.safe_dump(data, open(path, "w"), sort_keys=False)
EOF
# The full mix project, as the editor makes one. A real copy of the song: a link
# would open the stem project it came from.
SONG=$(find "$P" -maxdepth 1 -name '*.wav' -o -maxdepth 1 -name '*.mp3' -o -maxdepth 1 -name '*.flac' \
  -o -maxdepth 1 -name '*.m4a' -o -maxdepth 1 -name '*.ogg' | head -1)
mkdir -p "$WORK/song"
cp "$SONG" "$WORK/song/buttercup.${SONG##*.}"
CLEAVE_DATA=$WORK/data XDG_CONFIG_HOME=$WORK/config \
  "$PY" -m cleave separate "$WORK/song/buttercup.${SONG##*.}" --stems 0
for project in "$D" "$WORK/data/projects/buttercup"; do
  "$PY" "$WORK/markers.py" "$project/project.yaml"
done
# A second copy under a name with no project, for shot_new_project.py.
cp "$WORK/song/buttercup.${SONG##*.}" "$WORK/song/new-song.${SONG##*.}"
echo "capture workspace ready: $WORK (buttercup, and $SLUG for the stem shots)"
