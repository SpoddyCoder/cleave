"""The masks drawn on the frame a split wipe ends: right, and cheap to build."""

from __future__ import annotations

import numpy as np
import pytest

pygame = pytest.importorskip("pygame")

from cleave import gl_masked_compositor  # noqa: E402
from cleave.gl_compositor import GlCompositor  # noqa: E402
from cleave.gl_masked_compositor import GlMaskedCompositor  # noqa: E402
from cleave.layer_composite import LayerCompositeRequest  # noqa: E402
from cleave.split_mask import (  # noqa: E402
    SplitMaskParams,
    generate_hard_mask,
    generate_soft_weights,
)
from cleave.split_transition import MaskTransition, mask_transition_kind  # noqa: E402

W, H = 160, 90
_FROM = (True, True, False, False)
_TO = (True, False, True, True)


@pytest.fixture
def gl_context():
    pygame.init()
    pygame.display.set_mode((W, H), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    comp = GlCompositor(
        content_width=W, content_height=H, display_width=W, display_height=H
    )
    comp.init()
    masked = GlMaskedCompositor(W, H)
    masked.init()
    try:
        yield comp, masked
    finally:
        masked.release()
        comp.destroy()
        pygame.quit()


def _params(mask_type: str, feather_pct: int, invert: bool = False) -> SplitMaskParams:
    return SplitMaskParams(
        mask_type=mask_type, feather_pct=feather_pct, density=2.0, invert=invert, seed=3
    )


def _finish_wipe(comp, masked, params, monkeypatch=None, seen=None) -> None:
    layers = [
        comp.create_layer_fbo(f"l{i}", W, H, opacity=1.0, blend_mode="screen")
        for i in range(4)
    ]
    for t_sec in (1.0, 1.5, 2.0):
        if t_sec == 2.0 and monkeypatch is not None:
            real = gl_masked_compositor.generate_soft_weight_fields

            def spy(mask_type, width, height, *args, **kwargs):
                seen.append((width, height))
                return real(mask_type, width, height, *args, **kwargs)

            monkeypatch.setattr(
                gl_masked_compositor, "generate_soft_weight_fields", spy
            )
        transition = None
        if t_sec == 1.0:
            transition = MaskTransition(
                kind=mask_transition_kind(params.mask_type),
                start_sec=1.0,
                duration=1.0,
                from_slots=_FROM,
            )
        masked.composite(
            LayerCompositeRequest(
                target_fbo_id=comp.content_fbo_id,
                layers=layers,
                color_format=comp.color_format,
                mask=params,
                active_slots=_TO,
                song_time_sec=t_sec,
                transition=transition,
            )
        )


@pytest.mark.parametrize("invert", [False, True])
@pytest.mark.parametrize("feather_pct", [20, 100])
@pytest.mark.parametrize("mask_type", ["strips", "bars", "radial", "checker"])
def test_settled_soft_weights_match_the_reference(
    gl_context, mask_type, feather_pct, invert
) -> None:
    comp, masked = gl_context
    _finish_wipe(comp, masked, _params(mask_type, feather_pct, invert))
    drawn = np.frombuffer(
        masked._weight_array_mgl.read(alignment=1), dtype=np.uint8
    ).reshape(4, H, W)
    expected = generate_soft_weights(
        mask_type,
        W,
        H,
        4,
        density=2.0,
        invert=invert,
        seed=3,
        active_flags=_TO,
        feather_pct=feather_pct,
    ).transpose(2, 0, 1)
    assert np.abs(drawn.astype(int) - expected.astype(int)).max() <= 2


@pytest.mark.parametrize("mask_type", ["strips", "bars", "radial", "checker"])
def test_settled_hard_mask_matches_the_reference(gl_context, mask_type) -> None:
    comp, masked = gl_context
    _finish_wipe(comp, masked, _params(mask_type, 0))
    drawn = np.frombuffer(
        masked._bind_mask_mgl().read(alignment=1), dtype=np.uint8
    ).reshape(H, W)
    expected = generate_hard_mask(
        mask_type, W, H, 4, density=2.0, seed=3, active_flags=_TO
    )
    # Pixels exactly on a radial edge may round either way on the GPU.
    assert np.mean(drawn != expected) < 0.005


@pytest.mark.parametrize("feather_pct", [0, 50])
@pytest.mark.parametrize("mask_type", ["strips", "bars", "radial", "checker", "plasma"])
def test_last_wipe_frame_builds_no_full_size_weight_fields(
    gl_context, monkeypatch, mask_type, feather_pct
) -> None:
    comp, masked = gl_context
    seen: list[tuple[int, int]] = []
    _finish_wipe(comp, masked, _params(mask_type, feather_pct), monkeypatch, seen)
    assert all(width * 4 <= W and height * 4 <= H for width, height in seen)
    fields = masked._current_weight_fields
    assert fields is not None and fields.shape[2] * 4 <= W
    shares = masked.region_shares(2.0)
    assert shares is not None and sum(shares) == pytest.approx(1.0)
    assert [share > 0.0 for share in shares] == list(_TO)


def _read_weights(tex) -> np.ndarray:
    width, height, count = tex.size
    raw = np.frombuffer(tex.read(alignment=1), dtype=np.uint8)
    return raw.reshape(count, height, width).astype(int)


def _composite(comp, masked, layers, params, active, t_sec, from_slots=None) -> None:
    transition = None
    if from_slots is not None:
        transition = MaskTransition(
            kind="weight_field", start_sec=t_sec, duration=1.0, from_slots=from_slots
        )
    masked.composite(
        LayerCompositeRequest(
            target_fbo_id=comp.content_fbo_id,
            layers=layers,
            color_format=comp.color_format,
            mask=params,
            active_slots=active,
            song_time_sec=t_sec,
            transition=transition,
        )
    )


def _layers(comp, count: int = 4) -> list:
    return [
        comp.create_layer_fbo(f"l{i}", W, H, opacity=1.0, blend_mode="screen")
        for i in range(count)
    ]


@pytest.mark.parametrize("invert", [False, True])
@pytest.mark.parametrize("feather_pct", [0, 50])
def test_first_checker_wipe_frame_draws_both_ends(
    gl_context, feather_pct, invert
) -> None:
    comp, masked = gl_context
    params = _params("checker", feather_pct, invert)
    _composite(comp, masked, _layers(comp), params, _TO, 1.0, _FROM)
    for tex, slots in (
        (masked._transition_old_tex, _FROM),
        (masked._transition_target_tex, _TO),
    ):
        drawn = _read_weights(tex)
        height, width = drawn.shape[1:]
        kwargs = dict(density=2.0, invert=invert, active_flags=slots)
        if feather_pct == 0:
            winner = generate_hard_mask("checker", width, height, 4, **kwargs)
            assert set(np.unique(drawn)) == {0, 255}
            assert np.mean(np.argmax(drawn, axis=0) != winner) < 0.1
        else:
            expected = generate_soft_weights(
                "checker", width, height, 4, feather_pct=feather_pct, **kwargs
            ).transpose(2, 0, 1)
            assert np.abs(drawn - expected.astype(int)).max() <= 2


@pytest.mark.parametrize("feather_pct", [0, 50])
@pytest.mark.parametrize("mask_type", ["checker", "plasma"])
def test_first_wipe_frame_builds_only_small_fields(
    gl_context, monkeypatch, mask_type, feather_pct
) -> None:
    comp, masked = gl_context
    seen: list[tuple[int, int]] = []
    real = gl_masked_compositor.generate_soft_weight_fields

    def spy(mask_type, width, height, *args, **kwargs):
        seen.append((width, height))
        return real(mask_type, width, height, *args, **kwargs)

    monkeypatch.setattr(gl_masked_compositor, "generate_soft_weight_fields", spy)
    layers = _layers(comp)
    params = _params(mask_type, feather_pct)
    _composite(comp, masked, layers, params, _FROM, 0.0)
    _composite(comp, masked, layers, params, _TO, 1.0, _FROM)
    # One per slot set: the settled fields are reused as the wipe's start.
    assert len(seen) == 2
    assert all(width * 8 <= W and height * 8 <= H for width, height in seen)
    assert masked.live_slots(_TO, 1.5) == (True, True, True, True)


@pytest.mark.parametrize("mask_type", ["checker", "plasma"])
def test_interrupted_wipe_starts_from_the_weights_it_reached(
    gl_context, mask_type
) -> None:
    comp, masked = gl_context
    layers = _layers(comp)
    params = _params(mask_type, 50)
    _composite(comp, masked, layers, params, _TO, 1.0, _FROM)
    old = _read_weights(masked._transition_old_tex)
    target = _read_weights(masked._transition_target_tex)
    _composite(comp, masked, layers, params, (True,) * 4, 1.25, _TO)
    reached = _read_weights(masked._transition_old_tex)
    assert np.abs(reached - (old * 0.75 + target * 0.25)).max() <= 1.5


@pytest.mark.parametrize("mask_type", ["checker", "plasma"])
@pytest.mark.parametrize("interrupted", [False, True])
def test_wipe_survives_a_change_in_layer_count(
    gl_context, mask_type, interrupted
) -> None:
    comp, masked = gl_context
    layers = _layers(comp, 5)
    params = _params(mask_type, 50)
    if interrupted:
        _composite(comp, masked, layers[:4], params, _TO, 1.0, _FROM)
    else:
        _composite(comp, masked, layers[:4], params, _TO, 1.0)
    _composite(comp, masked, layers, params, (*_TO, True), 1.5, _TO)
    assert not _read_weights(masked._transition_old_tex)[4].any()
    _composite(comp, masked, layers[:3], params, _TO[:3], 1.75, (*_TO, True))
    assert masked._transition_old_tex.layers == 3
