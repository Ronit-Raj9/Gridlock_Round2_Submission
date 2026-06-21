"""Compute + actions + audit tests (real artifacts, no network).

Run: ``/home/raj/anaconda3/envs/aisehack/bin/python -m pytest backend/tests/test_compute.py -q``

These exercise the service layer directly against the loaded AppCtx (the same
objects the routers use), plus the hash-chain audit. No uvicorn, no LLM, no
external feed — everything is offline/dataset-only.
"""
from __future__ import annotations

import numpy as np
import pytest

import backend  # noqa: F401 - path bootstrap
from backend.settings import settings
from backend.data.artifacts import load_all
from backend.util import resolve_date


@pytest.fixture(scope="module")
def ctx():
    c = load_all(settings)
    if c.forecast is None or not (c.pc_ctx or {}).get("tt") is not None:
        pytest.skip("artifacts not available")
    return c


@pytest.fixture(scope="module")
def ds(ctx):
    date = resolve_date(ctx, None)
    return date, 0  # shift internal 0


# --------------------------------------------------------------------------- #
# optimize
# --------------------------------------------------------------------------- #
def test_optimize_shapes(ctx, ds):
    from backend.services import optimize_svc
    date, s = ds
    out = optimize_svc.solve(ctx, date, s, p=8, tau=12.0, robust=True)
    assert isinstance(out["placement"], dict)
    assert all(isinstance(k, str) for k in out["placement"])  # JSON-safe keys
    assert sum(out["placement"].values()) <= 8 + 1  # budget respected
    assert 0.0 <= out["coverage_pct"] <= 100.0
    assert out["basis"] == "LEARNED+PRESCRIBED"
    assert out["proposal"] is True


def test_optimize_cache_hit(ctx, ds):
    from backend.services import optimize_svc
    date, s = ds
    a = optimize_svc.solve(ctx, date, s, p=6, tau=12.0, robust=True)
    b = optimize_svc.solve(ctx, date, s, p=6, tau=12.0, robust=True)
    assert a == b  # second call served from cache, identical


def test_optimize_robust_uses_upper(ctx, ds):
    from backend.services.optimize_svc import demand_for
    date, s = ds
    up = demand_for(ctx, date, s, robust=True)
    pt = demand_for(ctx, date, s, robust=False)
    assert up.sum() >= pt.sum() - 1e-9  # lambda_upper >= lambda_point


# --------------------------------------------------------------------------- #
# simulate
# --------------------------------------------------------------------------- #
def test_simulate_vs_baseline(ctx, ds):
    from backend.services import optimize_svc, simulate_svc
    date, s = ds
    sol = optimize_svc.solve(ctx, date, s, p=8, tau=12.0, robust=True)
    sim = simulate_svc.simulate(ctx, date, s, sol["placement"], p=8, tau=12.0, robust=True)
    assert "no_action" in sim["vs_baselines"]
    # optimized coverage should not be worse than uniform no-action
    assert sim["coverage"] >= sim["vs_baselines"]["no_action"]["coverage"] - 1e-6


# --------------------------------------------------------------------------- #
# divert
# --------------------------------------------------------------------------- #
def test_divert_precomputed_or_live(ctx):
    from backend.services import divert_svc
    closed = next(iter(ctx.diversions)) if ctx.diversions else "10"
    out = divert_svc.divert(ctx, int(closed))
    assert out["closed_corridor"] == int(closed)
    assert "barricade" in out and out["barricade"].get("basis") == "IRC SP:55"
    assert isinstance(out["primary"], list)
    assert out["source"] in ("precomputed", "computed")


def test_divert_live_custom_srcdst(ctx):
    from backend.services import divert_svc
    out = divert_svc.divert(ctx, closed=5, src=1, dst=20)
    assert out["source"] == "computed"
    assert out["src"] == 1 and out["dst"] == 20


# --------------------------------------------------------------------------- #
# inject
# --------------------------------------------------------------------------- #
def test_inject_places_unit_on_corridor(ctx, ds):
    from backend.routers.inject import _inject
    date, s = ds
    out = _inject(ctx, date, s, corridor=3, magnitude=None, p=8, robust=True)
    assert out["injected_corridor"] == 3
    # planned mega-event is self-coverable only -> a unit must be staged ON it
    assert int(out["placement"].get("3", 0)) >= 1
    assert out["spike_to"] > 0


# --------------------------------------------------------------------------- #
# briefing
# --------------------------------------------------------------------------- #
def test_briefing_grounded(ctx, ds):
    from backend.services import briefing_svc
    date, s = ds
    b = briefing_svc.briefing(ctx, date, s, use_llm=False)
    assert b["grounded"] is True
    assert "SHIFT BRIEFING" in b["summary_text"] or len(b["summary_text"]) > 0
    assert isinstance(b["orders"], list)


