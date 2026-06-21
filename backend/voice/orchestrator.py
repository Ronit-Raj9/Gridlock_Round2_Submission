"""Voice turn orchestrator — STT, intent routing, commands, HITL confirm."""
from __future__ import annotations

import logging
import re
from typing import Any, Literal

from backend.ai import agent
from backend.data.artifacts import AppCtx
from backend.schemas.voice_turn import (
    AckIncidentCommand,
    ApproveActionCommand,
    ConfirmRequiredCommand,
    NavigateCommand,
    NeedsConfirm,
    SetDrawerCommand,
    SetFrameHourCommand,
    ToggleLayerCommand,
    UiSnapshot,
    VoiceCommand,
    VoiceTurnReq,
    VoiceTurnRes,
)
from backend.services import audit_svc, voice_context_svc
from backend.util import resolve_date, shift_to_internal
from backend.voice import session as voice_session
from backend.voice import stt as stt_adapter

log = logging.getLogger("prahari.voice.orchestrator")

_MAX_SPEAK_WORDS = 150
_Intent = Literal["read", "navigate", "ui_control", "query", "mutate", "clarify"]

_PAGE_ROUTES: dict[str, str] = {
    "incidents": "/incidents",
    "surge": "/surge",
    "forecast": "/forecast",
    "deploy": "/deploy",
    "deployment": "/deploy",
    "copilot": "/copilot",
    "settings": "/settings",
    "home": "/",
    "command": "/",
    "briefing": "/briefing",
    "diversions": "/diversions",
    "bandobast": "/bandobast",
}

_LAYER_ALIASES: dict[str, str] = {
    "risk": "risk",
    "units": "units",
    "incident": "incidents",
    "incidents": "incidents",
    "diversion": "diversions",
    "diversions": "diversions",
    "hoysala": "hoysala",
}

_CONFIRM_WORDS = ("confirm", "yes", "proceed", "go ahead", "do it", "approved")
_MUTATE_WORDS = ("approve", "assign", "ack", "acknowledge", "confirm action")
_READ_WORDS = (
    "situation", "what's happening", "whats happening", "what is happening",
    "what's going on", "whats going on", "status", "brief me", "read me",
)
_NAV_VERBS = ("open", "go to", "go ", "show", "navigate", "take me")
_QUERY_WORDS = (
    "forecast", "predict", "risk", "hotspot", "busiest", "demand",
    "optimize", "optimise", "place", "placement", "deploy", "stage", "allocate",
    "divert", "detour", "barricade", "close", "closure", "reroute",
    "brief", "briefing", "orders", "summary", "why",
)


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


def detect_voice_intent(text: str, *, has_pending: bool = False) -> str:
    """Route utterance into voice buckets (extends agent.detect_intent with UI intents)."""
    t = (text or "").lower().strip()
    if not t:
        return "clarify"

    if has_pending and any(w in t for w in _CONFIRM_WORDS):
        return "confirm"

    if any(w in t for w in _MUTATE_WORDS):
        return "mutate"

    if any(w in t for w in _READ_WORDS):
        return "read"

    if any(v in t for v in _NAV_VERBS) and any(p in t for p in _PAGE_ROUTES):
        return "navigate"
    if t.startswith("open ") or t.startswith("show "):
        return "navigate"

    if any(w in t for w in ("drawer", "alerts", "actions queue", "action queue", "scrub", "layer")):
        return "ui_control"
    if re.search(r"\b\d{1,2}\s*(pm|am|o'clock|hour)\b", t):
        return "ui_control"
    if "frame hour" in t or "scrub to" in t or "scrub hour" in t:
        return "ui_control"

    if any(w in t for w in _QUERY_WORDS):
        return "query"

    agent_intent = agent.detect_intent(text)
    if agent_intent in ("forecast", "optimize", "divert", "briefing"):
        return "query"

    return "clarify"


