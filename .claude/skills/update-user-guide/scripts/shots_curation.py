"""Preset curation mode, stepping a few presets. About 30 s.

Run on an unchanged project: with unsaved changes, curation mode asks to save
first. Pick the best of curation0-3 and copy it to out/curation.png.
"""
import sys; sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import *

STEPS = setup(60.0) + [("call", run("presets.curation_mode")), ("wait", 240), ("call", clear_toast), ("wait", 10)]
for i in range(4):
    STEPS += [("key", "right"), ("wait", 90), ("shot", f"curation{i}")]
