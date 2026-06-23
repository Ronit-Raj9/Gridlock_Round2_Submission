"""Typed voice intent classifier — ordered rule table + slot extractors."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from backend.ai import agent
from backend.voice import slots as slot_parsers

_word_in = slot_parsers.word_in
_mentions = slot_parsers.mentions
_phrase_in = slot_parsers.phrase_in


class Intent(str, Enum):
    CLARIFY = "clarify"
    CONFIRM = "confirm"
    CANCEL_PENDING = "cancel_pending"
    READ = "read"
    QUERY = "query"
    NAVIGATE_PAGE = "navigate_page"
    OPEN_CORRIDOR_PAGE = "open_corridor_page"
    SELECT_CORRIDOR = "select_corridor"
    MAP_FLY_TO = "map_fly_to"
    SET_DRAWER = "set_drawer"
    SET_PLAYING = "set_playing"
    SET_SPEED = "set_speed"
    SET_FRAME_HOUR = "set_frame_hour"
    SEEK_REPLAY = "seek_replay"
    RESTART_REPLAY = "restart_replay"
    SET_DATE = "set_date"
    SET_SHIFT = "set_shift"
    TOGGLE_LAYER = "toggle_layer"
    SET_LAYER = "set_layer"
    SELECT_INCIDENT = "select_incident"
    APPROVE_ACTION = "approve_action"
    ACK_INCIDENT = "ack_incident"
    ACTION_OVERRIDE = "action_override"
    CLOSE_CORRIDOR = "close_corridor"
    DRAFT_ADVISORY = "draft_advisory"
    INJECT_SCENARIO = "inject_scenario"
    PUBLISH_PLAN = "publish_plan"
    GENERATE_BANDOBAST = "generate_bandobast"
    DRAFT_ORDER = "draft_order"
    APPROVE_BRIEFING = "approve_briefing"
    TRIAGE_INCIDENT = "triage_incident"
    VISION_VERIFY = "vision_verify"


@dataclass
class Slots:
    corridor_label: str | None = None
    hour: int | None = None
    minute: int | None = None
    speed: int | None = None
    layer: str | None = None
    layer_visible: bool | None = None
    date: str | None = None
    shift: int | None = None
    scenario_kind: str | None = None
    incident_ref: str | None = None
    page: str | None = None
    drawer_mode: str | None = None
    drawer_open: bool | None = None
    playing: bool | None = None
    override_reason: str | None = None
    agent_intent: str | None = None
    read_kind: str | None = None
    horizon: str | None = None
    compare: bool | None = None
    extra: dict[str, Any] = field(default_factory=dict)


_BUCKET_READ = frozenset({Intent.READ})
_BUCKET_NAVIGATE = frozenset({Intent.NAVIGATE_PAGE, Intent.OPEN_CORRIDOR_PAGE})
_BUCKET_UI = frozenset({
    Intent.SELECT_CORRIDOR, Intent.MAP_FLY_TO, Intent.SET_DRAWER,
    Intent.SET_PLAYING, Intent.SET_SPEED, Intent.SET_FRAME_HOUR,
    Intent.SEEK_REPLAY, Intent.RESTART_REPLAY, Intent.SET_DATE,
    Intent.SET_SHIFT, Intent.TOGGLE_LAYER, Intent.SET_LAYER,
    Intent.SELECT_INCIDENT,
})
_BUCKET_QUERY = frozenset({Intent.QUERY})
_BUCKET_MUTATE = frozenset({
    Intent.APPROVE_ACTION, Intent.ACK_INCIDENT, Intent.ACTION_OVERRIDE,
    Intent.CLOSE_CORRIDOR, Intent.DRAFT_ADVISORY, Intent.INJECT_SCENARIO,
    Intent.PUBLISH_PLAN, Intent.GENERATE_BANDOBAST, Intent.DRAFT_ORDER,
    Intent.APPROVE_BRIEFING, Intent.TRIAGE_INCIDENT, Intent.VISION_VERIFY,
    Intent.CONFIRM,
})

_CONFIRM_PHRASES = ("go ahead", "do it", "confirm action")
_CONFIRM_WORDS = ("confirm", "yes", "proceed", "approved")
_CANCEL_WORDS = ("cancel", "stop", "no", "abort", "nevermind", "never mind")

_READ_PHRASES = (
    "what's happening", "whats happening", "what is happening",
    "what's going on", "whats going on",
)
_READ_WORDS = ("situation", "status", "brief me", "read me")

_NAV_VERBS = ("open", "go", "show", "navigate", "take")

_SCENARIO_KINDS = ("rally", "concert", "vip", "protest")


def intent_bucket(intent: Intent) -> str:
    if intent == Intent.CONFIRM:
        return "confirm"
    if intent == Intent.CANCEL_PENDING:
        return "clarify"
    if intent in _BUCKET_READ:
        return "read"
    if intent in _BUCKET_NAVIGATE:
        return "navigate"
    if intent in _BUCKET_UI:
        return "ui_control"
    if intent in _BUCKET_QUERY:
        return "query"
    if intent in _BUCKET_MUTATE:
        return "mutate"
    return "clarify"


def detect_voice_intent(text: str, *, has_pending: bool = False) -> str:
    intent, _ = classify(text, has_pending=has_pending)
    return intent_bucket(intent)


def _slots_from_dict(d: dict[str, Any] | None) -> Slots:
    if not d:
        return Slots()
    known = {f.name for f in Slots.__dataclass_fields__.values()}  # type: ignore[attr-defined]
    kw = {k: v for k, v in d.items() if k in known}
    extra = {k: v for k, v in d.items() if k not in known}
    s = Slots(**kw)
    if extra:
        s.extra = extra
    return s


def _normalize_text(text: str, src_lang: str | None = None) -> str:
    return slot_parsers.normalize_for_intent(text, src_lang)


def _is_confirm(text: str) -> bool:
    t = (text or "").lower()
    if any(_phrase_in(t, p) for p in _CONFIRM_PHRASES):
        return True
    return any(_word_in(t, w) for w in _CONFIRM_WORDS)


def _is_cancel(text: str) -> bool:
    t = (text or "").lower()
    return any(_word_in(t, w) for w in _CANCEL_WORDS)


def _has_nav_verb(text: str) -> bool:
    t = (text or "").lower()
    if _phrase_in(t, "go to") or _phrase_in(t, "take me"):
        return True
    return any(_word_in(t, v) for v in _NAV_VERBS)


def _query_slots(text: str) -> Slots | None:
    """Canonical QUERY routing via agent.detect_intent (single call)."""
    t = (text or "").lower()
    if _word_in(t, "drawer"):
        return None
    if _mentions(t, "incident") and (_word_in(t, "open") or _word_in(t, "select")):
        return None
    if _mentions(t, "action") and (_word_in(t, "open") or _phrase_in(t, "action queue")):
        return None

    meta = agent.parse_query_slots(text)
    if meta.get("read_kind") == "live":
        return None

    agent_intent = agent.detect_intent(text)
    if agent_intent == "general":
        return None

    return Slots(
        agent_intent=agent_intent,
        read_kind=meta.get("read_kind"),
        horizon=meta.get("horizon"),
        compare=meta.get("compare"),
    )


def _match_pending(text: str, has_pending: bool) -> tuple[Intent, Slots] | None:
    if not has_pending:
        return None
    if _is_cancel(text):
        return Intent.CANCEL_PENDING, Slots()
    if _is_confirm(text):
        return Intent.CONFIRM, Slots()
    return Intent.CLARIFY, Slots(extra={"pending_clarify": True})


def _match_mutate(text: str) -> tuple[Intent, Slots] | None:
    t = (text or "").lower()
    if _word_in(t, "override") or _phrase_in(t, "override action"):
        return Intent.ACTION_OVERRIDE, Slots(override_reason=slot_parsers.parse_override_reason(text))
    if _word_in(t, "acknowledge") or _word_in(t, "ack"):
        return Intent.ACK_INCIDENT, Slots()
    if _phrase_in(t, "approve briefing") or (
        _word_in(t, "approve") and _word_in(t, "briefing")
    ):
        return Intent.APPROVE_BRIEFING, Slots()
    if _phrase_in(t, "close corridor") or (
        _word_in(t, "close") and _word_in(t, "corridor")
    ):
        label = slot_parsers.extract_corridor_label(
            text, r"close\s+(?:the\s+)?(.+?)(?:\s+corridor)?$"
        )
        return Intent.CLOSE_CORRIDOR, Slots(corridor_label=label)
    if _phrase_in(t, "draft advisory") or (
        _word_in(t, "draft") and _word_in(t, "advisory")
    ):
        label = slot_parsers.extract_corridor_label(text, r"(?:draft\s+)?advisory\s+(?:for\s+)?(.+)")
        return Intent.DRAFT_ADVISORY, Slots(corridor_label=label)
    if _phrase_in(t, "draft order") or (_word_in(t, "draft") and _word_in(t, "order")):
        label = slot_parsers.extract_corridor_label(text, r"draft\s+order\s+(?:for\s+)?(.+)")
        return Intent.DRAFT_ORDER, Slots(corridor_label=label)
    if _phrase_in(t, "publish plan") or (_word_in(t, "publish") and _word_in(t, "plan")):
        return Intent.PUBLISH_PLAN, Slots()
    if _phrase_in(t, "generate bandobast") or (
        _word_in(t, "generate") and _word_in(t, "bandobast")
    ):
        return Intent.GENERATE_BANDOBAST, Slots()
    if _phrase_in(t, "inject") or _phrase_in(t, "simulate scenario"):
        kind = next((k for k in _SCENARIO_KINDS if _word_in(t, k)), None)
        if kind:
            label = slot_parsers.extract_corridor_label(
                text, r"(?:inject|simulate)\s+(?:\w+\s+)?scenario\s+(?:at|for|on)\s+(.+)"
            )
            return Intent.INJECT_SCENARIO, Slots(scenario_kind=kind, corridor_label=label)
    if _word_in(t, "triage"):
        return Intent.TRIAGE_INCIDENT, Slots(incident_ref=text)
    if _phrase_in(t, "vision verify") or (
        _word_in(t, "vision") and _word_in(t, "verify")
    ):
        return Intent.VISION_VERIFY, Slots(incident_ref=text)
    if _word_in(t, "approve") or _word_in(t, "assign"):
        return Intent.APPROVE_ACTION, Slots()
    return None


def _match_read(text: str) -> tuple[Intent, Slots] | None:
    t = (text or "").lower()
    meta = agent.parse_query_slots(text)
    if meta.get("read_kind") == "forecast":
        return None
    live_hit = meta.get("read_kind") == "live" or any(
        _phrase_in(t, p) for p in _READ_PHRASES
    ) or any(_word_in(t, w) for w in _READ_WORDS)
    if not live_hit:
        return None
    corridor = slot_parsers.extract_corridor_for_read(text)
    return Intent.READ, Slots(corridor_label=corridor, read_kind="live")


def _match_replay_ui(text: str) -> tuple[Intent, Slots] | None:
    t = (text or "").lower()
    if _phrase_in(t, "replay from start") or (
        _word_in(t, "restart") and (_word_in(t, "replay") or _phrase_in(t, "from start"))
    ):
        return Intent.RESTART_REPLAY, Slots()
    if _phrase_in(t, "set date") or (_word_in(t, "change") and _word_in(t, "date")):
        parsed = slot_parsers.parse_date(text)
        if parsed:
            return Intent.SET_DATE, Slots(date=parsed)
    shift = slot_parsers.parse_shift(text)
    if shift is not None:
        return Intent.SET_SHIFT, Slots(shift=shift)
    hour, minute = slot_parsers.parse_time(text)
    if hour is not None and minute is not None and minute > 0:
        return Intent.SEEK_REPLAY, Slots(hour=hour, minute=minute)
    if hour is not None and (
        re.search(r"\b\d{1,2}\s*(pm|am|o'clock|hour)\b", t)
        or _phrase_in(t, "frame hour") or _phrase_in(t, "scrub to") or _phrase_in(t, "scrub hour")
    ):
        return Intent.SET_FRAME_HOUR, Slots(hour=hour)
    if _word_in(t, "pause") or (_word_in(t, "stop") and not _word_in(t, "corridor")):
        return Intent.SET_PLAYING, Slots(playing=False)
    if _word_in(t, "play") or _word_in(t, "resume"):
        return Intent.SET_PLAYING, Slots(playing=True)
    speed = slot_parsers.parse_speed(text)
    if speed is not None or _word_in(t, "faster") or _word_in(t, "slower"):
        return Intent.SET_SPEED, Slots(speed=speed, extra={"relative": speed is None})
    return None


def _drawer_open_from_text(text: str) -> bool:
    t = (text or "").lower()
    return not (_word_in(t, "close") or _word_in(t, "hide"))


def _match_layers_drawers(text: str) -> tuple[Intent, Slots] | None:
    t = (text or "").lower()
    layer = slot_parsers.parse_layer(text)
    if layer and (_word_in(t, "toggle") or _phrase_in(t, "toggle layer")):
        return Intent.TOGGLE_LAYER, Slots(layer=layer)
    if layer and (
        _word_in(t, "show") or _word_in(t, "hide")
        or _phrase_in(t, "turn on") or _phrase_in(t, "turn off")
    ):
        has_layer_word = _word_in(t, "layer")
        page = slot_parsers.resolve_page(text)
        if page and not has_layer_word and (
            _phrase_in(t, "show me") or _word_in(t, "open") or _phrase_in(t, "go to")
        ):
            return None
        visible = not (_word_in(t, "hide") or _phrase_in(t, "turn off"))
        return Intent.SET_LAYER, Slots(layer=layer, layer_visible=visible)

    open_d = _drawer_open_from_text(text)
    if _phrase_in(t, "action queue") or (
        _has_nav_verb(text) and _mentions(t, "action")
    ):
        return Intent.SET_DRAWER, Slots(drawer_mode="actions", drawer_open=open_d)
    if _has_nav_verb(text) and _word_in(t, "alerts"):
        return Intent.SET_DRAWER, Slots(drawer_mode="alerts", drawer_open=open_d)
    if _has_nav_verb(text) and _word_in(t, "copilot"):
        return Intent.SET_DRAWER, Slots(drawer_mode="copilot", drawer_open=open_d)
    if _word_in(t, "drawer"):
        if _mentions(t, "incident"):
            return Intent.SET_DRAWER, Slots(drawer_mode="incidents", drawer_open=open_d)
        if _mentions(t, "action") or _phrase_in(t, "action queue"):
            return Intent.SET_DRAWER, Slots(drawer_mode="actions", drawer_open=open_d)
        if _word_in(t, "copilot"):
            return Intent.SET_DRAWER, Slots(drawer_mode="copilot", drawer_open=open_d)
    return None


def _match_corridor_map(text: str) -> tuple[Intent, Slots] | None:
    t = (text or "").lower()
    if _phrase_in(t, "open corridor") and not _phrase_in(t, "close corridor"):
        label = slot_parsers.extract_corridor_label(
            text, r"open\s+corridor\s+(?:page\s+)?(?:for\s+)?(.+)"
        )
        return Intent.OPEN_CORRIDOR_PAGE, Slots(corridor_label=label)
    for pattern in (r"show me\s+(.+)", r"fly to\s+(.+)", r"zoom to\s+(.+)"):
        label = slot_parsers.extract_corridor_label(text, pattern)
        if label:
            page = slot_parsers.resolve_page(label)
            if page and pattern.startswith("show me"):
                return Intent.NAVIGATE_PAGE, Slots(page=page)
            return Intent.MAP_FLY_TO, Slots(corridor_label=label)
    if _word_in(t, "select") and _word_in(t, "corridor"):
        label = slot_parsers.extract_corridor_label(text, r"select\s+(.+?)(?:\s+corridor)?$")
        return Intent.SELECT_CORRIDOR, Slots(corridor_label=label)
    if any(_word_in(t, w) for w in ("fly", "zoom", "focus")):
        return Intent.MAP_FLY_TO, Slots(corridor_label=text.strip())
    return None


def _match_incident_select(text: str) -> tuple[Intent, Slots] | None:
    t = (text or "").lower()
    if _mentions(t, "incident") and slot_parsers.page_name_in(text):
        return None
    if re.search(r"\bincidents\b", t) and not re.search(
        r"\b(?:first|second|third|top|latest|next|\d+)\s+incidents?\b", t
    ):
        return None
    if not (_mentions(t, "incident") and (_word_in(t, "open") or _word_in(t, "select"))):
        return None
    return Intent.SELECT_INCIDENT, Slots(incident_ref=text)


def _match_navigate(text: str) -> tuple[Intent, Slots] | None:
    t = (text or "").lower()
    specific_incident = bool(re.search(
        r"\b(?:first|second|third|top|latest|next|\d+)\s+incidents?\b", t
    ))
    page = slot_parsers.resolve_page(text)
    if page and _has_nav_verb(text):
        if specific_incident:
            return None
        return Intent.NAVIGATE_PAGE, Slots(page=page)
    if t.startswith("open ") or (t.startswith("show ") and not t.startswith("show me ")):
        if specific_incident:
            return None
        return Intent.NAVIGATE_PAGE, Slots(page=page or "/")
    return None


def _match_query(text: str) -> tuple[Intent, Slots] | None:
    slots = _query_slots(text)
    if slots is None:
        return None
    return Intent.QUERY, slots


RuleFn = Callable[[str], tuple[Intent, Slots] | None]


def _build_rules(has_pending: bool) -> list[RuleFn]:
    rules: list[RuleFn] = []
    if has_pending:
        rules.append(lambda t: _match_pending(t, True))
    rules.extend([
        lambda t: _match_mutate(t) if not has_pending else None,
        _match_read,
        _match_replay_ui,
        _match_layers_drawers,
        _match_incident_select,
        _match_navigate,
        _match_corridor_map,
        _match_query,
    ])
    return rules


def _classify_single(text: str, *, has_pending: bool = False) -> tuple[Intent, Slots]:
    t = (text or "").strip()
    if not t:
        return Intent.CLARIFY, Slots()
    for rule in _build_rules(has_pending):
        hit = rule(t)
        if hit is not None:
            intent, slots = hit
            if isinstance(slots, dict):
                return intent, _slots_from_dict(slots)
            return intent, slots
    return Intent.CLARIFY, Slots()


def classify_all(
    text: str,
    *,
    has_pending: bool = False,
    src_lang: str | None = None,
) -> list[tuple[Intent, Slots]]:
    """Return ordered intents for simple or compound utterances."""
    raw = (text or "").strip()
    if not raw:
        return [(Intent.CLARIFY, Slots())]

    normalized = _normalize_text(raw, src_lang)
    if has_pending:
        pending = _match_pending(normalized, True)
        if pending:
            return [pending]
        return [(Intent.CLARIFY, Slots(extra={"pending_clarify": True}))]

    segments = slot_parsers.split_compound(normalized)
    results: list[tuple[Intent, Slots]] = []
    for segment in segments:
        intent, slots = _classify_single(segment, has_pending=False)
        if intent != Intent.CLARIFY:
            results.append((intent, slots))
    if not results:
        return [(Intent.CLARIFY, Slots())]
    return results


def classify(
    text: str,
    *,
    has_pending: bool = False,
    src_lang: str | None = None,
) -> tuple[Intent, Slots]:
    """Classify utterance → first (Intent, Slots) for back-compat."""
    hits = classify_all(text, has_pending=has_pending, src_lang=src_lang)
    return hits[0]