def _resolve_page_path(text: str) -> str | None:
    t = (text or "").lower()
    for name, path in _PAGE_ROUTES.items():
        if name in t:
            return path
    return None


def _parse_hour(text: str) -> int | None:
    t = (text or "").lower()
    m = re.search(r"scrub(?:\s+to)?\s+(\d{1,2})", t)
    if m:
        return int(m.group(1)) % 24
    m = re.search(r"(\d{1,2})\s*(pm|am)", t)
    if m:
        hour = int(m.group(1))
        if m.group(2) == "pm" and hour < 12:
            hour += 12
        if m.group(2) == "am" and hour == 12:
            hour = 0
        return hour % 24
    m = re.search(r"hour\s+(\d{1,2})", t)
    if m:
        return int(m.group(1)) % 24
    return None


def _parse_layer(text: str) -> str | None:
    t = (text or "").lower()
    for alias, layer in _LAYER_ALIASES.items():
        if alias in t:
            return layer
    return None


def _build_read_speak_text(ui: UiSnapshot, ops: dict[str, Any] | None) -> str:
    parts: list[str] = []
    kpis = ui.live_kpis
    if kpis:
        parts.append(
            f"Coverage {_spoken_number(kpis.coverage_pct, suffix=' percent')}, "
            f"expected response {_spoken_number(kpis.exp_resp_min, suffix=' minutes')}, "
            f"{_spoken_number(kpis.units)} units staged."
        )
        if kpis.open_incidents is not None:
            parts.append(f"{_spoken_number(kpis.open_incidents)} open incidents on screen.")
    elif ui.active_incident_ids:
        parts.append(f"{len(ui.active_incident_ids)} active incidents on screen.")

    if ui.active_incident_ids:
        parts.append(f"Top active incident id {ui.active_incident_ids[0]}.")

    if ops:
        top_fc = (ops.get("forecast_top") or [])[:1]
        if top_fc:
            item = top_fc[0]
            parts.append(
                f"Forward forecast hotspot: {item.get('corridor_name')} "
                f"around {_spoken_number(item.get('predicted'))} predicted events."
            )
        top_act = (ops.get("top_actions") or [])[:1]
        if top_act:
            parts.append(f"Top recommended action: {top_act[0].get('title')}.")

    if not parts:
        return "I don't have a live snapshot yet. Open the command view and try again."
    return _limit_words(" ".join(parts))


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
    if not matches and unacked and any(w in t for w in ("first", "top", "latest")):
        return unacked[0]
    return None


def _match_action(text: str, actions: list[dict]) -> dict | None:
    t = (text or "").lower()
    if not actions:
        return None
    if any(w in t for w in ("first", "top", "primary")):
        return actions[0]
    for act in actions:
        name = (act.get("corridor_name") or "").lower()
        title = (act.get("title") or "").lower()
        aid = (act.get("id") or "").lower()
        if name and name in t:
            return act
        if title and any(tok in t for tok in title.split()[:4]):
            return act
        if aid and aid in t:
            return act
    return None


def _fetch_ops_context(ctx: AppCtx, ui: UiSnapshot) -> dict[str, Any]:
    date = ui.date or resolve_date(ctx, None)
    s_int = shift_to_internal(int(ui.shift))
    return voice_context_svc.build_context(ctx, date, s_int)


def _pending_cmd_dict(session: voice_session.VoiceSession) -> dict[str, Any]:
    pending = session.pending_confirm or {}
    return dict(pending.get("cmd") or {})


