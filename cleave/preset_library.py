"""Preset library: content-hash index and curation state in a SQLite database.

Curation (favourite, favourite tags, blacklist) is state keyed by a
hash of each preset's contents. Nothing under the preset tree is moved, copied, or deleted.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import os
import sqlite3
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal, Protocol, get_args

SCHEMA_VERSION = 6

CheckReason = Literal[
    "load_error",
    "compile_error",
    "shader_error",
    "missing_texture",
    "too_dark",
    "whiteout",
    "faded",
]
"""A screening test that blacklists what it finds (see ``cleave.preset_screening``)."""

CHECK_REASONS: tuple[CheckReason, ...] = (
    "load_error",
    "compile_error",
    "shader_error",
    "missing_texture",
    "too_dark",
    "whiteout",
    "faded",
)
"""In verdict order: when a preset fails more than one, the first names its mark,
so a fully white preset is a whiteout rather than faded, and a preset whose
broken code or shader leaves it black is a compile or shader error rather than
too dark."""

BlacklistReason = Literal[
    "manual",
    "load_error",
    "compile_error",
    "shader_error",
    "missing_texture",
    "too_dark",
    "whiteout",
    "faded",
]
"""Why a preset is blacklisted: by the user (``manual``) or by screening."""

BLACKLIST_REASON_LABEL: dict[BlacklistReason, str] = {
    "manual": "blacklisted by you",
    "load_error": "load error",
    "compile_error": "compile error",
    "shader_error": "shader error",
    "missing_texture": "missing texture",
    "too_dark": "too dark",
    "whiteout": "whiteout",
    "faded": "faded",
}

BuiltinCollection = Literal[
    "favourites",
    "all_favourites",
    "blacklisted",
    "all_blacklisted",
    "blacklisted_manual",
    "blacklisted_load_error",
    "blacklisted_compile_error",
    "blacklisted_shader_error",
    "blacklisted_missing_texture",
    "blacklisted_too_dark",
    "blacklisted_whiteout",
    "blacklisted_faded",
]
"""``favourites`` is the Favourites folder: it holds ``all_favourites`` and one
collection per tag, and no presets of its own. ``blacklisted`` is one flat
collection in normal editing; preset curation browses it as a folder holding
``all_blacklisted`` and one collection per reason."""

BLACKLIST_REASON_COLLECTION: dict[BlacklistReason, BuiltinCollection] = {
    "manual": "blacklisted_manual",
    "load_error": "blacklisted_load_error",
    "compile_error": "blacklisted_compile_error",
    "shader_error": "blacklisted_shader_error",
    "missing_texture": "blacklisted_missing_texture",
    "too_dark": "blacklisted_too_dark",
    "whiteout": "blacklisted_whiteout",
    "faded": "blacklisted_faded",
}


@dataclass(frozen=True)
class FavouriteTag:
    """The favourites carrying one tag, browsed as a folder inside Favourites."""

    name: str


PresetCollection = BuiltinCollection | FavouriteTag

UTILITY_TAG = "utility"
"""The favourite tag, in any capitals, for equalizers, scopes, and other presets
to place by hand. Generate timeline and the random splash leave them out."""

PRESET_COLLECTIONS: tuple[BuiltinCollection, ...] = (  # the top level
    "favourites",
    "blacklisted",
)

_BUILTIN_LABEL: dict[BuiltinCollection, str] = {
    "favourites": "Favourites",
    "all_favourites": "All favourites",
    "blacklisted": "Blacklisted",
    "all_blacklisted": "All blacklisted",
    "blacklisted_manual": "Blacklisted by you",
    "blacklisted_load_error": "Load errors",
    "blacklisted_compile_error": "Compile errors",
    "blacklisted_shader_error": "Shader errors",
    "blacklisted_missing_texture": "Missing textures",
    "blacklisted_too_dark": "Too dark",
    "blacklisted_whiteout": "Whiteout",
    "blacklisted_faded": "Faded",
}

_COLLECTION_REASON: dict[BuiltinCollection, BlacklistReason] = {
    collection: reason for reason, collection in BLACKLIST_REASON_COLLECTION.items()
}

TAG_NAME_MAX = 40


def collection_config(collection: PresetCollection) -> dict[str, str]:
    """*collection* as saved in a project: ``{"tag": name}`` or ``{"collection": name}``."""
    if isinstance(collection, FavouriteTag):
        return {"tag": collection.name}
    return {"collection": collection}


def collection_from_config(raw: object, where: str) -> PresetCollection:
    """The collection :func:`collection_config` saved; :class:`ValueError` when invalid."""
    if isinstance(raw, dict) and len(raw) == 1:
        ((kind, name),) = raw.items()
        if kind == "tag" and isinstance(name, str) and name.strip():
            return FavouriteTag(name)
        if kind == "collection" and name in get_args(BuiltinCollection):
            return name
    raise ValueError(f"{where} must be a folder, a favourite tag, or a preset collection")


def in_favourites(collection: PresetCollection | None) -> bool:
    """True for a collection inside the Favourites folder: All favourites or a tag."""
    return collection == "all_favourites" or isinstance(collection, FavouriteTag)


def in_blacklisted(collection: PresetCollection | None) -> bool:
    """True for a collection inside the curation Blacklisted folder."""
    return collection == "all_blacklisted" or collection in _COLLECTION_REASON


def collection_label(collection: PresetCollection, *, full: bool = False) -> str:
    """Display name: ``Favourites``, ``All favourites``, or a tag's name.

    *full* names a collection inside Favourites or Blacklisted with its parent,
    such as ``Favourites / a-tier``, for places that show it away from that
    folder.
    """
    name = (
        collection.name
        if isinstance(collection, FavouriteTag)
        else _BUILTIN_LABEL[collection]
    )
    if full and in_favourites(collection):
        return f"{_BUILTIN_LABEL['favourites']} / {name}"
    if full and in_blacklisted(collection):
        return f"{_BUILTIN_LABEL['blacklisted']} / {name}"
    return name


def blacklist_reason_text(reason: BlacklistReason, detail: str = "") -> str:
    """Such as ``load error (shader failed to compile)``."""
    label = BLACKLIST_REASON_LABEL[reason]
    return f"{label} ({detail})" if detail else label


def collection_key(collection: PresetCollection | None) -> str | None:
    """Plain-text identity for signatures and keys: ``favourites`` or ``tag:a-tier``."""
    if isinstance(collection, FavouriteTag):
        return f"tag:{collection.name}"
    return collection


@dataclass(frozen=True)
class FavouriteChoice:
    """Which favourites to clear: by tag, Cleave's, and your own untagged ones.

    A favourite in several of these groups stays while one it is in is left
    out, unless ``shared``.
    """

    tags: frozenset[str]
    """Tags to clear and delete."""
    untagged: bool = False
    """Also the favourites with no tag that are not Cleave's."""
    cleave: bool = False
    """Also Cleave's favourites (:meth:`PresetLibrary.cleave_favourite_count`)."""
    shared: bool = False
    """Also clear a favourite that is in a group left out. Without, it only
    loses the tags in ``tags``."""

    @property
    def empty(self) -> bool:
        return not (self.tags or self.untagged or self.cleave)


