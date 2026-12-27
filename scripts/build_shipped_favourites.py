"""Compare or write Cleave's shipped favourites from your own preset library.

Reads the favourites and tags in ``cleave.db`` (never writes to it) and compares
them with ``assets/preset-screening/cleave-favourites.json``, which users import
from Presets > Import Cleave favourites. Left out, and listed:

- presets blacklisted in the library or in Cleave's default blacklist
- presets not in a pack Cleave offers to download, which users would not have

    python scripts/build_shipped_favourites.py [--db PATH]            # report only
    python scripts/build_shipped_favourites.py [--db PATH] --write    # update the list

See ``.claude/skills/ship-favourites/SKILL.md``.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from cleave.default_blacklist import default_blacklist  # noqa: E402
from cleave.paths import library_db_path  # noqa: E402
from cleave.preset_curation import Curation, read_backup, write_backup  # noqa: E402
from cleave.preset_library import CurationEntry  # noqa: E402
from cleave.shipped_favourites import SHIPPED_FAVOURITES_NAME  # noqa: E402
from cleave.starter_packs import STARTER_PACKS  # noqa: E402

LIST_PATH = REPO / "assets" / "preset-screening" / SHIPPED_FAVOURITES_NAME
PACK_FOLDERS = frozenset(
    pack.dest_name for pack in STARTER_PACKS if pack.dest_parent_key == "presets"
)
# Dev builds of 0.6.0 put this on every imported favourite. It is not the author's.
IMPORT_TAG = "Cleave picks"


@dataclass(frozen=True)
class LibraryFavourites:
    """The favourites to ship, and the names of the ones left out."""

    curation: Curation
    blacklisted: tuple[str, ...]
    not_in_a_pack: tuple[str, ...]


def pack_hashes(conn: sqlite3.Connection) -> frozenset[str]:
    """Hashes of the indexed presets in a pack Cleave offers to download."""
    return frozenset(
        digest
        for path, digest in conn.execute("SELECT path, hash FROM files")
        if PACK_FOLDERS.intersection(re.split(r"[\\/]", path))
    )


def library_favourites(db: Path, known_bad: frozenset[str]) -> LibraryFavourites:
    """What *db* would ship, skipping its blacklist and *known_bad*."""
    conn = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)
    try:
        favourites = conn.execute("SELECT hash, name FROM favourites").fetchall()
        tag_rows = conn.execute("SELECT hash, tag FROM favourite_tags").fetchall()
        blacklist = {row[0] for row in conn.execute("SELECT hash FROM blacklist")}
        in_packs = pack_hashes(conn)
    finally:
        conn.close()
    tags: dict[str, list[str]] = {}
    for digest, tag in tag_rows:
        if tag != IMPORT_TAG:
            tags.setdefault(digest, []).append(tag)
    entries, bad, loose = [], [], []
    for digest, name in sorted(favourites, key=lambda row: (row[1].casefold(), row[0])):
        if digest in blacklist or digest in known_bad:
            bad.append(name)
        elif digest not in in_packs:
            loose.append(name)
        else:
            own = tuple(sorted(tags.get(digest, ()), key=str.casefold))
            entries.append(CurationEntry(digest, name, favourite=True, tags=own))
    names = {tag for entry in entries for tag in entry.tags}
    return LibraryFavourites(
        curation=Curation(tuple(entries), tags=tuple(sorted(names, key=str.casefold))),
        blacklisted=tuple(bad),
        not_in_a_pack=tuple(loose),
    )


def _section(title: str, lines: list[str]) -> list[str]:
    return [f"{title}: {len(lines):,}", *(f"  {line}" for line in lines)]


def _with_tags(entry: CurationEntry) -> str:
    return f"{entry.name} [{', '.join(entry.tags)}]"


def report(shipped: Curation, found: LibraryFavourites) -> tuple[str, bool]:
    """What writing the list would change, and whether it changes anything."""
    old = {entry.hash: entry for entry in shipped.entries}
    new = {entry.hash: entry for entry in found.curation.entries}
    added = [_with_tags(entry) for digest, entry in new.items() if digest not in old]
    removed = [_with_tags(entry) for digest, entry in old.items() if digest not in new]
    retagged = [
        f"{entry.name}: {', '.join(old[digest].tags)} -> {', '.join(entry.tags)}"
        for digest, entry in new.items()
        if digest in old and set(old[digest].tags) != set(entry.tags)
    ]
    counts = {
        tag: sum(tag in entry.tags for entry in new.values()) for tag in found.curation.tags
    }
    lines = [
        f"Shipped now: {len(old):,}. From your library: {len(new):,}.",
        "Tags: " + (", ".join(f"{tag} {n:,}" for tag, n in counts.items()) or "none"),
        *_section("Added", added),
        *_section("Removed", removed),
        *_section("Retagged", retagged),
        *_section("Left out, blacklisted", list(found.blacklisted)),
        *_section("Left out, not in a downloadable pack", list(found.not_in_a_pack)),
    ]
    return "\n".join(lines), bool(added or removed or retagged)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=library_db_path(), help="cleave.db to read")
    parser.add_argument("--write", action="store_true", help="update the shipped list")
    args = parser.parse_args()
    if not args.db.is_file():
        print(f"No preset library at {args.db}", file=sys.stderr)
        return 1
    shipped = read_backup(LIST_PATH) if LIST_PATH.exists() else Curation(entries=())
    found = library_favourites(args.db, default_blacklist())
    text, changed = report(shipped, found)
    print(text)
    if not changed:
        print("Up to date.")
    elif not args.write:
        print("Nothing written. Run again with --write to update the list.")
    elif not found.curation.entries:
        print("No favourites to ship, so the list was left alone.", file=sys.stderr)
        return 1
    else:
        LIST_PATH.unlink(missing_ok=True)
        write_backup(found.curation, LIST_PATH)
        print(f"Wrote {LIST_PATH.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
