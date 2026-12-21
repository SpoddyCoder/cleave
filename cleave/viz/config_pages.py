"""Settings, Project, and Presets pages opened from the menu bar.

They are inspector pages without a navigator row. The ids match the
inspector section map and the header hotkey map.
"""

from __future__ import annotations

from dataclasses import dataclass

from cleave.viz.editor_mode_controls import is_preset_curation_mode


@dataclass(frozen=True)
class ConfigPage:
    id: str
    menu: str
    label: str


CONFIG_PAGES: tuple[ConfigPage, ...] = (
    ConfigPage("settings.general", "Settings", "General"),
    ConfigPage("settings.ui", "Settings", "UI"),
    ConfigPage("settings.latency", "Settings", "Latency"),
    ConfigPage("settings.dev_tools", "Settings", "Dev Tools"),
    ConfigPage("presets.library", "Presets", "Library"),
    ConfigPage("presets.screening", "Presets", "Screening"),
    ConfigPage("project.settings", "Project", "Settings"),
)

_BY_ID: dict[str, ConfigPage] = {page.id: page for page in CONFIG_PAGES}


def config_page(page_id: str) -> ConfigPage | None:
    return _BY_ID.get(page_id)


def is_config_page(node_id: str) -> bool:
    return node_id in _BY_ID


def first_config_page_id(page_id: str) -> str:
    """The first page of the menu that opens *page_id*, a config page."""
    menu = _BY_ID[page_id].menu
    return next(page.id for page in CONFIG_PAGES if page.menu == menu)


def config_page_title(page_id: str) -> str:
    """Breadcrumb such as ``Project > Resolution``. Unknown ids return as given."""
    page = _BY_ID.get(page_id)
    if page is None:
        return page_id
    return f"{page.menu} > {page.label}"


def available_config_page_ids(editor_mode: str) -> tuple[str, ...]:
    """Pages the menu can open. Preset curation has no Project pages."""
    curation = is_preset_curation_mode(editor_mode)
    return tuple(
        page.id for page in CONFIG_PAGES if not (curation and page.menu == "Project")
    )
