---
name: cut-release
description: >-
  Prepare Cleave's next versioned GitHub Release from Unreleased changelog
  notes: drop the .dev0 suffix from cleave.__version__, date a Keep a
  Changelog section, draft its summary and highlights (the GitHub Release
  body), leave empty Added/Changed/Fixed headings, fix doc drift,
  and move finished plans to docs/dev/plans-completed/. Use when asked to cut
  a release, ship the next full release, or move Unreleased into a dated
  X.Y.Z section. Suggests a commit message. Does not commit, tag, or publish
  the cut; once the user has pushed it, offers to start the next version's
  pre-release branch.
---

# Cut a release

Prepare the tree for the next `vX.Y.Z` tag. Product SOP (tag, CI, freeze): [docs/dev/releases/README.md](../../../docs/dev/releases/README.md). Stance: [AGENTS.md](../../../AGENTS.md).

Copy this checklist and tick it as you go:

```
Cut progress:
- [ ] Choose X.Y.Z
- [ ] Changelog + version
- [ ] Shipped favourites up to date
- [ ] Summary + highlights (draft for the user to edit)
- [ ] Docs drift + completed plans
- [ ] Tests + release-notes preview
- [ ] Suggest commit message (do not commit)
- [ ] After the user pushes: offer the next pre-release branch
```

## Hard stops

Do **not** `git commit`, `git tag`, `git push`, or `gh release create` for the cut. Leave that to the user after review. The only commit this skill makes is the next branch's version bump in section 6, and only after the user says yes.

Do **not** bump `cleave.__version__` or add a dated changelog section unless this skill is the task (user asked to cut / ship / version a release).

Do **not** launch the editor or run a Windows freeze.

If `[Unreleased]` has no bullets, stop and say there is nothing to ship.

## 1. Choose the version

Single source of truth: `cleave.__version__` in [cleave/__init__.py](../../../cleave/__init__.py). On a pre-release branch it is the target with a dev suffix, such as `0.5.0.dev0`; the cut drops the suffix. Tags are `vX.Y.Z` and must match. [pyproject.toml](../../../pyproject.toml) is `{attr = "cleave.__version__"}`; [packaging/windows/cleave.iss](../../../packaging/windows/cleave.iss) gets `AppVersion` and `FileVersion` from [cleave/build_version.py](../../../cleave/build_version.py) at freeze time. Do not hardcode the version in those files.

The target is already in `__version__` (`0.5.0.dev0` ships as `0.5.0`), and the pre-release branch is usually named after it. Use it unless the user named another version. If Unreleased has only `Fixed` bullets and the target is a minor bump, point out that a patch (`0.4.1`) would also fit and ask which; pre-1.0, breaking changes are allowed on minor bumps.

State the chosen version in the handoff. Date is today's `YYYY-MM-DD`.

Cut on the pre-release branch, not on `main`: `main` only receives the finished cut by merge. If HEAD is `main`, say so and ask which pre-release branch holds the work.

## 2. Changelog and version

[CHANGELOG.md](../../../CHANGELOG.md) is Keep a Changelog. It keeps every bullet. The GitHub Release body is short: the dated section's summary and highlights, then a link to the full section in CHANGELOG.md at the tag, built by `scripts/changelog_section.py --release-notes` ([scripts/changelog_section.py](../../../scripts/changelog_section.py)). The in-app update dialog shows the summary sentence as its one-line description of the release.

1. Move every Unreleased bullet into a new `## [X.Y.Z] - YYYY-MM-DD` block, keeping `### Added` / `Changed` / `Fixed` / `Removed` that have bullets. Drop empty groups from the dated section.
2. Keep bullet wording. You may collapse extra blank lines inside a group. Do not add, drop, or rewrite the bullets during the cut; the summary below is the only new text. Do not edit older dated sections.
3. Set `__version__` in `cleave/__init__.py` to `X.Y.Z` (drop the `.dev0` suffix).
4. Run `scripts/version_badge.py`. With no dev suffix and `vX.Y.Z` not yet tagged, it sets the README badge to the release (`vX.Y.Z`), which is what the cut commit and `main` must show.
5. Do not edit [LICENSE](../../../LICENSE). It is Apache License 2.0 with Commons Clause and is not versioned per release.
6. Leave this empty Unreleased block (headings present, no bullets). Omit `### Removed` unless the user asks:

```markdown
## [Unreleased]

### Added

### Changed

### Fixed
```

7. Update the link refs at the bottom. Keep the existing GitHub org/repo from those lines:

```markdown
[unreleased]: https://github.com/ORG/REPO/compare/vX.Y.Z...HEAD
[X.Y.Z]: https://github.com/ORG/REPO/releases/tag/vX.Y.Z
[0.1.0]: https://github.com/ORG/REPO/releases/tag/v0.1.0
```

