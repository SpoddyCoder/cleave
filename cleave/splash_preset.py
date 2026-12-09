"""The preset the animated splash plays: Cleave's own, or a random one from the user's packs.

Cleave's own (:func:`default_splash_preset`) ships in ``assets/splash/`` and
plays while the user has no packs, so a first start still has one.

Favourites win when there are any. Blacklisted presets never play: the user's
own blacklist plus a bundled one (``assets/splash-blacklist.txt``), so a first
run before any screening still avoids presets known to fail. A preset the user
has exempted from the checks may still play.
"""

from __future__ import annotations

import random
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path

from cleave.paths import default_preset_root, library_db_path, resource_dir
from cleave.preset_library import (
    PresetLibrary,
    PresetLibraryError,
    preset_hash,
    scan_milk_files,
)
from cleave.user_config import load_user_config

BLACKLIST_NAME = "splash-blacklist.txt"
DEFAULT_PRESET_NAME = (
    "cope + flexi - mother-of-whirl [mr understatement] - if is a language.milk"
)
# Presets hashed before giving up when the library has no current index.
_UNINDEXED_TRIES = 50


def default_splash_preset() -> Path:
    """The preset that comes with Cleave, kept under its pack name for the corner label."""
    return resource_dir() / "assets" / "splash" / DEFAULT_PRESET_NAME


def bundled_blacklist(path: Path | None = None) -> frozenset[str]:
    """Hashes in the bundled splash blacklist; empty when the file is missing."""
    source = path or resource_dir() / "assets" / BLACKLIST_NAME
    try:
        text = source.read_text(encoding="utf-8")
    except OSError:
        return frozenset()
    return frozenset(
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )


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
    bundled = bundled_blacklist() if blacklist is None else blacklist
    rng = rng or random.Random()
    db = db_path or library_db_path()
    library: PresetLibrary | None = None
    try:
        if db.is_file():
            library = PresetLibrary.open(db)
        if library is not None and library.load_index(root):
            return _pick_indexed(library, bundled, rng)
        return _pick_unindexed(root, library, bundled, rng)
    except (OSError, sqlite3.Error, PresetLibraryError):
        return None
    finally:
        if library is not None:
            library.close()


def _blocked(
    digest: str, library: PresetLibrary | None, bundled: frozenset[str]
) -> bool:
    if library is None:
        return digest in bundled
    if library.blacklist_reason_of_hash(digest) is not None:
        return True
    return digest in bundled and not library.is_check_exempt_hash(digest)


def _pick_indexed(
    library: PresetLibrary, bundled: frozenset[str], rng: random.Random
) -> Path | None:
    playable: list[Path] = []
    favourites: list[Path] = []
    for path in library.indexed_paths():
        digest = library.hash_of(path)
        if digest is None or _blocked(digest, library, bundled):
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
    bundled: frozenset[str],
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
        if not _blocked(digest, library, bundled):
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
