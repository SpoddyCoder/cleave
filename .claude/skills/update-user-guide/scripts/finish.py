"""Crop captures into docs/user-guide/images and badge the overview.

Usage: CAPTURE_DIR=<work dir> python finish.py

Edit CROPS when a shot is added or the layout moves: each guide image maps
to (capture name, crop box or None for the full window). BADGES are the
numbered circles on editor-overview.png that "Finding your way around"
refers to (1 menu bar, 2 transport, 3 navigator, 4 inspector, 5 preview,
6 help column, 7 timeline strip); keep them on empty space.
"""

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WORK = Path(os.environ["CAPTURE_DIR"])
OUT = WORK / "out"
DEST = Path(__file__).resolve().parents[4] / "docs" / "user-guide" / "images"
FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)

CROPS = {
    "editor-overview": ("overview", None),
    "menu-bar": ("menu_project", (0, 0, 900, 240)),
    "help-follows-focus": ("help_focus", None),
    "help-in-dialog": ("gen_dialog", (444, 80, 1800, 1080)),
    "cleave-effects": ("effects", None),
    "preset-browser": ("browser", None),
    "preset-list-menu": ("preset_list_menu", None),
    "randomize-presets": ("randomize_dialog", (420, 200, 1212, 882)),
    "preset-curation": ("curation", None),
    "screen-presets": ("screen_dialog", (492, 80, 1800, 880)),
    "timeline-clip-menu": ("clip_menu", (0, 450, 1800, 1080)),
    "song-markers": ("song_markers", None),
    "mixer": ("mixer", (600, 448, 1800, 1080)),
    "overlay-card": ("overlay_card", None),
    "placement-handles": ("placement_drag", (0, 380, 1200, 980)),
    "preview-menu": ("preview_menu", (0, 300, 700, 760)),
    "render-dialog": ("render_dialog", (680, 80, 1800, 800)),
}
BADGES = [(1, 620, 20), (2, 1380, 20), (3, 950, 200), (4, 850, 700), (5, 300, 160), (6, 1745, 60), (7, 1528, 918)]


def badge(im: Image.Image) -> None:
    d = ImageDraw.Draw(im)
    r = 19
    for n, x, y in BADGES:
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 214, 0), outline=(0, 0, 0), width=2)
        d.text((x, y), str(n), font=FONT, fill=(0, 0, 0), anchor="mm")


for name, (src, box) in CROPS.items():
    path = OUT / f"{src}.png"
    if not path.exists():
        print("missing", path.name, "for", name)
        continue
    im = Image.open(path).convert("RGB")
    if box:
        im = im.crop(box)
    if name == "editor-overview":
        badge(im)
    im.save(DEST / f"{name}.png", optimize=True)
    print(name, im.size)
