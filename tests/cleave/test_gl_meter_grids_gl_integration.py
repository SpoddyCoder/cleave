"""OpenGL integration: many tone grids share one texture and one readback."""

from __future__ import annotations

import numpy as np
import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import (  # noqa: E402
    GL_COLOR_BUFFER_BIT,
    GL_SCISSOR_TEST,
    glClear,
    glClearColor,
    glDisable,
    glEnable,
    glFinish,
    glScissor,
)

from cleave import gl_meter_grids  # noqa: E402
from cleave.gl_compositor import GlCompositor  # noqa: E402
from cleave.gl_meter_grids import (  # noqa: E402
    METER_GRID_BUFFERS,
    MeterGridSource,
    place_grids,
)
from cleave.gl_post_process import GlPostProcess  # noqa: E402

_SIZE = 96


@pytest.fixture
def gl():
    pygame.init()
    pygame.display.set_mode((128, 128), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    comp = GlCompositor(
        content_width=_SIZE, content_height=_SIZE, display_width=128, display_height=128
    )
    comp.init()
    pp = GlPostProcess()
    pp.init()
    try:
        yield comp, pp
    finally:
        pp.destroy()
        comp.destroy()
        pygame.quit()


def _paint(comp: GlCompositor, name: str, *, top: float, bottom: float, right: float):
    """A layer whose left half is *bottom* under *top*, and right half *right*."""
    fbo = comp.create_layer_fbo(name, _SIZE, _SIZE)
    half = _SIZE // 2
    fbo.bind()
    glEnable(GL_SCISSOR_TEST)
    for rect, grey in (
        ((0, 0, half, half), bottom),
        ((0, half, half, half), top),
        ((half, 0, half, _SIZE), right),
    ):
        glScissor(*rect)
        glClearColor(grey, grey, grey, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)
    glDisable(GL_SCISSOR_TEST)
    fbo.unbind()
    return fbo


def _source(key: str, texture_id: int, grid: tuple[int, int] = (16, 9)) -> MeterGridSource:
    return MeterGridSource(key, texture_id, _SIZE, _SIZE, *grid)


def test_each_grid_matches_the_same_texture_sampled_alone(gl) -> None:
    comp, pp = gl
    sources = [
        _source(
            f"layer_{i}",
            _paint(comp, f"l{i}", top=0.1 * i, bottom=1.0 - 0.1 * i, right=0.5).texture_id,
            (64, 36) if i == 0 else (16, 9),
        )
        for i in range(9)
    ]
    with pp.batch():
        assert pp.queue_meter_grids(sources) is None
    glFinish()
    with pp.batch():
        together = pp.queue_meter_grids(sources)

    assert together is not None and set(together) == {s.key for s in sources}
    for source in sources:
        size = {"grid_width": source.grid_width, "grid_height": source.grid_height}
        pp.drop_queued_tone_grid()
        pp.queue_tone_grid(source.texture_id, _SIZE, _SIZE, **size)
        alone = pp.queue_tone_grid(source.texture_id, _SIZE, _SIZE, **size)
        assert np.array_equal(together[source.key], alone), source.key


def test_a_gpu_that_is_behind_is_never_waited_for(gl, monkeypatch) -> None:
    comp, pp = gl
    source = _source("a", _paint(comp, "a", top=1.0, bottom=1.0, right=1.0).texture_id)
    with monkeypatch.context() as patch:
        patch.setattr(gl_meter_grids, "_signalled", lambda _fence: False)
        for _ in range(METER_GRID_BUFFERS + 3):
            assert pp.queue_meter_grids([source]) is None
        assert not pp._meter_grids.has_room

    glFinish()
    grids = pp.queue_meter_grids([source])
    assert grids is not None
    assert float(grids["a"][..., 0].mean()) == pytest.approx(1.0, abs=0.01)


def test_dropped_grids_never_arrive(gl) -> None:
    comp, pp = gl
    source = _source("a", _paint(comp, "a", top=1.0, bottom=1.0, right=1.0).texture_id)
    pp.queue_meter_grids([source])
    pp.drop_meter_grids()
    glFinish()
    assert pp.queue_meter_grids([source]) is None


def test_more_layers_than_before_grow_the_texture(gl) -> None:
    comp, pp = gl
    texture_id = _paint(comp, "a", top=0.6, bottom=0.6, right=0.6).texture_id
    pp.queue_meter_grids([_source("a", texture_id)])
    many = [_source(f"s{i}", texture_id, (64, 36)) for i in range(4)]
    pp.queue_meter_grids(many)
    glFinish()
    grids = pp.queue_meter_grids(many)
    assert grids is not None and set(grids) == {s.key for s in many}
    for grid in grids.values():
        assert float(grid[..., 0].mean()) == pytest.approx(0.6, abs=0.01)


def test_the_limiters_grid_is_unchanged_by_meters_between_its_calls(gl) -> None:
    comp, pp = gl
    layer = _paint(comp, "a", top=0.2, bottom=0.9, right=0.4).texture_id
    other = _paint(comp, "b", top=1.0, bottom=1.0, right=1.0).texture_id
    pp.queue_tone_grid(layer, _SIZE, _SIZE)
    alone = pp.queue_tone_grid(layer, _SIZE, _SIZE)
    pp.queue_meter_grids([_source("b", other), _source("c", other, (64, 36))])
    beside = pp.queue_tone_grid(layer, _SIZE, _SIZE)
    assert np.array_equal(alone, beside)


def test_grids_are_placed_without_overlap_and_empty_sources_are_left_out() -> None:
    sources = [_source("out", 1, (64, 36)), _source("gone", 0)]
    sources += [_source(f"l{i}", 1) for i in range(8)]
    placed = place_grids(sources)
    assert "gone" not in {source.key for source, _rect in placed}
    cells = np.zeros((54, 64), dtype=int)
    for _source_, (x, y, w, h) in placed:
        cells[y : y + h, x : x + w] += 1
    assert cells.max() == 1 and cells.min() == 1
    assert place_grids([]) == []
