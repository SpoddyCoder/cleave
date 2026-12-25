"""Measure preset traits: how much of the frame a preset fills, how it moves, its colour.

Each preset is locked and rendered for 40 seconds at 1280x720 and 30 fps while
it hears a fixed sequence: music to warm up, silence, kicks, hi-hat ticks, a
sustained tone, then music again. The numbers are raw means, never bands, so
cut-offs can move without measuring again.

    python scripts/measure_preset_traits.py --out traits.jsonl --ship

The output has one JSON line per preset, keyed by content hash. Running again
with the same --out measures only what is missing. --ship then writes what was
measured to assets/preset-screening/preset-traits.json, which Cleave reads.
Blacklisted presets are measured too: they are not blacklisted for everyone.
The preset library is opened read only. On WSL set GALLIUM_DRIVER=d3d12, or it
renders on the CPU.
"""

from __future__ import annotations

import argparse
import json
import queue
import random
import sqlite3
import sys
import threading
import time
from collections.abc import Mapping, Sequence
from functools import lru_cache
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from cleave.paths import default_texture_paths, library_db_path  # noqa: E402
from cleave.preset_screening.audio import frame_pcm  # noqa: E402
from cleave.preset_screening.checks import CHECK_FPS, CHECK_HEIGHT, CHECK_WIDTH  # noqa: E402
from cleave.preset_screening.protocol import (  # noqa: E402
    CheckRequest,
    PresetJob,
    ProtocolError,
    WorkerEvent,
    decode_job,
    decode_request,
    encode_event,
)
from cleave.preset_screening.runner import PresetRunner  # noqa: E402
from cleave.preset_screening.scan import _Child  # noqa: E402
from cleave.preset_traits import traits_path  # noqa: E402

MEASURE_VERSION = 1
"""Raise it when the sequence, the size, or a formula changes."""

TRAITS = (
    "fill",
    "brightness",
    "near_white",
    "detail",
    "motion_silence",
    "motion_kicks",
    "motion_hats",
    "motion_tone",
    "motion_music",
    "reactivity",
    "saturation",
    "hue",
    "hue_share",
)
"""The numbers each preset ships with, in the shipped file's order."""

SAMPLE_RATE = 44100
SAMPLES = SAMPLE_RATE // CHECK_FPS
MIP_LEVEL = 3
GRID_WIDTH = CHECK_WIDTH >> MIP_LEVEL
GRID_HEIGHT = CHECK_HEIGHT >> MIP_LEVEL

VISIBLE_LUMA = 0.08
NEAR_WHITE_LUMA = 0.6
HUE_BINS = 36

SEQUENCE = (
    ("warmup", 4),
    ("silence", 5),
    ("kicks", 6),
    ("hats", 6),
    ("tone", 5),
    ("music", 14),
)
SETTLE_SEC = {"music": 4}
"""Seconds ignored at the start of a segment (one where not given). Music after
the quiet tone overshoots for a few seconds, and many presets flash white."""

MUSIC_OFFSET_SEC = {"warmup": 0, "music": 10}
STILL_FRAMES = 6
"""Frames of the last music segment that --frames keeps, evenly spaced."""

PRESET_TIMEOUT_SEC = 180.0
"""Generous: a heavy preset on a busy machine is slow, not hung."""
START_TIMEOUT_SEC = 60.0


# --- test signals ------------------------------------------------------------


@lru_cache(maxsize=None)
def _segment_audio(name: str, seconds: int) -> np.ndarray:
    """Mono samples for one made-up segment."""
    count = seconds * SAMPLE_RATE
    t = np.arange(count) / SAMPLE_RATE
    beat = t % 0.5
    if name == "silence":
        out = np.zeros(count)
    elif name == "kicks":
        phase = 50.0 * beat + 6.0 * (1.0 - np.exp(-30.0 * beat))
        out = 0.9 * np.sin(2.0 * np.pi * phase) * np.exp(-14.0 * beat)
    elif name == "hats":
        noise = np.random.default_rng(0).uniform(-1.0, 1.0, count + 1)
        out = 0.25 * np.diff(noise) * np.exp(-45.0 * beat)
    elif name == "tone":
        out = sum(
            0.12 * np.sin(2.0 * np.pi * hz * t)
            for hz in (220.0, 277.2, 329.6, 440.0, 660.0)
        )
    else:
        raise ValueError(name)
    return np.clip(out, -1.0, 1.0).astype(np.float32)


def segment_pcm(name: str, seconds: int, frame: int) -> np.ndarray:
    """Interleaved stereo samples for one frame of a segment."""
    offset = MUSIC_OFFSET_SEC.get(name)
    if offset is not None:
        return frame_pcm(offset * CHECK_FPS + frame, CHECK_FPS)
    mono = _segment_audio(name, seconds)[frame * SAMPLES : (frame + 1) * SAMPLES]
    return np.ascontiguousarray(np.repeat(mono, 2))


