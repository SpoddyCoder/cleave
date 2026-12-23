"""Several small tone grids read back together, without waiting for the GPU.

The Mixer's meters sample every layer and the finished frame. All the grids
of one frame are drawn into one small texture and copied into one pixel buffer
with a fence behind it. A buffer is read only once its fence has signalled, so
a GPU running a few frames behind makes the meters later, never the frame.

``GlPostProcess.queue_meter_grids`` draws the grids; this module places them
in the texture and owns the buffers.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import moderngl
import numpy as np
from OpenGL.GL import (
    GL_ALREADY_SIGNALED,
    GL_CONDITION_SATISFIED,
    GL_SYNC_GPU_COMMANDS_COMPLETE,
    glClientWaitSync,
    glDeleteSync,
    glFenceSync,
)

# Frames that may be in flight before a frame goes unsampled.
METER_GRID_BUFFERS = 3
_COMPONENTS = 2
_CELL_BYTES = _COMPONENTS * 4


@dataclass(frozen=True)
class MeterGridSource:
    """A texture to sample, and the size of its grid."""

    key: str
    texture_id: int
    width: int
    height: int
    grid_width: int
    grid_height: int


# (x, y, w, h) of a grid inside the shared texture.
_Rect = tuple[int, int, int, int]
PlacedGrids = list[tuple[MeterGridSource, _Rect]]


def place_grids(sources: Sequence[MeterGridSource]) -> PlacedGrids:
    """Lay the drawable grids out in rows no wider than the widest one."""
    drawable = [
        source
        for source in sources
        if source.texture_id and source.width > 0 and source.height > 0
    ]
    row_width = max((source.grid_width for source in drawable), default=0)
    placed: PlacedGrids = []
    x = y = row_height = 0
    for source in drawable:
        if x + source.grid_width > row_width:
            x, y, row_height = 0, y + row_height, 0
        placed.append((source, (x, y, source.grid_width, source.grid_height)))
        x += source.grid_width
        row_height = max(row_height, source.grid_height)
    return placed


@dataclass
class _InFlight:
    buffer: moderngl.Buffer
    fence: Any
    size: tuple[int, int]
    rects: dict[str, _Rect]


def _signalled(fence: Any) -> bool:
    # A zero timeout asks without waiting. The flip flushes the fence.
    status = glClientWaitSync(fence, 0, 0)
    return status in (GL_ALREADY_SIGNALED, GL_CONDITION_SATISFIED)


class MeterGridReadback:
    """The shared texture and its ring of pixel buffers."""

    def __init__(self, ctx: moderngl.Context) -> None:
        self._ctx = ctx
        self._tex: moderngl.Texture | None = None
        self._fbo: moderngl.Framebuffer | None = None
        self._size = (0, 0)
        self._free: list[moderngl.Buffer] = []
        self._in_flight: deque[_InFlight] = deque()

    @property
    def has_room(self) -> bool:
        return len(self._in_flight) < METER_GRID_BUFFERS

    def place(self, sources: Sequence[MeterGridSource]) -> PlacedGrids:
        return place_grids(sources)

    def target(self, placed: PlacedGrids) -> moderngl.Framebuffer:
        """The framebuffer to draw *placed* into, grown to hold it."""
        width = max(x + w for _source, (x, _y, w, _h) in placed)
        height = max(y + h for _source, (_x, y, _w, h) in placed)
        if self._fbo is None or width > self._size[0] or height > self._size[1]:
            size = (max(width, self._size[0]), max(height, self._size[1]))
            self.release()
            self._size = size
            self._tex = self._ctx.texture(size, _COMPONENTS, dtype="f4")
            self._fbo = self._ctx.framebuffer(color_attachments=[self._tex])
            self._free = [
                self._ctx.buffer(reserve=size[0] * size[1] * _CELL_BYTES)
                for _ in range(METER_GRID_BUFFERS)
            ]
        return self._fbo

    def submit(self, placed: PlacedGrids) -> None:
        """Copy the drawn grids into a free buffer, with a fence behind them."""
        assert self._fbo is not None
        buffer = self._free.pop()
        self._fbo.read_into(
            buffer,
            viewport=(0, 0, *self._size),
            components=_COMPONENTS,
            alignment=1,
            dtype="f4",
        )
        self._in_flight.append(
            _InFlight(
                buffer=buffer,
                fence=glFenceSync(GL_SYNC_GPU_COMMANDS_COMPLETE, 0),
                size=self._size,
                rects={source.key: rect for source, rect in placed},
            )
        )

    def take_finished(self) -> dict[str, np.ndarray] | None:
        """The newest finished set of grids, or None. Older ones are skipped."""
        newest: _InFlight | None = None
        while self._in_flight and _signalled(self._in_flight[0].fence):
            newest = self._in_flight.popleft()
            self._retire(newest)
        if newest is None:
            return None
        width, height = newest.size
        cells = np.frombuffer(newest.buffer.read(), dtype=np.float32).reshape(
            height, width, _COMPONENTS
        )
        return {
            key: cells[y : y + h, x : x + w]
            for key, (x, y, w, h) in newest.rects.items()
        }

    def drop(self) -> None:
        """Forget every set in flight."""
        while self._in_flight:
            self._retire(self._in_flight.popleft())

    def release(self) -> None:
        self.drop()
        for buffer in self._free:
            buffer.release()
        self._free = []
        if self._fbo is not None:
            self._fbo.release()
        if self._tex is not None:
            self._tex.release()
        self._fbo = None
        self._tex = None
        self._size = (0, 0)

    def _retire(self, entry: _InFlight) -> None:
        glDeleteSync(entry.fence)
        self._free.append(entry.buffer)
