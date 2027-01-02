from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

from cleave.build_version import display_version
from cleave.config_schema.project_render import PROJECT_RENDER_FORMATS
from cleave.paths import is_frozen, resolve_project
from cleave.render_progress import (
    format_render_progress_line,
    render_progress_env_enabled,
)
from cleave.win_console import attach_parent_console

if TYPE_CHECKING:
    from cleave.open_target import OpenTarget
    from cleave.stems import StemCount, StemSource
    from cleave.viz.render import RenderResult, RenderSegment

# Parser/help constants (must match defining modules; avoid importing them for -h).
VIZ_CONFIG_FILENAME = "cleave-viz.yaml"
BEAT_DETECTION_STEM_CHOICES = (
    "drums",
    "full-mix",
    "bass",
    "vocals",
    "guitar",
    "piano",
    "other",
)
STEM_COUNT_CHOICES = (0, 4, 6)

SIGNALS_FILENAME = "signals.json"
_TARGET_HELP = "Source audio file or cleave project (path or slug)"
_PLAY_TARGET_HELP = (
    "Source audio file or cleave project (path or slug). "
    "Omit to browse for one in the editor window"
)
_PROJECT_DIR_HELP = "Cleave project directory (path or slug)"
COMMANDS = (
    "separate",
    "play",
    "render",
    "backup",
    "restore",
    "screen-presets",
    "reset-blacklists",
    "reset-favourites",
)
_PAUSE_PROMPT = "Press Enter to close…"
_MB_ICONERROR = 0x00000010
_parent_console_attached = False


class _CleaveHelpFormatter(argparse.RawDescriptionHelpFormatter):
    def _format_action(self, action):
        if isinstance(action, argparse._SubParsersAction):
            return "".join(self._format_action(sub) for sub in action._get_subactions())
        return super()._format_action(action)


def _fatal_message_box(message: str) -> None:
    """Show a Windows error dialog when a frozen GUI launch has no console."""
    if sys.platform != "win32" or not is_frozen() or _parent_console_attached:
        return
    import ctypes

    ctypes.windll.user32.MessageBoxW(0, message, "Cleave", _MB_ICONERROR)


def _exit_error(message: str) -> None:
    print(message, file=sys.stderr)
    _fatal_message_box(message)
    sys.exit(1)


def _parser_error(message: str) -> None:
    _exit_error(message)


