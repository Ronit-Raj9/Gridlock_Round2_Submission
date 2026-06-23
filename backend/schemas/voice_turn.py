"""Schemas for voice turn orchestration (Layer A/B/D contracts).

Layer A (``UiSnapshot``) carries the replay clock + live KPIs from the client.
Layer B (``VoiceContextRes``) is forward-looking ops context only — no live KPIs.
``VoiceCommand`` mirrors the frontend executor union (validated server-side).
"""
from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field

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
    model_config = ConfigDict(extra="ignore")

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


class SeverityTopItem(BaseModel):
    corridor_id: int
    corridor_name: str
    severity_index: float
    share_elevated: float | None = None


class ClearanceHintItem(BaseModel):
    corridor_id: int
    corridor_name: str
    exp_clearance_min: float


class HawkesFlagItem(BaseModel):
    corridor_id: int
    corridor_name: str
    cascade_score: float


class ModelCard(BaseModel):
    picp_0_90: float | None = None
    precision_at_k: float | None = None
    pai: float | None = None
    poisson_dev: float | None = None
    severity_f1: float | None = None
    clearance_mae_min: float | None = None


class VoiceContextRes(BaseModel):
    as_of: str
    forecast_top: list[ForecastTopItem] = Field(default_factory=list)
    top_actions: list[ActionTopItem] = Field(default_factory=list)
    unacked_incidents: list[UnackedIncidentItem] = Field(default_factory=list)
    severity_top: list[SeverityTopItem] = Field(default_factory=list)
    clearance_hints: list[ClearanceHintItem] = Field(default_factory=list)
    hawkes_flags: list[HawkesFlagItem] = Field(default_factory=list)
    model_card: ModelCard | None = None
    diversion_ready: list[int] = Field(default_factory=list)
    data_as_of: str = ""
    t: str | None = None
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


class SelectCorridorCommand(BaseModel):
    type: Literal["select_corridor"] = "select_corridor"
    corridor_id: int


class SetFrameHourCommand(BaseModel):
    type: Literal["set_frame_hour"] = "set_frame_hour"
    hour: int = Field(..., ge=0, le=23)


class ToggleLayerCommand(BaseModel):
    type: Literal["toggle_layer"] = "toggle_layer"
    layer: Literal["risk", "units", "incidents", "diversions", "hoysala"]


class SetPlayingCommand(BaseModel):
    type: Literal["set_playing"] = "set_playing"
    playing: bool


class SetSpeedCommand(BaseModel):
    type: Literal["set_speed"] = "set_speed"
    speed: Literal[1, 4, 16]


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


class SetDateCommand(BaseModel):
    type: Literal["set_date"] = "set_date"
    date: str = Field(..., description="YYYY-MM-DD")


class SetShiftCommand(BaseModel):
    type: Literal["set_shift"] = "set_shift"
    shift: int = Field(..., ge=1, le=3, description="API shift id 1/2/3.")


class RestartReplayCommand(BaseModel):
    type: Literal["restart_replay"] = "restart_replay"


class SeekReplayCommand(BaseModel):
    type: Literal["seek_replay_t"] = "seek_replay_t"
    t: str = Field(..., description="ISO timestamp, minute-level.")


class SelectIncidentCommand(BaseModel):
    type: Literal["select_incident"] = "select_incident"
    incident_id: str


class SetLayerCommand(BaseModel):
    type: Literal["set_layer"] = "set_layer"
    layer: Literal["risk", "units", "incidents", "diversions", "hoysala"]
    visible: bool


class CloseCorridorCommand(BaseModel):
    type: Literal["close_corridor"] = "close_corridor"
    corridor_id: int
    confirmed: bool | None = None


class DraftAdvisoryCommand(BaseModel):
    type: Literal["draft_advisory"] = "draft_advisory"
    corridor_id: int
    confirmed: bool | None = None


class InjectScenarioCommand(BaseModel):
    type: Literal["inject_scenario"] = "inject_scenario"
    kind: Literal["rally", "concert", "vip", "protest"]
    corridor_id: int | None = None
    confirmed: bool | None = None


class PublishPlanCommand(BaseModel):
    type: Literal["publish_plan"] = "publish_plan"
    confirmed: bool | None = None


class GenerateBandobastCommand(BaseModel):
    type: Literal["generate_bandobast"] = "generate_bandobast"


class DraftOrderCommand(BaseModel):
    type: Literal["draft_order"] = "draft_order"
    corridor_id: int | None = None


class ApproveBriefingCommand(BaseModel):
    type: Literal["approve_briefing"] = "approve_briefing"
    confirmed: bool | None = None


class TriageIncidentCommand(BaseModel):
    type: Literal["triage_incident"] = "triage_incident"
    incident_id: str


class VisionVerifyCommand(BaseModel):
    type: Literal["vision_verify"] = "vision_verify"
    incident_id: str


_VOICE_COMMAND_LEAVES = (
    NavigateCommand,
    SetDrawerCommand,
    MapFlyToCommand,
    SelectCorridorCommand,
    SetFrameHourCommand,
    ToggleLayerCommand,
    SetPlayingCommand,
    SetSpeedCommand,
    AckIncidentCommand,
    ApproveActionCommand,
    ActionOverrideCommand,
    SetDateCommand,
    SetShiftCommand,
    RestartReplayCommand,
    SeekReplayCommand,
    SelectIncidentCommand,
    SetLayerCommand,
    CloseCorridorCommand,
    DraftAdvisoryCommand,
    InjectScenarioCommand,
    PublishPlanCommand,
    GenerateBandobastCommand,
    DraftOrderCommand,
    ApproveBriefingCommand,
    TriageIncidentCommand,
    VisionVerifyCommand,
)

_VoiceCommandLeaf = Annotated[
    Union[*_VOICE_COMMAND_LEAVES],
    Field(discriminator="type"),
]


class ConfirmRequiredCommand(BaseModel):
    type: Literal["confirm_required"] = "confirm_required"
    pending: _VoiceCommandLeaf
    prompt: str = Field(..., min_length=1)


VoiceCommand = Annotated[
    Union[*_VOICE_COMMAND_LEAVES, ConfirmRequiredCommand],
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
    include_audio: bool = False


class NeedsConfirm(BaseModel):
    type: Literal[
        "approve_action",
        "ack_incident",
        "action_override",
        "close_corridor",
        "draft_advisory",
        "inject_scenario",
        "publish_plan",
        "approve_briefing",
    ]
    id: str
    prompt: str | None = None


class VoiceTurnRes(BaseModel):
    transcript: str
    intent: Literal["read", "navigate", "ui_control", "query", "mutate", "clarify"] = "read"
    speak_text: str
    commands: list[VoiceCommand] = Field(default_factory=list)
    needs_confirm: NeedsConfirm | None = None
    confirm_prompt: str | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)
    session_id: str
    mode: Literal["template", "llm"] = "template"
    grounded: bool = True
    audio_b64: str | None = None
    audio_mime: str | None = None
    data_as_of: str | None = None


# --------------------------------------------------------------------------- #
# Confirm request / response (POST /voice/confirm — UI tap HITL)
# --------------------------------------------------------------------------- #
class VoiceConfirmReq(BaseModel):
    session_id: str = Field(..., min_length=1)
    decision: Literal["confirm", "cancel"]


class VoiceConfirmRes(BaseModel):
    commands: list[VoiceCommand] = Field(default_factory=list)
    speak_text: str
    cleared: bool
