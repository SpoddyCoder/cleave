"""The preset the animated splash plays: Cleave's own, or a random one from the user's packs.

Cleave's own (:func:`default_splash_preset`) ships in ``assets/splash/`` and
plays while the user has no packs, so a first start still has one.

Favourites win when there are any. Blacklisted presets never play: the user's
own blacklist plus the default one (:mod:`cleave.default_blacklist`). Nor do
presets tagged utility, such as equalizers and scopes.
"""

from __future__ import annotations

import random
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path

from cleave.default_blacklist import default_blacklist, is_blocked
from cleave.paths import default_preset_root, library_db_path, resource_dir
from cleave.preset_library import (
    PresetLibrary,
    PresetLibraryError,
    preset_hash,
    scan_milk_files,
)
from cleave.user_config import load_user_config

DEFAULT_PRESET_NAME = "Phat_shifter - Angel4 (Jelly 5-55).milk"
# Presets hashed before giving up when the library has no current index.
_UNINDEXED_TRIES = 50


def default_splash_preset() -> Path:
    """The preset that comes with Cleave, kept under its pack name for the corner label."""
    return resource_dir() / "assets" / "splash" / DEFAULT_PRESET_NAME


def saved_preset_root() -> Path:
    """The preset folder from the user config, else the default one."""
    try:
        root = load_user_config().preset_root
    except (OSError, ValueError):
        root = None
    return root or default_preset_root()


def pick_splash_preset(
    preset_root: Path | None = None,
    db_path: Path | None = None,
    *,
    blacklist: frozenset[str] | None = None,
    rng: random.Random | None = None,
) -> Path | None:
    """A random playable preset under the preset folder, or None when there is none."""
    root = preset_root or saved_preset_root()
    if not root.is_dir():
        return None
    defaults = default_blacklist() if blacklist is None else blacklist
    rng = rng or random.Random()
    db = db_path or library_db_path()
    library: PresetLibrary | None = None
    try:
        if db.is_file():
            library = PresetLibrary.open(db)
        if library is not None and library.load_index(root):
            return _pick_indexed(library, defaults, rng)
        return _pick_unindexed(root, library, defaults, rng)
    except (OSError, sqlite3.Error, PresetLibraryError):
        return None
    finally:
        if library is not None:
            library.close()


def _never_plays(
    digest: str, library: PresetLibrary | None, defaults: frozenset[str]
) -> bool:
    return is_blocked(digest, library, defaults) or (
        library is not None and library.is_utility_hash(digest)
    )


def _pick_indexed(
    library: PresetLibrary, defaults: frozenset[str], rng: random.Random
) -> Path | None:
    playable: list[Path] = []
    favourites: list[Path] = []
    for path in library.indexed_paths():
        digest = library.hash_of(path)
        if digest is None or _never_plays(digest, library, defaults):
            continue
        playable.append(path)
        if library.is_favourite(path):
            favourites.append(path)
    for pool in (favourites, playable):
        rng.shuffle(pool)
        for path in pool:
            if path.is_file():
                return path
    return None


def _pick_unindexed(
    root: Path,
    library: PresetLibrary | None,
    defaults: frozenset[str],
    rng: random.Random,
) -> Path | None:
    """Without a current index, hash a few random files and take the first playable one."""
    found = [Path(entry[0]) for entry in scan_milk_files(root)]
    rng.shuffle(found)
    for path in found[:_UNINDEXED_TRIES]:
        try:
            digest = preset_hash(path)
        except OSError:
            continue
        if not _never_plays(digest, library, defaults):
            return path
    return None


class SplashPick:
    """:func:`pick_splash_preset` running on a worker thread."""

    def __init__(self, choose: Callable[[], Path | None] = pick_splash_preset) -> None:
        self._preset: Path | None = None
        self._done = threading.Event()
        threading.Thread(
            target=self._run, args=(choose,), name="splash-preset", daemon=True
        ).start()

    def _run(self, choose: Callable[[], Path | None]) -> None:
        try:
            self._preset = choose()
        finally:
            self._done.set()

    @property
    def ready(self) -> bool:
        return self._done.is_set()

    @property
    def preset(self) -> Path | None:
        """The chosen preset once :attr:`ready`; None when the packs have none to play."""
        return self._preset