# --------------------------------------------------------------------------- #
# alerts / incidents (replay)
# --------------------------------------------------------------------------- #
def test_incidents_derived(ctx, ds):
    from backend.services import alerts_svc
    date, s = ds
    inc = alerts_svc.derive_incidents(ctx, date, s)
    assert isinstance(inc, list)
    for x in inc:
        assert x["tier"] in ("critical", "high", "watch")
        assert x["id"].startswith("inc-")
    kpi = alerts_svc.kpi_snapshot(ctx, date, s, n_open=len(inc))
    assert set(kpi).issuperset({"coverage", "exp_resp", "units", "open"})


# --------------------------------------------------------------------------- #
# chat (template)
# --------------------------------------------------------------------------- #
def test_chat_template_grounded(ctx, ds):
    from backend.ai import agent
    date, s = ds
    res = agent.answer(ctx, [{"role": "user", "content": "where should I place units?"}],
                       date=date, shift_api=1)
    assert res["mode"] == "template"
    assert res["grounded"] is True
    assert "optimize" in res["tool_runs"]
    assert len(res["sources"]) >= 1


def test_chat_forecast_intent(ctx, ds):
    from backend.ai import agent
    date, s = ds
    res = agent.answer(ctx, [{"role": "user", "content": "what's the risk forecast?"}],
                       date=date, shift_api=1)
    assert "forecast" in res["tool_runs"]


# --------------------------------------------------------------------------- #
# audit hash-chain
# --------------------------------------------------------------------------- #
def test_audit_hash_chain():
    from backend.core import audit
    r1 = audit.append({"action": "test.one", "x": 1})
    r2 = audit.append({"action": "test.two", "y": 2})
    assert r2["prev_hash"] == r1["hash"]
    assert r2["seq"] == r1["seq"] + 1
    assert audit.verify() is True


def test_audit_detects_tamper(tmp_path, monkeypatch):
    from backend.core import audit
    # point the log at a temp file so we can corrupt it safely
    log = tmp_path / "audit.jsonl"
    monkeypatch.setattr(audit, "LOG_PATH", str(log))
    audit.append({"action": "a"})
    audit.append({"action": "b"})
    assert audit.verify() is True
    # tamper: flip a byte in the first record's payload
    data = log.read_text().splitlines()
    data[0] = data[0].replace('"a"', '"HACKED"')
    log.write_text("\n".join(data) + "\n")
    assert audit.verify() is False


def test_deployment_persist_and_audit(ctx, ds, tmp_path, monkeypatch):
    from backend.services import deployment_svc
    from backend.core import audit
    monkeypatch.setattr(audit, "LOG_PATH", str(tmp_path / "audit.jsonl"))
    monkeypatch.setattr(deployment_svc, "DEPLOY_PATH", str(tmp_path / "dep.jsonl"))
    date, s = ds
    out = deployment_svc.publish(date, s, {"3": 2, "5": 1}, note="test")
    assert out["status"] == "published"
    assert out["id"].startswith("dep-")
    deps = deployment_svc.read_all()
    assert deps and deps[-1]["units"] == 3
    assert audit.verify() is True


# --------------------------------------------------------------------------- #
# F8 hawkes cascade flags
# --------------------------------------------------------------------------- #
def test_hawkes_cascade_flags(ctx, ds):
    from backend.routers.hawkes import _hawkes
    from backend.schemas.hawkes import HawkesRes

    date, s = ds
    out = _hawkes(ctx, date, s)
    res = HawkesRes(**out)
    assert res.mode == "hawkes"
    assert res.date == date
    assert res.shift == s
    if ctx.tt is not None:
        assert len(res.flags) >= 1
        f0 = res.flags[0]
        assert 0.0 <= f0.cascade_risk <= 1.0
        assert f0.flag == (f0.cascade_risk >= 0.55)
        assert f0.corridor_id >= 0


# --------------------------------------------------------------------------- #
# F9 clearance-time prediction
# --------------------------------------------------------------------------- #
def test_clearance_prediction(ctx, ds):
    from backend.routers.clearance import _clearance
    from backend.schemas.clearance import ClearanceRes

    date, s = ds
    out = _clearance(ctx, 3, "breakdown")
    res = ClearanceRes(**out)
    assert res.corridor_id == 3
    assert 15.0 <= res.predicted_clearance_min <= 180.0
    assert res.cause_group == "breakdown"
    assert res.basis == "LEARNED+PRESCRIBED"
    assert res.proposal is True