def clean_tag_name(text: str) -> str:
    """*text* trimmed, or :class:`ValueError` naming what is wrong with it."""
    name = " ".join(text.split())
    if not name:
        raise ValueError("Enter a name for the tag")
    if len(name) > TAG_NAME_MAX:
        raise ValueError(f"Use at most {TAG_NAME_MAX} characters")
    if "/" in name or "\\" in name:
        raise ValueError("A tag name cannot contain / or \\")
    return name

ProgressCallback = Callable[[int, int], bool]

PRESET_FLAG_MARKERS: tuple[tuple[str, str], ...] = (
    ("[F]", "Favourite"),
    ("[B]", "Blacklisted"),
    ("[L]", "In the preset list"),
)

_MARKER_MEANING: dict[str, str] = dict(PRESET_FLAG_MARKERS)


def marker_tooltip(
    token: str,
    *,
    tags: tuple[str, ...] = (),
    blacklist: tuple[BlacklistReason, str] | None = None,
) -> str | None:
    """Hover text for one marker token from ``PresetLibrary.marker``.

    ``"[F]"``, ``"[B]"``, and ``"[L]"`` name their flag, ``"[F]"`` lists
    the preset's *tags*, and ``"[B]"`` names a check's *blacklist* reason and
    detail. Unknown tokens give None.
    """
    meaning = _MARKER_MEANING.get(token)
    if token == "[F]" and tags:
        return f"{meaning}. Tags: {', '.join(tags)}"
    if token == "[B]" and blacklist is not None and blacklist[0] != "manual":
        return f"{meaning}: {blacklist_reason_text(*blacklist)}"
    return meaning


_SCHEMA = """
CREATE TABLE files (
    path TEXT PRIMARY KEY,
    size INTEGER NOT NULL,
    mtime_ns INTEGER NOT NULL,
    hash TEXT NOT NULL
);
CREATE INDEX files_hash ON files(hash);
CREATE TABLE favourites (hash TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE blacklist (
    hash TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT 'manual',
    detail TEXT NOT NULL DEFAULT ''
);
CREATE TABLE index_state (root TEXT PRIMARY KEY, fingerprint TEXT NOT NULL);
CREATE TABLE tags (name TEXT PRIMARY KEY COLLATE NOCASE);
CREATE TABLE favourite_tags (
    hash TEXT NOT NULL,
    tag TEXT NOT NULL COLLATE NOCASE,
    PRIMARY KEY (hash, tag)
);
CREATE TABLE imported_favourites (hash TEXT PRIMARY KEY);
CREATE TABLE check_exempt (hash TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE check_verdicts (
    hash TEXT NOT NULL,
    check_id TEXT NOT NULL,
    cache_key TEXT NOT NULL,
    passed INTEGER NOT NULL,
    detail TEXT NOT NULL,
    PRIMARY KEY (hash, check_id)
);
"""

class PresetLibraryError(RuntimeError):
    """The preset library database cannot be opened."""


@dataclass(frozen=True)
class CurationEntry:
    """Curation of one preset, keyed by :func:`preset_hash`.

    ``name`` is the file name the preset had when it was curated; matching
    uses ``hash`` only.
    """

    hash: str
    name: str
    favourite: bool = False
    blacklisted: bool = False
    tags: tuple[str, ...] = ()
    """Tag names; only a favourite carries tags."""
    blacklist_reason: BlacklistReason = "manual"
    """Why it is blacklisted; meaningful only while ``blacklisted``."""
    blacklist_detail: str = ""
    check_exempt: bool = False
    """The user restored it from a screening blacklist, so screening skips it."""


@dataclass(frozen=True)
class LibraryOverview:
    """Counts across the indexed library; a preset copied twice counts once."""

    presets: int = 0
    favourites: int = 0
    tagged: int = 0
    """Presets with at least one tag; one with several counts once."""
    tags: dict[str, int] = field(default_factory=dict)
    """Presets per tag, in tag order."""
    blacklisted: dict[BlacklistReason, int] = field(
        default_factory=lambda: {reason: 0 for reason in BLACKLIST_REASON_LABEL}
    )

    @property
    def blacklisted_total(self) -> int:
        return sum(self.blacklisted.values())


@dataclass(frozen=True)
class CheckVerdict:
    """One check's result for one preset.

    ``cache_key`` names the check version, libprojectM build, and thresholds
    the result was made with; a stored verdict counts only while it matches.
    """

    hash: str
    check_id: CheckReason
    cache_key: str
    passed: bool
    detail: str = ""


