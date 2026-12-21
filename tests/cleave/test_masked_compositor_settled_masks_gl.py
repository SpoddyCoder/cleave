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
    pygame.display.set_mode((W, H), pygame.OPENGL | pygame.DOUBLEBUF)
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
