---
name: ship-favourites
description: >-
  Update the favourite presets Cleave ships for users to import (Presets >
  Import Cleave favourites) from the user's own preset library: compare the
  favourites and tags in their cleave.db with the shipped list, show what would
  be added, removed, or retagged, and write the list once they approve. Use
  when asked to ship, upload, publish, or refresh the author's favourites, or
  to add newly curated presets to the ones that come with Cleave. Suggests a
  commit message. Does not commit.
---

# Ship favourites

The shipped list is [assets/preset-screening/cleave-favourites.json](../../../assets/preset-screening/cleave-favourites.json): preset hashes, names, and tags, never the presets themselves. [scripts/build_shipped_favourites.py](../../../scripts/build_shipped_favourites.py) builds it from `cleave.db`, which it opens read-only. The import is [cleave/shipped_favourites.py](../../../cleave/shipped_favourites.py).

Python is `/home/fernpa/anaconda3/envs/cleave/bin/python`.

## 1. Report

```bash
/home/fernpa/anaconda3/envs/cleave/bin/python scripts/build_shipped_favourites.py
```

It reads the library in this machine's data folder. If the user curates elsewhere (the Windows app keeps its library in `Documents/Cleave/cleave.db`), pass that file with `--db`. If the report says `Up to date.`, tell the user and stop.

## 2. Ask before writing

Show the user, and wait for a yes:

- how many are added, removed, and retagged, with the names (all of them when there are 30 or fewer, otherwise the count per tag and a sample)
- the tag names that would ship. Users see them, so point out any that is new or looks private
- what was left out and why: blacklisted, or not in a pack Cleave offers to download

A big **Removed** count usually means the wrong library. Ask before going on.

What users get, if they ask:

- New importers get the whole list as it stands.
- Users who imported before are offered only presets they have not imported. Presets removed from the list stay in their favourites, and changed tags do not reach them.

## 3. Write

Run the same command with `--write`, then:

```bash
/home/fernpa/anaconda3/envs/cleave/bin/python tests/run_unit_tests.py -k "shipped_favourites"
```

## 4. Changelog

Under `## [Unreleased]` in [CHANGELOG.md](../../../CHANGELOG.md):

- If Unreleased already has a bullet about the shipped favourites, update its count.
- Otherwise add one under `### Added`, such as: ``**Presets > Import Cleave favourites** has 40 more presets, 293 in all. If you have imported them before, importing again adds just the new ones.``
- Only removals or retags: one bullet under `### Changed` saying what new importers get.

If the list now draws on a different set of packs, fix the pack names in the dialog help (`cleave/viz/shipped_favourites_controls.py`), the row help (`cleave/viz/row_specs/settings.py`), and the user guide's "Importing Cleave's favourites".

## 5. Hand off

Say what shipped and suggest a commit message, such as `Ship 40 more favourite presets`. Do not commit unless the user asks.
