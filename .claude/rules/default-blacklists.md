---
description: Keep default-blacklist.txt in step with the shipped per-test default-*.json blacklists
paths:
  - "assets/preset-screening/**"
  - "scripts/build_default_blacklists.py"
globs:
  - "assets/preset-screening/**"
  - "scripts/build_default_blacklists.py"
alwaysApply: false
---

# Default blacklists

`assets/preset-screening/default-<test>.json` are the shipped per-test blacklists, one curation backup per screening test. `assets/preset-screening/default-blacklist.txt` (read by `cleave/default_blacklist.py` for the splash and new-project preset picks) is every preset any of them blacklists.

- **Rebuild them together.** Whenever any `default-*.json` changes, regenerate `default-blacklist.txt` in the same change so it is the union of their blacklisted hashes. Never edit either by hand.
- **Use the script.** `/home/fernpa/anaconda3/envs/cleave/bin/python scripts/build_default_blacklists.py [--db PATH]` writes all seven JSON files and the text file from a fully screened `cleave.db`. To rebuild only the text file from the JSON already in the repo, pass `--text-only`.
