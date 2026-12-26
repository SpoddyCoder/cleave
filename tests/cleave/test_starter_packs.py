"""Tests for first-run Milkdrop starter pack download."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from urllib.error import URLError

import pytest

from cleave.starter_packs import (
    CLEAVE_PRESETS,
    MILKDROP_ORIGINAL,
    STARTER_PACKS,
    StarterPackError,
    _DownloadProgress,
    download_pack,
    pack_needed,
    starter_packs_needed,
)


class _FakeResp:
    def __init__(self, data: bytes, *, content_length: bool = True) -> None:
        self._buf = io.BytesIO(data)
        self.headers: dict[str, str] = {}
        if content_length:
            self.headers["Content-Length"] = str(len(data))

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def __enter__(self) -> _FakeResp:
        return self

    def __exit__(self, *exc: object) -> None:
        return None


def _zip_bytes(repo: str, *, branch: str = "main") -> bytes:
    buf = io.BytesIO()
    root = f"{repo}-{branch}"
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(f"{root}/", "")
        zf.writestr(f"{root}/marker.txt", repo)
    return buf.getvalue()


def _install_fake_urlopen(
    monkeypatch: pytest.MonkeyPatch,
    payloads: dict[str, bytes],
    *,
    content_length: bool = True,
) -> list[str]:
    requested: list[str] = []

    def fake_urlopen(url: object, timeout: object = None) -> _FakeResp:
        raw = url if isinstance(url, str) else url.full_url
        requested.append(raw)
        try:
            data = payloads[raw]
        except KeyError as exc:
            raise URLError(f"unexpected url: {raw}") from exc
        return _FakeResp(data, content_length=content_length)

    monkeypatch.setattr("cleave.starter_packs.urllib.request.urlopen", fake_urlopen)
    return requested


def test_starter_packs_needed_empty_presets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    (tmp_path / "presets").mkdir()
    assert starter_packs_needed() is True


def test_starter_packs_needed_with_milk(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    nested = tmp_path / "presets" / "pack" / "nested"
    nested.mkdir(parents=True)
    (nested / "demo.milk").write_text("dummy\n")
    assert starter_packs_needed() is False


def test_starter_packs_needed_no_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    assert not (tmp_path / "presets").exists()
    assert starter_packs_needed() is True


@pytest.mark.parametrize("branch", ["main", "master"])
def test_download_pack_extracts_and_renames(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, branch: str
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    payloads = {pack.url: _zip_bytes(pack.repo, branch=branch) for pack in STARTER_PACKS}
    _install_fake_urlopen(monkeypatch, payloads)

    for pack in STARTER_PACKS:
        assert pack_needed(pack)
        download_pack(pack)
        assert not pack_needed(pack)
        dest = tmp_path / pack.dest_parent_key / pack.dest_name
        assert dest.is_dir()
        assert (dest / "marker.txt").read_text() == pack.repo
        assert not (dest.parent / f"{pack.repo}-main").exists()
        assert not (dest.parent / f"{pack.repo}-master").exists()


def test_download_pack_skips_existing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    pack = STARTER_PACKS[0]
    dest = tmp_path / pack.dest_parent_key / pack.dest_name
    dest.mkdir(parents=True)
    (dest / "keep.txt").write_text("keep")
    requested = _install_fake_urlopen(monkeypatch, {pack.url: _zip_bytes(pack.repo)})

    assert not pack_needed(pack)
    download_pack(pack)

    assert requested == []
    assert (dest / "keep.txt").read_text() == "keep"
    assert not (dest / "marker.txt").exists()


@pytest.mark.parametrize("content_length", [True, False])
def test_download_pack_reports_progress(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, content_length: bool
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    pack = STARTER_PACKS[0]
    _install_fake_urlopen(
        monkeypatch, {pack.url: _zip_bytes(pack.repo)}, content_length=content_length
    )
    calls: list[tuple[str, float | None]] = []

    download_pack(pack, lambda message, fraction: calls.append((message, fraction)))

    assert calls
    assert all(message.startswith(f"Downloading {pack.repo}") for message, _ in calls)
    assert all(isinstance(fraction, float) for _, fraction in calls)
    fractions = [fraction for _, fraction in calls]
    assert all(0.0 <= fraction <= 1.0 for fraction in fractions)
    assert fractions[0] == pytest.approx(0.0)
    assert fractions[-1] == pytest.approx(1.0)


def test_download_progress_never_none_without_content_length() -> None:
    calls: list[tuple[str, float | None]] = []
    aggregator = _DownloadProgress(
        3, lambda message, fraction: calls.append((message, fraction)), "Downloading"
    )
    aggregator.on_bytes(0, None)
    aggregator.on_bytes(4096, None)
    aggregator.pulse()
    aggregator.finish_file()
    aggregator.on_bytes(0, None)
    aggregator.pulse()
    aggregator.finish_file()
    aggregator.on_bytes(50, 100)
    aggregator.finish_file()

    assert calls
    assert all(isinstance(fraction, float) for _, fraction in calls)
    assert all(0.0 <= fraction <= 1.0 for _, fraction in calls)
    assert calls[-1][1] == pytest.approx(1.0)


def test_download_pack_network_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))

    def boom(url: object, timeout: object = None) -> None:
        raise URLError("offline")

    monkeypatch.setattr("cleave.starter_packs.urllib.request.urlopen", boom)

    with pytest.raises(StarterPackError, match="network connection"):
        download_pack(STARTER_PACKS[0])


def test_starter_pack_urls() -> None:
    for pack in STARTER_PACKS:
        assert pack.url.endswith(f"/{pack.repo}/archive/refs/heads/{pack.branch}.zip")
        assert pack.dest_name == pack.repo
    assert "/SpoddyCoder/cleave-presets/" in CLEAVE_PRESETS.url
    assert CLEAVE_PRESETS.branch == "main"
    assert {p.branch for p in STARTER_PACKS if p is not CLEAVE_PRESETS} == {"master"}


def test_cleave_presets_come_first_in_every_list() -> None:
    """Tag lists sort by path, so the pack's folder name decides."""
    assert STARTER_PACKS[0] is CLEAVE_PRESETS
    folders = [p.dest_name for p in STARTER_PACKS if p.dest_parent_key == "presets"]
    assert min(folders) == CLEAVE_PRESETS.dest_name


