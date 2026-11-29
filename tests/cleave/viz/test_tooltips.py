from __future__ import annotations

import pytest

from imgui_bundle import imgui

from cleave.viz import tooltips
from cleave.viz.imgui_theme import rgba
from cleave.viz.theme import palette


@pytest.fixture(autouse=True)
def _restore() -> None:
    yield
    tooltips.set_tooltips_enabled(True)


def test_show_tooltip_draws_only_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    shown: list[str] = []
    monkeypatch.setattr(tooltips, "draw_tooltip", shown.append)
    tooltips.show_tooltip("tip")
    tooltips.set_tooltips_enabled(False)
    tooltips.show_tooltip("hidden")
    assert shown == ["tip"]


def test_show_tooltip_skips_empty_text(monkeypatch: pytest.MonkeyPatch) -> None:
    shown: list[str] = []
    monkeypatch.setattr(tooltips, "draw_tooltip", shown.append)
    tooltips.show_tooltip("")
    assert shown == []


def _vec(c: imgui.ImVec4) -> tuple[float, float, float, float]:
    return (c.x, c.y, c.z, c.w)


def test_draw_tooltip_sets_its_own_text_fill_and_border(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A caller's pushed text or border colour must not reach the tooltip."""
    calls: list[tuple] = []
    monkeypatch.setattr(
        imgui, "push_style_color", lambda slot, c: calls.append(("color", slot, _vec(c)))
    )
    monkeypatch.setattr(
        imgui, "push_style_var", lambda var, v: calls.append(("var", var, v))
    )
    monkeypatch.setattr(imgui, "pop_style_color", lambda n=1: calls.append(("pop_color", n)))
    monkeypatch.setattr(imgui, "pop_style_var", lambda n=1: calls.append(("pop_var", n)))
    monkeypatch.setattr(
        imgui.internal, "begin_tooltip_ex", lambda flags, extra: calls.append(("begin",)) or True
    )
    monkeypatch.setattr(imgui, "text_unformatted", lambda t: calls.append(("text", t)))
    monkeypatch.setattr(imgui, "end_tooltip", lambda: calls.append(("end",)))

    tooltips.draw_tooltip("tip")

    p = palette()
    begin = calls.index(("begin",))
    pushed = {c[1]: c[2] for c in calls[:begin] if c[0] == "color"}
    assert pushed[imgui.Col_.text] == _vec(rgba(p.value))
    assert pushed[imgui.Col_.popup_bg] == _vec(rgba(p.surface_bg))
    assert pushed[imgui.Col_.border] == _vec(rgba(p.surface_edge))
    assert ("var", imgui.StyleVar_.popup_border_size, 1.0) in calls[:begin]
    assert calls[begin:] == [
        ("begin",),
        ("text", "tip"),
        ("end",),
        ("pop_var", 1),
        ("pop_color", 3),
    ]
