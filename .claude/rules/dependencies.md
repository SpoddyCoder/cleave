---
description: Pin every new third-party import so the Windows freeze bundles it
paths:
  - "cleave/**/*.py"
  - "requirements*.txt"
  - "packaging/cleave.spec"
globs:
  - "cleave/**/*.py"
  - "requirements*.txt"
  - "packaging/cleave.spec"
alwaysApply: false
---

# Dependencies

A package that is installed in the dev env is not necessarily in the Windows freeze. The freeze venv installs only [requirements-freeze.txt](../../requirements-freeze.txt), the CPU torch file, and the analyse pins. It never installs `requirements.txt`, and [packaging/cleave.spec](../../packaging/cleave.spec) excludes matplotlib.

When code in `cleave/` imports a third-party package that is not already pinned:

- **Pin it directly.** Add it to [requirements.txt](../../requirements.txt) at the version in the dev env. Never rely on a package arriving through another one: Pillow came only through matplotlib, and the frozen editor crashed on launch.
- **Editor, play, or render code:** pin the same version in `requirements-freeze.txt` too, and add it to the shared-pins list in [docs/dev/releases/dependency-updates.md](../../docs/dev/releases/dependency-updates.md).
- **Analyse-only code:** also add it to the analyse `pip install` line in each place `dependency-updates.md` lists.
- **Imports PyInstaller cannot see** (`importlib`, pickle, plugins) go in `EXTRA_HIDDENIMPORTS` in the spec. Packages that carry native libraries or data files go in `COLLECT_PACKAGES`.

The freeze CI smoke test runs only `--version` and `--help`, so it will not catch a missing package. Check these lists by hand.