# --- formulas ----------------------------------------------------------------


def frame_luma(rgb: np.ndarray) -> np.ndarray:
    return rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


class ColourMeter:
    """Mean saturation and main hue of the visible area, over many frames."""

    def __init__(self) -> None:
        self._saturation = 0.0
        self._visible = 0
        self._hues = np.zeros(HUE_BINS)

    def feed(self, rgb: np.ndarray, luma: np.ndarray) -> None:
        pixels = rgb[luma > VISIBLE_LUMA]
        if not len(pixels):
            return
        high = pixels.max(axis=1)
        chroma = high - pixels.min(axis=1)
        self._saturation += float((chroma / high).sum())
        self._visible += len(pixels)
        coloured = chroma > 0.02
        pixels, high, chroma = pixels[coloured], high[coloured], chroma[coloured]
        red, green, blue = pixels.T
        hue = np.where(
            high == red,
            ((green - blue) / chroma) % 6.0,
            np.where(high == green, (blue - red) / chroma + 2.0, (red - green) / chroma + 4.0),
        )
        bins = (hue / 6.0 * HUE_BINS).astype(int) % HUE_BINS
        self._hues += np.bincount(bins, weights=chroma, minlength=HUE_BINS)

    def traits(self) -> dict[str, float | None]:
        if not self._visible:
            return {"saturation": 0.0, "hue": None, "hue_share": 0.0}
        total = float(self._hues.sum())
        # The strongest five bins side by side, then the mean hue inside them.
        offsets = np.arange(-2, 3)
        window = sum(np.roll(self._hues, -k) for k in offsets)
        peak = int(np.argmax(window))
        inside = self._hues[(peak + offsets) % HUE_BINS]
        hue = None
        if total > 0.0:
            centre = peak + 0.5 + float((inside * offsets).sum() / inside.sum())
            hue = (centre * 360.0 / HUE_BINS) % 360.0
        return {
            "saturation": self._saturation / self._visible,
            "hue": hue,
            "hue_share": 0.0 if total <= 0.0 else float(window[peak]) / total,
        }


def reactivity(music_motion: float, silence_motion: float) -> float:
    return float(np.log(music_motion / (silence_motion + 0.001) + 0.001))


class TraitRunner(PresetRunner):
    """Plays the sequence to one preset at a time and measures it."""

    def __init__(self, request: CheckRequest) -> None:
        from OpenGL.GL import (
            GL_LINEAR,
            GL_LINEAR_MIPMAP_NEAREST,
            GL_TEXTURE_2D,
            GL_TEXTURE_MAG_FILTER,
            GL_TEXTURE_MIN_FILTER,
            glBindTexture,
            glGenerateMipmap,
            glTexParameteri,
        )

        super().__init__(request)
        glBindTexture(GL_TEXTURE_2D, self._texture)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glGenerateMipmap(GL_TEXTURE_2D)
        glBindTexture(GL_TEXTURE_2D, 0)

    def _small_frame(self) -> np.ndarray:
        """The frame averaged down on the GPU, as RGB from 0 to 1."""
        from OpenGL.GL import (
            GL_PACK_ALIGNMENT,
            GL_RGBA,
            GL_TEXTURE_2D,
            GL_UNSIGNED_BYTE,
            glBindTexture,
            glGenerateMipmap,
            glGetTexImage,
            glPixelStorei,
        )

        glPixelStorei(GL_PACK_ALIGNMENT, 1)
        glBindTexture(GL_TEXTURE_2D, self._texture)
        glGenerateMipmap(GL_TEXTURE_2D)
        raw = glGetTexImage(GL_TEXTURE_2D, MIP_LEVEL, GL_RGBA, GL_UNSIGNED_BYTE)
        glBindTexture(GL_TEXTURE_2D, 0)
        rgba = np.frombuffer(raw, dtype=np.uint8).reshape(GRID_HEIGHT, GRID_WIDTH, 4)
        return rgba[..., :3].astype(np.float32) / 255.0

    def measure(self, path: Path, stills: Path | None) -> dict[str, object]:
        """The preset's traits, or its load failure under ``error``."""
        pm = self._pm
        pm.drain_log_lines()
        pm.drain_preset_failures()
        pm.load_preset(path, smooth=False)
        motion: dict[str, float] = {}
        sums = {"fill": 0.0, "brightness": 0.0, "near_white": 0.0, "detail": 0.0}
        colour = ColourMeter()
        kept: list[np.ndarray] = []
        music_frames = 0
        for name, seconds in SEQUENCE:
            total = seconds * CHECK_FPS
            settled = SETTLE_SEC.get(name, 1) * CHECK_FPS
            still_at = set(
                np.linspace(settled, total - 1, STILL_FRAMES).astype(int).tolist()
            )
            previous: np.ndarray | None = None
            moved = 0.0
            steps = 0
            for frame in range(total):
                self._step(segment_pcm(name, seconds, frame))
                if name == "warmup":
                    if frame == 2:
                        failures = [
                            f for f in pm.drain_preset_failures() if not f.exhausted
                        ]
                        if failures:
                            return {"error": failures[0].message or "failed to load"}
                    continue
                if frame < settled - 1:
                    continue
                rgb = self._small_frame()
                luma = frame_luma(rgb)
                if previous is not None:
                    moved += float(np.abs(luma - previous).mean())
                    steps += 1
                previous = luma
                if name != "music" or frame < settled:
                    continue
                music_frames += 1
                sums["fill"] += float((luma > VISIBLE_LUMA).mean())
                sums["brightness"] += float(luma.mean())
                sums["near_white"] += float((luma > NEAR_WHITE_LUMA).mean())
                sums["detail"] += float(
                    np.abs(np.diff(luma, axis=1)).mean()
                    + np.abs(np.diff(luma, axis=0)).mean()
                )
                colour.feed(rgb, luma)
                if stills is not None and frame in still_at:
                    kept.append((rgb[::-1] * 255.0).astype(np.uint8))
            if name != "warmup":
                motion[name] = moved / max(1, steps)
        if stills is not None:
            np.save(stills, np.stack(kept))
        traits: dict[str, object] = {k: v / music_frames for k, v in sums.items()}
        traits.update({f"motion_{name}": value for name, value in motion.items()})
        traits["reactivity"] = reactivity(motion["music"], motion["silence"])
        traits.update(colour.traits())
        return {
            k: round(v, 5) if isinstance(v, float) else v for k, v in traits.items()
        }


