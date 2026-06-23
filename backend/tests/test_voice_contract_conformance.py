"""Hermetic backend↔frontend voice contract parity (no server required)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal, get_args, get_origin

import pytest

import backend  # noqa: F401 - path bootstrap
from backend.schemas import voice_turn as vt

_REPO = Path(backend._ROOT)
_BACKEND_SCHEMA = _REPO / "backend" / "schemas" / "voice_turn.py"
_FRONTEND_TYPES = _REPO / "frontend" / "types" / "voice.ts"


def _literal_args(annotation: Any) -> tuple[str, ...]:
    if get_origin(annotation) is Literal:
        return get_args(annotation)
    args = get_args(annotation)
    if args and all(isinstance(a, str) for a in args):
        return args
    for arg in args:
        inner = _literal_args(arg)
        if inner:
            return inner
    return ()


def _backend_leaf_command_types() -> set[str]:
    out: set[str] = set()
    for cls in vt._VOICE_COMMAND_LEAVES:
        default = cls.model_fields["type"].default
        if default:
            out.add(str(default))
    return out


def _backend_all_command_types() -> set[str]:
    leaves = _backend_leaf_command_types()
    leaves.add(vt.ConfirmRequiredCommand.model_fields["type"].default)
    return leaves


def _backend_needs_confirm_types() -> set[str]:
    field = vt.NeedsConfirm.model_fields["type"]
    return set(_literal_args(field.annotation))


def _extract_ts_block(ts_text: str, start_marker: str, end_marker: str) -> str:
    start = ts_text.index(start_marker)
    search_from = start + len(start_marker)
    end = ts_text.index(end_marker, search_from)
    return ts_text[start:end]


def _frontend_type_literals(section: str) -> set[str]:
    inline = set(re.findall(r"type:\s*'([^']+)'", section))
    piped = set(re.findall(r"\|\s*'([^']+)'", section))
    return inline | piped


def _frontend_interface_fields(ts_text: str, interface_name: str) -> set[str]:
    pattern = rf"export interface {interface_name}\s*\{{([^}}]+)\}}"
    match = re.search(pattern, ts_text, re.DOTALL)
    assert match, f"{interface_name} not found in voice.ts"
    body = match.group(1)
    fields: set[str] = set()
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("//") or stripped.startswith("*"):
            continue
        name = re.match(r"^(\w+)\??\s*:", stripped)
        if name:
            fields.add(name.group(1))
    return fields


def _pydantic_model_fields(model: type) -> set[str]:
    return set(model.model_fields.keys())


def test_repo_paths_exist():
    assert _BACKEND_SCHEMA.is_file(), str(_BACKEND_SCHEMA)
    assert _FRONTEND_TYPES.is_file(), str(_FRONTEND_TYPES)


def test_voice_command_types_match_exactly():
    ts_text = _FRONTEND_TYPES.read_text(encoding="utf-8")
    leaf_section = _extract_ts_block(ts_text, "export type VoiceCommandLeaf", "export type VoiceCommand")
    fe_leaves = _frontend_type_literals(leaf_section)
    fe_all = fe_leaves | {"confirm_required"}

    be_leaves = _backend_leaf_command_types()
    be_all = _backend_all_command_types()

    assert len(be_leaves) == 26, f"expected 26 leaf commands, got {len(be_leaves)}"
    assert fe_leaves == be_leaves, {
        "backend_only": sorted(be_leaves - fe_leaves),
        "frontend_only": sorted(fe_leaves - be_leaves),
    }
    assert fe_all == be_all


def test_needs_confirm_types_match():
    ts_text = _FRONTEND_TYPES.read_text(encoding="utf-8")
    nc_section = _extract_ts_block(ts_text, "export interface NeedsConfirm", "/** Scenario injection")
    # NeedsConfirm uses a multiline union (`type:\n    | 'foo'`), not `type: 'foo'`.
    fe_types = set(re.findall(r"\|\s*'([^']+)'", nc_section))
    if not fe_types:
        fe_types = _frontend_type_literals(nc_section)
    be_types = _backend_needs_confirm_types()
    assert fe_types == be_types


def test_voice_context_res_field_parity():
    ts_text = _FRONTEND_TYPES.read_text(encoding="utf-8")
    fe_fields = _frontend_interface_fields(ts_text, "VoiceContextRes")
    be_fields = _pydantic_model_fields(vt.VoiceContextRes)

    required = {
        "severity_top",
        "clearance_hints",
        "hawkes_flags",
        "model_card",
        "diversion_ready",
        "data_as_of",
        "t",
        "unacked_incidents",
        "as_of",
        "forecast_top",
        "top_actions",
        "etag",
    }
    assert required <= fe_fields
    assert required <= be_fields
    assert fe_fields == be_fields


def test_unacked_incident_ref_field_parity():
    ts_text = _FRONTEND_TYPES.read_text(encoding="utf-8")
    fe_fields = _frontend_interface_fields(ts_text, "UnackedIncidentRef")
    be_fields = _pydantic_model_fields(vt.UnackedIncidentItem)
    required = {"id", "corridor_id", "corridor_name", "tier", "ts"}
    assert required <= fe_fields
    assert required <= be_fields
    assert fe_fields == be_fields


def test_sanity_drift_detection():
    """Document expected failure mode when backend adds a command without TS mirror."""
    fake_only = {"fake_backend_only_command"}
    real = _backend_leaf_command_types()
    assert fake_only.isdisjoint(real)
    with pytest.raises(AssertionError):
        assert fake_only == real