def test_cleave_presets_keep_their_only_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("cleave-presets-main/README.md", "readme")
        zf.writestr("cleave-presets-main/Equalizer/a.milk", "// a")
    _install_fake_urlopen(monkeypatch, {CLEAVE_PRESETS.url: buf.getvalue()})

    download_pack(CLEAVE_PRESETS)

    dest = tmp_path / "presets" / "cleave-presets"
    assert (dest / "Equalizer" / "a.milk").is_file()
    assert (dest / "README.md").is_file()


def test_download_pack_hoists_lone_subfolder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    pack = MILKDROP_ORIGINAL
    root = f"{pack.repo}-master"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(f"{root}/README.md", "top readme")
        zf.writestr(f"{root}/LICENSE", "license")
        zf.writestr(f"{root}/Inner/README.md", "inner readme")
        zf.writestr(f"{root}/Inner/a.milk", "// a")
    _install_fake_urlopen(monkeypatch, {pack.url: buf.getvalue()})

    download_pack(pack)

    dest = tmp_path / pack.dest_parent_key / pack.dest_name
    assert (dest / "a.milk").read_text() == "// a"
    assert (dest / "LICENSE").read_text() == "license"
    assert (dest / "README.md").read_text() == "inner readme"
    assert not (dest / "Inner").exists()


def test_download_pack_keeps_multi_folder_layout(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLEAVE_DATA", str(tmp_path))
    pack = STARTER_PACKS[0]
    root = f"{pack.repo}-master"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(f"{root}/One/a.milk", "// a")
        zf.writestr(f"{root}/Two/b.milk", "// b")
    _install_fake_urlopen(monkeypatch, {pack.url: buf.getvalue()})

    download_pack(pack)

    dest = tmp_path / pack.dest_parent_key / pack.dest_name
    assert (dest / "One" / "a.milk").is_file()
    assert (dest / "Two" / "b.milk").is_file()
