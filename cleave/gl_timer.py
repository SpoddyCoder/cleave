"""GPU section times from timestamp queries, read without waiting for the GPU.

A section is two timestamps: one queued where it begins and one where it ends.
Results land a few frames later, so frames wait in a short queue and are read
only once the driver says they are finished. While the queue is full, new
frames go untimed. Nothing here makes the CPU wait. The queries still cost some
CPU time, so only one frame in ``SAMPLE_EVERY`` is timed.

Mesa's D3D12 driver (WSL) returns a clock that never moves. Such frames are
dropped, so the GPU reads as unknown rather than idle.

A section's span includes any time the GPU sat idle inside it, waiting for the
CPU to send more work. On a frame limited by the CPU, read a GPU time that
matches its section's CPU time as an upper bound.
"""

from __future__ import annotations

import ctypes
from collections import deque
from dataclasses import dataclass, field

from OpenGL.GL import (
    GL_QUERY_COUNTER_BITS,
    GL_QUERY_RESULT,
    GL_QUERY_RESULT_AVAILABLE,
    GL_TIMESTAMP,
    glDeleteQueries,
    glGenQueries,
    glGetQueryiv,
    glGetQueryObjectui64v,
    glGetQueryObjectuiv,
    glQueryCounter,
)

# Frames whose results may be outstanding before new frames go untimed.
MAX_FRAMES_IN_FLIGHT = 5
SAMPLE_EVERY = 3
_QUERY_BATCH = 32


@dataclass
class _Span:
    name: str
    start: int
    parent: _Span | None
    end: int = 0


@dataclass
class _Frame:
    spans: list[_Span] = field(default_factory=list)
    # The query issued last; once it is ready, so are the ones before it.
    last_query: int = 0


def _timestamps_supported() -> bool:
    if not glQueryCounter:
        return False
    bits = (ctypes.c_int * 1)()
    glGetQueryiv(GL_TIMESTAMP, GL_QUERY_COUNTER_BITS, bits)
    return bits[0] > 0


def _query_ready(query: int) -> bool:
    ready = (ctypes.c_uint * 1)()
    glGetQueryObjectuiv(query, GL_QUERY_RESULT_AVAILABLE, ready)
    return bool(ready[0])


def _query_ns(query: int) -> int:
    result = (ctypes.c_uint64 * 1)()
    glGetQueryObjectui64v(query, GL_QUERY_RESULT, result)
    return int(result[0])


class GpuTimer:
    """Times nested GPU sections. Makes no GL call until the first section."""

    def __init__(self, sample_every: int = SAMPLE_EVERY) -> None:
        self._sample_every = sample_every
        self._frame_index = 0
        self._supported: bool | None = None
        self._free: list[int] = []
        self._all: list[int] = []
        self._frame = _Frame()
        self._open: list[_Span] = []
        self._in_flight: deque[_Frame] = deque()
        self._recording = True

    def begin(self, name: str) -> None:
        """Open section *name* inside whichever section is already open."""
        if not self._recording:
            return
        if self._supported is None:
            self._supported = _timestamps_supported()
        if not self._supported:
            self._recording = False
            return
        parent = self._open[-1] if self._open else None
        span = _Span(name, self._stamp(), parent)
        self._frame.spans.append(span)
        self._open.append(span)

    def end(self) -> None:
        """Close the section opened last."""
        if self._open:
            self._open.pop().end = self._stamp()

    def end_frame(self) -> list[dict[str, float]]:
        """Close the frame; return every timed frame finished since the last call.

        Each is milliseconds by section, less the sections nested inside it.
        """
        if self._supported is None or not self._supported:
            return []
        if self._frame.spans:
            self._in_flight.append(self._frame)
            self._frame = _Frame()
        finished: list[dict[str, float]] = []
        while self._in_flight and _query_ready(self._in_flight[0].last_query):
            times = self._resolve(self._in_flight.popleft())
            if any(times.values()):
                finished.append(times)
        self._frame_index += 1
        self._recording = (
            self._frame_index % self._sample_every == 0
            and len(self._in_flight) < MAX_FRAMES_IN_FLIGHT
        )
        return finished

    def reset(self) -> None:
        """Drop every open and unread section and free the queries."""
        if self._all:
            glDeleteQueries(len(self._all), self._all)
        self._all = []
        self._free = []
        self._frame = _Frame()
        self._open = []
        self._in_flight.clear()
        self._recording = self._supported is not False

    def _stamp(self) -> int:
        if not self._free:
            batch = [int(query) for query in glGenQueries(_QUERY_BATCH)]
            self._all.extend(batch)
            self._free.extend(batch)
        query = self._free.pop()
        glQueryCounter(query, GL_TIMESTAMP)
        self._frame.last_query = query
        return query

    def _resolve(self, frame: _Frame) -> dict[str, float]:
        times: dict[str, float] = {}
        for span in frame.spans:
            ms = (_query_ns(span.end) - _query_ns(span.start)) / 1e6
            times[span.name] = times.get(span.name, 0.0) + ms
            if span.parent is not None:
                times[span.parent.name] -= ms
            self._free.extend((span.start, span.end))
        return times