class PresetCatalog(Protocol):
    """What preset browsing needs: blacklist filtering and virtual collections."""

    def collections(self) -> tuple[PresetCollection, ...]: ...

    def favourite_collections(self) -> tuple[PresetCollection, ...]: ...

    def blacklist_collections(self) -> tuple[PresetCollection, ...]: ...

    def hash_of(self, path: Path) -> str | None: ...

    def is_check_exempt_hash(self, digest: str) -> bool: ...

    def is_utility_hash(self, digest: str) -> bool: ...

    def visible(self, paths: Iterable[Path]) -> tuple[Path, ...]: ...

    def collection_paths(self, collection: PresetCollection) -> tuple[Path, ...]: ...

    def indexed_paths(self) -> tuple[Path, ...]: ...

    def preset_counts_by_dir(self) -> dict[Path, int]: ...


class UnfilteredCatalog:
    """Catalog for headless callers (render, CI): no filter, no collections."""

    def collections(self) -> tuple[PresetCollection, ...]:
        return ()

    def favourite_collections(self) -> tuple[PresetCollection, ...]:
        return ()

    def blacklist_collections(self) -> tuple[PresetCollection, ...]:
        return ()

    def hash_of(self, path: Path) -> str | None:
        try:
            return preset_hash(path)
        except OSError:
            return None

    def is_check_exempt_hash(self, digest: str) -> bool:
        del digest
        return False

    def is_utility_hash(self, digest: str) -> bool:
        del digest
        return False

    def visible(self, paths: Iterable[Path]) -> tuple[Path, ...]:
        return tuple(paths)

    def collection_paths(self, collection: PresetCollection) -> tuple[Path, ...]:
        del collection
        return ()

    def indexed_paths(self) -> tuple[Path, ...]:
        return ()

    def preset_counts_by_dir(self) -> dict[Path, int]:
        return {}


UNFILTERED_CATALOG = UnfilteredCatalog()


def without_utility(paths: Iterable[Path], catalog: PresetCatalog) -> tuple[Path, ...]:
    """*paths* minus the presets tagged :data:`UTILITY_TAG`."""

    def utility(path: Path) -> bool:
        digest = catalog.hash_of(path)
        return digest is not None and catalog.is_utility_hash(digest)

    return tuple(path for path in paths if not utility(path))


def preset_hash(path: Path) -> str:
    """Hash of a preset's bytes with CRLF normalised to LF."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.blake2b(data, digest_size=16).hexdigest()


def _is_milk(name: str) -> bool:
    """``*.milk`` match with the platform's case rule, as ``Path.glob`` uses."""
    return os.path.normcase(name).endswith(".milk")


def scan_milk_files(root: Path) -> list[tuple[str, int, int]]:
    """``(resolved path, size, mtime_ns)`` for every ``*.milk`` under ``root``.

    One ``os.scandir`` pass: directory entries carry the stat on Windows, and
    nothing is resolved except symlinks, so a 100k-file tree walks in well
    under a second. Symlinked directories are followed once each (like
    ``Path.rglob``) and reported under their real path, as ``Path.resolve``
    would.
    """
    out: list[tuple[str, int, int]] = []
    top = os.path.realpath(root)
    seen_dirs = {top}
    stack = [top]
    while stack:
        current = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_dir():
                    real = (
                        os.path.realpath(entry.path) if entry.is_symlink() else entry.path
                    )
                    if real not in seen_dirs:
                        seen_dirs.add(real)
                        stack.append(real)
                    continue
                if not _is_milk(entry.name) or not entry.is_file():
                    continue
                if entry.is_symlink():
                    path = os.path.realpath(entry.path)
                    stat = os.stat(path)
                else:
                    path = entry.path
                    stat = entry.stat()
            except OSError:
                continue
            out.append((path, stat.st_size, stat.st_mtime_ns))
    return out


@dataclass(frozen=True)
class PresetIndex:
    """Result of :func:`build_index`: the indexed root and each file's hash."""

    root: Path
    path_hash: dict[str, str]


def index_fingerprint(root: Path) -> str:
    """Cheap signature of ``root``'s top level: the root and each folder's mtime.

    Adding, removing, or renaming a preset pack (or a file directly in the
    root) changes it. Changes deeper inside a pack do not; Presets > Check for new
    presets picks those up.
    """
    try:
        entries = [(".", os.stat(root).st_mtime_ns)]
        with os.scandir(root) as it:
            for entry in it:
                if entry.is_dir():
                    entries.append((entry.name, entry.stat().st_mtime_ns))
    except OSError:
        return "missing"
    return json.dumps(sorted(entries))


def build_index(
    conn: sqlite3.Connection,
    preset_root: Path,
    on_progress: ProgressCallback | None = None,
) -> PresetIndex | None:
    """Hash every ``*.milk`` under ``preset_root``; rehash only changed files.

    Reads and updates the ``files`` table on *conn*, which may belong to a
    worker thread. Returns None when ``on_progress`` asks to cancel (returns
    False); the table is then untouched.
    """
    root = preset_root.resolve()
    fingerprint = index_fingerprint(root)
    cached: dict[str, tuple[int, int, str]] = {
        row[0]: (row[1], row[2], row[3])
        for row in conn.execute("SELECT path, size, mtime_ns, hash FROM files")
    }
    found = scan_milk_files(root)
    total = len(found)
    path_hash: dict[str, str] = {}
    upserts: list[tuple[str, int, int, str]] = []
    for done, (key, size, mtime_ns) in enumerate(found):
        if on_progress is not None and done % 1000 == 0:
            if not on_progress(done, total):
                return None
        entry = cached.get(key)
        if entry is not None and entry[0] == size and entry[1] == mtime_ns:
            digest = entry[2]
        else:
            try:
                digest = preset_hash(Path(key))
            except OSError:
                continue
            upserts.append((key, size, mtime_ns, digest))
        path_hash[key] = digest
    prefix = os.path.join(str(root), "")
    stale = [
        (key,)
        for key in cached
        if key.startswith(prefix) and key not in path_hash
    ]
    with conn:
        conn.executemany(
            "INSERT OR REPLACE INTO files (path, size, mtime_ns, hash) VALUES (?, ?, ?, ?)",
            upserts,
        )
        conn.executemany("DELETE FROM files WHERE path = ?", stale)
        conn.execute(
            "INSERT OR REPLACE INTO index_state (root, fingerprint) VALUES (?, ?)",
            (str(root), fingerprint),
        )
    if on_progress is not None:
        on_progress(total, total)
    return PresetIndex(root=root, path_hash=path_hash)


