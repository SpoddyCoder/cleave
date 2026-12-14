"""Update check state in the user config: the last check and what it found.

``last_checked`` is when Cleave last asked GitHub for the latest release (UTC,
ISO 8601), so the launch check runs at most once a day. ``latest_version`` and
``release_summary`` are what that check found, so the notice can show on later
launches without asking again. ``dismissed_version`` is the release the user
chose to skip; the notice stays hidden until a newer one is out.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from cleave.config_schema.descriptors import (
    FieldDescriptor,
    ParseCtx,
    PersistCtx,
    as_mapping,
    dump_fields,
    dump_scalar,
    parse_field,
)

UPDATE_CHECK_SECTION_KEY = "update_check"


@dataclass(frozen=True)
class UpdateCheckState:
    """The last update check. Every field is None until a check succeeds."""

    last_checked: datetime | None = None
    latest_version: str | None = None
    release_summary: str | None = None
    dismissed_version: str | None = None


def _parse_optional_text(raw: Any, _ctx: ParseCtx, label: str) -> str | None:
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ValueError(f"{label} must be text")
    return raw or None


def _parse_timestamp(raw: Any, _ctx: ParseCtx, label: str) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        stamp = raw
    elif isinstance(raw, str):
        try:
            stamp = datetime.fromisoformat(raw)
        except ValueError as exc:
            raise ValueError(f"{label} must be a date and time") from exc
    else:
        raise ValueError(f"{label} must be a date and time")
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp


def _dump_timestamp(value: datetime | None, _ctx: PersistCtx) -> str | None:
    if value is None:
        return None
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _is_none(value: Any) -> bool:
    return value is None


UPDATE_CHECK_FIELDS: tuple[FieldDescriptor, ...] = (
    FieldDescriptor(
        "last_checked", None, _parse_timestamp, _dump_timestamp, omit_when=_is_none
    ),
    FieldDescriptor(
        "latest_version", None, _parse_optional_text, dump_scalar, omit_when=_is_none
    ),
    FieldDescriptor(
        "release_summary", None, _parse_optional_text, dump_scalar, omit_when=_is_none
    ),
    FieldDescriptor(
        "dismissed_version",
        None,
        _parse_optional_text,
        dump_scalar,
        omit_when=_is_none,
    ),
)


def parse_update_check_section(data: dict[str, Any]) -> UpdateCheckState:
    section = as_mapping(data.get(UPDATE_CHECK_SECTION_KEY), UPDATE_CHECK_SECTION_KEY)
    ctx = ParseCtx()
    parsed = {
        field.yaml_key: parse_field(section, field, ctx, UPDATE_CHECK_SECTION_KEY)
        for field in UPDATE_CHECK_FIELDS
    }
    return UpdateCheckState(
        last_checked=parsed["last_checked"],
        latest_version=parsed["latest_version"],
        release_summary=parsed["release_summary"],
        dismissed_version=parsed["dismissed_version"],
    )


def dump_update_check_section(state: UpdateCheckState) -> dict[str, Any]:
    values = {
        "last_checked": state.last_checked,
        "latest_version": state.latest_version,
        "release_summary": state.release_summary,
        "dismissed_version": state.dismissed_version,
    }
    return dump_fields(UPDATE_CHECK_FIELDS, values, PersistCtx(cfg=None, session=None))
