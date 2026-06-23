"""F-PE — Post-event reconciliation & closed-loop learning (Theme 2 core).

WHAT THIS IS (and why it matters for PS2)
-----------------------------------------
The #1 pain in Theme 2 is "no post-event learning system": we predict, the event
happens, and nobody ever checks whether the prediction was right or feeds the lesson
back in. ``src/retrain.py`` only does a drift check — it never closes the loop.

This module IS the closed loop. After every artifact is produced it reconciles
PREDICTED vs ACTUAL across all three learned signals and emits concrete, ranked
LESSONS the next training run / OR weights should act on:

  1. FORECAST   — forecast.parquet lambda_point  vs  panel.parquet n_incidents
                  per corridor: MAE, bias, calibration; flag persistent
                  UNDER-prediction (missed surge) and OVER-prediction (wasted staffing).
  2. SEVERITY   — severity_events.parquet pred_class  vs  the realized 3-class label
                  rebuilt POST-HOC from raw via src.severity.build_target.
                  Per event_type / event_cause confusion; where the model UNDER-RATES.
  3. CLEARANCE  — clearance_corridor.exp_clearance_min  vs  actual on-scene minutes
                  (src.severity._clearance_minutes) for labelled events; error by
                  corridor / cause.
  4. LESSONS    — ranked, actionable strings (the deliverable of the loop), e.g.
                  "corridor 7 under-forecast by 0.42 incidents/shift -> raise demand weight".

It is READ-ONLY on every existing artifact and ADDITIVE in output: it writes ONE
new artifact (artifacts/post_event_report.json) and adds a "post_event" key to
metrics.json (read-merge-write, all other keys preserved). NO PII — corridor_id /
event_id only, never veh_no.

NOTE ON LEAKAGE: rebuilding the severity label from the label-defining columns here
is intentional and correct. This is POST-HOC evaluation against ground truth, not
model training, so using the realized label is exactly what reconciliation requires.
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

from src.config import PATHS, Cfg
from src import severity

POST_EVENT_REPORT = PATHS["artifacts"] + "/post_event_report.json"

# Thresholds for flagging persistent mis-forecast (incidents / shift).
_UNDER_BIAS = -0.10   # mean(pred-actual) below this => persistently UNDER-forecast
_OVER_BIAS = 0.10     # mean(pred-actual) above this => persistently OVER-forecast
_MIN_ACTUAL = 3.0     # ignore corridors with too few actual incidents to be reliable
_CLEAR_ERR_MIN = 15.0  # |clearance error| (min) worth flagging


# --------------------------------------------------------------------------- #
# Raw rebuild — IDENTICAL ordering to severity.run so event_id (positional)
# aligns row-for-row with severity_events.parquet.
# --------------------------------------------------------------------------- #
def _rebuild_raw() -> pd.DataFrame:
    raw = pd.read_csv(PATHS["data_csv"], low_memory=False)
    ts = pd.to_datetime(raw["start_datetime"], format="mixed", utc=True, errors="coerce")
    raw = raw.loc[ts.notna()].copy()
    raw["_ts"] = ts.loc[ts.notna()].to_numpy()
    raw = raw.sort_values("_ts").reset_index(drop=True)
    return raw


# --------------------------------------------------------------------------- #
# 1) FORECAST reconciliation
# --------------------------------------------------------------------------- #
def _reconcile_forecast(cfg: Cfg) -> dict:
    fc = pd.read_parquet(PATHS["forecast"])
    pn = pd.read_parquet(PATHS["panel"])[["corridor_id", "date", "shift_id", "n_incidents"]]

    # normalize join keys (forecast.date is str, panel.date is Timestamp)
    fc = fc.copy()
    fc["date"] = pd.to_datetime(fc["date"]).dt.normalize()
    pn = pn.copy()
    pn["date"] = pd.to_datetime(pn["date"]).dt.normalize()

    j = fc.merge(pn, on=["corridor_id", "date", "shift_id"], how="inner")
    j["err"] = j["lambda_point"] - j["n_incidents"]   # pred - actual

    n_matched = int(len(j))
    overall = {
        "n_cells": n_matched,
        "mae": round(float(j["err"].abs().mean()), 4),
        "bias": round(float(j["err"].mean()), 4),  # +ve = over-forecast on average
        "rmse": round(float(np.sqrt((j["err"] ** 2).mean())), 4),
        "total_pred": round(float(j["lambda_point"].sum()), 1),
        "total_actual": int(j["n_incidents"].sum()),
    }

    g = j.groupby("corridor_id")
    per = g.agg(
        n_cells=("err", "size"),
        actual=("n_incidents", "sum"),
        pred=("lambda_point", "sum"),
        mae=("err", lambda s: float(s.abs().mean())),
        bias=("err", "mean"),
    ).reset_index()
    per["actual"] = per["actual"].astype(float)
    per["pred"] = per["pred"].round(2)
    per["mae"] = per["mae"].round(4)
    per["bias"] = per["bias"].round(4)
    # bias per shift in incidents/shift is already the mean -> directly comparable
    per["status"] = "ok"
    per.loc[(per["bias"] <= _UNDER_BIAS) & (per["actual"] >= _MIN_ACTUAL), "status"] = "under_forecast"
    per.loc[(per["bias"] >= _OVER_BIAS) & (per["actual"] >= _MIN_ACTUAL), "status"] = "over_forecast"

    # CALIBRATION: do corridors we rank high-risk actually realize high counts?
    # Spearman rank corr between summed predicted lambda and summed actual per corridor.
    calib = float(per["pred"].corr(per["actual"], method="spearman")) if len(per) > 2 else float("nan")

    under = per[per["status"] == "under_forecast"].sort_values("bias")
    over = per[per["status"] == "over_forecast"].sort_values("bias", ascending=False)

    return {
        "overall": overall,
        "rank_calibration_spearman": round(calib, 4) if calib == calib else None,
        "per_corridor": per.sort_values("corridor_id").to_dict("records"),
        "under_forecast_corridors": under[["corridor_id", "bias", "actual", "pred"]].to_dict("records"),
        "over_forecast_corridors": over[["corridor_id", "bias", "actual", "pred"]].to_dict("records"),
    }


# --------------------------------------------------------------------------- #
# 2) SEVERITY reconciliation
# --------------------------------------------------------------------------- #
def _reconcile_severity(raw: pd.DataFrame) -> dict:
    ev = pd.read_parquet(PATHS["severity_corridor"])  # touch to validate presence
    del ev
    events = pd.read_parquet(severity.SEVERITY_EVENTS)

    y_true, tgt_meta = severity.build_target(raw)
    y_true = y_true.reset_index(drop=True)

    n = min(len(events), len(raw), len(y_true))
    df = pd.DataFrame({
        "event_id": events["event_id"].to_numpy()[:n],
        "corridor_id": events["corridor_id"].to_numpy()[:n],
        "pred_class": events["pred_class"].to_numpy()[:n].astype(int),
        "true_class": y_true.to_numpy()[:n].astype(int),
        "event_type": raw["event_type"].astype(str).to_numpy()[:n],
        "event_cause": raw["event_cause"].astype(str).fillna("none").to_numpy()[:n],
    })

    # overall accuracy + 3x3 confusion (rows=true, cols=pred)
    from sklearn.metrics import confusion_matrix, f1_score
    labels = [0, 1, 2]
    cm = confusion_matrix(df["true_class"], df["pred_class"], labels=labels).tolist()
    acc = float((df["pred_class"] == df["true_class"]).mean())
    # UNDER-RATE = predicted a less-severe class than realized (pred < true)
    under_rate = float((df["pred_class"] < df["true_class"]).mean())
    over_rate = float((df["pred_class"] > df["true_class"]).mean())

    def _grp(col: str) -> list:
        out = []
        for key, sub in df.groupby(col):
            if len(sub) < 20:
                continue
            ur = float((sub["pred_class"] < sub["true_class"]).mean())
            orr = float((sub["pred_class"] > sub["true_class"]).mean())
            out.append({
                col: str(key),
                "n": int(len(sub)),
                "accuracy": round(float((sub["pred_class"] == sub["true_class"]).mean()), 4),
                "under_rate": round(ur, 4),
                "over_rate": round(orr, 4),
                "mean_true": round(float(sub["true_class"].mean()), 3),
                "mean_pred": round(float(sub["pred_class"].mean()), 3),
            })
        return sorted(out, key=lambda d: d["under_rate"], reverse=True)

    by_type = _grp("event_type")
    by_cause = _grp("event_cause")

    return {
        "overall": {
            "n_events": int(len(df)),
            "accuracy": round(acc, 4),
            "f1_macro": round(float(f1_score(df["true_class"], df["pred_class"], average="macro", zero_division=0)), 4),
            "under_rate": round(under_rate, 4),  # model too soft (dangerous)
            "over_rate": round(over_rate, 4),    # model too harsh (wasteful)
            "confusion_true_x_pred": cm,
            "class_names": severity.CLASS_NAMES,
            "label_definition": tgt_meta["definition"],
        },
        "by_event_type": by_type,
        "by_event_cause": by_cause,
    }


# --------------------------------------------------------------------------- #
# 3) CLEARANCE reconciliation
# --------------------------------------------------------------------------- #
def _reconcile_clearance(raw: pd.DataFrame) -> dict:
    clr = pd.read_parquet(PATHS["clearance_corridor"])[["corridor_id", "exp_clearance_min"]]
    events = pd.read_parquet(severity.SEVERITY_EVENTS)[["event_id", "corridor_id"]]

    actual = severity._clearance_minutes(raw).reset_index(drop=True)
    n = min(len(events), len(raw), len(actual))
    df = pd.DataFrame({
        "corridor_id": events["corridor_id"].to_numpy()[:n],
        "event_cause": raw["event_cause"].astype(str).fillna("none").to_numpy()[:n],
        "actual_min": actual.to_numpy()[:n],
    })
    # only labelled (resolved) events have an actual clearance time
    df = df.dropna(subset=["actual_min", "corridor_id"]).copy()
    df["corridor_id"] = df["corridor_id"].astype(int)

    # per-event PREDICTION = the corridor-level expected clearance the OR layer uses
    df = df.merge(clr, on="corridor_id", how="left")
    df = df.dropna(subset=["exp_clearance_min"])
    df["err"] = df["exp_clearance_min"] - df["actual_min"]  # pred - actual

    if df.empty:
        return {"overall": {"n_labelled": 0}, "per_corridor": [], "by_cause": [], "worst_corridors": []}

    overall = {
        "n_labelled": int(len(df)),
        "mae_min": round(float(df["err"].abs().mean()), 2),
        "bias_min": round(float(df["err"].mean()), 2),  # +ve = over-estimating duration
        "median_actual_min": round(float(df["actual_min"].median()), 1),
    }

    pc = df.groupby("corridor_id").agg(
        n=("err", "size"),
        mae_min=("err", lambda s: float(s.abs().mean())),
        bias_min=("err", "mean"),
        actual_med=("actual_min", "median"),
        pred=("exp_clearance_min", "first"),
    ).reset_index()
    pc[["mae_min", "bias_min", "actual_med", "pred"]] = pc[["mae_min", "bias_min", "actual_med", "pred"]].round(2)

    bc = df.groupby("event_cause").agg(
        n=("err", "size"),
        mae_min=("err", lambda s: float(s.abs().mean())),
        bias_min=("err", "mean"),
    ).reset_index()
    bc = bc[bc["n"] >= 20]
    bc[["mae_min", "bias_min"]] = bc[["mae_min", "bias_min"]].round(2)

    worst = pc[pc["n"] >= 10].reindex(
        pc[pc["n"] >= 10]["mae_min"].sort_values(ascending=False).index
    ).head(5)

    return {
        "overall": overall,
        "per_corridor": pc.sort_values("corridor_id").to_dict("records"),
        "by_cause": bc.sort_values("mae_min", ascending=False).to_dict("records"),
        "worst_corridors": worst.to_dict("records"),
    }


# --------------------------------------------------------------------------- #
# 4) LESSONS — the closed-loop output
# --------------------------------------------------------------------------- #
def _build_lessons(fc: dict, sev: dict, clr: dict) -> list:
    lessons = []

    # --- forecast lessons ---
    for r in fc["under_forecast_corridors"][:5]:
        lessons.append({
            "domain": "forecast",
            "severity": round(min(1.0, abs(r["bias"]) * 2), 3),
            "corridor_id": int(r["corridor_id"]),
            "finding": (
                f"corridor {int(r['corridor_id'])} persistently UNDER-forecast by "
                f"{abs(r['bias']):.2f} incidents/shift (actual {int(r['actual'])} vs pred {r['pred']:.1f}) "
                f"-> missed surge"
            ),
            "action": "raise demand weight / add lag-features for this corridor next retrain",
        })
    for r in fc["over_forecast_corridors"][:3]:
        lessons.append({
            "domain": "forecast",
            "severity": round(min(1.0, abs(r["bias"]) * 1.5), 3),
            "corridor_id": int(r["corridor_id"]),
            "finding": (
                f"corridor {int(r['corridor_id'])} OVER-forecast by {r['bias']:.2f} incidents/shift "
                f"(actual {int(r['actual'])} vs pred {r['pred']:.1f}) -> wasted staffing"
            ),
            "action": "trim demand weight / inspect exposure offset for this corridor",
        })
    cal = fc.get("rank_calibration_spearman")
    if cal is not None and cal < 0.6:
        lessons.append({
            "domain": "forecast",
            "severity": round(1.0 - cal, 3),
            "finding": f"high-risk ranking weakly calibrated (Spearman {cal:.2f}) -> top corridors not realizing high counts",
            "action": "recheck Precision@K targeting; consider monotone calibration on lambda",
        })

    # --- severity lessons ---
    so = sev["overall"]
    if so["under_rate"] > 0.15:
        lessons.append({
            "domain": "severity",
            "severity": round(min(1.0, so["under_rate"]), 3),
            "finding": f"severity model UNDER-RATES {so['under_rate']*100:.1f}% of events (predicts milder than realized)",
            "action": "increase critical/elevated class weights; add cost-asymmetric loss next retrain",
        })
    for r in sev["by_event_cause"][:3]:
        if r["under_rate"] >= 0.20:
            lessons.append({
                "domain": "severity",
                "severity": round(min(1.0, r["under_rate"]), 3),
                "event_cause": r["event_cause"],
                "finding": (
                    f"cause '{r['event_cause']}' severity UNDER-rated {r['under_rate']*100:.0f}% of "
                    f"{r['n']} events (mean true {r['mean_true']} vs pred {r['mean_pred']})"
                ),
                "action": f"reweight '{r['event_cause']}' upward / add cause-specific severity feature",
            })

    # --- clearance lessons ---
    if clr["overall"].get("n_labelled", 0) > 0:
        co = clr["overall"]
        if abs(co["bias_min"]) >= 8:
            direction = "over" if co["bias_min"] > 0 else "under"
            lessons.append({
                "domain": "clearance",
                "severity": round(min(1.0, abs(co["bias_min"]) / 60.0), 3),
                "finding": f"clearance time globally {direction}-estimated by {abs(co['bias_min']):.0f} min (MAE {co['mae_min']:.0f})",
                "action": f"recalibrate clearance regression ({direction}-prediction biases Erlang service time)",
            })
        for r in clr["by_cause"][:2]:
            if r["mae_min"] >= _CLEAR_ERR_MIN:
                lessons.append({
                    "domain": "clearance",
                    "severity": round(min(1.0, r["mae_min"] / 60.0), 3),
                    "event_cause": r["event_cause"],
                    "finding": f"clearance for cause '{r['event_cause']}' off by MAE {r['mae_min']:.0f} min (bias {r['bias_min']:+.0f})",
                    "action": f"add cause '{r['event_cause']}' interaction to clearance model",
                })
        for r in clr["worst_corridors"][:2]:
            lessons.append({
                "domain": "clearance",
                "severity": round(min(1.0, r["mae_min"] / 60.0), 3),
                "corridor_id": int(r["corridor_id"]),
                "finding": f"corridor {int(r['corridor_id'])} clearance MAE {r['mae_min']:.0f} min (pred {r['pred']:.0f} vs actual~{r['actual_med']:.0f})",
                "action": "use corridor-specific clearance prior in OR service-time",
            })

    lessons.sort(key=lambda d: d.get("severity", 0), reverse=True)
    for i, l in enumerate(lessons):
        l["rank"] = i + 1
    return lessons


# --------------------------------------------------------------------------- #
# DRIVER
# --------------------------------------------------------------------------- #
def run(cfg: Cfg | None = None) -> dict:
    """Reconcile predicted-vs-actual across forecast/severity/clearance, emit lessons,
    write artifacts/post_event_report.json, add metrics.json['post_event']."""
    cfg = cfg or Cfg()

    raw = _rebuild_raw()
    fc = _reconcile_forecast(cfg)
    sev = _reconcile_severity(raw)
    clr = _reconcile_clearance(raw)
    lessons = _build_lessons(fc, sev, clr)

    report = {
        "schema": "post_event_report/v1",
        "description": "closed-loop predicted-vs-actual reconciliation + ranked lessons",
        "forecast": fc,
        "severity": sev,
        "clearance": clr,
        "lessons": lessons,
    }
    with open(POST_EVENT_REPORT, "w") as f:
        json.dump(report, f, indent=2, default=float)

    # --- metrics.json: ADD "post_event" summary (preserve everything else) ---
    metrics = {}
    try:
        with open(PATHS["metrics"]) as f:
            metrics = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        metrics = {}
    metrics["post_event"] = {
        "forecast": {
            "mae": fc["overall"]["mae"],
            "bias": fc["overall"]["bias"],
            "rank_calibration_spearman": fc["rank_calibration_spearman"],
            "n_under_forecast_corridors": len(fc["under_forecast_corridors"]),
            "n_over_forecast_corridors": len(fc["over_forecast_corridors"]),
        },
        "severity": {
            "accuracy": sev["overall"]["accuracy"],
            "f1_macro": sev["overall"]["f1_macro"],
            "under_rate": sev["overall"]["under_rate"],
            "over_rate": sev["overall"]["over_rate"],
        },
        "clearance": {
            "n_labelled": clr["overall"].get("n_labelled", 0),
            "mae_min": clr["overall"].get("mae_min"),
            "bias_min": clr["overall"].get("bias_min"),
        },
        "n_lessons": len(lessons),
        "top_lessons": [l["finding"] for l in lessons[:5]],
        "report_path": os.path.relpath(POST_EVENT_REPORT, PATHS["root"]),
    }
    with open(PATHS["metrics"], "w") as f:
        json.dump(metrics, f, indent=2)

    return {
        "forecast_mae": fc["overall"]["mae"],
        "forecast_bias": fc["overall"]["bias"],
        "forecast_calibration": fc["rank_calibration_spearman"],
        "under_forecast": [int(r["corridor_id"]) for r in fc["under_forecast_corridors"]],
        "over_forecast": [int(r["corridor_id"]) for r in fc["over_forecast_corridors"]],
        "severity_accuracy": sev["overall"]["accuracy"],
        "severity_under_rate": sev["overall"]["under_rate"],
        "clearance_mae_min": clr["overall"].get("mae_min"),
        "n_lessons": len(lessons),
        "top_lessons": [l["finding"] for l in lessons[:5]],
        "report_path": POST_EVENT_REPORT,
    }


if __name__ == "__main__":
    import time
    t = time.time()
    out = run(Cfg())
    print(f"[post_event] {time.time()-t:.1f}s")
    print("forecast MAE", out["forecast_mae"], "bias", out["forecast_bias"], "calib", out["forecast_calibration"])
    print("severity acc", out["severity_accuracy"], "under_rate", out["severity_under_rate"])
    print("clearance MAE(min)", out["clearance_mae_min"])
    print(f"lessons ({out['n_lessons']}):")
    for l in out["top_lessons"]:
        print("  -", l)