_memory_names = itertools.count()


def _known_reason(raw: str) -> BlacklistReason:
    """A stored reason, or ``manual`` for one this build does not know."""
    return raw if raw in BLACKLIST_REASON_LABEL else "manual"  # type: ignore[return-value]


def _is_under(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


class PresetLibrary:
    """Hash index of presets plus favourite / tag / blacklist state.

    ``database_uri`` opens another connection to the same database, for a
    worker thread running :func:`build_index`.
    """

    def __init__(self, conn: sqlite3.Connection, database_uri: str) -> None:
        self._conn = conn
        # The preset browser's listing worker hashes presets missing from the
        # index through this connection; one transaction at a time.
        self._db_lock = threading.RLock()
        self.database_uri = database_uri
        self._root: Path | None = None
        self._path_hash: dict[str, str] = {}
        self._alias_hash: dict[Path, str] = {}
        self._favourites: set[str] = set()
        self._blacklist: set[str] = set()
        self._blacklist_why: dict[str, tuple[BlacklistReason, str]] = {}
        self._check_exempt: set[str] = set()
        self._imported_favourites: frozenset[str] = frozenset()
        self._tags: tuple[str, ...] = ()
        self._tag_members: dict[str, set[str]] = {}
        self.revision = 0
        self._sorted_paths: tuple[Path, ...] = ()
        self._sorted_paths_source: dict[str, str] | None = None
        self._dir_counts: dict[Path, int] = {}
        self._dir_counts_revision = -1
        self._overview = LibraryOverview()
        self._overview_revision = -1
        self._load_curation()

    @classmethod
    def in_memory(cls) -> PresetLibrary:
        """Empty, unpersisted library (offline render and tests)."""
        uri = f"file:cleave-presets-{next(_memory_names)}?mode=memory&cache=shared"
        conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
        conn.executescript(_SCHEMA)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        return cls(conn, uri)

    @classmethod
    def open(cls, db_path: Path) -> PresetLibrary:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        # Serialized SQLite: the preset browser's listing worker reads hashes
        # through this connection while the editor writes curation.
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            has_tables = conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'"
            ).fetchone()[0]
            if has_tables:
                conn.close()
                raise PresetLibraryError(
                    f"preset library {db_path} has no schema version; delete it to rebuild"
                )
            conn.executescript(_SCHEMA)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            conn.commit()
            version = SCHEMA_VERSION
        if version != SCHEMA_VERSION:
            conn.close()
            raise PresetLibraryError(
                f"preset library {db_path} has schema version {version}, "
                f"expected {SCHEMA_VERSION}; delete it to rebuild"
            )
        return cls(conn, f"{db_path.resolve().as_uri()}?mode=rw")

    def close(self) -> None:
        self._conn.close()

    @property
    def root(self) -> Path | None:
        return self._root

    def _load_curation(self) -> None:
        self._favourites = {
            row[0] for row in self._conn.execute("SELECT hash FROM favourites")
        }
        self._blacklist_why = {
            row[0]: (_known_reason(row[1]), row[2])
            for row in self._conn.execute("SELECT hash, reason, detail FROM blacklist")
        }
        self._blacklist = set(self._blacklist_why)
        self._check_exempt = {
            row[0] for row in self._conn.execute("SELECT hash FROM check_exempt")
        }
        self._imported_favourites = frozenset(
            row[0] for row in self._conn.execute("SELECT hash FROM imported_favourites")
        )
        self._tags = tuple(
            sorted(
                (row[0] for row in self._conn.execute("SELECT name FROM tags")),
                key=str.casefold,
            )
        )
        canonical = {name.casefold(): name for name in self._tags}
        self._tag_members = {name: set() for name in self._tags}
        for digest, tag in self._conn.execute("SELECT hash, tag FROM favourite_tags"):
            name = canonical.get(tag.casefold())
            if name is not None:
                self._tag_members[name].add(digest)

    def index(
        self,
        preset_root: Path,
        on_progress: ProgressCallback | None = None,
    ) -> bool:
        """Index ``preset_root`` on this connection (see :func:`build_index`).

        Returns False when ``on_progress`` asks to cancel (returns False).
        """
        built = build_index(self._conn, preset_root, on_progress)
        if built is None:
            return False
        self.adopt(built)
        return True

    def load_index(self, preset_root: Path) -> bool:
        """Use the stored index of ``preset_root`` when its top level is unchanged.

        Returns False, leaving the library as it was, when the root was never
        indexed or :func:`index_fingerprint` differs; call :meth:`index` then.
        """
        root = preset_root.resolve()
        row = self._conn.execute(
            "SELECT fingerprint FROM index_state WHERE root = ?", (str(root),)
        ).fetchone()
        if row is None or row[0] != index_fingerprint(root):
            return False
        prefix = os.path.join(str(root), "")
        path_hash = {
            path: digest
            for path, digest in self._conn.execute("SELECT path, hash FROM files")
            if path.startswith(prefix)
        }
        self.adopt(PresetIndex(root=root, path_hash=path_hash))
        return True

    def adopt(self, index: PresetIndex) -> None:
        """Use *index* (built here or on a worker connection) from now on."""
        self._root = index.root
        self._path_hash = index.path_hash
        self._alias_hash = {}
        self.revision += 1

    def hash_of(self, path: Path) -> str | None:
        """Content hash of ``path``; hashes and caches files outside the index."""
        digest = self._path_hash.get(str(path)) or self._alias_hash.get(path)
        if digest is not None:
            return digest
        resolved = path.resolve()
        digest = self._path_hash.get(str(resolved))
        if digest is not None:
            self._alias_hash[path] = digest
            return digest
        try:
            stat = resolved.stat()
        except OSError:
            return None
        with self._db_lock:
            row = self._conn.execute(
                "SELECT size, mtime_ns, hash FROM files WHERE path = ?",
                (str(resolved),),
            ).fetchone()
            if row is not None and row[0] == stat.st_size and row[1] == stat.st_mtime_ns:
                digest = row[2]
            else:
                try:
                    digest = preset_hash(resolved)
                except OSError:
                    return None
                with self._conn:
                    self._conn.execute(
                        "INSERT OR REPLACE INTO files (path, size, mtime_ns, hash) "
                        "VALUES (?, ?, ?, ?)",
                        (str(resolved), stat.st_size, stat.st_mtime_ns, digest),
                    )
        self._alias_hash[path] = digest
        self._alias_hash[resolved] = digest
        return digest

    def is_favourite(self, path: Path) -> bool:
        return self.hash_of(path) in self._favourites

    def is_blacklisted(self, path: Path) -> bool:
        return self.hash_of(path) in self._blacklist

    def _set_flag(self, table: str, members: set[str], path: Path, on: bool) -> None:
        digest = self.hash_of(path)
        if digest is None:
            return
        with self._db_lock, self._conn:
            if on:
                self._conn.execute(
                    f"INSERT OR REPLACE INTO {table} (hash, name) VALUES (?, ?)",
                    (digest, path.name),
                )
                members.add(digest)
            else:
                self._conn.execute(f"DELETE FROM {table} WHERE hash = ?", (digest,))
                members.discard(digest)
        self.revision += 1

    def set_favourite(self, path: Path, on: bool) -> int:
        """Favourite or unfavourite *path*; returns how many tags that removed."""
        removed = 0
        if not on:
            digest = self.hash_of(path)
            if digest is not None:
                removed = len(self._tags_of_hash(digest))
                with self._db_lock, self._conn:
                    self._conn.execute(
                        "DELETE FROM favourite_tags WHERE hash = ?", (digest,)
                    )
                for members in self._tag_members.values():
                    members.discard(digest)
        self._set_flag("favourites", self._favourites, path, on)
        return removed

    def tags(self) -> tuple[str, ...]:
        """Every tag, sorted by name ignoring case."""
        return self._tags

    def _tags_of_hash(self, digest: str) -> tuple[str, ...]:
        return tuple(name for name in self._tags if digest in self._tag_members[name])

    def tags_of(self, path: Path) -> tuple[str, ...]:
        """Tags on *path*, sorted by name."""
        digest = self.hash_of(path)
        if digest is None:
            return ()
        return self._tags_of_hash(digest)

    def tag_count(self, tag: str) -> int:
        return len(self._tag_members.get(tag, ()))

    def new_tag_name(self, text: str, *, renaming: str | None = None) -> str:
        """*text* as a tag's name; :class:`ValueError` when invalid or taken.

        *renaming* is the tag being renamed, which may keep its name with
        different capital letters.
        """
        name = clean_tag_name(text)
        folded = name.casefold()
        if any(
            existing.casefold() == folded and existing != renaming
            for existing in self._tags
        ):
            raise ValueError(f"There is already a tag named {name}")
        return name

    def rename_tag(self, tag: str, text: str) -> str:
        """Rename *tag* (see :meth:`new_tag_name`); its presets keep it."""
        if tag not in self._tag_members:
            raise ValueError(f"There is no tag named {tag}")
        name = self.new_tag_name(text, renaming=tag)
        if name == tag:
            return name
        with self._db_lock, self._conn:
            self._conn.execute("UPDATE tags SET name = ? WHERE name = ?", (name, tag))
            self._conn.execute(
                "UPDATE favourite_tags SET tag = ? WHERE tag = ?", (name, tag)
            )
        self._tag_members[name] = self._tag_members.pop(tag)
        self._tags = tuple(
            sorted((name if t == tag else t for t in self._tags), key=str.casefold)
        )
        self.revision += 1
        return name

    def delete_tag(self, tag: str) -> int:
        """Delete *tag*; returns how many presets lost it. They stay favourites."""
        members = self._tag_members.pop(tag, None)
        if members is None:
            return 0
        with self._db_lock, self._conn:
            self._conn.execute("DELETE FROM tags WHERE name = ?", (tag,))
            self._conn.execute("DELETE FROM favourite_tags WHERE tag = ?", (tag,))
        self._tags = tuple(t for t in self._tags if t != tag)
        self.revision += 1
        return len(members)

    def untagged_favourite_count(self) -> int:
        return len(self._untagged_favourites())

    def _untagged_favourites(self) -> set[str]:
        return self._favourites.difference(
            self._imported_favourites, *self._tag_members.values()
        )

    def cleave_favourite_count(self) -> int:
        """Favourites on the Cleave list the user imported, theirs before or not."""
        return len(self._favourites & self._imported_favourites)

    def favourites_to_clear(self, choice: FavouriteChoice) -> frozenset[str]:
        """Hashes :meth:`clear_favourites` would unfavourite."""
        going: set[str] = set()
        staying: set[str] = set()
        for name, members in self._tag_members.items():
            (going if name in choice.tags else staying).update(members)
        (going if choice.cleave else staying).update(
            self._favourites & self._imported_favourites
        )
        if not choice.shared:
            going -= staying
        if choice.untagged:
            going |= self._untagged_favourites()
        return frozenset(going)

    def shared_favourite_count(self, choice: FavouriteChoice) -> int:
        """How many favourites are in a group in *choice* and in one left out."""
        going = self.favourites_to_clear(replace(choice, shared=True))
        return len(going - self.favourites_to_clear(replace(choice, shared=False)))

    def clear_favourites(self, choice: FavouriteChoice) -> tuple[int, tuple[str, ...]]:
        """Delete the tags in *choice* and unfavourite their presets.

        Cleave favourites it unfavourites can be imported again; clearing the
        last favourite forgets every import. Returns ``(presets unfavourited,
        tags deleted)``.
        """
        digests = self.favourites_to_clear(choice)
        deleted = tuple(name for name in self._tags if name in choice.tags)
        rows = [(digest,) for digest in digests]
        names = [(name,) for name in deleted]
        with self._db_lock, self._conn:
            self._conn.executemany("DELETE FROM favourites WHERE hash = ?", rows)
            self._conn.executemany("DELETE FROM favourite_tags WHERE hash = ?", rows)
            self._conn.executemany("DELETE FROM favourite_tags WHERE tag = ?", names)
            self._conn.executemany("DELETE FROM tags WHERE name = ?", names)
            if digests == self._favourites:
                self._conn.execute("DELETE FROM imported_favourites")
            else:
                self._conn.executemany(
                    "DELETE FROM imported_favourites WHERE hash = ?", rows
                )
        self._load_curation()
        self.revision += 1
        return len(digests), deleted

    def add_tag(self, text: str) -> str:
        """Create a tag (see :meth:`new_tag_name`) and return its name."""
        name = self.new_tag_name(text)
        with self._db_lock, self._conn:
            self._conn.execute("INSERT INTO tags (name) VALUES (?)", (name,))
        self._tags = tuple(sorted((*self._tags, name), key=str.casefold))
        self._tag_members[name] = set()
        self.revision += 1
        return name

    def set_tagged(self, path: Path, tag: str, on: bool) -> None:
        """Put the tag *tag* on *path*, favouriting it, or take it off."""
        digest = self.hash_of(path)
        if digest is None or tag not in self._tag_members:
            return
        with self._db_lock, self._conn:
            if on:
                self._conn.execute(
                    "INSERT OR REPLACE INTO favourites (hash, name) VALUES (?, ?)",
                    (digest, path.name),
                )
                self._conn.execute(
                    "INSERT OR IGNORE INTO favourite_tags (hash, tag) VALUES (?, ?)",
                    (digest, tag),
                )
                self._favourites.add(digest)
                self._tag_members[tag].add(digest)
            else:
                self._conn.execute(
                    "DELETE FROM favourite_tags WHERE hash = ? AND tag = ?",
                    (digest, tag),
                )
                self._tag_members[tag].discard(digest)
        self.revision += 1

    def set_blacklisted(
        self,
        path: Path,
        on: bool,
        reason: BlacklistReason = "manual",
        detail: str = "",
    ) -> None:
        """Blacklist *path* for *reason*, or take it off the blacklist.

        Taking off a mark a check made exempts the preset from checks; a
        manual mark clears the exemption, since the user has judged it again.
        """
        digest = self.hash_of(path)
        if digest is None:
            return
        with self._db_lock, self._conn:
            if on:
                self._conn.execute(
                    "INSERT OR REPLACE INTO blacklist (hash, name, reason, detail) "
                    "VALUES (?, ?, ?, ?)",
                    (digest, path.name, reason, detail),
                )
                self._blacklist.add(digest)
                self._blacklist_why[digest] = (reason, detail)
                if reason == "manual":
                    self._conn.execute(
                        "DELETE FROM check_exempt WHERE hash = ?", (digest,)
                    )
                    self._check_exempt.discard(digest)
            else:
                previous = self._blacklist_why.pop(digest, None)
                self._conn.execute("DELETE FROM blacklist WHERE hash = ?", (digest,))
                self._blacklist.discard(digest)
                if previous is not None and previous[0] != "manual":
                    self._conn.execute(
                        "INSERT OR REPLACE INTO check_exempt (hash, name) VALUES (?, ?)",
                        (digest, path.name),
                    )
                    self._check_exempt.add(digest)
        self.revision += 1

    def blacklist_counts(self) -> dict[BlacklistReason, int]:
        """How many presets are blacklisted for each reason (every reason listed)."""
        counts: dict[BlacklistReason, int] = {
            reason: 0 for reason in BLACKLIST_REASON_LABEL
        }
        for reason, _detail in self._blacklist_why.values():
            counts[reason] += 1
        return counts

    def check_exempt_count(self) -> int:
        return len(self._check_exempt)

    def clear_blacklists(
        self, reasons: Iterable[BlacklistReason], *, exemptions: bool
    ) -> tuple[int, int]:
        """Take presets blacklisted for any of *reasons* off the blacklist.

        A check reason also forgets that check's stored verdicts, so the next
        check looks at every preset again. *exemptions* forgets which presets
        checks skip, and their verdicts. Returns ``(presets taken off the
        blacklist, exemptions cleared)``.
        """
        chosen = set(reasons)
        digests = [
            digest for digest, why in self._blacklist_why.items() if why[0] in chosen
        ]
        exempt = list(self._check_exempt) if exemptions else []
        with self._db_lock, self._conn:
            self._conn.executemany(
                "DELETE FROM blacklist WHERE hash = ?", [(d,) for d in digests]
            )
            self._conn.executemany(
                "DELETE FROM check_verdicts WHERE check_id = ?",
                [(reason,) for reason in CHECK_REASONS if reason in chosen],
            )
            self._conn.executemany(
                "DELETE FROM check_exempt WHERE hash = ?", [(d,) for d in exempt]
            )
            self._conn.executemany(
                "DELETE FROM check_verdicts WHERE hash = ?", [(d,) for d in exempt]
            )
        for digest in digests:
            self._blacklist.discard(digest)
            self._blacklist_why.pop(digest, None)
        self._check_exempt.difference_update(exempt)
        self.revision += 1
        return len(digests), len(exempt)

    def blacklist_reason(self, path: Path) -> tuple[BlacklistReason, str] | None:
        """``(reason, detail)`` while *path* is blacklisted, else None."""
        digest = self.hash_of(path)
        if digest is None:
            return None
        return self._blacklist_why.get(digest)

    def blacklist_reason_of_hash(self, digest: str) -> tuple[BlacklistReason, str] | None:
        return self._blacklist_why.get(digest)

    def is_check_exempt(self, path: Path) -> bool:
        return self.hash_of(path) in self._check_exempt

    def is_check_exempt_hash(self, digest: str) -> bool:
        return digest in self._check_exempt

    def is_utility_hash(self, digest: str) -> bool:
        return any(
            tag.casefold() == UTILITY_TAG and digest in members
            for tag, members in self._tag_members.items()
        )

    def check_exempt_hashes(self) -> frozenset[str]:
        return frozenset(self._check_exempt)

    def manual_blacklist_hashes(self) -> frozenset[str]:
        return frozenset(
            digest for digest, why in self._blacklist_why.items() if why[0] == "manual"
        )

    def stored_verdicts(
        self, check_id: CheckReason, cache_key: str
    ) -> dict[str, CheckVerdict]:
        """Current verdicts of *check_id*, by hash; other cache keys are stale."""
        with self._db_lock:
            rows = self._conn.execute(
                "SELECT hash, passed, detail FROM check_verdicts "
                "WHERE check_id = ? AND cache_key = ?",
                (check_id, cache_key),
            ).fetchall()
        return {
            digest: CheckVerdict(digest, check_id, cache_key, bool(passed), detail)
            for digest, passed, detail in rows
        }

    def apply_verdicts(
        self, results: Iterable[tuple[CheckVerdict, str]]
    ) -> list[CheckVerdict]:
        """Store each ``(verdict, file name)`` and blacklist what failed.

        A failure blacklists the preset for its check unless it is exempt or
        already blacklisted. A pass takes off a mark the same check made, with
        no exemption. Returns the verdicts that added a blacklist mark.
        """
        blacklisted: list[CheckVerdict] = []
        with self._db_lock, self._conn:
            for verdict, name in results:
                digest = verdict.hash
                self._conn.execute(
                    "INSERT OR REPLACE INTO check_verdicts "
                    "(hash, check_id, cache_key, passed, detail) VALUES (?, ?, ?, ?, ?)",
                    (
                        digest,
                        verdict.check_id,
                        verdict.cache_key,
                        int(verdict.passed),
                        verdict.detail,
                    ),
                )
                current = self._blacklist_why.get(digest)
                if verdict.passed:
                    if current is not None and current[0] == verdict.check_id:
                        self._conn.execute(
                            "DELETE FROM blacklist WHERE hash = ?", (digest,)
                        )
                        self._blacklist_why.pop(digest, None)
                        self._blacklist.discard(digest)
                    continue
                if current is not None or digest in self._check_exempt:
                    continue
                self._conn.execute(
                    "INSERT OR REPLACE INTO blacklist (hash, name, reason, detail) "
                    "VALUES (?, ?, ?, ?)",
                    (digest, name, verdict.check_id, verdict.detail),
                )
                self._blacklist.add(digest)
                self._blacklist_why[digest] = (verdict.check_id, verdict.detail)
                blacklisted.append(verdict)
        self.revision += 1
        return blacklisted

    def curation_entries(self) -> tuple[CurationEntry, ...]:
        """Every curated preset, sorted by name then hash."""
        names: dict[str, str] = {}
        with self._db_lock:
            for table in ("check_exempt", "blacklist", "favourites"):
                for digest, name in self._conn.execute(
                    f"SELECT hash, name FROM {table}"
                ):
                    names[digest] = name
        entries = [
            CurationEntry(
                hash=digest,
                name=name,
                favourite=digest in self._favourites,
                blacklisted=digest in self._blacklist,
                tags=self._tags_of_hash(digest),
                blacklist_reason=self._blacklist_why.get(digest, ("manual", ""))[0],
                blacklist_detail=self._blacklist_why.get(digest, ("manual", ""))[1],
                check_exempt=digest in self._check_exempt,
            )
            for digest, name in names.items()
        ]
        entries.sort(key=lambda entry: (entry.name.casefold(), entry.hash))
        return tuple(entries)

    def check_verdicts(self) -> tuple[CheckVerdict, ...]:
        """Every stored check result, current or stale, sorted by check then hash."""
        with self._db_lock:
            rows = self._conn.execute(
                "SELECT hash, check_id, cache_key, passed, detail FROM check_verdicts "
                "ORDER BY check_id, hash"
            ).fetchall()
        return tuple(
            CheckVerdict(digest, check_id, key, bool(passed), detail)
            for digest, check_id, key, passed, detail in rows
        )

    def indexed_hashes(self) -> frozenset[str]:
        """Hashes of the presets in the current index."""
        return frozenset(self._path_hash.values())

    def imported_favourites(self) -> frozenset[str]:
        """Hashes of the Cleave favourites imported so far, whether or not they
        are still favourites (see ``cleave.shipped_favourites``)."""
        return self._imported_favourites

    def apply_curation(
        self,
        entries: Iterable[CurationEntry],
        *,
        tags: Iterable[str] = (),
        verdicts: Iterable[CheckVerdict] = (),
        imported_favourites: Iterable[str] = (),
        replace: bool,
    ) -> None:
        """Write *entries*, the tag names *tags*, the check *verdicts*, and the
        *imported_favourites* hashes in one transaction.

        *replace* clears every favourite, tag, blacklist mark, check
        exemption, stored check result, and imported favourite record first. Otherwise flags and tags are
        added (never cleared), a tag matches an existing one ignoring case, and
        an entry's blacklist reason and a verdict replace the preset's current
        ones. Verdicts never add or remove blacklist marks
        here: the entries carry those.
        """
        favourites: list[tuple[str, str]] = []
        blacklist: list[tuple[str, str, str, str]] = []
        exempt: list[tuple[str, str]] = []
        tag_names: dict[str, str] = {}
        memberships: list[tuple[str, str]] = []
        for name in tags:
            tag_names.setdefault(name.casefold(), name)
        for entry in entries:
            for name in entry.tags:
                tag_names.setdefault(name.casefold(), name)
                memberships.append((entry.hash, name))
            if entry.favourite or entry.tags:
                favourites.append((entry.hash, entry.name))
            if entry.blacklisted:
                blacklist.append(
                    (entry.hash, entry.name, entry.blacklist_reason, entry.blacklist_detail)
                )
            if entry.check_exempt:
                exempt.append((entry.hash, entry.name))
        with self._db_lock, self._conn:
            if replace:
                for table in (
                    "favourites",
                    "blacklist",
                    "check_exempt",
                    "tags",
                    "favourite_tags",
                    "check_verdicts",
                    "imported_favourites",
                ):
                    self._conn.execute(f"DELETE FROM {table}")
            self._conn.executemany(
                "INSERT OR IGNORE INTO tags (name) VALUES (?)",
                [(name,) for name in tag_names.values()],
            )
            self._conn.executemany(
                "INSERT OR IGNORE INTO favourite_tags (hash, tag) VALUES (?, ?)",
                memberships,
            )
            self._conn.executemany(
                "INSERT OR REPLACE INTO favourites (hash, name) VALUES (?, ?)",
                favourites,
            )
            self._conn.executemany(
                "INSERT OR REPLACE INTO blacklist (hash, name, reason, detail) "
                "VALUES (?, ?, ?, ?)",
                blacklist,
            )
            self._conn.executemany(
                "INSERT OR REPLACE INTO check_exempt (hash, name) VALUES (?, ?)",
                exempt,
            )
            self._conn.executemany(
                "INSERT OR IGNORE INTO imported_favourites (hash) VALUES (?)",
                [(digest,) for digest in imported_favourites],
            )
            self._conn.executemany(
                "INSERT OR REPLACE INTO check_verdicts "
                "(hash, check_id, cache_key, passed, detail) VALUES (?, ?, ?, ?, ?)",
                [
                    (v.hash, v.check_id, v.cache_key, int(v.passed), v.detail)
                    for v in verdicts
                ],
            )
        self._load_curation()
        self.revision += 1

    def _in_collection(self, digest: str, collection: PresetCollection) -> bool:
        if isinstance(collection, FavouriteTag):
            return digest in self._tag_members.get(collection.name, ())
        if collection == "all_favourites":
            return digest in self._favourites
        if collection == "favourites":
            return False
        if collection in ("blacklisted", "all_blacklisted"):
            return digest in self._blacklist
        why = self._blacklist_why.get(digest)
        return why is not None and why[0] == _COLLECTION_REASON[collection]

    def collections(self) -> tuple[PresetCollection, ...]:
        """Collections offered beside top-level preset folders."""
        return PRESET_COLLECTIONS

    def tag_collections(self) -> tuple[FavouriteTag, ...]:
        """One collection per tag, sorted by name."""
        return tuple(FavouriteTag(name) for name in self._tags)

    def favourite_collections(self) -> tuple[PresetCollection, ...]:
        """What the Favourites folder holds: All favourites, then each tag."""
        return ("all_favourites", *self.tag_collections())

    def blacklist_collections(self) -> tuple[PresetCollection, ...]:
        """What the curation Blacklisted folder holds: All blacklisted, by you,
        then one collection per check."""
        return (
            "all_blacklisted",
            *(BLACKLIST_REASON_COLLECTION[reason] for reason in ("manual", *CHECK_REASONS)),
        )

    def collection_paths(self, collection: PresetCollection) -> tuple[Path, ...]:
        """Indexed files in ``collection``, one path per hash, sorted by path."""
        members = sorted(
            (Path(key), digest)
            for key, digest in self._path_hash.items()
            if self._in_collection(digest, collection)
        )
        seen: set[str] = set()
        out: list[Path] = []
        for path, digest in members:
            if digest in seen:
                continue
            if self._root is not None and not _is_under(path, self._root):
                continue
            if not path.is_file():
                continue
            seen.add(digest)
            out.append(path)
        return tuple(out)

    def visible(self, paths: Iterable[Path]) -> tuple[Path, ...]:
        """``paths`` without blacklisted presets."""
        if not self._blacklist:
            return tuple(paths)
        return tuple(p for p in paths if self.hash_of(p) not in self._blacklist)

    def indexed_paths(self) -> tuple[Path, ...]:
        """Every indexed preset, sorted by path; empty before the first index."""
        if self._sorted_paths_source is not self._path_hash:
            self._sorted_paths = tuple(Path(key) for key in sorted(self._path_hash))
            self._sorted_paths_source = self._path_hash
        return self._sorted_paths

    def preset_counts_by_dir(self) -> dict[Path, int]:
        """Visible presets at or below each indexed folder, up to the root."""
        if self._dir_counts_revision != self.revision:
            counts: dict[Path, int] = {}
            root = self._root
            for path in self.indexed_paths():
                if self._path_hash.get(str(path)) in self._blacklist:
                    continue
                folder = path.parent
                while True:
                    counts[folder] = counts.get(folder, 0) + 1
                    if folder == root or folder.parent == folder:
                        break
                    folder = folder.parent
            self._dir_counts = counts
            self._dir_counts_revision = self.revision
        return self._dir_counts

    def overview(self) -> LibraryOverview:
        """Preset, favourite, tagged, and blacklist counts for the indexed library."""
        if self._overview_revision != self.revision:
            hashes = set(self._path_hash.values())
            blacklisted: dict[BlacklistReason, int] = {
                reason: 0 for reason in BLACKLIST_REASON_LABEL
            }
            for digest in hashes & self._blacklist:
                reason, _detail = self._blacklist_why.get(digest, ("manual", ""))
                blacklisted[reason] += 1
            self._overview = LibraryOverview(
                presets=len(hashes),
                favourites=len(hashes & self._favourites),
                tagged=len(hashes.intersection(set().union(*self._tag_members.values()))),
                tags={name: len(hashes & self._tag_members[name]) for name in self._tags},
                blacklisted=blacklisted,
            )
            self._overview_revision = self.revision
        return self._overview

    def marker(self, path: Path, *, in_preset_list: bool = False) -> str:
        """Panel marker such as ``" [F] [L]"``; empty when uncurated.

        *in_preset_list* adds ``[L]``: the layer's preset list holds this preset.
        """
        digest = self.hash_of(path)
        parts: list[str] = []
        if digest is not None and digest in self._favourites:
            parts.append("[F]")
        if digest is not None and digest in self._blacklist:
            parts.append("[B]")
        if in_preset_list:
            parts.append("[L]")
        if not parts:
            return ""
        return " " + " ".join(parts)
