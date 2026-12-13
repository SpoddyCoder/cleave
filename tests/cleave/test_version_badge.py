"""Tests for the version guard in scripts/version_badge.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "version_badge.py"


@pytest.fixture
def badge(monkeypatch: pytest.MonkeyPatch):
    spec = importlib.util.spec_from_file_location("version_badge", _SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "tag_exists", lambda tag: tag in {"v0.4.0"})
    return mod


def test_dev_version_on_a_pre_release_branch_is_fine(badge) -> None:
    assert badge.version_problem("0.5.0.dev0", "0.5.0", "v0.4.0") is None


def test_the_cut_commit_is_fine(badge) -> None:
    assert badge.version_problem("0.5.0", "0.5.0", "v0.4.0") is None
    assert badge.version_problem("0.4.0", "main", "v0.4.0") is None


def test_dev_version_on_main_is_refused(badge) -> None:
    assert "main holds releases only" in badge.version_problem("0.5.0.dev0", "main", "v0.4.0")


def test_unbumped_next_branch_is_refused(badge) -> None:
    problem = badge.version_problem("0.4.0", "0.5.0", "v0.4.0")
    assert "already released" in problem
    assert "0.5.0.dev0" in problem


def test_dev_target_must_be_newer_than_the_last_release(badge) -> None:
    assert "not newer" in badge.version_problem("0.4.0.dev0", "0.5.0", "v0.4.0")
