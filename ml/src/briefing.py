"""Shift-briefing generator — DETERMINISTIC template first, optional Claude path.

``make_briefing(alloc_json, use_llm=False)`` turns one shift's allocation JSON into
a plain-language officer briefing:

    {"orders": [...per-corridor order dicts...], "summary_text": str, "grounded": bool}

DESIGN (IMPLEMENTATION_PLAN.md §10):
  * The deterministic jinja/f-string template ships FIRST and ALWAYS works offline.
    Every number in the text is copied verbatim from the source JSON -> grounded by
    construction. The briefing is framed as a *recommendation for human approval,
    never a command*.
  * The Claude Haiku path (model 'claude-haiku-4-5') is OPTIONAL polish behind
    ``use_llm=True``. It is grounded on the JSON only, asks for structured output,
    then a grounding-verify checks that EVERY number in the generated text exists in
    the JSON; on any failure (no API key, network, parse error, ungrounded number)
    it SILENTLY falls back to the template. The LLM phrases, never computes.

Theme-2 naming: incidents are called "Unplanned Micro-Events" throughout.
"""
from __future__ import annotations

import os
import re
from typing import Any

# Theme-2 label for incidents (used everywhere in the product).
EVENT_LABEL = "Unplanned Micro-Events"
APPROVAL_DISCLAIMER = (
    "This is a recommendation for human approval, not a command. "
    "Forecast = modeled incident risk (not measured delay); response times are "
    "modeled (Larson 2-level approximation), to be confirmed by the duty officer."
)
def _llm_model() -> str:
    model = (os.environ.get("PRAHARI_LLM_MODEL") or "gpt-4o-mini").strip()
    provider = (os.environ.get("PRAHARI_LLM_PROVIDER") or "openai").lower()
    if "/" in model:
        return model
    prefixes = {"openai": "openai", "anthropic": "anthropic", "google": "gemini", "gemini": "gemini"}
    return f"{prefixes.get(provider, provider)}/{model}"