# --------------------------------------------------------------------------- #
# F17 shift deployment plan
# --------------------------------------------------------------------------- #
def test_shift_plan_shapes(ctx, ds):
    from backend.services import shift_plan_svc
    from backend.schemas.shift_plan import ShiftPlanRes

    date, _ = ds
    out = shift_plan_svc.plan(ctx, date)
    res = ShiftPlanRes(**out)
    assert res.date == date
    assert len(res.shifts) == 2
    for sh in res.shifts:
        assert sh.shift in (0, 1)
        assert len(sh.rows) >= 1
        assert sh.relocations <= sh.max_relocations
        assert 0.0 <= sh.coverage_pct <= 100.0
        for row in sh.rows:
            assert row.delta == row.planned_units - row.current_units
            assert row.planned == row.planned_units
            assert row.current == row.current_units
            if row.attendance_pct is not None:
                assert 0.0 <= row.attendance_pct <= 100.0


# --------------------------------------------------------------------------- #
# F21 draft deployment / bandobast order
# --------------------------------------------------------------------------- #
def test_draft_order_deployment(ctx, ds):
    from backend.services import draft_order_svc
    from backend.schemas.draft_order import DraftOrderRes

    date, s = ds
    out = draft_order_svc.draft(ctx, date, s, "deployment")
    res = DraftOrderRes(**out)
    assert res.type == "deployment"
    assert res.mode == "template"
    assert "DEPLOYMENT ORDER" in res.order_text
    assert res.shift == s
    assert res.proposal is True


def test_draft_order_bandobast(ctx, ds):
    from backend.services import draft_order_svc
    from backend.schemas.draft_order import DraftOrderRes

    date, s = ds
    out = draft_order_svc.draft(ctx, date, s, "bandobast", corridor=10, event="match")
    res = DraftOrderRes(**out)
    assert res.type == "bandobast"
    assert "BANDOBAST ORDER" in res.order_text
    assert "match" in res.order_text.lower()


# --------------------------------------------------------------------------- #
# F30 public diversion advisory
# --------------------------------------------------------------------------- #
def test_advisory_from_diversion(ctx, ds):
    from backend.routers.advisory import _advisory
    from backend.schemas.advisory import AdvisoryRes

    date, s = ds
    out = _advisory(ctx, 10, None, date, s + 1)
    res = AdvisoryRes(**out)
    assert res.closed_corridor == 10
    assert len(res.text) > 50
    assert res.social_ready is True
    assert "X" in res.channels
    assert res.mode == "template"
    assert res.proposal is True


# --------------------------------------------------------------------------- #
# F22 proactive anomaly agent
# --------------------------------------------------------------------------- #
def test_anomaly_agent_scan(ctx, ds):
    from backend.services import anomaly_agent_svc

    date, s = ds
    alerts = anomaly_agent_svc.scan(ctx, date, s, max_n=5)
    assert isinstance(alerts, list)
    assert len(alerts) >= 1
    for a in alerts:
        assert a["event"] == "alert.tier"
        assert a["tier"] in ("watch", "warning", "critical")
        assert a["source"] == "anomaly-agent"
        assert a["lambda_upper"] > 0
        assert a["id"].startswith("alert-")


# --------------------------------------------------------------------------- #
# F28 crowd-surge early warning
# --------------------------------------------------------------------------- #
def test_surge_warnings(ctx, ds):
    from backend.schemas.surge import SurgeRes
    from backend.services import surge_svc

    date, s = ds
    out = surge_svc.warnings(ctx, date, s)
    res = SurgeRes(**out)
    assert res.date == date
    assert res.shift == s
    assert res.mode == "event-metadata"
    assert res.proposal is True
    assert len(res.warnings) >= 1
    w = res.warnings[0]
    assert w.id.startswith("surge-")
    assert w.tier in ("watch", "warning", "critical")
    assert 0.0 < w.risk_score <= 1.0
    assert len(w.signals) >= 1
    assert w.recommendation


# --------------------------------------------------------------------------- #
# F31/F32 action drivers + confidence
# --------------------------------------------------------------------------- #
def test_actions_drivers_and_confidence(ctx, ds):
    from backend.services import actions_svc, drivers_svc
    from backend.schemas.actions import ActionsRes

    date, s = ds
    out = actions_svc.recommend(ctx, date, s, p=8, tau=12.0, robust=True)
    res = ActionsRes(**out)
    assert len(res.actions) >= 1
    for act in res.actions:
        assert 0.0 <= act.confidence <= 1.0
        assert isinstance(act.abstain, bool)
        assert act.abstain == (act.confidence < 0.5)
        assert len(act.why) == 3
        assert all(isinstance(w, str) and w for w in act.why)

    cid = res.actions[0].corridor_id
    drivers = drivers_svc.top_drivers(date, s, cid, k=3)
    assert len(drivers) == 3
