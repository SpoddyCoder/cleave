"""Write Cleave's shipped blacklists from the author's fully screened library.

One curation backup per screening test, ``assets/preset-screening/default-<test>.json``:
every preset that test failed, blacklisted with that test as the reason and its
detail, plus every stored result for that test (passes included), so importing a
file also counts as having run that test on those presets.

``default-picked-by-hand.json`` holds the presets blacklisted by hand, leaving out
any that are not in a pack Cleave offers to download.

Then rewrites ``default-blacklist.txt`` (the splash, new-project, and Generate
picks skip it) as every preset those files blacklist, leaving out the lists that
are only there to import (``IMPORT_ONLY_CHECKS``), so the two never drift apart.

Run it on a machine whose ``cleave.db`` has screened the whole library with every
test, at the libprojectM build Cleave ships:

    python scripts/build_default_blacklists.py [--db PATH]

``--picked-only`` rewrites just the hand-picked list and ``default-blacklist.txt``,
and needs no screening results. ``--text-only`` rebuilds just
``default-blacklist.txt`` from the JSON files already in the repo.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from build_shipped_favourites import pack_hashes  # noqa: E402
from cleave.paths import library_db_path  # noqa: E402
from cleave.default_blacklist import (  # noqa: E402
    BLACKLIST_NAME,
    HAND_PICKED,
    IMPORT_ONLY_CHECKS,
    default_list_name,
    load_default_lists,
)
from cleave.preset_curation import (  # noqa: E402
    Curation,
    count_curation,
    write_backup,
)
from cleave.preset_library import CurationEntry, PresetLibrary  # noqa: E402
from cleave.preset_screening.checks import CHECK_LABEL, SCREENING_ORDER  # noqa: E402

OUT_DIR = REPO / "assets" / "preset-screening"

TEXT_HEADER = (
    "# The default blacklist: presets known to fail, skipped by the splash and new-project preset\n"
    "# picks. Content hashes (cleave.preset_library.preset_hash), one per line. "
    "Merged with the user's own blacklist.\n"
)


def write_text_blacklist() -> None:
    """Rewrite ``default-blacklist.txt`` from the shipped ``default-*.json`` lists."""
    hashes: set[str] = set()
    for check, curation in load_default_lists(OUT_DIR).items():
        if check not in IMPORT_ONLY_CHECKS:
            hashes.update(entry.hash for entry in curation.entries if entry.blacklisted)
    dest = OUT_DIR / BLACKLIST_NAME
    dest.write_text(TEXT_HEADER + "".join(f"{h}\n" for h in sorted(hashes)), encoding="utf-8")
    print(f"{dest.name}: {len(hashes):,} presets")


def write_hand_picked(library: PresetLibrary, in_packs: frozenset[str]) -> None:
    """Rewrite the hand-picked list from the presets *library* blacklists by hand,
    keeping only the ones among *in_packs*."""
    picked, loose = [], []
    for entry in library.curation_entries():
        if entry.blacklisted and entry.blacklist_reason == HAND_PICKED:
            (picked if entry.hash in in_packs else loose).append(entry)
    entries = tuple(
        CurationEntry(entry.hash, entry.name, favourite=False, blacklisted=True)
        for entry in sorted(picked, key=lambda entry: (entry.name.casefold(), entry.hash))
    )
    dest = OUT_DIR / default_list_name(HAND_PICKED)
    dest.unlink(missing_ok=True)
    write_backup(Curation(entries=entries), dest)
    print(f"{dest.name}: {len(entries):,} presets")
    for entry in loose:
        print(f"  left out, not in a downloadable pack: {entry.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=None, help="cleave.db to read")
    parser.add_argument(
        "--text-only",
        action="store_true",
        help="only rebuild default-blacklist.txt from the JSON files in the repo",
    )
    parser.add_argument(
        "--picked-only",
        action="store_true",
        help="only rewrite the hand-picked list and default-blacklist.txt",
    )
    args = parser.parse_args()
    if args.text_only:
        write_text_blacklist()
        return 0
    db = args.db or library_db_path()
    library = PresetLibrary.open(db)
    conn = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)
    in_packs = pack_hashes(conn)
    conn.close()
    write_hand_picked(library, in_packs)
    if args.picked_only:
        write_text_blacklist()
        return 0
    names = {entry.hash: entry.name for entry in library.curation_entries()}
    verdicts = library.check_verdicts()
    for check in SCREENING_ORDER:
        results = tuple(v for v in verdicts if v.check_id == check)
        if not results:
            print(f"{CHECK_LABEL[check]}: no results, skipped", file=sys.stderr)
            continue
        entries = tuple(
            sorted(
                (
                    CurationEntry(
                        hash=v.hash,
                        name=names.get(v.hash, v.hash),
                        favourite=False,
                        blacklisted=True,
                        tags=(),
                        blacklist_reason=check,
                        blacklist_detail=v.detail,
                        check_exempt=False,
                    )
                    for v in results
                    if not v.passed
                ),
                key=lambda entry: (entry.name.casefold(), entry.hash),
            )
        )
        curation = Curation(entries=entries, results=results)
        dest = OUT_DIR / default_list_name(check)
        dest.unlink(missing_ok=True)
        write_backup(curation, dest)
        print(f"{dest.name}: {count_curation(curation).summary()}")
    write_text_blacklist()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