def _llm_available() -> bool:
    return bool(
        os.environ.get("OPENAI_API_KEY")
        or os.environ.get("ANTHROPIC_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
    )


# ---------------------------------------------------------------------------
# Helpers to normalize the allocation JSON into a flat list of corridor orders
# ---------------------------------------------------------------------------

def _round(x: Any, nd: int = 1):
    """Round numerics for display; pass through None / non-numerics unchanged."""
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return x
    if nd == 0:
        return int(round(v))
    return round(v, nd)


def _corridor_name(cid: int, names: dict | None) -> str:
    if names and cid in names:
        return str(names[cid])
    if names and str(cid) in names:
        return str(names[str(cid)])
    return f"Corridor {cid}"


def build_orders(alloc_json: dict) -> list[dict]:
    """Build ranked per-corridor order dicts from one shift's allocation JSON.

    Expected ``alloc_json`` keys (all optional except risk/placement):
      risk:        {corridor_id: predicted micro-events (lambda_upper)}
      placement:   {corridor_id: units staged}
      prev_units:  {corridor_id: baseline units} (optional, for "up from N")
      exp_resp:    {corridor_id: expected response minutes} (optional)
      covered:     {corridor_id: bool} (optional)
      names:       {corridor_id: corridor name} (optional)
      diversions:  {corridor_id: {...}} (optional, flags barricade/detour corridors)
      shift_label / date: context strings (optional)

    Orders are sorted by staged units desc, then predicted events desc, so the
    highest-leverage actions surface first. Numbers are copied straight from the
    JSON (grounded by construction).
    """
    risk = {int(k): v for k, v in (alloc_json.get("risk") or {}).items()}
    placement = {int(k): v for k, v in (alloc_json.get("placement") or {}).items()}
    prev_units = {int(k): v for k, v in (alloc_json.get("prev_units") or {}).items()}
    exp_resp = {int(k): v for k, v in (alloc_json.get("exp_resp") or {}).items()}
    covered = {int(k): v for k, v in (alloc_json.get("covered") or {}).items()}
    names = alloc_json.get("names") or {}
    if names:
        names = {int(k): v for k, v in names.items()}
    diversions = alloc_json.get("diversions") or {}
    div_ids = {int(k) for k in diversions.keys()}

    cids = sorted(set(risk) | set(placement))
    orders = []
    for cid in cids:
        units = int(placement.get(cid, 0) or 0)
        pred = _round(risk.get(cid, 0.0), 0)
        er = _round(exp_resp.get(cid), 1)
        has_div = cid in div_ids
        orders.append({
            "corridor_id": cid,
            "corridor": _corridor_name(cid, names),
            "predicted_micro_events": pred,
            "units_staged": units,
            "prev_units": int(prev_units[cid]) if cid in prev_units else None,
            "expected_response_min": er,
            "covered": bool(covered.get(cid, er is not None and er <= 99)),
            "has_diversion": has_div,
            "text": _order_sentence(
                _corridor_name(cid, names), pred, units,
                int(prev_units[cid]) if cid in prev_units else None, er, has_div),
        })

    # rank: staged units first, then predicted events, then faster-to-help
    orders.sort(key=lambda o: (o["units_staged"], o["predicted_micro_events"] or 0,
                               -(o["expected_response_min"] or 1e9)), reverse=True)
    return orders


def _order_sentence(name, pred, units, prev_units, er, has_div) -> str:
    """One grounded plain-language order line for a corridor."""
    parts = [f"{name}: predicted {pred} {EVENT_LABEL} this shift"]
    if units > 0:
        chunk = f"stage {units} response unit{'s' if units != 1 else ''}"
        if prev_units is not None and prev_units != units:
            chunk += f" (from {prev_units})"
        parts.append(chunk)
    else:
        parts.append("hold (covered by adjacent staging)")
    if er is not None:
        parts.append(f"expected response {er} min")
    if has_div:
        parts.append("diversion + barricade plan ready if closure required")
    return "; ".join(parts) + "."


# ---------------------------------------------------------------------------
# Deterministic template (jinja2 if available, else f-string) — ALWAYS works
# ---------------------------------------------------------------------------

_SUMMARY_TEMPLATE = """SHIFT BRIEFING{% if context %} — {{ context }}{% endif %}
Predicted {{ event_label }} (total): {{ total_events }} across {{ n_corridors }} corridors.
Recommended staging: {{ total_units }} response units; coverage {{ coverage_pct }}%; \
fleet-wide expected response {{ exp_resp_min }} min.
{% if delta_line %}{{ delta_line }}
{% endif %}TOP ACTIONS:
{% for o in top_orders %}  {{ loop.index }}. {{ o.text }}
{% endfor %}{% if n_more > 0 %}  (+{{ n_more }} more corridors on hold/standby.)
{% endif %}
{{ disclaimer }}"""


def _render_template(alloc_json: dict, orders: list[dict]) -> str:
    """Render the deterministic summary text from grounded numbers."""
    risk = {int(k): v for k, v in (alloc_json.get("risk") or {}).items()}
    placement = {int(k): v for k, v in (alloc_json.get("placement") or {}).items()}
    total_events = _round(sum(float(v) for v in risk.values()), 0) if risk else 0
    total_units = int(sum(int(v or 0) for v in placement.values())) if placement else 0
    n_corridors = len(set(risk) | set(placement))
    coverage_pct = _round(alloc_json.get("coverage_pct"), 1)
    exp_resp_min = _round(alloc_json.get("exp_resp_min"), 1)

    ctx_bits = [b for b in (alloc_json.get("date"), alloc_json.get("shift_label")) if b]
    context = " · ".join(str(b) for b in ctx_bits)

    delta_line = ""
    base = alloc_json.get("baseline_exp_resp_min")
    base_cov = alloc_json.get("baseline_coverage_pct")
    if base is not None and exp_resp_min is not None:
        d = _round(float(base) - float(exp_resp_min), 1)
        delta_line = (f"With-vs-without: response {d} min faster"
                      f" vs no pre-positioning ({_round(base,1)} min")
        if base_cov is not None and coverage_pct is not None:
            delta_line += f", coverage +{_round(float(coverage_pct)-float(base_cov),1)} pts"
        delta_line += ")."

    active = [o for o in orders if o["units_staged"] > 0]
    top_orders = active[:5] if active else orders[:3]
    n_more = max(0, len(orders) - len(top_orders))

    fields = dict(
        context=context, event_label=EVENT_LABEL, total_events=total_events,
        n_corridors=n_corridors, total_units=total_units,
        coverage_pct=coverage_pct if coverage_pct is not None else "n/a",
        exp_resp_min=exp_resp_min if exp_resp_min is not None else "n/a",
        delta_line=delta_line, top_orders=top_orders, n_more=n_more,
        disclaimer=APPROVAL_DISCLAIMER,
    )
    try:
        import jinja2
        return jinja2.Template(_SUMMARY_TEMPLATE, trim_blocks=False,
                               lstrip_blocks=False).render(**fields)
    except Exception:  # noqa: BLE001 - jinja missing/parse -> manual f-string
        return _render_fstring(fields)


def _render_fstring(f: dict) -> str:
    """Pure-Python fallback render (no jinja)."""
    lines = ["SHIFT BRIEFING" + (f" — {f['context']}" if f["context"] else "")]
    lines.append(f"Predicted {f['event_label']} (total): {f['total_events']} "
                 f"across {f['n_corridors']} corridors.")
    lines.append(f"Recommended staging: {f['total_units']} response units; "
                 f"coverage {f['coverage_pct']}%; fleet-wide expected response "
                 f"{f['exp_resp_min']} min.")
    if f["delta_line"]:
        lines.append(f["delta_line"])
    lines.append("TOP ACTIONS:")
    for i, o in enumerate(f["top_orders"], 1):
        lines.append(f"  {i}. {o['text']}")
    if f["n_more"] > 0:
        lines.append(f"  (+{f['n_more']} more corridors on hold/standby.)")
    lines.append("")
    lines.append(f["disclaimer"])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Grounding verification (used to gate the optional LLM path)
# ---------------------------------------------------------------------------

_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")
# Dates / times are CONTEXT, not numeric claims -> strip them before grounding so
# their digits (year, month, hour) are never mistaken for ungrounded numbers.
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_TIME_RE = re.compile(r"\b\d{1,2}-\d{2}\b")  # shift labels like "06-14"


def _numbers_in(text: str) -> set[float]:
    text = _DATE_RE.sub(" ", text or "")
    text = _TIME_RE.sub(" ", text)
    out = set()
    for m in _NUM_RE.findall(text):
        try:
            out.add(round(float(m), 2))
        except ValueError:
            continue
    return out


def _allowed_numbers(alloc_json: dict, orders: list[dict]) -> set[float]:
    """All numbers a grounded briefing is allowed to mention (from the JSON)."""
    allowed: set[float] = set()

    def _add(v):
        try:
            allowed.add(round(float(v), 2))
            allowed.add(round(float(v), 1))
            allowed.add(round(float(v), 0))
        except (TypeError, ValueError):
            pass

    for key in ("coverage_pct", "exp_resp_min", "baseline_exp_resp_min",
                "baseline_coverage_pct"):
        if alloc_json.get(key) is not None:
            _add(alloc_json[key])
    for d in (alloc_json.get("risk") or {}).values():
        _add(d)
    for u in (alloc_json.get("placement") or {}).values():
        _add(u)
    for u in (alloc_json.get("prev_units") or {}).values():
        _add(u)
    for e in (alloc_json.get("exp_resp") or {}).values():
        _add(e)
    for o in orders:
        _add(o.get("corridor_id"))
        _add(o.get("predicted_micro_events"))
        _add(o.get("units_staged"))
        _add(o.get("prev_units"))
        _add(o.get("expected_response_min"))
    # derived aggregates the template itself reports
    risk = (alloc_json.get("risk") or {})
    placement = (alloc_json.get("placement") or {})
    if risk:
        _add(sum(float(v) for v in risk.values()))
        allowed.add(float(len(set(map(int, risk)) | set(map(int, placement)))))
    if placement:
        _add(sum(int(v or 0) for v in placement.values()))
    if alloc_json.get("baseline_exp_resp_min") is not None and \
            alloc_json.get("exp_resp_min") is not None:
        b = float(alloc_json["baseline_exp_resp_min"])
        e = float(alloc_json["exp_resp_min"])
        _add(b - e)
        _add(round(b, 1) - round(e, 1))  # display-rounded delta the template shows
    if alloc_json.get("baseline_coverage_pct") is not None and \
            alloc_json.get("coverage_pct") is not None:
        bc = float(alloc_json["baseline_coverage_pct"])
        ec = float(alloc_json["coverage_pct"])
        _add(ec - bc)
        _add(round(ec, 1) - round(bc, 1))
    # rank ordinals 1..len always allowed
    for i in range(1, len(orders) + 2):
        allowed.add(float(i))
    allowed.add(0.0)
    return allowed


def grounding_ok(text: str, alloc_json: dict, orders: list[dict]) -> bool:
    """True iff every number in ``text`` is present in the source JSON."""
    allowed = _allowed_numbers(alloc_json, orders)
    used = _numbers_in(text)
    ungrounded = {n for n in used if n not in allowed}
    return len(ungrounded) == 0


# ---------------------------------------------------------------------------
# Optional Claude Haiku path (grounded; silent fallback to template)
# ---------------------------------------------------------------------------

def _llm_summary(alloc_json: dict, orders: list[dict]) -> str | None:
    """Try litellm.completion; return grounded text or None on ANY problem."""
    if not _llm_available():
        return None
    try:
        import json as _json

        import litellm

        litellm.drop_params = True
        payload = {
            "event_label": EVENT_LABEL,
            "coverage_pct": alloc_json.get("coverage_pct"),
            "exp_resp_min": alloc_json.get("exp_resp_min"),
            "baseline_exp_resp_min": alloc_json.get("baseline_exp_resp_min"),
            "context": " · ".join(
                str(b) for b in (alloc_json.get("date"), alloc_json.get("shift_label")) if b),
            "orders": [
                {"corridor": o["corridor"],
                 "predicted_micro_events": o["predicted_micro_events"],
                 "units_staged": o["units_staged"],
                 "expected_response_min": o["expected_response_min"]}
                for o in orders if o["units_staged"] > 0
            ][:6],
        }
        system = (
            "You are a duty-desk assistant for Bengaluru traffic police. Write a SHORT "
            "shift briefing using ONLY the numbers in the provided JSON. Do NOT invent or "
            "compute any number. Frame everything as a recommendation for a human officer "
            "to APPROVE, never a command. Call incidents 'Unplanned Micro-Events'. End with "
            "a one-line note that response times are modeled, not measured."
        )
        user = ("Write the briefing as plain text (<=140 words). JSON:\n"
                + _json.dumps(payload, default=str))
        api_key = (
            os.environ.get("OPENAI_API_KEY")
            or os.environ.get("ANTHROPIC_API_KEY")
            or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
        )
        resp = litellm.completion(
            model=_llm_model(),
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=400,
            temperature=0.0,
            timeout=float(os.environ.get("PRAHARI_LLM_TIMEOUT_S", "30")),
            api_key=api_key,
        )
        text = (resp.choices[0].message.content or "").strip()
        if not text:
            return None
        # GROUNDING-VERIFY: every number in the text must exist in the JSON.
        if not grounding_ok(text, alloc_json, orders):
            return None
        return text + "\n\n" + APPROVAL_DISCLAIMER
    except Exception:  # noqa: BLE001 - any failure -> silent template fallback
        return None


# ---------------------------------------------------------------------------
# Public entrypoint
# ---------------------------------------------------------------------------

def make_briefing(alloc_json: dict, use_llm: bool = False) -> dict:
    """Return a grounded shift briefing for one (date, shift) allocation.

    Parameters
    ----------
    alloc_json : one shift's allocation context (see ``build_orders`` for keys).
    use_llm    : if True AND ANTHROPIC_API_KEY is set AND the generated text passes
                 grounding-verify, use Claude Haiku phrasing; otherwise ALWAYS fall
                 back to the deterministic template. Never blocks, never networks
                 without a key.

    Returns
    -------
    {"orders": list[dict], "summary_text": str, "grounded": bool}
    """
    alloc_json = alloc_json or {}
    orders = build_orders(alloc_json)

    summary_text = None
    if use_llm:
        summary_text = _llm_summary(alloc_json, orders)

    if summary_text is None:
        summary_text = _render_template(alloc_json, orders)

    return {
        "orders": orders,
        "summary_text": summary_text,
        "grounded": grounding_ok(summary_text, alloc_json, orders),
    }