def _handle_confirm(
    session: voice_session.VoiceSession,
) -> tuple[str, list[VoiceCommand], NeedsConfirm | None]:
    cmd = _pending_cmd_dict(session)
    ctype = cmd.get("type")
    commands: list[VoiceCommand] = []

    if ctype == "approve_action":
        action_id = str(cmd.get("action_id"))
        commands.append(ApproveActionCommand(action_id=action_id, confirmed=True))
        speak = "Approved. Assignment recorded."
        voice_session.add_decision(session.session_id, {"type": ctype, "id": action_id})
    elif ctype == "ack_incident":
        incident_id = str(cmd.get("incident_id"))
        commands.append(AckIncidentCommand(incident_id=incident_id))
        speak = "Acknowledged. Incident marked."
        voice_session.add_decision(session.session_id, {"type": ctype, "id": incident_id})
    else:
        return "I could not find a pending action to confirm.", [], None

    voice_session.clear_pending_confirm(session.session_id)
    return speak, commands, None


def _handle_mutate(
    text: str,
    session: voice_session.VoiceSession,
    ops: dict[str, Any],
) -> tuple[str, list[VoiceCommand], NeedsConfirm | None]:
    t = (text or "").lower()
    commands: list[VoiceCommand] = []

    if any(w in t for w in ("ack", "acknowledge")):
        target = _match_incident(text, ops.get("unacked_incidents") or [])
        if target is None:
            return (
                "Which incident should I acknowledge? Name the corridor or say the first one.",
                [],
                None,
            )
        pending_cmd = AckIncidentCommand(incident_id=str(target["id"]))
        prompt = (
            f"Acknowledge incident on {target.get('corridor_name') or target['id']}? "
            "Say confirm or tap."
        )
        voice_session.set_pending_confirm(
            session.session_id, pending_cmd.model_dump(), prompt,
        )
        commands.append(ConfirmRequiredCommand(pending=pending_cmd, prompt=prompt))
        return prompt, commands, NeedsConfirm(
            type="ack_incident",
            id=str(target["id"]),
            prompt=prompt,
        )

    target = _match_action(text, ops.get("top_actions") or [])
    if target is None:
        return (
            "Which action should I assign? Say the corridor name or ask for the first action.",
            [],
            None,
        )
    pending_cmd = ApproveActionCommand(action_id=str(target["id"]))
    prompt = f"Approve {target.get('title')}? Say confirm or tap."
    voice_session.set_pending_confirm(
        session.session_id, pending_cmd.model_dump(), prompt,
    )
    commands.append(ConfirmRequiredCommand(pending=pending_cmd, prompt=prompt))
    return prompt, commands, NeedsConfirm(
        type="approve_action",
        id=str(target["id"]),
        prompt=prompt,
    )


def _handle_navigate(text: str, ui: UiSnapshot) -> tuple[str, list[VoiceCommand]]:
    path = _resolve_page_path(text) or ui.pathname or "/"
    commands: list[VoiceCommand] = [NavigateCommand(path=path)]
    speak = f"Opening {path.strip('/') or 'command center'}."
    if "incident" in (text or "").lower():
        commands.append(SetDrawerCommand(mode="incidents", open=True))
        speak = "Opening incidents."
    elif "action" in (text or "").lower() or "queue" in (text or "").lower():
        commands.append(SetDrawerCommand(mode="actions", open=True))
        speak = "Opening action queue."
    return speak, commands


def _handle_ui_control(text: str, _ui: UiSnapshot) -> tuple[str, list[VoiceCommand]]:
    t = (text or "").lower()
    commands: list[VoiceCommand] = []

    if "alert" in t or "incident" in t:
        commands.append(SetDrawerCommand(
            mode="incidents", open="close" not in t and "hide" not in t,
        ))
        return "Toggling incidents drawer.", commands
    if "action" in t:
        open_drawer = "close" not in t and "hide" not in t
        commands.append(SetDrawerCommand(mode="actions", open=open_drawer))
        return "Toggling actions drawer.", commands
    if "copilot" in t:
        commands.append(SetDrawerCommand(mode="copilot", open="close" not in t))
        return "Toggling copilot drawer.", commands

    hour = _parse_hour(text)
    if hour is not None:
        commands.append(SetFrameHourCommand(hour=hour))
        return f"Scrubbing to hour {hour}.", commands

    layer = _parse_layer(text)
    if layer:
        commands.append(ToggleLayerCommand(layer=layer))  # type: ignore[arg-type]
        return f"Toggling {layer} layer.", commands

    return "Tell me which drawer, hour, or map layer to change.", commands


