"""Voice turn orchestrator — STT, intent routing, commands, HITL confirm."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel

from backend.ai import agent
from backend.ai import grounding
from backend.ai.prompts import TEMPLATE_FOOTER
from backend.data.artifacts import AppCtx
from backend.schemas.voice_turn import (
    AckIncidentCommand,
    ActionOverrideCommand,
    ApproveActionCommand,
    ApproveBriefingCommand,
    CloseCorridorCommand,
    ConfirmRequiredCommand,
    DraftAdvisoryCommand,
    DraftOrderCommand,
    GenerateBandobastCommand,
    InjectScenarioCommand,
    MapFlyToCommand,
    NavigateCommand,
    NeedsConfirm,
    PublishPlanCommand,
    RestartReplayCommand,
    SeekReplayCommand,
    SelectCorridorCommand,
    SelectIncidentCommand,
    SetDateCommand,
    SetDrawerCommand,
    SetFrameHourCommand,
    SetLayerCommand,
    SetPlayingCommand,
    SetShiftCommand,
    SetSpeedCommand,
    ToggleLayerCommand,
    TriageIncidentCommand,
    UiSnapshot,
    VisionVerifyCommand,
    VoiceCommand,
    VoiceTurnReq,
    VoiceTurnRes,
)
from backend.services import audit_svc, voice_context_svc
from backend.util import resolve_date, shift_to_internal
from backend.voice import resolve as corridor_resolve
from backend.voice import session as voice_session
from backend.voice import stt as stt_adapter
from backend.voice import tts as tts_adapter
from backend.voice.intent import Intent, Slots, classify, detect_voice_intent, intent_bucket
from backend.voice.tts import SarvamTtsError

try:
    from backend.voice.intent import classify_all as _classify_all
except ImportError:
    def _classify_all(text: str, *, has_pending: bool = False) -> list[tuple[Intent, Slots]]:
        return [classify(text, has_pending=has_pending)]

try:
    from backend.services.ops_narrative import render_ops_lines as _render_ops_lines
except ModuleNotFoundError:
    _render_ops_lines = None  # F4 seam — filled by backend/services/ops_narrative.py

log = logging.getLogger("prahari.voice.orchestrator")

_MAX_SPEAK_WORDS = 150
_RouteIntent = Literal["read", "navigate", "ui_control", "query", "mutate", "clarify"]

_HITL_INTENTS = frozenset({
    Intent.APPROVE_ACTION, Intent.ACK_INCIDENT, Intent.ACTION_OVERRIDE,
    Intent.CLOSE_CORRIDOR, Intent.DRAFT_ADVISORY, Intent.INJECT_SCENARIO,
    Intent.PUBLISH_PLAN, Intent.APPROVE_BRIEFING,
})
_DIRECT_MUTATE = frozenset({
    Intent.GENERATE_BANDOBAST, Intent.DRAFT_ORDER,
    Intent.TRIAGE_INCIDENT, Intent.VISION_VERIFY,
})
_UI_INTENTS = frozenset({
    Intent.NAVIGATE_PAGE, Intent.OPEN_CORRIDOR_PAGE, Intent.SELECT_CORRIDOR,
    Intent.MAP_FLY_TO, Intent.SET_DRAWER, Intent.SET_PLAYING, Intent.SET_SPEED,
    Intent.SET_FRAME_HOUR, Intent.SEEK_REPLAY, Intent.RESTART_REPLAY,
    Intent.SET_DATE, Intent.SET_SHIFT, Intent.TOGGLE_LAYER, Intent.SET_LAYER,
    Intent.SELECT_INCIDENT,
})

_PENDING_CMD_MODELS: dict[str, type[BaseModel]] = {
    "approve_action": ApproveActionCommand,
    "ack_incident": AckIncidentCommand,
    "action_override": ActionOverrideCommand,
    "close_corridor": CloseCorridorCommand,
    "draft_advisory": DraftAdvisoryCommand,
    "inject_scenario": InjectScenarioCommand,
    "publish_plan": PublishPlanCommand,
    "approve_briefing": ApproveBriefingCommand,
}

_ROUTE_RANK = {"mutate": 0, "read": 1, "query": 2, "navigate": 3, "ui_control": 4, "clarify": 5}

# Re-export for tests
__all__ = ["detect_voice_intent", "run_turn"]


@dataclass
class _TurnSlice:
    speak: str = ""
    commands: list[VoiceCommand] = field(default_factory=list)
    needs_confirm: NeedsConfirm | None = None
    sources: list[dict[str, Any]] = field(default_factory=list)
    mode: Literal["template", "llm"] = "template"
    grounded: bool = True
    route: _RouteIntent = "clarify"


def _mentions(text: str, root: str) -> bool:
    return bool(re.search(rf"\b{re.escape(root)}s?\b", (text or "").lower()))


def _word_in(text: str, word: str) -> bool:
    return bool(re.search(rf"\b{re.escape(word)}\b", (text or "").lower()))


def _limit_words(text: str, max_words: int = _MAX_SPEAK_WORDS) -> str:
    words = (text or "").split()
    if len(words) <= max_words:
        return (text or "").strip()
    return " ".join(words[:max_words]).strip() + "…"


def _spoken_number(val: float | int | None, *, suffix: str = "") -> str:
    if val is None:
        return "unknown"
    if isinstance(val, float) and val == int(val):
        val = int(val)
    return f"{val}{suffix}"


def _resolve_cid(label: str | None, text: str, names: dict[int, str]) -> int | None:
    if label:
        cid = corridor_resolve.resolve_corridor(label, names)
        if cid is not None:
            return cid
    return corridor_resolve.resolve_corridor(text, names)


def _corridor_name(names: dict[int, str], cid: int) -> str:
    return names.get(cid) or names.get(str(cid)) or f"corridor {cid}"


def _fly_commands(cid: int) -> list[VoiceCommand]:
    return [SelectCorridorCommand(corridor_id=cid), MapFlyToCommand(corridor_id=cid)]


def _read_kind(slots: Slots, transcript: str) -> str:
    rk = getattr(slots, "read_kind", None) or slots.extra.get("read_kind")
    if rk in ("live", "forecast"):
        return rk
    t = (transcript or "").lower()
    forecast_kw = (
        "forecast", "predict", "risk", "severity", "clearance",
        "hotspot", "busiest", "demand", "next shift",
    )
    if any(_word_in(t, w) for w in forecast_kw):
        return "forecast"
    return "live"


def _speak_ops_lines(ops: dict[str, Any], ui: UiSnapshot, mode: str) -> str:
    if _render_ops_lines is not None:
        lines = _render_ops_lines(ops, ui, mode)
        text = lines if isinstance(lines, str) else " ".join(str(ln).strip() for ln in lines if ln)
        return _limit_words(text) if text else (
            "Replay still loading. Give the timeline a moment and ask again."
            if mode == "live" else "I don't have forecast context yet."
        )
    if mode == "live":
        if ui.live_kpis is None:
            return "Replay still loading. Give the timeline a moment and ask again."
        parts: list[str] = []
        if ui.replay_clock_t:
            parts.append(f"Live view as of replay time {ui.replay_clock_t.replace('T', ' ')[:16]}:")
        kpis = ui.live_kpis
        parts.append(
            f"Coverage {_spoken_number(kpis.coverage_pct, suffix=' percent')}, "
            f"expected response {_spoken_number(kpis.exp_resp_min, suffix=' minutes')}, "
            f"{_spoken_number(kpis.units)} units staged."
        )
        if kpis.open_incidents is not None:
            parts.append(f"{_spoken_number(kpis.open_incidents)} open incidents on screen.")
        if ui.active_incident_ids:
            parts.append(f"Top active incident {ui.active_incident_ids[0]}.")
        return _limit_words(" ".join(parts))
    lines = ["Shift forecast overview."]
    for item in (ops.get("forecast_top") or [])[:2]:
        lines.append(
            f"{item.get('corridor_name')}: about {_spoken_number(item.get('predicted'))} predicted events."
        )
    return _limit_words(" ".join(lines))


def _spoken_from_agent(text: str) -> str:
    body = (text or "").split("\n\n")[0]
    body = re.sub(r"\s+", " ", body).strip()
    return _limit_words(body)


def _match_incident(text: str, unacked: list[dict]) -> dict | None:
    t = (text or "").lower()
    matches = []
    for inc in unacked:
        name = (inc.get("corridor_name") or "").lower()
        iid = (inc.get("id") or "").lower()
        if name and name in t:
            matches.append(inc)
        elif iid and iid in t:
            matches.append(inc)
    if len(matches) == 1:
        return matches[0]
    if not matches and unacked and any(_word_in(t, w) for w in ("first", "top", "latest")):
        return unacked[0]
    return None


def _match_action(text: str, actions: list[dict]) -> dict | None:
    t = (text or "").lower()
    if not actions:
        return None
    if any(_word_in(t, w) for w in ("first", "top", "primary")):
        return actions[0]
    for act in actions:
        name = (act.get("corridor_name") or "").lower()
        title = (act.get("title") or "").lower()
        aid = (act.get("id") or "").lower()
        if name and name in t:
            return act
        if title and any(_word_in(t, tok) for tok in title.split()[:4] if len(tok) > 2):
            return act
        if aid and aid in t:
            return act
    return None


def _fetch_ops_context(ctx: AppCtx, ui: UiSnapshot) -> dict[str, Any]:
    date = ui.date or resolve_date(ctx, None)
    s_int = shift_to_internal(int(ui.shift))
    return voice_context_svc.build_context(
        ctx, date, s_int, replay_clock_t=ui.replay_clock_t,
    )


def _pending_cmd_dict(session: voice_session.VoiceSession) -> dict[str, Any]:
    pending = session.pending_confirm or {}
    return dict(pending.get("cmd") or {})


def _deserialize_pending_cmd(cmd_dict: dict[str, Any]) -> VoiceCommand:
    ctype = str(cmd_dict.get("type") or "")
    model = _PENDING_CMD_MODELS.get(ctype)
    if model is None:
        raise ValueError(f"unknown pending command type: {ctype}")
    return model.model_validate(cmd_dict)  # type: ignore[return-value]


def _needs_id_from_cmd(cmd_dict: dict[str, Any]) -> str:
    return str(
        cmd_dict.get("action_id")
        or cmd_dict.get("incident_id")
        or cmd_dict.get("corridor_id")
        or cmd_dict.get("kind")
        or ""
    )


def _rehydrate_pending_confirm(
    session: voice_session.VoiceSession,
) -> tuple[str, list[VoiceCommand], NeedsConfirm | None]:
    pending = session.pending_confirm or {}
    cmd_dict = pending.get("cmd") or {}
    prompt = str(pending.get("prompt") or "Say confirm or tap to proceed.")
    ctype = cmd_dict.get("type")
    if not ctype or ctype not in _PENDING_CMD_MODELS:
        return "There is a pending confirmation. Say confirm, cancel, or tap the prompt.", [], None
    pending_cmd = _deserialize_pending_cmd(cmd_dict)
    nc = NeedsConfirm(type=ctype, id=_needs_id_from_cmd(cmd_dict), prompt=prompt)  # type: ignore[arg-type]
    commands = [ConfirmRequiredCommand(pending=pending_cmd, prompt=prompt)]
    speak = "There is a pending confirmation. Say confirm, cancel, or tap the prompt."
    return speak, commands, nc


def _start_hitl(
    session: voice_session.VoiceSession,
    pending_cmd: VoiceCommand,
    prompt: str,
    *,
    needs_type: str,
    needs_id: str,
) -> tuple[str, list[VoiceCommand], NeedsConfirm]:
    voice_session.set_pending_confirm(
        session.session_id, pending_cmd.model_dump(), prompt,
    )
    commands: list[VoiceCommand] = [
        ConfirmRequiredCommand(pending=pending_cmd, prompt=prompt),
    ]
    nc = NeedsConfirm(type=needs_type, id=needs_id, prompt=prompt)  # type: ignore[arg-type]
    return prompt, commands, nc


def _handle_confirm(session: voice_session.VoiceSession) -> tuple[str, list[VoiceCommand], NeedsConfirm | None]:
    cmd = _pending_cmd_dict(session)
    ctype = cmd.get("type")
    commands: list[VoiceCommand] = []
    speak = ""
    decision_id = _needs_id_from_cmd(cmd)

    if ctype == "approve_action":
        action_id = str(cmd.get("action_id"))
        commands.append(ApproveActionCommand(action_id=action_id, confirmed=True))
        speak = "Approved. Assignment recorded."
        decision_id = action_id
    elif ctype == "ack_incident":
        incident_id = str(cmd.get("incident_id"))
        commands.append(AckIncidentCommand(incident_id=incident_id))
        speak = "Acknowledged. Incident marked."
        decision_id = incident_id
    elif ctype == "action_override":
        commands.append(ActionOverrideCommand(
            action_id=str(cmd.get("action_id")),
            reason=str(cmd.get("reason") or ""),
            confirmed=True,
        ))
        speak = "Override recorded."
        decision_id = str(cmd.get("action_id"))
    elif ctype == "close_corridor":
        commands.append(CloseCorridorCommand(
            corridor_id=int(cmd["corridor_id"]), confirmed=True,
        ))
        speak = "Corridor closure confirmed."
        decision_id = str(cmd["corridor_id"])
    elif ctype == "draft_advisory":
        commands.append(DraftAdvisoryCommand(
            corridor_id=int(cmd["corridor_id"]), confirmed=True,
        ))
        speak = "Advisory draft confirmed."
        decision_id = str(cmd["corridor_id"])
    elif ctype == "inject_scenario":
        commands.append(InjectScenarioCommand(
            kind=cmd["kind"],
            corridor_id=cmd.get("corridor_id"),
            confirmed=True,
        ))
        speak = "Scenario injection confirmed."
        decision_id = str(cmd.get("corridor_id") or cmd.get("kind"))
    elif ctype == "publish_plan":
        commands.append(PublishPlanCommand(confirmed=True))
        speak = "Plan publish confirmed."
        decision_id = "publish_plan"
    elif ctype == "approve_briefing":
        commands.append(ApproveBriefingCommand(confirmed=True))
        speak = "Briefing approval confirmed."
        decision_id = "approve_briefing"
    else:
        return "I could not find a pending action to confirm.", [], None

    voice_session.add_decision(session.session_id, {"type": ctype, "id": decision_id})
    voice_session.clear_pending_confirm(session.session_id)
    return speak, commands, None


def _resolve_corridor_for_hitl(
    intent: Intent,
    text: str,
    slots: Slots,
    names: dict[int, str],
    *,
    selected_corridor: int | None = None,
) -> tuple[int | None, str | None]:
    """Disambiguate corridor before HITL for corridor-scoped mutations."""
    if intent not in (Intent.CLOSE_CORRIDOR, Intent.DRAFT_ADVISORY, Intent.INJECT_SCENARIO):
        return None, None
    label = slots.corridor_label
    cid = _resolve_cid(label, text if not label else label, names)
    if cid is None and selected_corridor is not None:
        cid = selected_corridor
    if cid is None:
        if intent == Intent.CLOSE_CORRIDOR:
            return None, "Which corridor should I close? Name the corridor."
        if intent == Intent.DRAFT_ADVISORY:
            return None, "Which corridor needs an advisory draft?"
        kind = slots.scenario_kind or "rally"
        return None, f"Which corridor for the {kind}?"
    return cid, None


def _handle_hitl_intent(
    intent: Intent,
    text: str,
    slots: Slots,
    session: voice_session.VoiceSession,
    ops: dict[str, Any],
    names: dict[int, str],
    *,
    selected_corridor: int | None = None,
) -> tuple[str, list[VoiceCommand], NeedsConfirm | None]:
    if intent == Intent.ACTION_OVERRIDE:
        target = _match_action(text, ops.get("top_actions") or [])
        reason = slots.override_reason
        if target is None:
            return "Which action should I override? Name the corridor or ask for the first action.", [], None
        if not reason:
            return (
                "Tell me why you're overriding — for example, "
                "'override the first action because crowd density changed'.",
                [], None,
            )
        pending = ActionOverrideCommand(action_id=str(target["id"]), reason=reason)
        prompt = f"Override {target.get('title')}? Say confirm or tap."
        return _start_hitl(session, pending, prompt, needs_type="action_override", needs_id=str(target["id"]))

    if intent == Intent.ACK_INCIDENT:
        target = _match_incident(text, ops.get("unacked_incidents") or [])
        if target is None:
            return "Which incident should I acknowledge? Name the corridor or say the first one.", [], None
        pending = AckIncidentCommand(incident_id=str(target["id"]))
        prompt = f"Acknowledge incident on {target.get('corridor_name') or target['id']}? Say confirm or tap."
        return _start_hitl(session, pending, prompt, needs_type="ack_incident", needs_id=str(target["id"]))

    if intent == Intent.APPROVE_ACTION:
        target = _match_action(text, ops.get("top_actions") or [])
        if target is None:
            return "Which action should I assign? Say the corridor name or ask for the first action.", [], None
        pending = ApproveActionCommand(action_id=str(target["id"]))
        prompt = f"Approve {target.get('title')}? Say confirm or tap."
        return _start_hitl(session, pending, prompt, needs_type="approve_action", needs_id=str(target["id"]))

    cid, err = _resolve_corridor_for_hitl(
        intent, text, slots, names, selected_corridor=selected_corridor,
    )
    if err:
        return err, [], None

    if intent == Intent.CLOSE_CORRIDOR:
        pending = CloseCorridorCommand(corridor_id=cid)  # type: ignore[arg-type]
        nm = _corridor_name(names, cid)  # type: ignore[arg-type]
        prompt = f"Close {nm}? Say confirm or tap."
        return _start_hitl(session, pending, prompt, needs_type="close_corridor", needs_id=str(cid))

    if intent == Intent.DRAFT_ADVISORY:
        pending = DraftAdvisoryCommand(corridor_id=cid)  # type: ignore[arg-type]
        prompt = f"Draft advisory for {_corridor_name(names, cid)}? Say confirm or tap."  # type: ignore[arg-type]
        return _start_hitl(session, pending, prompt, needs_type="draft_advisory", needs_id=str(cid))

    if intent == Intent.INJECT_SCENARIO:
        kind = slots.scenario_kind or "rally"
        pending = InjectScenarioCommand(kind=kind, corridor_id=cid)  # type: ignore[arg-type]
        prompt = f"Inject {kind} scenario? Say confirm or tap."
        return _start_hitl(
            session, pending, prompt,
            needs_type="inject_scenario",
            needs_id=str(cid or kind),
        )

    if intent == Intent.PUBLISH_PLAN:
        pending = PublishPlanCommand()
        prompt = "Publish the deployment plan? Say confirm or tap."
        return _start_hitl(session, pending, prompt, needs_type="publish_plan", needs_id="publish_plan")

    if intent == Intent.APPROVE_BRIEFING:
        pending = ApproveBriefingCommand()
        prompt = "Approve the briefing? Say confirm or tap."
        return _start_hitl(session, pending, prompt, needs_type="approve_briefing", needs_id="approve_briefing")

    return "I couldn't process that action.", [], None


def _handle_direct_mutate(
    intent: Intent,
    text: str,
    slots: Slots,
    ops: dict[str, Any],
    names: dict[int, str],
) -> tuple[str, list[VoiceCommand], NeedsConfirm | None]:
    commands: list[VoiceCommand] = []
    if intent == Intent.GENERATE_BANDOBAST:
        commands.append(GenerateBandobastCommand())
        return "Generating bandobast plan.", commands, None
    if intent == Intent.DRAFT_ORDER:
        cid = _resolve_cid(slots.corridor_label, text, names)
        commands.append(DraftOrderCommand(corridor_id=cid))
        return "Drafting order.", commands, None
    if intent == Intent.TRIAGE_INCIDENT:
        target = _match_incident(text, ops.get("unacked_incidents") or [])
        if target is None:
            return "Which incident should I triage?", [], None
        commands.append(TriageIncidentCommand(incident_id=str(target["id"])))
        return f"Triage started for {target.get('corridor_name') or target['id']}.", commands, None
    if intent == Intent.VISION_VERIFY:
        target = _match_incident(text, ops.get("unacked_incidents") or [])
        if target is None:
            return "Which incident should I verify?", [], None
        commands.append(VisionVerifyCommand(incident_id=str(target["id"])))
        return "Starting vision verification.", commands, None
    return "", [], None


def _parse_speed_relative(text: str, current: int | None) -> int | None:
    t = (text or "").lower()
    m = re.search(r"(?:speed\s*)?(1|4|16)\s*x", t)
    if m:
        return int(m.group(1))  # type: ignore[return-value]
    if "fastest" in t or "16x" in t:
        return 16
    if "4x" in t:
        return 4
    if "1x" in t or "normal speed" in t:
        return 1
    if _word_in(t, "faster"):
        cur = current or 1
        return 4 if cur == 1 else 16
    if _word_in(t, "slower"):
        cur = current or 4
        return 1 if cur >= 4 else 1
    return None


def _dispatch_ui_intent(
    intent: Intent,
    text: str,
    slots: Slots,
    ui: UiSnapshot,
    names: dict[int, str],
) -> tuple[str, list[VoiceCommand]]:
    commands: list[VoiceCommand] = []

    if intent == Intent.NAVIGATE_PAGE:
        path = slots.page or ui.pathname or "/"
        commands.append(NavigateCommand(path=path))
        speak = f"Opening {path.strip('/') or 'command center'}."
        if _mentions(text, "incident"):
            commands.append(SetDrawerCommand(mode="incidents", open=True))
            speak = "Opening incidents."
        elif _mentions(text, "action") or _word_in(text, "queue"):
            commands.append(SetDrawerCommand(mode="actions", open=True))
            speak = "Opening action queue."
        return speak, commands

    if intent == Intent.OPEN_CORRIDOR_PAGE:
        cid = _resolve_cid(slots.corridor_label, text, names)
        if cid is None:
            return "I couldn't find that corridor.", commands
        path = f"/corridors/{cid}"
        commands.append(NavigateCommand(path=path))
        return f"Opening corridor page for {_corridor_name(names, cid)}.", commands

    if intent == Intent.SELECT_CORRIDOR:
        cid = _resolve_cid(slots.corridor_label, text, names)
        if cid is None:
            return "I couldn't find that corridor.", commands
        commands.append(SelectCorridorCommand(corridor_id=cid))
        return f"Selecting {_corridor_name(names, cid)}.", commands

    if intent == Intent.MAP_FLY_TO:
        cid = _resolve_cid(slots.corridor_label, text, names)
        if cid is None:
            return "I couldn't find a corridor to fly to.", commands
        commands.extend(_fly_commands(cid))
        return f"Flying to {_corridor_name(names, cid)}.", commands

    if intent == Intent.SET_PLAYING:
        playing = slots.playing if slots.playing is not None else True
        commands.append(SetPlayingCommand(playing=playing))
        return ("Resuming replay." if playing else "Pausing replay."), commands

    if intent == Intent.SET_SPEED:
        speed = slots.speed if slots.speed is not None else _parse_speed_relative(text, ui.speed)
        if speed is None:
            return "Tell me a speed: 1x, 4x, or 16x.", commands
        commands.append(SetSpeedCommand(speed=speed))  # type: ignore[arg-type]
        return f"Setting replay speed to {speed}x.", commands

    if intent == Intent.SET_FRAME_HOUR and slots.hour is not None:
        commands.append(SetFrameHourCommand(hour=slots.hour))
        return f"Scrubbing to hour {slots.hour}.", commands

    if intent == Intent.SEEK_REPLAY and slots.hour is not None:
        minute = slots.minute or 0
        iso_t = f"{ui.date}T{slots.hour:02d}:{minute:02d}:00"
        commands.append(SeekReplayCommand(t=iso_t))
        return f"Seeking replay to {slots.hour}:{minute:02d}.", commands

    if intent == Intent.RESTART_REPLAY:
        commands.append(RestartReplayCommand())
        return "Restarting replay from the start.", commands

    if intent == Intent.SET_DATE and slots.date:
        commands.append(SetDateCommand(date=slots.date))
        return f"Setting date to {slots.date}.", commands

    if intent == Intent.SET_SHIFT and slots.shift is not None:
        commands.append(SetShiftCommand(shift=slots.shift))
        return f"Switching to shift {slots.shift}.", commands

    if intent == Intent.TOGGLE_LAYER and slots.layer:
        commands.append(ToggleLayerCommand(layer=slots.layer))  # type: ignore[arg-type]
        return f"Toggling {slots.layer} layer.", commands

    if intent == Intent.SET_LAYER and slots.layer is not None and slots.layer_visible is not None:
        commands.append(SetLayerCommand(layer=slots.layer, visible=slots.layer_visible))  # type: ignore[arg-type]
        verb = "Showing" if slots.layer_visible else "Hiding"
        return f"{verb} {slots.layer} layer.", commands

    if intent == Intent.SET_DRAWER and slots.drawer_mode:
        open_d = slots.drawer_open if slots.drawer_open is not None else True
        commands.append(SetDrawerCommand(mode=slots.drawer_mode, open=open_d))  # type: ignore[arg-type]
        return f"Toggling {slots.drawer_mode} drawer.", commands

    return "Tell me which drawer, hour, or map layer to change.", commands


def _dispatch_select_incident(
    text: str,
    ops: dict[str, Any],
    ui: UiSnapshot,
) -> tuple[str, list[VoiceCommand]]:
    unacked = ops.get("unacked_incidents") or []
    active = [{"id": iid} for iid in ui.active_incident_ids]
    pool = unacked or active
    target = _match_incident(text, pool)
    if target is None and ui.active_incident_ids:
        target = {"id": ui.active_incident_ids[0]}
    if target is None:
        return "Which incident should I open?", []
    iid = str(target["id"])
    commands: list[VoiceCommand] = [
        SelectIncidentCommand(incident_id=iid),
        SetDrawerCommand(mode="detail", open=True),
    ]
    return f"Opening incident {iid}.", commands


def _corridor_scoped_turn(
    ctx: AppCtx,
    ui: UiSnapshot,
    ops: dict[str, Any],
    corridor_id: int,
) -> tuple[str, list[dict], bool]:
    s_int = shift_to_internal(int(ui.shift))
    date = ui.date or resolve_date(ctx, None)
    body, _, sources = agent.corridor_answer(ctx, date, s_int, corridor_id, ops)
    speak = _spoken_from_agent(body + "\n\n" + TEMPLATE_FOOTER)
    grounded = grounding.grounding_ok(body, sources)
    return speak, sources, grounded


def _messages_for_agent(
    req: VoiceTurnReq,
    transcript: str,
    session: voice_session.VoiceSession,
) -> list[dict]:
    messages: list[dict] = []
    if session.summary:
        messages.append({
            "role": "system",
            "content": f"Session summary (prior turns):\n{session.summary}",
        })
    for turn in session.turns[-6:]:
        messages.append({"role": turn.role, "content": turn.text})
    messages.extend({"role": m.role, "content": m.content} for m in (req.messages or []))
    messages.append({"role": "user", "content": transcript})
    return messages


def _audit_commands(transcript: str, commands: list[VoiceCommand], *, confirmed: bool) -> None:
    for cmd in commands:
        audit_svc.record("voice.command", {
            "transcript": transcript,
            "command": cmd.model_dump(),
            "confirmed": confirmed,
        })


def _merge_slices(slices: list[_TurnSlice]) -> _TurnSlice:
    if not slices:
        return _TurnSlice(
            speak=(
                "I didn't catch that. Try 'what's the situation', 'open incidents', "
                "or 'forecast for evening shift'."
            ),
        )
    speaks = [s.speak for s in slices if s.speak]
    merged = _TurnSlice(
        speak=" ".join(speaks),
        commands=[cmd for s in slices for cmd in s.commands],
        sources=[src for s in slices for src in s.sources],
    )
    for s in slices:
        if s.needs_confirm is not None:
            merged.needs_confirm = s.needs_confirm
            break
    merged.mode = next((s.mode for s in slices if s.mode != "template"), "template")
    merged.grounded = all(s.grounded for s in slices)
    merged.route = min((s.route for s in slices), key=lambda r: _ROUTE_RANK.get(r, 99))
    return merged


_UI_BASELINE_TYPE = "ui_baseline"


def _latest_ui_baseline(session: voice_session.VoiceSession) -> dict[str, Any] | None:
    for decision in reversed(session.decisions):
        if decision.get("type") == _UI_BASELINE_TYPE:
            return decision
    return None


def _build_ui_baseline(ui: UiSnapshot, ops: dict[str, Any]) -> dict[str, Any]:
    live = ui.live_kpis
    forecast_top = ops.get("forecast_top") or []
    top_fc: str | None = None
    if forecast_top:
        top_fc = str(forecast_top[0].get("corridor_name") or "")
    return {
        "type": _UI_BASELINE_TYPE,
        "replay_clock_t": ui.replay_clock_t,
        "live_kpis": {
            "coverage_pct": live.coverage_pct if live else None,
            "exp_resp_min": live.exp_resp_min if live else None,
            "units": live.units if live else None,
            "open_incidents": live.open_incidents if live else None,
        },
        "top_forecast_corridor": top_fc,
        "active_incident_count": len(ui.active_incident_ids),
        "active_incident_ids": list(ui.active_incident_ids[:5]),
    }


def _record_ui_baseline(session_id: str, ui: UiSnapshot, ops: dict[str, Any]) -> None:
    voice_session.add_decision(session_id, _build_ui_baseline(ui, ops))


def _enriched_ui_snapshot(ui: UiSnapshot, ops: dict[str, Any]) -> dict[str, Any]:
    snap = ui.model_dump()
    forecast_top = ops.get("forecast_top") or []
    if forecast_top:
        snap["top_forecast_corridor"] = forecast_top[0].get("corridor_name")
    return snap


@dataclass
class _DispatchCtx:
    ctx: AppCtx
    req: VoiceTurnReq
    ui: UiSnapshot
    session: voice_session.VoiceSession
    ops: dict[str, Any]
    names: dict[int, str]
    transcript: str
    ui_baseline_prev: dict[str, Any] | None = None


def _query_slots_payload(slots: Slots) -> dict[str, Any]:
    return {
        k: v
        for k, v in {
            "horizon": slots.horizon,
            "compare": slots.compare,
            "agent_intent": slots.agent_intent,
            "read_kind": slots.read_kind,
        }.items()
        if v is not None
    }


def _process_intent(dctx: _DispatchCtx, intent: Intent, slots: Slots) -> _TurnSlice:
    transcript = dctx.transcript
    ui, ops, names = dctx.ui, dctx.ops, dctx.names

    if intent == Intent.READ:
        kind = _read_kind(slots, transcript)
        if kind == "live":
            speak = _speak_ops_lines(ops, ui, "live")
            sources = [{
                "kind": "ui_snapshot",
                "live_kpis": ui.live_kpis.model_dump() if ui.live_kpis else {},
                "replay_clock_t": ui.replay_clock_t,
            }]
            return _TurnSlice(speak=speak, sources=sources, route="read")
        cid = _resolve_cid(slots.corridor_label, transcript, names)
        if cid is not None:
            speak, sources, grounded = _corridor_scoped_turn(dctx.ctx, ui, ops, cid)
            return _TurnSlice(speak=speak, sources=sources, grounded=grounded, route="read")
        speak = _speak_ops_lines(ops, ui, "forecast")
        return _TurnSlice(
            speak=speak,
            sources=[{"kind": "forecast_ops", "mode": "forecast"}],
            route="read",
        )

    if intent == Intent.QUERY:
        cid = _resolve_cid(slots.corridor_label, transcript, names)
        if cid is not None:
            speak, sources, grounded = _corridor_scoped_turn(dctx.ctx, ui, ops, cid)
            return _TurnSlice(
                speak=speak, commands=_fly_commands(cid),
                sources=sources, grounded=grounded, route="query",
            )
        query_slots = _query_slots_payload(slots)
        if dctx.ui_baseline_prev is not None:
            query_slots["ui_baseline_prev"] = dctx.ui_baseline_prev
        result = agent.answer(
            dctx.ctx,
            _messages_for_agent(dctx.req, transcript, dctx.session),
            ui.date or resolve_date(dctx.ctx, None),
            int(ui.shift),
            ui_snapshot=_enriched_ui_snapshot(ui, dctx.ops),
            query_slots=query_slots,
        )
        return _TurnSlice(
            speak=_spoken_from_agent(result.get("text", "")),
            sources=result.get("sources", []),
            mode=result.get("mode", "template"),
            grounded=bool(result.get("grounded", True)),
            route="query",
        )

    if intent in _HITL_INTENTS:
        speak, commands, nc = _handle_hitl_intent(
            intent, transcript, slots, dctx.session, ops, names,
            selected_corridor=ui.selected_corridor,
        )
        return _TurnSlice(speak=speak, commands=commands, needs_confirm=nc, route="mutate")

    if intent in _DIRECT_MUTATE:
        speak, commands, nc = _handle_direct_mutate(intent, transcript, slots, ops, names)
        return _TurnSlice(speak=speak, commands=commands, needs_confirm=nc, route="mutate")

    if intent == Intent.SELECT_INCIDENT:
        speak, commands = _dispatch_select_incident(transcript, ops, ui)
        return _TurnSlice(speak=speak, commands=commands, route="ui_control")

    if intent in _UI_INTENTS:
        speak, commands = _dispatch_ui_intent(intent, transcript, slots, ui, names)
        route: _RouteIntent = "navigate" if intent_bucket(intent) == "navigate" else "ui_control"
        return _TurnSlice(speak=speak, commands=commands, route=route)

    if intent == Intent.CLARIFY:
        return _TurnSlice(
            speak=(
                "I didn't catch that. Try 'what's the situation', 'open incidents', "
                "or 'forecast for evening shift'."
            ),
        )
    return _TurnSlice()


def run_turn(ctx: AppCtx, req: VoiceTurnReq) -> VoiceTurnRes:
    """Execute one voice turn: STT → route → speak_text + commands."""
    lang = (req.language or "en-IN").strip()
    stt_mode = "codemix" if lang.lower().startswith(("kn", "hi")) else "transcribe"
    stt_out = stt_adapter.transcribe(
        req.audio_b64,
        language=lang,
        mode=stt_mode,
        mime_type=req.mime_type,
        filename=req.filename,
    )
    transcript = str(stt_out.get("transcript") or "").strip()
    intent_text = str(stt_out.get("intent_text") or transcript).strip()
    stt_lang = str(stt_out.get("language") or lang)
    # STT already emits English-normalized intent_text for kn/hi — do not re-normalize.
    classify_src = "en" if stt_out.get("intent_text") else stt_lang

    ui = req.ui_snapshot
    date = ui.date or resolve_date(ctx, None)
    shift_api = int(ui.shift)

    session = voice_session.get_or_create(req.session_id, date=date, shift=shift_api)
    ops = _fetch_ops_context(ctx, ui)
    voice_session.set_ops_snapshot_etag(session.session_id, ops.get("etag"))
    names: dict[int, str] = (ctx.pc_ctx or {}).get("names", {}) or {}
    ui_baseline_prev = _latest_ui_baseline(session)

    has_pending = session.pending_confirm is not None
    classified = _classify_all(intent_text, has_pending=has_pending, src_lang=classify_src)
    dctx = _DispatchCtx(
        ctx=ctx, req=req, ui=ui, session=session, ops=ops, names=names,
        transcript=transcript, ui_baseline_prev=ui_baseline_prev,
    )

    first_intent, first_slots = classified[0] if classified else (Intent.CLARIFY, Slots())
    needs_confirm: NeedsConfirm | None = None
    mode: Literal["template", "llm"] = "template"

    if first_intent == Intent.CONFIRM:
        speak_text, commands, needs_confirm = _handle_confirm(session)
        result = _TurnSlice(speak=speak_text, commands=commands, needs_confirm=needs_confirm, route="mutate")
    elif first_intent == Intent.CANCEL_PENDING:
        voice_session.clear_pending_confirm(session.session_id)
        result = _TurnSlice(speak="Cancelled. What would you like to do next?", route="clarify")
    elif has_pending and first_intent not in (Intent.CONFIRM, Intent.CANCEL_PENDING):
        speak_text, commands, needs_confirm = _rehydrate_pending_confirm(session)
        result = _TurnSlice(speak=speak_text, commands=commands, needs_confirm=needs_confirm, route="clarify")
    else:
        slices = [_process_intent(dctx, intent, slots) for intent, slots in classified]
        result = _merge_slices(slices)

    commands = result.commands
    sources = result.sources
    speak_text = result.speak
    needs_confirm = result.needs_confirm
    mode = result.mode
    grounded = result.grounded
    res_intent = result.route

    voice_session.append_turn(session.session_id, "user", transcript)
    voice_session.append_turn(
        session.session_id, "assistant", speak_text,
        commands=[c.model_dump() for c in commands],
    )
    _record_ui_baseline(session.session_id, ui, ops)
    voice_session.summarize_if_needed(session.session_id)

    audit_svc.record("voice.turn", {
        "session_id": session.session_id,
        "intent": res_intent,
        "transcript": transcript,
        "speak_len": len(speak_text),
        "commands": [c.model_dump() for c in commands],
        "confirmed": needs_confirm is None,
        "needs_confirm": needs_confirm.model_dump() if needs_confirm else None,
        "language": stt_out.get("language"),
        "confidence": stt_out.get("confidence"),
    })
    if commands:
        _audit_commands(transcript, commands, confirmed=needs_confirm is None)

    audio_b64: str | None = None
    audio_mime: str | None = None
    if req.include_audio and speak_text:
        try:
            tts_out = tts_adapter.synthesize(speak_text, language=lang)
            audio_b64 = tts_out.get("audio_b64")
            audio_mime = tts_out.get("audio_mime")
        except SarvamTtsError as exc:
            log.warning("TTS failed; returning turn without audio: %s", exc)

    confirm_prompt = needs_confirm.prompt if needs_confirm else None

    return VoiceTurnRes(
        transcript=transcript,
        intent=res_intent,
        speak_text=speak_text,
        commands=commands,
        needs_confirm=needs_confirm,
        confirm_prompt=confirm_prompt,
        sources=sources,
        session_id=session.session_id,
        mode=mode,
        grounded=grounded,
        audio_b64=audio_b64,
        audio_mime=audio_mime,
        data_as_of=ops.get("data_as_of"),
    )
