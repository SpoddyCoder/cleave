"""Tile captures into contact sheets to review several shots in one image.

Usage: CAPTURE_DIR=<work dir> python sheet.py <glob> [<glob> ...]
Writes out/sheet<N>.png, four half-size captures per sheet.
"""
import os
import sys
from pathlib import Path

from PIL import Image

out = Path(os.environ["CAPTURE_DIR"]) / "out"
files = sorted({f for g in sys.argv[1:] for f in out.glob(g) if not f.name.startswith("sheet")})
for n, k in enumerate(range(0, len(files), 4)):
    sheet = Image.new("RGB", (1800, 1080))
    for i, f in enumerate(files[k:k + 4]):
        sheet.paste(Image.open(f).convert("RGB").resize((900, 540)), ((i % 2) * 900, (i // 2) * 540))
    sheet.save(out / f"sheet{n}.png")
    print(out / f"sheet{n}.png", [f.stem for f in files[k:k + 4]])
