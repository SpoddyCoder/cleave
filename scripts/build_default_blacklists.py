"""Write Cleave's shipped per-test blacklists from a fully screened library.

One curation backup per screening test, ``assets/preset-screening/default-<test>.json``:
every preset that test failed, blacklisted with that test as the reason and its
detail, plus every stored result for that test (passes included), so importing a
file also counts as having run that test on those presets.

Then rewrites ``default-blacklist.txt`` (the splash and new-project picks skip
it) as every preset those files blacklist, so the two never drift apart.

Run it on a machine whose ``cleave.db`` has screened the whole library with every
test, at the libprojectM build Cleave ships:

    python scripts/build_default_blacklists.py [--db PATH]

``--text-only`` rebuilds just ``default-blacklist.txt`` from the JSON files
already in the repo.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from cleave.paths import library_db_path  # noqa: E402
from cleave.default_blacklist import BLACKLIST_NAME  # noqa: E402
from cleave.preset_curation import (  # noqa: E402
    Curation,
    count_curation,
    read_backup,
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


def file_name(check: str) -> str:
    """Such as ``default-missing-textures.json`` for ``missing_texture``."""
    return f"default-{CHECK_LABEL[check].lower().replace(' ', '-')}.json"


def write_text_blacklist() -> None:
    """Rewrite ``default-blacklist.txt`` from every shipped ``default-*.json``."""
    hashes: set[str] = set()
    for path in sorted(OUT_DIR.glob("default-*.json")):
        hashes.update(entry.hash for entry in read_backup(path).entries if entry.blacklisted)
    dest = OUT_DIR / BLACKLIST_NAME
    dest.write_text(TEXT_HEADER + "".join(f"{h}\n" for h in sorted(hashes)), encoding="utf-8")
    print(f"{dest.name}: {len(hashes):,} presets")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=None, help="cleave.db to read")
    parser.add_argument(
        "--text-only",
        action="store_true",
        help="only rebuild default-blacklist.txt from the JSON files in the repo",
    )
    args = parser.parse_args()
    if args.text_only:
        write_text_blacklist()
        return 0
    library = PresetLibrary.open(args.db or library_db_path())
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
                        role=None,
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
        dest = OUT_DIR / file_name(check)
        dest.unlink(missing_ok=True)
        write_backup(curation, dest)
        print(f"{dest.name}: {count_curation(curation).summary()}")
    write_text_blacklist()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