`[unreleased]` must compare from the new tag, not the previous one.

### Summary and highlights

Write the release's pitch between the dated heading and its first `### ` group, then hand it to the user to edit in the handoff. Read the whole dated section first, and compare it with the previous release's section so a highlight never claims something that shipped before.

```markdown
## [X.Y.Z] - YYYY-MM-DD

One sentence naming the release's biggest changes, in plain words.

- **Feature or area.** What it lets you do, in a sentence or two.
- ...

### Added
```

- **Summary sentence:** one line, at most 140 characters (`SUMMARY_MAX_CHARS` in [cleave/update_check.py](../../../cleave/update_check.py)), since the update dialog shows it as the release's description and cuts anything longer. Lead with what a user can now do, not with fixes or internals.
- **Highlights:** five to eight bullets, most important first, grouping related bullets into one area (Mixer, timeline, presets, rendering). End-user language and ASCII, per [documentation-style](../../rules/documentation-style.md); bold the feature or menu path, as the bullets do. Leave out fixes unless one is the headline, and leave out CLI-only and dev-tool items.
- A patch release with only fixes still gets a summary sentence; one or two highlight bullets, or none, is fine.
- `test_changelog_has_section_for_current_version` fails on a release `__version__` whose section has no summary, and `changelog_section.py --release-notes` refuses one, so the release workflow cannot publish without it.

### Shipped favourites

Run `scripts/build_shipped_favourites.py` (it only reports). If it lists anything added, removed, or retagged, tell the user what has changed since the list last shipped and ask whether to ship it in this release, with the `ship-favourites` skill ([.claude/skills/ship-favourites/SKILL.md](../ship-favourites/SKILL.md)), before going on. Skip this when the machine has no `cleave.db`, and say so.

## 3. Documentation

Style: [documentation-style](../../rules/documentation-style.md). Living references stay in `docs/dev/`.

Tree:

- [docs/user-guide/](../../../docs/user-guide/) - end-user pages
- [docs/dev/](../../../docs/dev/) - living development notes, todos, roadmap
- [docs/dev/plans/](../../../docs/dev/plans/) - outstanding plans
- [docs/dev/plans-completed/](../../../docs/dev/plans-completed/) - shipped plans

### Drift

Read Unreleased (now the dated section) and check these for "until a tag", "next tagged release", "source-only", "no `__version__` bump", or "testers use Actions artifacts until then":

- [README.md](../../../README.md) (Releases / Windows zip)
- [docs/dev/releases/README.md](../../../docs/dev/releases/README.md) (lead and release procedure)
- [docs/dev/todos.md](../../../docs/dev/todos.md)
- [docs/dev/releases/windows-freeze.md](../../../docs/dev/releases/windows-freeze.md) only if a user-facing sentence is now wrong

After the first tag that attaches the Windows zip and setup exe, README should describe those as Release assets, not as "the next tag will attach them". `v0.1.0` staying source-only is historical and can remain.

Leave `docs/dev/todos.md` items that are still open. Strike or remove only work this cut actually shipped, and only when the todo would otherwise claim it is still outstanding.

### Completed plans

Live design plans sit in `docs/dev/plans/`. Living references never move out of `docs/dev/`: `releases/` (`README.md`, `windows-freeze.md`, `dependency-updates.md`), `roadmap.md`, `todos.md`, `projectm-api-coverage.md`.

Move a plan to `docs/dev/plans-completed/` only when remaining work is shipped **or** explicitly parked in `todos.md` / `roadmap.md`. Mixed plans: extract shipped slices to `plans-completed/`; leave outstanding slices in `plans/`.

`docs/dev/plans-completed/` is ignored by Cursor (`.cursorignore`) and read-denied in `.claude/settings.json`. Do not read it; `git mv` into it with Bash:

```bash
git mv docs/dev/plans/<plan>.md docs/dev/plans-completed/<plan>.md
```

Then:

- In the moved file, sibling links that were `../foo.md` (living `docs/dev/` files) stay. Links to repo-root paths (`../../../cleave/...`) stay. Links to other outstanding plans become `../plans/<plan>.md`.
- In live docs, rules, and README, retarget inbound links to `docs/dev/plans-completed/<plan>.md`.
- Do not rewrite the moved plan's design content.

### Other docs hygiene

