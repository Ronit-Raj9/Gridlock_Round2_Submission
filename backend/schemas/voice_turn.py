"""Schemas for voice turn orchestration (Layer A/B/D contracts).

Layer A (``UiSnapshot``) carries the replay clock + live KPIs from the client.
Layer B (``VoiceContextRes``) is forward-looking ops context only — no live KPIs.
``VoiceCommand`` mirrors the frontend executor union (validated server-side).
"""
from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, Field

from backend.schemas.chat import ChatMessage


# --------------------------------------------------------------------------- #
# Layer A — UI snapshot (client → every turn)
# --------------------------------------------------------------------------- #
class MapLayersSnapshot(BaseModel):
    risk: bool = True
    units: bool = True
    incidents: bool = True
    diversions: bool = False
    hoysala: bool = False


class MapSnapshot(BaseModel):
    lon: float
    lat: float
    zoom: float
    frame_hour: int = Field(..., ge=0, le=23)
    layers: MapLayersSnapshot = Field(default_factory=MapLayersSnapshot)


class LiveKpisSnapshot(BaseModel):
    """Client-computed KPIs at replay clock ``t`` (matches on-screen numbers)."""

    coverage_pct: float | None = None
    exp_resp_min: float | None = None
    units: int | None = None
    open_incidents: int | None = None


class UiSnapshot(BaseModel):
    pathname: str
    date: str
    shift: int = Field(..., ge=1, le=3, description="API shift id 1/2/3.")
    drawer: Literal["actions", "incidents", "detail", "copilot"] | None = None
    drawer_open: bool = False
    selected_corridor: int | None = None
    selected_incident: str | None = None
    map: MapSnapshot
    connection_live: bool = True
    ops_etag: str | None = Field(
        default=None,
        description="Client-held Layer B etag; skip rebuild when unchanged.",
    )
    replay_clock_t: str | None = Field(
        default=None,
        description="ISO timestamp — replay clock position on screen.",
    )
    playing: bool | None = None
    speed: Literal[1, 4, 16] | None = None
    live_kpis: LiveKpisSnapshot | None = None
    active_incident_ids: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Layer B — ops snapshot (GET /voice/context; forward-looking only)
# --------------------------------------------------------------------------- #
class ForecastTopItem(BaseModel):
    corridor_id: int
    corridor_name: str
    predicted: float = Field(..., description="Point demand estimate (λ).")


class ActionTopItem(BaseModel):
    id: str
    rank: int
    title: str
    corridor_id: int
    corridor_name: str
    units: int
    confidence: float = Field(..., ge=0, le=1)


class UnackedIncidentItem(BaseModel):
    id: str
    corridor_id: int
    corridor_name: str | None = None
    tier: str
    ts: str


class VoiceContextRes(BaseModel):
    as_of: str
    forecast_top: list[ForecastTopItem] = Field(default_factory=list)
    top_actions: list[ActionTopItem] = Field(default_factory=list)
    unacked_incidents: list[UnackedIncidentItem] = Field(default_factory=list)
    etag: str


# --------------------------------------------------------------------------- #
# Voice commands (discriminated union — mirror frontend voice-executor)
# --------------------------------------------------------------------------- #
class NavigateCommand(BaseModel):
    type: Literal["navigate"] = "navigate"
    path: str


class SetDrawerCommand(BaseModel):
    type: Literal["set_drawer"] = "set_drawer"
    mode: Literal["actions", "incidents", "detail", "copilot"]
    open: bool


class MapFlyToCommand(BaseModel):
    type: Literal["map_fly_to"] = "map_fly_to"
    corridor_id: int


class SetFrameHourCommand(BaseModel):
    type: Literal["set_frame_hour"] = "set_frame_hour"
    hour: int = Field(..., ge=0, le=23)


class ToggleLayerCommand(BaseModel):
    type: Literal["toggle_layer"] = "toggle_layer"
    layer: Literal["risk", "units", "incidents", "diversions", "hoysala"]


class AckIncidentCommand(BaseModel):
    type: Literal["ack_incident"] = "ack_incident"
    incident_id: str


class ApproveActionCommand(BaseModel):
    type: Literal["approve_action"] = "approve_action"
    action_id: str
    confirmed: bool | None = None


class ActionOverrideCommand(BaseModel):
    type: Literal["action_override"] = "action_override"
    action_id: str
    reason: str = Field(..., min_length=1)
    confirmed: bool | None = None


_VoiceCommandLeaf = Annotated[
    Union[
        NavigateCommand,
        SetDrawerCommand,
        MapFlyToCommand,
        SetFrameHourCommand,
        ToggleLayerCommand,
        AckIncidentCommand,
        ApproveActionCommand,
        ActionOverrideCommand,
    ],
    Field(discriminator="type"),
]


class ConfirmRequiredCommand(BaseModel):
    type: Literal["confirm_required"] = "confirm_required"
    pending: _VoiceCommandLeaf
    prompt: str = Field(..., min_length=1)


VoiceCommand = Annotated[
    Union[
        NavigateCommand,
        SetDrawerCommand,
        MapFlyToCommand,
        SetFrameHourCommand,
        ToggleLayerCommand,
        AckIncidentCommand,
        ApproveActionCommand,
        ActionOverrideCommand,
        ConfirmRequiredCommand,
    ],
    Field(discriminator="type"),
]


# --------------------------------------------------------------------------- #
# Turn request / response
# --------------------------------------------------------------------------- #
class VoiceTurnReq(BaseModel):
    audio_b64: str = Field(..., min_length=32, description="Base64-encoded audio blob.")
    language: str = Field(default="en-IN", description="BCP-47 code: en-IN, kn-IN, hi-IN, …")
    ui_snapshot: UiSnapshot
    messages: list[ChatMessage] = Field(default_factory=list)
    session_id: str | None = None
    mime_type: str | None = Field(default="audio/webm", description="Recorded MIME type.")
    filename: str | None = Field(default="recording.webm")


class NeedsConfirm(BaseModel):
    type: Literal["approve_action", "ack_incident", "action_override"]
    id: str
    prompt: str | None = None


class VoiceTurnRes(BaseModel):
    transcript: str
    intent: Literal["read", "navigate", "ui_control", "query", "mutate", "clarify"] = "read"
    speak_text: str
    commands: list[VoiceCommand] = Field(default_factory=list)
    needs_confirm: NeedsConfirm | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)
    session_id: str
    mode: Literal["template", "llm"] = "template"
    grounded: bool = True