def owns_console() -> bool:
    """Return True when this process is the only one attached to the console.

    Windowed frozen builds attach to a parent terminal when one exists
    (count > 1, so this is False) and have no console on GUI launch
    (also False). True only when this process alone owns a console.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        buf = (wintypes.DWORD * 2)()
        get_list = ctypes.windll.kernel32.GetConsoleProcessList
        get_list.argtypes = [ctypes.POINTER(wintypes.DWORD), wintypes.DWORD]
        get_list.restype = wintypes.DWORD
        count = int(get_list(buf, len(buf)))
    except (AttributeError, OSError, TypeError, ValueError):
        return False
    return count == 1


def _is_error_exit(exc: SystemExit) -> bool:
    code = exc.code
    if code is None:
        return False
    try:
        return int(code) != 0
    except (TypeError, ValueError):
        return True


def _pause_on_frozen_console_error() -> None:
    if not is_frozen() or not owns_console():
        return
    try:
        sys.stderr.flush()
        sys.stdout.flush()
        input(_PAUSE_PROMPT)
    except EOFError:
        pass


def _is_play_target(arg: str) -> bool:
    if Path(arg).exists():
        return True
    try:
        resolve_project(arg)
    except (FileNotFoundError, OSError, ValueError):
        return False
    return True


def normalise_argv(argv: list[str]) -> list[str]:
    """Prepend ``play`` when a single positional is an existing path or project."""
    argv = list(argv)
    positional = [i for i, arg in enumerate(argv) if not arg.startswith("-")]
    if len(positional) != 1:
        return argv
    index = positional[0]
    target = argv[index]
    if target in COMMANDS:
        return argv
    if not _is_play_target(target):
        return argv
    argv.insert(index, "play")
    return argv


def _format_elapsed(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    mins, secs = divmod(total, 60)
    return f"{mins} mins {secs} secs"


def _high_quality_clause(high_quality: bool) -> str:
    return ", in high-quality mode" if high_quality else ""


def _render_scope_clause(segment: RenderSegment | None) -> str:
    if segment is None:
        return "final render"
    return f"segment render {segment.start_sec}-{segment.end_label_sec}s"


def _optional_beat_detection_stem(args: argparse.Namespace) -> StemSource | None:
    from cleave.stems import parse_beat_detection_stem

    raw = getattr(args, "beat_detection_stem", None)
    if raw is None:
        return None
    return parse_beat_detection_stem(raw)


def _optional_stem_count(args: argparse.Namespace) -> StemCount | None:
    from cleave.stems import parse_stem_count

    raw = getattr(args, "stems", None)
    if raw is None:
        return None
    return parse_stem_count(raw)


def cmd_separate(args: argparse.Namespace) -> None:
    from cleave.config import project_viz_config_path
    from cleave.separate import (
        beat_detection_stem_mismatch,
        project_stems_complete,
        resolve_separate_target,
        run_separate,
        signals_complete,
        stem_count_change,
    )
    from cleave.stems import FULL_MIX_ONLY, project_stem_count

    target = Path(args.target)
    stem_count = _optional_stem_count(args)
    beat_stem = _optional_beat_detection_stem(args)
    if args.worker:
        from cleave.separate_job import run_worker

        raise SystemExit(
            run_worker(
                target,
                force=args.force,
                stem_count=stem_count,
                beat_detection_stem=beat_stem,
            )
        )
    try:
        project_dir, audio_path = resolve_separate_target(target)
    except (FileNotFoundError, ValueError) as e:
        _exit_error(f"error: {e}")

    if (
        project_viz_config_path(project_dir).is_file()
        and project_stems_complete(project_dir)
        and signals_complete(project_dir)
        and not args.force
        and not stem_count_change(project_dir, stem_count)
        and not beat_detection_stem_mismatch(project_dir, beat_stem)
    ):
        if project_stem_count(project_dir) == FULL_MIX_ONLY:
            print(
                f"project {project_dir} has only the full mix; "
                "use --stems 4 or --stems 6 to separate it"
            )
            return
        print(
            f"project {project_dir} has stems and signals; "
            "use --force to redo separation and analysis"
        )
        return

    stems_before = project_stems_complete(project_dir)
    signals_before = signals_complete(project_dir)

    track_name = audio_path.name
    started = time.perf_counter()
    try:
        result = run_separate(
            target,
            force=args.force,
            stem_count=stem_count,
            beat_detection_stem=beat_stem,
        )
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        _exit_error(f"error: {e}")
    elapsed = _format_elapsed(time.perf_counter() - started)

    signals_path = result / SIGNALS_FILENAME
    if args.force or (stems_before and stem_count is not None):
        print(f"Re-separated and analysed project at {result}")
    elif stems_before and not signals_before:
        print(f"Wrote signals to {signals_path}")
    else:
        print(f"Wrote project to {result}")

    done = "separated and analysed" if project_stem_count(result) else "analysed"
    print(f"{track_name} audio {done}, in {elapsed}")


def _apply_play_dev_flags(args: argparse.Namespace) -> None:
    """``--simulated-screen`` and ``--fresh-install``, then a reset the last session asked for."""
    import yaml

    from cleave.paths import backups_dir
    from cleave.simulated_screen import SIMULATED_SCREEN_ENV, format_screen_size
    from cleave.user_config import (
        apply_pending_fresh_install,
        back_up_user_config,
        reset_to_fresh_install,
    )

    if args.simulated_screen is not None:
        os.environ[SIMULATED_SCREEN_ENV] = format_screen_size(args.simulated_screen)
    if args.fresh_install:
        try:
            backup = back_up_user_config(backups_dir())
            reset_to_fresh_install()
        except (OSError, ValueError, yaml.YAMLError) as e:
            _exit_error(f"error: could not reset to a fresh install: {e}")
            return
        if backup is not None:
            print(f"Previous settings saved as {backup}", file=sys.stderr)
    apply_pending_fresh_install()


def _screen_size_arg(text: str) -> tuple[int, int]:
    from cleave.simulated_screen import parse_screen_size

    try:
        return parse_screen_size(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from e


def cmd_play(args: argparse.Namespace) -> None:
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    _apply_play_dev_flags(args)
    from cleave.crash_log import start_crash_log

    start_crash_log()
    from cleave.viz import LaunchError, open_loading_window

    try:
        window = open_loading_window()
    except LaunchError as e:
        _exit_error(f"error: {e}")
        return
    from cleave.viz.loading import show_splash

    show_splash(window)
    if window.quit_requested:
        window.close()
        return

    from cleave.first_run import first_run_items, needed_items, welcome_needed
    from cleave.paths import ensure_data_dirs
    from cleave.starter_packs import starter_packs_needed
    from cleave.user_config import saved_first_run_state

    ensure_data_dirs()

    needed = needed_items(first_run_items())
    if welcome_needed(
        needed, saved_first_run_state(), presets_missing=starter_packs_needed()
    ):
        from cleave.viz.welcome_host import run_welcome

        run_welcome(window, needed)
        if window.quit_requested:
            window.close()
            return

    play_target: OpenTarget | None
    if args.target is None:
        play_target = None
    else:
        try:
            play_target = _play_open_target(str(args.target))
        except (FileNotFoundError, ValueError, RuntimeError) as e:
            from cleave.viz.file_picker_host import show_picker_error

            show_picker_error(window, str(e))
            window.close()
            print(f"error: {e}", file=sys.stderr)
            sys.exit(1)

    if play_target is not None:
        play_target = _with_stem_count(play_target, _optional_stem_count(args))

    from cleave.viz.session_loop import run_editor_sessions

    run_editor_sessions(
        window,
        play_target,
        config=args.config,
        beat_detection_stem=_optional_beat_detection_stem(args),
    )


def _with_stem_count(target: OpenTarget, stem_count: StemCount | None) -> OpenTarget:
    """Apply ``--stems``: audio skips the window prompt; a project with another
    count is re-separated before it opens."""
    from dataclasses import replace

    from cleave.open_target import OpenTargetKind
    from cleave.separate import stem_count_change

    if stem_count is None:
        return target
    if target.kind is OpenTargetKind.AUDIO:
        return replace(target, stem_count=stem_count)
    if stem_count_change(target.path, stem_count):
        return replace(target, kind=OpenTargetKind.RESEPARATE, stem_count=stem_count)
    return target


def _play_open_target(target: str) -> OpenTarget:
    """Classify an explicit ``play`` path. Raises the same errors as separate."""
    from cleave.open_target import (
        OpenTarget,
        OpenTargetKind,
        classify_open_target,
        is_project_target,
    )
    from cleave.separate import resolve_separate_target

    path = Path(target)
    found = classify_open_target(path)
    if found is not None:
        return found
    project_dir, _audio = resolve_separate_target(path)
    if not is_project_target(project_dir):
        raise ValueError(f"not a Cleave project or audio file: {path}")
    return OpenTarget(path=project_dir, kind=OpenTargetKind.PROJECT)


def cmd_render(args: argparse.Namespace) -> None:
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    from cleave.paths import resolve_project
    from cleave.viz.render import render

    try:
        project_dir = resolve_project(Path(args.project_dir))
    except (FileNotFoundError, ValueError) as e:
        _exit_error(f"error: {e}")

    started = time.perf_counter()

    def on_progress(_message: str, fraction: float | None) -> None:
        if fraction is not None and render_progress_env_enabled():
            print(format_render_progress_line(fraction), file=sys.stderr, flush=True)

    try:
        result = render(
            project_dir,
            config=args.config,
            output=args.output,
            high_quality=args.high_quality,
            start_sec=args.start,
            end_sec=args.end,
            width=args.width,
            height=args.height,
            fps=args.fps,
            render_format=args.render_format,
            hdr_peak_nits=args.peak_nits,
            sdr_white_nits=args.sdr_white_nits,
            on_progress=on_progress,
        )
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        _exit_error(f"error: {e}")
    elapsed = _format_elapsed(time.perf_counter() - started)

    print(f"Rendered to {result.output_path}")
    size = f"{result.output_width}x{result.output_height}"
    print(
        f"{result.mix_filename} {_render_scope_clause(result.segment)} at {size} "
        f"completed{_high_quality_clause(args.high_quality)}, in {elapsed}"
    )
    print(_render_format_line(result))


def _render_format_line(result: RenderResult) -> str:
    from cleave.config_schema.project_render import PROJECT_RENDER_FORMAT_LABELS

    line = f"Format: {PROJECT_RENDER_FORMAT_LABELS[result.render_format]}"
    if result.max_fall_nits is not None:
        line += f", measured MaxFALL {result.max_fall_nits} nits"
    return line


def _open_library():
    from cleave.paths import library_db_path
    from cleave.preset_library import PresetLibrary, PresetLibraryError

    try:
        return PresetLibrary.open(library_db_path())
    except (PresetLibraryError, OSError, sqlite3.Error) as e:
        _exit_error(f"error: {e}")


def _backup_presets(args: argparse.Namespace) -> None:
    from cleave.paths import backups_dir
    from cleave.preset_curation import CurationBackupError, back_up_library

    if args.destination is not None:
        _exit_error("error: backup --presets takes one destination at most")
    dest = Path(args.project_dir) if args.project_dir is not None else backups_dir()
    library = _open_library()
    try:
        if not library.curation_entries() and not library.tags():
            _exit_error("error: no preset is curated yet; nothing to back up")
        path, counts = back_up_library(library, dest)
    except CurationBackupError as e:
        _exit_error(f"error: {e}")
    finally:
        library.close()
    print(f"Backed up {counts.summary()} to {path}")


def _current_check_keys() -> dict[str, str] | None:
    """The current screening cache key per test, or None without libprojectM."""
    from cleave.paths import default_texture_paths
    from cleave.preset_screening.checks import CHECK_IDS
    from cleave.preset_screening.scan import current_cache_keys
    from cleave.user_config import load_user_config, saved_screening_settings

    textures = load_user_config().texture_paths or default_texture_paths()
    try:
        return dict(current_cache_keys(CHECK_IDS, saved_screening_settings(), textures))
    except (OSError, RuntimeError) as e:
        print(f"warning: screening results restored as they are: {e}", file=sys.stderr)
        return None


def _restore_presets(args: argparse.Namespace) -> None:
    from cleave.paths import backups_dir, default_preset_root
    from cleave.preset_curation import (
        CurationBackupError,
        preview_restore,
        read_backup,
        restore_into,
    )

    if args.as_slug is not None:
        _exit_error("error: --as applies to project archives, not preset backups")
    try:
        curation = read_backup(Path(args.archive))
    except CurationBackupError as e:
        _exit_error(f"error: {e}")
    if curation.empty:
        _exit_error("error: this backup has no curated presets in it")
    keys = _current_check_keys() if curation.results else None
    library = _open_library()
    try:
        indexed = library.load_index(default_preset_root())
        preview = preview_restore(library, curation, keys)
        for mismatch in preview.mismatches:
            print(
                f"warning: {mismatch.label} screening results were made with other "
                f"settings ({mismatch.line()}); imported as current",
                file=sys.stderr,
            )
        safety = restore_into(
            library,
            curation,
            replace=args.replace,
            safety_dir=backups_dir(),
            check_keys=keys,
        )
    except (CurationBackupError, OSError, sqlite3.Error) as e:
        _exit_error(f"error: {e}")
    finally:
        library.close()
    verb = "Replaced" if args.replace else "Merged"
    print(f"{verb} {preview.counts.summary()}")
    if indexed:
        print(
            f"{preview.installed:,} of {preview.counts.presets:,} match presets "
            "in your presets folder"
        )
    if safety is not None:
        print(f"Previous curation saved to {safety}")


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError(f"expected a whole number of at least 1, got {text!r}")
    return value


def _screen_preset_paths(args: argparse.Namespace, library) -> tuple[Path, ...]:
    from cleave.paths import default_preset_root
    from cleave.user_config import load_user_config

    root = load_user_config().preset_root or default_preset_root()
    if not library.load_index(root):
        print(f"Indexing presets in {root}…", file=sys.stderr, flush=True)
        library.index(root)
    paths = library.indexed_paths()
    if args.folder is None:
        return paths
    folder = Path(args.folder).expanduser().resolve()
    if not folder.is_dir():
        _exit_error(f"error: {folder} is not a folder")
    prefix = os.path.join(str(folder), "")
    inside = tuple(path for path in paths if str(path).startswith(prefix))
    if inside:
        return inside
    return tuple(sorted(p.resolve() for p in folder.rglob("*.milk")))


def cmd_screen_presets(args: argparse.Namespace) -> None:
    if args.worker:
        from cleave.preset_screening.worker import run_worker

        raise SystemExit(run_worker())
    from cleave.paths import default_texture_paths
    from cleave.preset_screening.checks import CHECK_IDS, CHECK_LABEL, DEFAULT_CHECKS
    from cleave.preset_screening.estimate import (
        estimate_scan,
        format_duration,
        learned_rates,
        rate_for,
        remaining_seconds,
    )
    from cleave.preset_screening.scan import (
        CheckProgress,
        CheckRun,
        CheckRunError,
        current_cache_keys,
        default_jobs,
        select_work,
    )
    from cleave.user_config import (
        load_user_config,
        persist_screening_settings,
        saved_screening_settings,
    )

    checks = tuple(check for check in CHECK_IDS if getattr(args, check))
    if not checks:
        checks = DEFAULT_CHECKS
    settings = saved_screening_settings()
    textures = load_user_config().texture_paths or default_texture_paths()
    library = _open_library()
    try:
        paths = _screen_preset_paths(args, library)
        keys = current_cache_keys(checks, settings, textures)
        work = select_work(library, paths, checks, keys, rescreen=args.rescreen)
        estimate = estimate_scan(work, settings.rates)
        for check in checks:
            print(
                f"{CHECK_LABEL[check]}: {work.pending[check]:,} presets to screen, "
                f"{format_duration(estimate.per_check[check])}",
                file=sys.stderr,
            )
        jobs = args.jobs or default_jobs()
        noun = "preset" if jobs == 1 else "presets"
        print(
            f"Total: {work.total:,} presets, {format_duration(estimate.total)}, "
            f"{jobs} {noun} at once",
            file=sys.stderr,
            flush=True,
        )
        if args.estimate or not work.jobs:
            return
        run = CheckRun(
            work,
            keys,
            texture_paths=[str(path) for path in textures],
            jobs=jobs,
            settings=settings,
        )
        collected = []
        fallback = max(rate_for(check, settings.rates) for check in checks)
        tty = sys.stderr.isatty()

        def on_progress(progress: CheckProgress) -> None:
            if progress.current is not None:
                return
            if not tty and progress.done % 100 and progress.done != progress.total:
                return
            left = remaining_seconds(
                progress.done, progress.total, progress.elapsed, fallback
            )
            line = (
                f"Screened {progress.done:,} / {progress.total:,}, "
                f"{format_duration(left)} left"
            )
            print(f"\r{line}   " if tty else line, end="" if tty else "\n",
                  file=sys.stderr, flush=True)

        def on_result(job, verdicts) -> None:
            if args.dry_run:
                # One mark per preset, named by its first failing test, as
                # apply_verdicts would file it.
                failed = next((v for v in verdicts if not v.passed), None)
                if failed is not None:
                    collected.append((job, failed))
                return
            for verdict in library.apply_verdicts(
                (v, Path(job.path).name) for v in verdicts
            ):
                collected.append((job, verdict))

        try:
            result = run.run(on_result, on_progress)
        except KeyboardInterrupt:
            run.cancel.set()
            raise
        except CheckRunError as e:
            _exit_error(f"error: {e}")
        if tty:
            print(file=sys.stderr)
        verb = "Would blacklist" if args.dry_run else "Blacklisted"
        print(
            f"Screened {result.checked:,} presets in "
            f"{_format_elapsed(result.elapsed)}. {verb} {len(collected):,}.",
            file=sys.stderr,
        )
        for job, verdict in collected:
            print(
                f"  {CHECK_LABEL[verdict.check_id]}: {job.path}"
                + (f" ({verdict.detail})" if verdict.detail else ""),
                file=sys.stderr,
            )
        if not args.dry_run:
            rates = learned_rates(settings.rates, work, result.checked, result.elapsed)
            if rates != settings.rates:
                from dataclasses import replace

                persist_screening_settings(replace(settings, rates=rates))
    except (OSError, sqlite3.Error) as e:
        _exit_error(f"error: {e}")
    finally:
        library.close()


def cmd_reset_blacklists(args: argparse.Namespace) -> None:
    from cleave.paths import backups_dir
    from cleave.preset_curation import CurationBackupError, reset_blacklists
    from cleave.preset_library import BLACKLIST_REASON_LABEL

    chosen = [reason for reason in BLACKLIST_REASON_LABEL if getattr(args, reason)]
    exemptions = args.exemptions
    if not chosen and not exemptions:
        chosen, exemptions = list(BLACKLIST_REASON_LABEL), True
    library = _open_library()
    try:
        counts = library.blacklist_counts()
        presets = sum(counts[reason] for reason in chosen)
        exempt = library.check_exempt_count() if exemptions else 0
        if args.dry_run:
            for reason in chosen:
                print(f"Would take {counts[reason]:,} off the blacklist: "
                      f"{BLACKLIST_REASON_LABEL[reason]}")
            if exemptions:
                print(f"Would clear {exempt:,} screening exemptions")
            return
        if not presets and not exempt:
            print("Nothing to reset")
            return
        result = reset_blacklists(
            library, chosen, exemptions=exemptions, safety_dir=backups_dir()
        )
    except (CurationBackupError, OSError, sqlite3.Error) as e:
        _exit_error(f"error: {e}")
    finally:
        library.close()
    print(f"Reset blacklists: {result.summary()}")
    if result.safety is not None:
        print(f"Previous curation saved to {result.safety}")


def cmd_reset_favourites(args: argparse.Namespace) -> None:
    from cleave.paths import backups_dir
    from cleave.preset_curation import CurationBackupError, reset_favourites
    from cleave.preset_library import FavouriteChoice

    library = _open_library()
    try:
        by_name = {tag.casefold(): tag for tag in library.tags()}
        everything = not (args.tag or args.untagged or args.cleave)
        chosen = set(by_name.values()) if everything else set()
        for name in args.tag or ():
            tag = by_name.get(name.casefold())
            if tag is None:
                _exit_error(f"error: no favourite tag named {name}")
            chosen.add(tag)
        choice = FavouriteChoice(
            frozenset(chosen),
            untagged=everything or args.untagged,
            cleave=everything or args.cleave,
            shared=args.shared,
        )
        count = len(library.favourites_to_clear(choice))
        if args.dry_run:
            print(f"Favourites to clear: {count:,}")
            print(f"Tags to delete: {len(chosen):,}")
            return
        if not count and not chosen:
            print("Nothing to reset")
            return
        result = reset_favourites(library, choice, safety_dir=backups_dir())
    except (CurationBackupError, OSError, sqlite3.Error) as e:
        _exit_error(f"error: {e}")
    finally:
        library.close()
    print(f"Reset favourites: {result.summary()}")
    if result.safety is not None:
        print(f"Previous curation saved to {result.safety}")


def cmd_backup(args: argparse.Namespace) -> None:
    from cleave.archive import backup_project
    from cleave.paths import resolve_project

    if args.presets:
        _backup_presets(args)
        return
    if args.project_dir is None or args.destination is None:
        _exit_error("error: backup needs a project and a destination (or --presets)")
    try:
        project_dir = resolve_project(Path(args.project_dir))
    except (FileNotFoundError, ValueError) as e:
        _exit_error(f"error: {e}")

    print("Backing up project, please wait…", file=sys.stderr)
    try:
        archive_path = backup_project(
            project_dir, Path(args.destination), force=args.force
        )
    except (FileNotFoundError, ValueError, FileExistsError, OSError) as e:
        _exit_error(f"error: {e}")

    print(f"Backed up to {archive_path}")


def cmd_restore(args: argparse.Namespace) -> None:
    from cleave.archive import restore_project
    from cleave.preset_curation import BACKUP_SUFFIX

    if Path(args.archive).suffix.lower() == BACKUP_SUFFIX:
        _restore_presets(args)
        return
    if args.replace:
        _exit_error("error: --replace applies to preset backups, not project archives")
    print("Restoring project, please wait…", file=sys.stderr)
    try:
        project_path = restore_project(
            Path(args.archive), as_slug=args.as_slug, force=args.force
        )
    except (FileNotFoundError, ValueError, FileExistsError, OSError) as e:
        _exit_error(f"error: {e}")

    print(f"Restored to {project_path}")


def _add_beat_detection_stem_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-bds",
        "--beat-detection-stem",
        choices=BEAT_DETECTION_STEM_CHOICES,
        default=None,
        help=(
            "Audio source for Beat This! beat/downbeat grid "
            "(default: full-mix, or value stored in signals.json when re-analysing)"
        ),
    )


def _add_stems_arg(parser: argparse.ArgumentParser, *, editor: bool) -> None:
    default_help = (
        "new projects ask in the window"
        if editor
        else "the project's current count, else 4"
    )
    parser.add_argument(
        "--stems",
        type=int,
        choices=STEM_COUNT_CHOICES,
        default=None,
        help=(
            "Stem count: 0 (full mix only, no separation), 4 (drums, bass, "
            "vocals, other), or 6 (adds guitar and piano). A different count "
            "re-separates; 0 leaves a separated project's stems alone "
            f"(default: {default_help})"
        ),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cleave",
        description=(
            "Stem-driven music visualizer and video editor\n\n"
            "positional arguments:\n"
            f"  target                {_TARGET_HELP}"
        ),
        usage="%(prog)s [-h] <command> target",
        formatter_class=_CleaveHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"cleave {display_version()}")
    subparsers = parser.add_subparsers(
        dest="command", required=True, title="commands"
    )

    separate = subparsers.add_parser(
        "separate",
        prog="cleave separate",
        help="Separate audio into stems and extract signals",
    )
    separate.add_argument(
        "target",
        help=_TARGET_HELP,
    )
    separate.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Re-run Demucs and signal extraction even when outputs exist",
    )
    _add_stems_arg(separate, editor=False)
    _add_beat_detection_stem_arg(separate)
    separate.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    separate.set_defaults(func=cmd_separate)

    play = subparsers.add_parser(
        "play",
        prog="cleave play",
        help="Open the editor (sets up a new song first)",
    )
    play.add_argument(
        "target",
        nargs="?",
        help=_PLAY_TARGET_HELP,
    )
    _add_stems_arg(play, editor=True)
    _add_beat_detection_stem_arg(play)
    play.add_argument(
        "-c",
        "--config",
        type=Path,
        help=f"Config path (default: <project>/{VIZ_CONFIG_FILENAME})",
    )
    play.add_argument(
        "--simulated-screen",
        type=_screen_size_arg,
        metavar="WxH",
        help=(
            "Open the editor as though the screen were this size, such as "
            "2560x1440 (dev tool; overrides Settings > Dev Tools)"
        ),
    )
    play.add_argument(
        "--fresh-install",
        action="store_true",
        help=(
            "Reset Cleave's settings to a new install's before opening, after "
            "backing them up (dev tool; projects and presets are kept)"
        ),
    )
    play.set_defaults(func=cmd_play)

    render = subparsers.add_parser(
        "render",
        prog="cleave render",
        help="Render project visuals to a video file",
    )
    render.add_argument(
        "project_dir",
        help=_PROJECT_DIR_HELP,
    )
    render.add_argument(
        "-c",
        "--config",
        type=Path,
        help=f"Config path (default: <project>/{VIZ_CONFIG_FILENAME})",
    )
    render.add_argument(
        "-o",
        "--output",
        type=Path,
        help=(
            "Output video path, ending .mp4, or .mov for ProRes "
            "(default: <project>/renders/<project slug>.mp4)"
        ),
    )
    render.add_argument(
        "-hq",
        "--hq",
        "--high-quality",
        dest="high_quality",
        action="store_true",
        help=(
            "slower encoder preset for best quality (veryslow for H.264, "
            "slow for HEVC; ProRes is unchanged)"
        ),
    )
    render.add_argument(
        "--start",
        type=int,
        metavar="SEC",
        help="Segment start in whole seconds (default: 0)",
    )
    render.add_argument(
        "--end",
        type=int,
        metavar="SEC",
        help="Segment end in whole seconds, exclusive (default: full track)",
    )
    render.add_argument(
        "--width",
        type=int,
        metavar="PX",
        help="Output width in pixels (default: project.yaml resolution.width)",
    )
    render.add_argument(
        "--height",
        type=int,
        metavar="PX",
        help="Output height in pixels (default: project.yaml resolution.height)",
    )
    render.add_argument(
        "--fps",
        type=int,
        metavar="N",
        help="Output frame rate (default: project.yaml render.fps)",
    )
    render.add_argument(
        "--format",
        dest="render_format",
        choices=PROJECT_RENDER_FORMATS,
        help="Output format (default: project.yaml render.format)",
    )
    render.add_argument(
        "--peak-nits",
        type=int,
        metavar="NITS",
        help="HDR peak brightness (default: project.yaml render.hdr_peak_nits)",
    )
    render.add_argument(
        "--sdr-white-nits",
        type=int,
        metavar="NITS",
        help="HDR level of SDR white (default: project.yaml render.sdr_white_nits)",
    )
    render.set_defaults(func=cmd_render)

    backup = subparsers.add_parser(
        "backup",
        prog="cleave backup",
        help=(
            "Backup a project to a .cleave-tar.gz archive, or preset curation "
            "(--presets) to a .json file"
        ),
    )
    backup.add_argument(
        "project_dir",
        nargs="?",
        help=(
            f"{_PROJECT_DIR_HELP}. With --presets: the .json file or folder to "
            "write (default: the backups folder in the Cleave data folder)"
        ),
    )
    backup.add_argument(
        "destination",
        nargs="?",
        help="Archive file path, directory, or parent path to create",
    )
    backup.add_argument(
        "--presets",
        action="store_true",
        help="Back up preset curation (favourites, tags, blacklist, screening results) instead of a project",
    )
    backup.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Overwrite existing archive without prompting",
    )
    backup.set_defaults(func=cmd_backup)

    restore = subparsers.add_parser(
        "restore",
        prog="cleave restore",
        help=(
            "Restore a project from a .cleave-tar.gz archive, or preset curation "
            "from a .json backup"
        ),
    )
    restore.add_argument(
        "archive",
        help=(
            "Path to a .cleave-tar.gz archive, or a .json preset curation backup "
            "(merged into your curation; the current curation is backed up first)"
        ),
    )
    restore.add_argument(
        "--replace",
        action="store_true",
        help="Preset backups: clear the current curation before restoring",
    )
    restore.add_argument(
        "--as",
        dest="as_slug",
        metavar="SLUG",
        help="Restore under a different project slug",
    )
    restore.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Replace existing project without prompting",
    )
    restore.set_defaults(func=cmd_restore)

    screen = subparsers.add_parser(
        "screen-presets",
        prog="cleave screen-presets",
        help=(
            "Screen presets for problems and blacklist the ones that fail "
            "(close the editor first)"
        ),
        description=(
            "Screen presets for problems and blacklist the ones that fail. Name "
            "tests to run only those; with none named, the recommended tests run: "
            "every test except --missing-textures and --compile-errors."
        ),
    )
    screen.add_argument(
        "--load-errors",
        dest="load_error",
        action="store_true",
        help="Screen for presets that fail to load",
    )
    screen.add_argument(
        "--compile-errors",
        dest="compile_error",
        action="store_true",
        help=(
            "Screen for presets that load with broken init, per-frame, or "
            "per-pixel code"
        ),
    )
    screen.add_argument(
        "--shader-errors",
        dest="shader_error",
        action="store_true",
        help=(
            "Screen for presets whose warp or composite shader is broken; they "
            "still play with a plain shader"
        ),
    )
    screen.add_argument(
        "--missing-textures",
        dest="missing_texture",
        action="store_true",
        help=(
            "Screen for presets that ask for a texture not in your texture "
            "folders; they still play without it"
        ),
    )
    screen.add_argument(
        "--too-dark",
        dest="too_dark",
        action="store_true",
        help=(
            "Screen for presets that show nothing, at the editor's too dark "
            "settings"
        ),
    )
    screen.add_argument(
        "--whiteout",
        dest="whiteout",
        action="store_true",
        help=(
            "Screen for presets that wash out to white, at the editor's whiteout "
            "settings"
        ),
    )
    screen.add_argument(
        "--faded",
        dest="faded",
        action="store_true",
        help=(
            "Screen for presets that stay pale, dull, or plain, at the editor's "
            "faded settings"
        ),
    )
    screen.add_argument(
        "--folder",
        metavar="PATH",
        help="Screen only presets in this folder (default: the whole presets folder)",
    )
    screen.add_argument(
        "--rescreen",
        action="store_true",
        help="Screen presets again even when they were screened before",
    )
    screen.add_argument(
        "--estimate",
        action="store_true",
        help="Print how many presets need screening and how long it would take",
    )
    screen.add_argument(
        "--dry-run",
        action="store_true",
        help="Report what would be blacklisted without changing anything",
    )
    screen.add_argument(
        "--jobs",
        metavar="N",
        type=_positive_int,
        help="How many presets to screen at once (default: half the CPU cores, at most 3)",
    )
    screen.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    screen.set_defaults(func=cmd_screen_presets)

    reset = subparsers.add_parser(
        "reset-blacklists",
        prog="cleave reset-blacklists",
        help=(
            "Take presets off the blacklist by reason, after backing up preset "
            "curation (close the editor first)"
        ),
    )
    reset.add_argument(
        "--manual",
        action="store_true",
        help="Presets you blacklisted (default: every reason, and --exemptions)",
    )
    reset.add_argument(
        "--load-errors",
        dest="load_error",
        action="store_true",
        help="Presets screening found failing to load; also forgets those results",
    )
    reset.add_argument(
        "--compile-errors",
        dest="compile_error",
        action="store_true",
        help="Presets screening found with broken code; also forgets those results",
    )
    reset.add_argument(
        "--shader-errors",
        dest="shader_error",
        action="store_true",
        help="Presets screening found with a broken shader; also forgets those results",
    )
    reset.add_argument(
        "--missing-textures",
        dest="missing_texture",
        action="store_true",
        help=(
            "Presets screening found asking for a missing texture; also forgets "
            "those results"
        ),
    )
    reset.add_argument(
        "--too-dark",
        dest="too_dark",
        action="store_true",
        help="Presets screening found too dark; also forgets those results",
    )
    reset.add_argument(
        "--whiteout",
        dest="whiteout",
        action="store_true",
        help="Presets screening found washing out; also forgets those results",
    )
    reset.add_argument(
        "--faded",
        dest="faded",
        action="store_true",
        help="Presets screening found faded; also forgets those results",
    )
    reset.add_argument(
        "--exemptions",
        action="store_true",
        help="Presets you took off a screening blacklist, so screening looks at them again",
    )
    reset.add_argument(
        "--dry-run",
        action="store_true",
        help="Report what would be reset without changing anything",
    )
    reset.set_defaults(func=cmd_reset_blacklists)

    favourites = subparsers.add_parser(
        "reset-favourites",
        prog="cleave reset-favourites",
        help=(
            "Clear your favourite presets, after backing up preset curation "
            "(close the editor first)"
        ),
    )
    favourites.add_argument(
        "--tag",
        action="append",
        metavar="NAME",
        help="Delete this tag and clear its favourites; repeat for more (default: all)",
    )
    favourites.add_argument(
        "--untagged",
        action="store_true",
        help="Clear your own favourites with no tag",
    )
    favourites.add_argument(
        "--cleave",
        action="store_true",
        help="Clear the favourites on the list you imported from Cleave",
    )
    favourites.add_argument(
        "--shared",
        action="store_true",
        help="Also clear favourites that are in a tag or list you are keeping",
    )
    favourites.add_argument(
        "--dry-run",
        action="store_true",
        help="Report what would be reset without changing anything",
    )
    favourites.set_defaults(func=cmd_reset_favourites)

    return parser


def main(argv: list[str] | None = None) -> None:
    global _parent_console_attached
    _parent_console_attached = attach_parent_console()
    from cleave.cuda_extra import activate_cuda_extra
    from cleave.gl_error_checking import configure_gl_error_checking

    configure_gl_error_checking()

    activate_cuda_extra()
    try:
        parser = build_parser()
        parser.error = _parser_error  # type: ignore[method-assign]
        raw = sys.argv[1:] if argv is None else list(argv)
        if not raw:
            # Start Menu and double-click give the frozen exe empty argv; there
            # is no console to read help from, so open the editor and browse.
            if not is_frozen():
                parser.print_help()
                raise SystemExit(0)
            raw = ["play"]
        args = parser.parse_args(normalise_argv(raw))
        args.func(args)
    except KeyboardInterrupt:
        # Ctrl+C in a console: exit quietly with the usual SIGINT status.
        print(file=sys.stderr)
        raise SystemExit(130) from None
    except SystemExit as exc:
        if _is_error_exit(exc):
            _pause_on_frozen_console_error()
        raise