- Changelog bullets that describe current product behaviour should match README (picker, Windows zip/installer, CUDA extra, data dirs). Fix README if it lags; do not invent features.
- Check the released section against [docs/user-guide/README.md](../../../docs/user-guide/README.md) too: every Added feature has a home in the guide, and no Changed or Removed bullet leaves a stale menu path, key, or label there. Fix the guide if it lags, and list any screenshot in `docs/user-guide/images/` that no longer matches the UI.
- Do not add a changelog bullet for this cut (docs/refactors/tests stay out per project-context).
- Do not bump anything in `.claude/rules/` except inbound plan links you broke by `git mv`.

## 4. Health checks

Repo Python: `/home/fernpa/anaconda3/envs/cleave/bin/python`.

```bash
/home/fernpa/anaconda3/envs/cleave/bin/python tests/run_unit_tests.py -k "changelog_section or test_version"
/home/fernpa/anaconda3/envs/cleave/bin/python scripts/changelog_section.py --release-notes X.Y.Z
```

The release notes must print the summary sentence, the highlights, and a `Full list of changes` link to `blob/vX.Y.Z/CHANGELOG.md#` and the section's anchor, and nothing from the `### ` groups. `test_changelog_has_section_for_current_version` fails if a release `__version__` has no dated section.

Also:

- `git status` / `git diff`: only intended files. Warn on unrelated dirty files; do not revert them.
- Confirm you did not edit `pyproject.toml` version, hardcode `AppVersion` in `cleave.iss`, or edit [LICENSE](../../../LICENSE).

Useful, still in-tree only:

- If Unreleased mixed several milestones, do not split versions unless the user asked. One dated section for this cut.
- If README still tells testers to grab 5-day Actions artifacts *instead of* a Release, fix that once this tag will attach the zip.
- Do not refresh requirement pins or freeze sidecars unless the user asked; note them in the handoff if they look stale, and point to [docs/dev/releases/dependency-updates.md](../../../docs/dev/releases/dependency-updates.md) and the `update-dependencies` skill for the update procedure (done before the cut, as its own change).

## 5. Handoff (no commit)

In the reply:

1. Version, date, and a one-line summary of what this cut ships.
2. Files changed (changelog, `__init__.py`, docs, moved plans).
3. Preview of the GitHub Release body (`scripts/changelog_section.py --release-notes` output), and ask the user to review and edit the summary and highlights before they commit.
4. A suggested commit message. Do not run `git commit`. Prefer:

```
Cut X.Y.Z.

Move Unreleased notes into a dated changelog section and drop the dev suffix from cleave.__version__.
```

Tune the second line if docs moves or README drift dominated.

5. After the user reviews and commits, they still need to (do not run these):

```bash
git checkout main
git merge --ff-only <pre-release-branch>
git tag vX.Y.Z
git push origin main
git push origin vX.Y.Z
```

`main` holds releases only, so it receives the cut by merge and the tag goes on that `main` commit. If `--ff-only` refuses, merge with a merge commit (the pre-commit hook keeps the release badge). Later work starts on a new pre-release branch from `main` (section 6). CI ([.github/workflows/release.yml](../../../.github/workflows/release.yml)) checks the tag against `__version__`, creates the GitHub Release from the changelog section, then attaches `cleave-<version>-windows-x64.zip` and `cleave-<version>-windows-x64-setup.exe`. If freeze fails, the source Release still exists and can be retried. Manual GPU proof stays the human spot-check in docs/dev/releases/README.md; do not treat CI green as compositor proof.

6. Tell the user to come back once they have committed, merged, tagged, and pushed, and you will offer to start the next version's branch.

## 6. Start the next version

When the user says the cut is pushed (or this skill resumes after they did it), check before offering anything:

```bash
git fetch origin --tags
git rev-parse vX.Y.Z origin/main
git status --short
```

The tag must exist and point at `origin/main`, and the tree must be clean. If not, say what is missing and stop.

Then ask with `AskUserQuestion` whether to create the next pre-release branch. Offer the next minor (`X.(Y+1).0`) first, then the next patch (`X.Y.(Z+1)`), and let the user type another. On yes:

```bash
git checkout main
git pull --ff-only origin main
git checkout -b <A.B.C>
```

1. Set `__version__` in `cleave/__init__.py` to `A.B.C.dev0`.
2. Run `/home/fernpa/anaconda3/envs/cleave/bin/python scripts/version_badge.py`; it must print `version badge: vA.B.C-dev.1`.
3. Commit only those two files, with message `Start A.B.C.` and the attribution lines the session asks for.
4. Ask before pushing; if they agree, `git push -u origin <A.B.C>`.

Branch from `main` after the tag, never from the old pre-release branch: dev builds count commits from the last release tag `git describe` can reach, and a branch cut before the tag keeps counting from the release before it. Do not change the CHANGELOG; the empty Unreleased block from the cut is already there.
