"""OpenGL integration: layers of every type draw in the one order, on either side
of the Post-FX line, through the same two steps live play and a render take."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

pygame = pytest.importorskip("pygame")
from OpenGL.GL import (  # noqa: E402
    GL_COLOR_BUFFER_BIT,
    GL_FLOAT,
    GL_FRAMEBUFFER,
    GL_RGB,
    glBindFramebuffer,
    glClear,
    glClearColor,
    glReadPixels,
)

from cleave.effects.runtime import EffectRuntime  # noqa: E402
from cleave.gl_color_format import RGBA16F  # noqa: E402
from cleave.gl_compositor import GlCompositor  # noqa: E402
from cleave.gl_masked_compositor import GlMaskedCompositor  # noqa: E402
from cleave.gl_post_process import GlPostProcess  # noqa: E402
from cleave.layer_order import POST_FX_LINE  # noqa: E402
from cleave.output_encoding import (  # noqa: E402
    SDR_OUTPUT,
    OutputEncoding,
    pq_encode,
)
from cleave.placement import CardPlacement, Placement  # noqa: E402
from cleave.preset_playlist import PresetPlaylist  # noqa: E402
from cleave.timeline import TimelineLane  # noqa: E402
from cleave.viz import layer_pipeline  # noqa: E402
from cleave.viz.app import VisualizerCore, tick_frame_core  # noqa: E402
from cleave.viz.frame_finish import finish_content_frame  # noqa: E402
from cleave.viz.layer import StemLayer  # noqa: E402
from cleave.viz.layer_stack import CardPanelCaches, FrameText  # noqa: E402
from cleave.viz.session import (  # noqa: E402
    LayerRuntime,
    TextLayersRuntime,
    TuningSession,
    set_layer_order,
)
from cleave.viz.visual_limiter import VisualLimiterState  # noqa: E402
from tests.support.text_cards import text_clip, text_layer  # noqa: E402

W, H = 320, 180
SONG = 60.0
RED, GREEN, BLUE = (0.7, 0.0, 0.0), (0.0, 0.7, 0.0), (0.0, 0.0, 0.7)
WHITE = (1.0, 1.0, 1.0)
TEXT = "text_layer:text_1"
STEP = 3.0 / 255.0
# White once the display transform has fitted it.
FITTED_WHITE = (0.944,) * 3
# A box over the left of the frame.
LEFT = Placement(0.15, 0.5, 0.3, 1.0)
HDR = OutputEncoding(bits=10, transfer="pq", peak_nits=1000, sdr_white_nits=203)


class _FlatPreset:
    """A projectM stand-in that fills its canvas with one colour."""

    load_failed = False

    def __init__(self, colour: tuple[float, float, float]) -> None:
        self.colour = colour

    def __getattr__(self, name: str) -> MagicMock:
        return MagicMock(return_value=())

    def render_to_fbo(self, _fbo_id: int) -> None:
        glClearColor(*self.colour, 1.0)
        glClear(GL_COLOR_BUFFER_BIT)


@pytest.fixture(scope="module")
def gl():
    pygame.init()
    pygame.display.set_mode((W, H), pygame.OPENGL | pygame.DOUBLEBUF | pygame.HIDDEN)
    comp = GlCompositor(content_width=W, content_height=H, color_format=RGBA16F)
    comp.init()
    post = GlPostProcess(color_format=RGBA16F)
    post.init()
    try:
        yield comp, post
    finally:
        post.destroy()
        comp.destroy()
        pygame.quit()


class _Frames:
    """Two flat visualizers, ``layer_1`` in front, and one white block of text
    low in the middle of the frame. Post-FX and the Washout Guards are off until
    a test turns them on."""

    def __init__(self, gl) -> None:
        self.comp, self.post = gl
        self.masked = GlMaskedCompositor(W, H, color_format=RGBA16F)
        self.masked.init()
        playlist = PresetPlaylist(current_dir=Path("/tmp"), paths=(), index=0)
        clip = text_clip(0.0, SONG, "WORDS", placement=CardPlacement("centre", 0.5, 0.75))
        look = clip.look
        white = (255, 255, 255)
        look = replace(
            look,
            body=replace(look.body, colour=white, font_size=160),
            background=replace(
                look.background,
                colour=white,
                opacity=1.0,
                border=replace(look.background.border, width=0),
            ),
            animation=replace(look.animation, type="none"),
        )
        slots = ("layer_1", "layer_2")
        self.session = TuningSession(
            layer_order=[TEXT, POST_FX_LINE, *slots],
            layers={
                slot: LayerRuntime(
                    playlist=playlist,
                    browse_floor=Path("/tmp"),
                    stem="drums",
                    opacity_pct=100,
                    blend_mode="solid",
                    follow_stem=False,
                )
                for slot in slots
            },
            text=TextLayersRuntime(text_layers=[text_layer(replace(clip, look=look))]),
        )
        self.session.post_fx.fade.enabled = False
        self.session.layout.washout_guards = False
        self.layers: dict[str, StemLayer] = {}
        for slot, colour in zip(slots, (RED, GREEN)):
            self.session.timeline.lanes[slot] = TimelineLane(baseline=1.0, cues=[])
            self.layers[slot] = StemLayer(
                slot=slot,
                pm=_FlatPreset(colour),  # type: ignore[arg-type]
                fbo=self.comp.create_layer_fbo(slot, W, H, opacity=1.0),
                playlist=playlist,
            )
        self.core = VisualizerCore(
            seed=SimpleNamespace(  # type: ignore[arg-type]
                session=self.session,
                duration_sec=SONG,
                pcm_bank=MagicMock(),
                effect_runtime=EffectRuntime(),
                signals=None,
            ),
            layers=list(self.layers.values()),
            layers_by_slot=self.layers,
            compositor=self.comp,
            post_process=self.post,
            masked_compositor=self.masked,
            visual_limiter=VisualLimiterState(),
        )
        self.panel_cache: CardPanelCaches | None = None
        self.probed: np.ndarray | None = None

    def order(self, *keys: str) -> None:
        set_layer_order(self.session, keys)

    def draw(
        self,
        t_sec: float = 10.0,
        *,
        paused: bool = False,
        blank: bool = False,
        output: OutputEncoding = SDR_OUTPUT,
    ) -> np.ndarray:
        """The finished frame, top row first."""
        text = FrameText(SONG, panel_cache=self.panel_cache)
        tick_frame_core(
            self.core,
            t_sec,
            paused=paused,
            was_paused=paused,
            pm_time_sec=t_sec,
            text=text,
            blank_visualizers=blank,
        )
        finish_content_frame(
            self.core,
            t_sec,
            text=text,
            blank_visualizers=blank,
            output=output,
            output_probe=lambda *_size: setattr(self, "probed", self.read()),
        )
        return self.read()

    def read(self) -> np.ndarray:
        glBindFramebuffer(GL_FRAMEBUFFER, self.comp.content_fbo_id)
        raw = glReadPixels(0, 0, W, H, GL_RGB, GL_FLOAT)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        return np.frombuffer(raw, dtype=np.float32).reshape(H, W, 3)[::-1].copy()

    def close(self) -> None:
        self.masked.release()
        for slot in self.layers:
            self.comp.remove_layer_fbo(slot)


@pytest.fixture
def frames(gl, monkeypatch):
    monkeypatch.setattr(layer_pipeline, "_feed_layer_pcm", lambda *_a, **_k: None)
    made = _Frames(gl)
    yield made
    made.close()


def _text(frame: np.ndarray) -> np.ndarray:
    """The middle of the text's panel, which is as white as its letters."""
    return frame[round(H * 0.75), W // 2]


def _corner(frame: np.ndarray) -> np.ndarray:
    return frame[5, 5]


def _is(pixel: np.ndarray, colour: tuple[float, float, float], atol: float = STEP) -> bool:
    return bool(np.allclose(pixel, colour, atol=atol))


def test_a_visualizer_covers_the_text_behind_it(frames) -> None:
    assert _is(_text(frames.draw()), WHITE)
    frames.order(POST_FX_LINE, "layer_1", TEXT, "layer_2")
    assert np.ptp(frames.draw()[..., 0]) < STEP
    # In a box to the left, it leaves the words beside it alone.
    front = frames.session.layers["layer_1"]
    front.placed, front.placement = True, LEFT
    frame = frames.draw()
    assert _is(_text(frame), FITTED_WHITE)
    assert _corner(frame)[0] > 0.5 and _corner(frame)[1] < STEP
    assert frame[5, -5][1] > 0.5 and frame[5, -5][0] < STEP


@pytest.mark.parametrize("line", range(4))
def test_where_the_line_is_changes_no_layers_place(frames, line: int) -> None:
    # With Post-FX and the guards off, only the display transform tells.
    order = ["layer_1", TEXT, "layer_2"]
    frames.session.layers["layer_1"].placed = True
    frames.session.layers["layer_1"].placement = Placement(0.25, 0.5, 0.5, 1.0)
    order.insert(line, POST_FX_LINE)
    frames.order(*order)
    frame = frames.draw()
    assert _corner(frame).argmax() == 0
    assert frame[5, -5].argmax() == 1
    assert _is(frame[round(H * 0.75), W // 2 + 4], WHITE, atol=0.06)
    assert frame[round(H * 0.75), W // 2 - 4].argmax() == 0


def _fade(frames) -> None:
    fade = frames.session.post_fx.fade
    fade.enabled, fade.fade_in.start, fade.fade_in.end = True, 20.0, 30.0


def _colour(frames) -> None:
    colour = frames.session.post_fx.colour
    colour.enabled, colour.brightness_pct = True, 50


def _bloom(frames) -> None:
    bloom = frames.session.post_fx.bloom
    bloom.enabled, bloom.strength_pct, bloom.threshold_pct = True, 100, 20


def _mirror(frames) -> None:
    mirror = frames.session.post_fx.mirror
    mirror.enabled, mirror.mode = True, "vertical"


@pytest.mark.parametrize("effect", [_fade, _colour, _bloom, _mirror])
def test_each_post_fx_effect_reaches_text_below_the_line_and_none_above(
    frames, effect
) -> None:
    for slot in ("layer_1", "layer_2"):
        frames.session.layers[slot].enabled = False
    below = [POST_FX_LINE, TEXT, "layer_1", "layer_2"]
    above = [TEXT, POST_FX_LINE, "layer_1", "layer_2"]
    frames.order(*above)
    plain_above = frames.draw()
    frames.order(*below)
    plain_below = frames.draw()
    effect(frames)
    changed = np.abs(frames.draw() - plain_below)
    assert changed.max() > 0.05
    frames.order(*above)
    assert np.allclose(frames.draw(), plain_above, atol=STEP)


def test_a_visualizer_above_the_line_stays_at_full_strength_through_a_fade(frames) -> None:
    border = frames.session.layers["layer_1"]
    border.placed, border.placement = True, LEFT
    frames.order("layer_1", POST_FX_LINE, TEXT, "layer_2")
    _fade(frames)
    frame = frames.draw()
    assert _is(_corner(frame), RED)
    assert frame[:, W // 2 :].max() < STEP


@pytest.mark.parametrize("mode", ["composite", "per_layer"])
def test_the_guards_leave_a_visualizer_above_the_line_alone(frames, mode: str) -> None:
    pale = (0.98, 0.9, 0.86)
    for layer in frames.layers.values():
        layer.pm.colour = pale
    frames.session.layers["layer_1"].placed = True
    frames.session.layers["layer_1"].placement = LEFT
    layout = frames.session.layout
    layout.washout_guards = True
    for guard in (layout.highlight_rolloff, layout.chroma_boost):
        guard.enabled, guard.mode = True, mode
    layout.highlight_rolloff.threshold_pct = 40
    layout.highlight_rolloff.ceiling_pct = 60
    layout.highlight_rolloff.strength_pct = 100
    frames.order("layer_1", POST_FX_LINE, "layer_2", TEXT)
    playing = frames.draw()
    assert _is(_corner(playing), pale)
    below = playing[5, -5]
    assert below.max() < 0.8

    # Paused, crossing the line puts the guards on the held picture, and back.
    frames.draw(paused=True)
    frames.order(POST_FX_LINE, "layer_1", "layer_2", TEXT)
    assert _is(_corner(frames.draw(paused=True)), tuple(below))
    frames.order("layer_1", POST_FX_LINE, "layer_2", TEXT)
    assert _is(_corner(frames.draw(paused=True)), pale)


def test_a_visualizer_above_the_line_is_no_washout(frames) -> None:
    session = frames.session
    session.layers["layer_1"].blend_mode = "add"
    session.layout.washout_guards = True
    session.layout.highlight_rolloff.enabled = False
    limiter = session.layout.limiter
    limiter.enabled, limiter.threshold = True, 0.2
    frames.layers["layer_1"].pm.colour = WHITE
    session.text.text_layers[0] = replace(session.text.text_layers[0], enabled=False)

    def play(start: float) -> VisualLimiterState:
        for step in range(40):
            frames.draw(start + step / 30.0)
        return frames.core.visual_limiter

    frames.order(TEXT, "layer_1", POST_FX_LINE, "layer_2")
    state = play(5.0)
    assert state.envelope < 0.2
    assert all(state.gain_for(slot) == 1.0 for slot in session.layers)
    # Below the line the same picture washes out.
    frames.order(TEXT, POST_FX_LINE, "layer_1", "layer_2")
    state = play(15.0)
    assert min(state.gain_for(slot) for slot in session.layers) < 0.9
    # Moved above it, the layer comes back to full strength.
    frames.order(TEXT, "layer_1", POST_FX_LINE, "layer_2")
    play(16.5)
    assert frames.core.visual_limiter.gain_for("layer_1") == 1.0


def test_the_mixers_probe_reads_what_is_below_the_line(frames) -> None:
    frames.order("layer_1", POST_FX_LINE, TEXT, "layer_2")
    frame = frames.draw()
    assert _is(_text(frame), RED) and _is(_corner(frame), RED)
    assert frames.probed is not None
    assert _is(_text(frames.probed), FITTED_WHITE)
    assert _corner(frames.probed).argmax() == 1


def _split(frames) -> None:
    layout = frames.session.layout
    layout.mode, layout.pattern, layout.feather_pct = "split", "strips", 0
    layout.transition_unit, layout.transition = "seconds", 1.0


def test_the_split_hides_what_is_behind_it_and_nothing_in_front(frames) -> None:
    _split(frames)
    frames.order(POST_FX_LINE, "layer_1", "layer_2", TEXT)
    hidden = frames.draw()
    assert not _is(_text(hidden), FITTED_WHITE)
    assert {int(colour.argmax()) for colour in hidden[5]} == {0, 1}
    frames.order(POST_FX_LINE, TEXT, "layer_1", "layer_2")
    assert _is(_text(frames.draw()), FITTED_WHITE)
    # With nobody in the split, everything draws.
    frames.order(POST_FX_LINE, "layer_1", "layer_2", TEXT)
    for slot in ("layer_1", "layer_2"):
        frames.session.layers[slot].in_split = False
        frames.session.layers[slot].blend_mode = "screen"
    assert _text(frames.draw(10.0)).min() > 0.5
    for slot in ("layer_1", "layer_2"):
        frames.session.layers[slot].in_split = True
        frames.session.layers[slot].blend_mode = "solid"
    # A placed visualizer keeps its place against the text.
    placed = frames.session.layers["layer_1"]
    placed.placed, placed.placement = True, Placement(0.5, 0.75, 0.2, 0.5)
    frames.order(POST_FX_LINE, "layer_1", TEXT, "layer_2")
    assert _text(frames.draw(20.0)).argmax() == 0
    assert _text(frames.draw(20.0))[1] < STEP
    frames.order(POST_FX_LINE, TEXT, "layer_1", "layer_2")
    assert _is(_text(frames.draw(20.0)), FITTED_WHITE)


def test_crossing_the_line_wipes_the_split(frames) -> None:
    _split(frames)
    session = frames.session
    # Above the line it draws over the whole frame, so watch the picture below.
    session.text.text_layers[0] = replace(session.text.text_layers[0], enabled=False)

    def share() -> float:
        assert frames.probed is not None
        return float((frames.probed[..., 0] > 0.3).mean())

    frames.draw(1.0)
    before = share()
    assert 0.3 < before < 0.7
    session.layers["layer_1"].in_split = False
    frames.order(TEXT, "layer_1", POST_FX_LINE, "layer_2")
    closing = []
    for t_sec in (1.1, 1.35, 1.6, 1.85, 2.5):
        assert _is(_corner(frames.draw(t_sec)), RED)
        closing.append(share())
    assert closing == sorted(closing, reverse=True)
    assert before > closing[2] > closing[-1] == 0.0
    session.layers["layer_1"].in_split = True
    frames.order(TEXT, POST_FX_LINE, "layer_1", "layer_2")
    opening = []
    for t_sec in (2.6, 2.85, 3.1, 3.35, 4.5):
        frames.draw(t_sec)
        opening.append(share())
    assert opening == sorted(opening)
    assert opening[-1] == pytest.approx(before, abs=0.01)


def test_calibration_blanks_the_visualizers_and_keeps_the_text(frames) -> None:
    for order in (
        ("layer_1", POST_FX_LINE, TEXT, "layer_2"),
        (TEXT, "layer_1", POST_FX_LINE, "layer_2"),
    ):
        frames.order(*order)
        frame = frames.draw(blank=True)
        assert frame[: H // 3].max() < STEP
        assert _text(frame).min() > 0.9


def test_white_text_lands_at_sdr_white_on_both_sides_in_an_hdr_render(frames) -> None:
    white = (float(pq_encode(HDR.sdr_white_nits)),) * 3
    for order in (
        (TEXT, POST_FX_LINE, "layer_1", "layer_2"),
        (POST_FX_LINE, TEXT, "layer_1", "layer_2"),
    ):
        frames.order(*order)
        assert _is(_text(frames.draw(output=HDR)), white, atol=3.0 / 1023.0)


def test_a_shader_blend_draws_above_the_line(frames) -> None:
    # It is a post-process pass of its own, which saves GL state itself.
    frames.order(POST_FX_LINE, "layer_2", "layer_1", TEXT)
    plain = _corner(frames.draw())
    frames.session.layers["layer_1"].blend_mode = "colour"
    frames.order("layer_1", POST_FX_LINE, "layer_2", TEXT)
    frame = frames.draw()
    assert np.abs(_corner(frame) - plain).max() > 0.1
    assert np.allclose(frames.draw(), frame, atol=2 * STEP)


def test_the_panel_cache_changes_no_pixels(frames) -> None:
    # Live play caches its panels and a render does not.
    session = frames.session
    second = replace(session.text.text_layers[0], id="text_2")
    session.text.text_layers.append(second)
    session.layer_order.append("text_layer:text_2")
    frames.order(TEXT, "layer_1", POST_FX_LINE, "text_layer:text_2", "layer_2")
    session.layers["layer_1"].blend_mode = "screen"
    rendered = frames.draw()
    frames.panel_cache = CardPanelCaches()
    assert np.array_equal(frames.draw(), rendered)
    assert np.array_equal(frames.draw(), rendered)


@pytest.mark.parametrize("feather", [0, 40])
@pytest.mark.parametrize("output", [SDR_OUTPUT, HDR], ids=["sdr", "hdr"])
def test_the_split_above_the_line_goes_over_the_finished_picture(
    frames, feather, output
) -> None:
    _split(frames)
    layout = frames.session.layout
    layout.feather_pct = feather
    frames.order("layer_1", "layer_2", POST_FX_LINE, TEXT)
    hidden = frames.draw(output=output)
    # What it is drawn over, which is all the light meters see.
    assert frames.probed is not None
    assert _text(frames.probed).min() > 0.5
    assert np.ptp(_text(frames.probed)) < STEP
    assert _is(_corner(frames.probed), (0.0, 0.0, 0.0))
    assert {int(colour.argmax()) for colour in hidden[5]} == {0, 1}
    assert _text(hidden).min() < 0.3
    layout.split_blend_mode = "screen"
    over = frames.draw(output=output)
    assert _text(over).min() > _text(hidden).min() + 0.2
    assert np.allclose(over[5], hidden[5], atol=3 * STEP)
    # A layer in front of it there still shows whole.
    frames.order(TEXT, "layer_1", "layer_2", POST_FX_LINE)
    layout.split_blend_mode = "solid"
    white = (
        (float(pq_encode(HDR.sdr_white_nits)),) * 3 if output is HDR else WHITE
    )
    assert _is(_text(frames.draw(output=output)), white, atol=3.0 / 255.0)
    # With the visualizers blanked, it goes too.
    assert _corner(frames.draw(blank=True)).max() < 3 * STEP


@pytest.mark.parametrize("blend", ["cover", "colour", "difference"])
def test_every_kind_of_blend_draws_the_split_on_both_sides(frames, blend) -> None:
    _split(frames)
    frames.session.layout.split_blend_mode = blend
    frames.order(POST_FX_LINE, "layer_1", "layer_2", TEXT)
    below = frames.draw()
    frames.order("layer_1", "layer_2", POST_FX_LINE, TEXT)
    above = frames.draw()
    for frame in (below, above):
        assert {int(colour.argmax()) for colour in frame[5]} == {0, 1}
        assert np.isfinite(frame).all()