def _audit_commands(
    transcript: str,
    commands: list[VoiceCommand],
    *,
    confirmed: bool,
) -> None:
    for cmd in commands:
        audit_svc.record("voice.command", {
            "transcript": transcript,
            "command": cmd.model_dump(),
            "confirmed": confirmed,
        })


def _messages_for_agent(req: VoiceTurnReq, transcript: str) -> list[dict]:
    messages = [{"role": m.role, "content": m.content} for m in (req.messages or [])]
    messages.append({"role": "user", "content": transcript})
    return messages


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

    ui = req.ui_snapshot
    date = ui.date or resolve_date(ctx, None)
    shift_api = int(ui.shift)

    session = voice_session.get_or_create(
        req.session_id,
        date=date,
        shift=shift_api,
    )

    ops = _fetch_ops_context(ctx, ui)
    voice_session.set_ops_snapshot_etag(session.session_id, ops.get("etag"))

    has_pending = session.pending_confirm is not None
    routed = detect_voice_intent(transcript, has_pending=has_pending)

    commands: list[VoiceCommand] = []
    sources: list[dict[str, Any]] = []
    speak_text = ""
    needs_confirm: NeedsConfirm | None = None
    mode: Literal["template", "llm"] = "template"
    grounded = True
    intent: _Intent = "clarify"

    if routed == "confirm":
        speak_text, commands, needs_confirm = _handle_confirm(session)
        intent = "mutate"
    elif routed == "read":
        speak_text = _build_read_speak_text(ui, ops)
        sources = [{
            "kind": "ui_snapshot",
            "live_kpis": ui.live_kpis.model_dump() if ui.live_kpis else {},
        }]
        if ops.get("forecast_top"):
            sources.append({"kind": "forecast_top", "items": ops["forecast_top"][:3]})
        intent = "read"
    elif routed == "navigate":
        speak_text, commands = _handle_navigate(transcript, ui)
        intent = "navigate"
    elif routed == "ui_control":
        speak_text, commands = _handle_ui_control(transcript, ui)
        intent = "ui_control"
    elif routed == "query":
        result = agent.answer(
            ctx, _messages_for_agent(req, transcript), date, shift_api,
        )
        speak_text = _spoken_from_agent(result.get("text", ""))
        sources = result.get("sources", [])
        mode = result.get("mode", "template")
        grounded = bool(result.get("grounded", True))
        intent = "query"
    elif routed == "mutate":
        speak_text, commands, needs_confirm = _handle_mutate(transcript, session, ops)
        intent = "mutate"
    else:
        speak_text = (
            "I didn't catch that. Try 'what's the situation', 'open incidents', "
            "or 'forecast for evening shift'."
        )
        intent = "clarify"

    voice_session.append_turn(session.session_id, "user", transcript)
    voice_session.append_turn(
        session.session_id,
        "assistant",
        speak_text,
        commands=[c.model_dump() for c in commands],
    )
    voice_session.summarize_if_needed(session.session_id)

    audit_svc.record("voice.turn", {
        "session_id": session.session_id,
        "intent": intent,
        "transcript": transcript,
        "speak_len": len(speak_text),
        "commands": [c.model_dump() for c in commands],
        "needs_confirm": needs_confirm.model_dump() if needs_confirm else None,
        "language": stt_out.get("language"),
        "confidence": stt_out.get("confidence"),
    })
    if commands:
        _audit_commands(transcript, commands, confirmed=needs_confirm is None)

    return VoiceTurnRes(
        transcript=transcript,
        intent=intent,
        speak_text=speak_text,
        commands=commands,
        needs_confirm=needs_confirm,
        sources=sources,
        session_id=session.session_id,
        mode=mode,
        grounded=grounded,
    )