# --- worker ------------------------------------------------------------------


def run_worker(stills_dir: Path | None) -> int:
    from cleave.preset_screening.worker import _open_hidden_window

    out = sys.stdout
    sys.stdout = sys.stderr

    def send(event: WorkerEvent) -> None:
        out.write(encode_event(event) + "\n")
        out.flush()

    try:
        request = decode_request(sys.stdin.readline())
        _open_hidden_window()
        from OpenGL.GL import GL_RENDERER, glGetString

        renderer = glGetString(GL_RENDERER).decode(errors="replace")
        runner = TraitRunner(request)
    except (ProtocolError, Exception) as exc:  # noqa: BLE001 - any GL failure ends the run
        send(WorkerEvent("error", message=f"could not start: {exc}"))
        return 3
    send(WorkerEvent("ready", message=renderer))
    for line in sys.stdin:
        if not line.strip():
            continue
        job = decode_job(line)
        started = time.perf_counter()
        still = None if stills_dir is None else stills_dir / f"{job.hash}.npy"
        extra = runner.measure(Path(job.path), still)
        send(
            WorkerEvent(
                "result", hash=job.hash, extra=extra, elapsed=time.perf_counter() - started
            )
        )
    runner.close()
    return 0


# --- parent ------------------------------------------------------------------


def _next_event(child: _Child, timeout: float) -> WorkerEvent | None:
    """The child's next event; None when it stopped or ran out of time."""
    try:
        return child.events.get(timeout=timeout)
    except queue.Empty:
        return None


def _lane(
    command: Sequence[str],
    request: CheckRequest,
    todo: queue.SimpleQueue[PresetJob],
    done: queue.SimpleQueue[tuple[PresetJob | None, dict[str, object]]],
) -> None:
    """Feed presets to one child, replacing it after a crash or a hang.

    A preset that ends its child gets one more try: under load a good one
    sometimes does.
    """
    child: _Child | None = None
    retry: PresetJob | None = None
    try:
        while True:
            again = retry is not None
            try:
                job = retry or todo.get_nowait()
            except queue.Empty:
                return
            retry = None
            if child is None:
                child = _Child(command, request)
                event = _next_event(child, START_TIMEOUT_SEC)
                if event is None or event.type != "ready":
                    reason = "the checker did not start" if event is None else event.message
                    done.put((None, {"fatal": reason}))
                    return
                done.put((None, {"renderer": event.message}))
            sent = child.send(job)
            event = _next_event(child, PRESET_TIMEOUT_SEC) if sent else None
            if event is not None and event.type == "result":
                done.put((job, event.extra))
                continue
            child.kill()
            child = None
            if again:
                done.put((job, {"error": "crashed or timed out"}))
            else:
                retry = job
    finally:
        if child is not None:
            child.kill()
        done.put((None, {"ended": True}))


def library_jobs(db: Path, *, favourites: bool) -> list[PresetJob]:
    """One job per preset content hash, blacklisted presets included."""
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        where = "WHERE hash IN (SELECT hash FROM favourites)" if favourites else ""
        rows = conn.execute(
            f"SELECT hash, MIN(path) FROM files {where} GROUP BY hash ORDER BY hash"
        ).fetchall()
    finally:
        conn.close()
    return [PresetJob(hash=digest, path=path) for digest, path in rows]


def read_results(path: Path) -> dict[str, dict[str, object]]:
    """Results by content hash; a line from another measurement is ignored."""
    if not path.is_file():
        return {}
    rows = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line)
    return {row["hash"]: row for row in rows if row.get("version") == MEASURE_VERSION}


def write_shipped(results: Mapping[str, Mapping[str, object]], path: Path) -> int:
    """Write the traits file Cleave ships from *results*; how many presets it
    holds. Presets that could not be measured are left out."""
    rows = [
        f"{json.dumps(digest)}:{json.dumps([row[name] for name in TRAITS], separators=(',', ':'))}"
        for digest, row in sorted(results.items())
        if "error" not in row
    ]
    head = f'{{"version":{MEASURE_VERSION},"traits":{json.dumps(TRAITS)},"presets":{{\n'
    path.write_text(head + ",\n".join(rows) + "\n}}\n", encoding="utf-8")
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--out", type=Path, help="results file, one JSON line per preset")
    parser.add_argument("--db", type=Path, default=library_db_path())
    parser.add_argument("--favourites", action="store_true", help="only favourites")
    parser.add_argument("--shuffle", type=int, metavar="SEED", help="measure in another order")
    parser.add_argument("--limit", type=int, help="stop after this many presets")
    parser.add_argument("--jobs", type=int, default=4, help="renders at once (default 4)")
    parser.add_argument("--ship", action="store_true", help="then write the traits file Cleave ships")
    parser.add_argument("--stills", type=Path, metavar="DIR", help="also keep small frames here")
    args = parser.parse_args()
    if args.worker:
        return run_worker(args.stills)
    if args.out is None:
        parser.error("--out is required")

    jobs = library_jobs(args.db, favourites=args.favourites)
    if args.shuffle is not None:
        random.Random(args.shuffle).shuffle(jobs)
    if args.limit is not None:
        jobs = jobs[: args.limit]
    held = read_results(args.out)
    jobs = [job for job in jobs if job.hash not in held]
    print(f"{len(jobs):,} presets to measure, {len(held):,} already done", file=sys.stderr)
    if jobs and not measure_all(jobs, args):
        return 1
    if args.ship:
        count = write_shipped(read_results(args.out), traits_path())
        print(f"wrote {count:,} presets to {traits_path()}", file=sys.stderr)
    return 0


def measure_all(jobs: Sequence[PresetJob], args: argparse.Namespace) -> bool:
    """Measure *jobs* into ``args.out``; False when the renderer would not start."""
    command = [sys.executable, str(Path(__file__).resolve()), "--worker"]
    if args.stills is not None:
        args.stills.mkdir(parents=True, exist_ok=True)
        command += ["--stills", str(args.stills.resolve())]
    request = CheckRequest(
        checks=(), texture_paths=tuple(str(p) for p in default_texture_paths())
    )
    todo: queue.SimpleQueue[PresetJob] = queue.SimpleQueue()
    for job in jobs:
        todo.put(job)
    done: queue.SimpleQueue[tuple[PresetJob | None, dict[str, object]]] = queue.SimpleQueue()
    alive = max(1, min(args.jobs, len(jobs)))
    for _ in range(alive):
        threading.Thread(target=_lane, args=(command, request, todo, done), daemon=True).start()

    started = time.monotonic()
    finished = failed = 0
    fatal = ""
    renderers: set[str] = set()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("a", encoding="utf-8") as fh:
        while alive:
            job, extra = done.get()
            if job is None:
                alive -= "ended" in extra
                fatal = fatal or str(extra.get("fatal", ""))
                renderer = extra.get("renderer")
                if renderer is not None and renderer not in renderers:
                    renderers.add(str(renderer))
                    print(f"rendering on {renderer}", file=sys.stderr)
                continue
            finished += 1
            failed += "error" in extra
            row = {"version": MEASURE_VERSION, "hash": job.hash, "name": Path(job.path).name}
            fh.write(json.dumps({**row, **extra}) + "\n")
            fh.flush()
            if finished % 25 == 0 or finished == len(jobs):
                rate = (time.monotonic() - started) / finished
                print(
                    f"{finished:,}/{len(jobs):,}  {rate:.2f} s each, {failed} failed",
                    file=sys.stderr,
                )
    if fatal:
        print(f"error: {fatal}", file=sys.stderr)
    return not fatal


if __name__ == "__main__":
    raise SystemExit(main())
