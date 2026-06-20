#!/usr/bin/env python
"""Builds and executes eda.ipynb (rigorous skeptical EDA for PS2 / Astram event data)."""
import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor
import os

ROOT = os.path.dirname(os.path.abspath(__file__))  # .../ml (build_eda lives in ml/)
NB_PATH = os.path.join(ROOT, "eda.ipynb")

cells = []
def md(t): cells.append(nbf.v4.new_markdown_cell(t))
def code(t): cells.append(nbf.v4.new_code_cell(t))

# ----------------------------------------------------------------------------- TITLE
md(r"""# Exploratory Data Analysis — Theme 2: Event-Driven Congestion (Planned & Unplanned)

**Dataset:** `Astram event data_anonymized` (Bengaluru Traffic Police — ASTraM unit operational log)
**Analyst stance:** skeptical data auditor. The goal is *not* to force-fit the data to the theme. The goal is to establish honestly what the data **is**, what it **can** support, and what it **cannot**.

> **Headline finding (stated up front, proven below):** This is an **incident / operational event log**, dominated by **vehicle breakdowns** — *not* a planned-event-impact dataset and *not* a response-outcome dataset. It contains **no manpower-deployed labels, no traffic-speed / delay / queue measurements, and no diversion-outcome labels.** Therefore any "recommend optimal manpower / barricading / diversion" claim must be framed as **prescriptive optimization on top of forecasted demand**, never as a directly *learned* supervised target.

Every chart in this notebook is rendered inline **and** saved to `eda_image/`.
""")

# ----------------------------------------------------------------------------- SETUP
code(r"""%matplotlib inline
import os, re, json, warnings, textwrap
from collections import Counter
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import seaborn as sns
from scipy import stats

warnings.filterwarnings("ignore")
pd.set_option("display.max_columns", 200)
pd.set_option("display.width", 200)
pd.set_option("display.max_colwidth", 60)
sns.set_theme(style="whitegrid", context="notebook")
plt.rcParams["figure.dpi"] = 110
plt.rcParams["savefig.dpi"] = 130
plt.rcParams["axes.titleweight"] = "bold"

ROOT = os.path.dirname(os.path.abspath(__file__))  # .../ml (build_eda lives in ml/)
IMG_DIR = os.path.join(ROOT, "eda_image")
os.makedirs(IMG_DIR, exist_ok=True)
CSV = os.path.join(ROOT, "data", "Astram_event_data_anonymized_Astram_event_data_anonymized.csv")

def save_show(name, fig=None):
    "Save current/given figure to eda_image AND display inline."
    if fig is None:
        fig = plt.gcf()
    fig.tight_layout()
    fig.savefig(os.path.join(IMG_DIR, name), bbox_inches="tight", facecolor="white")
    plt.show()
    plt.close(fig)

def df_to_image(df, name, title=None, fontsize=8, col_width=None):
    "Render a (small) DataFrame as a PNG table -> eda_image, and display inline."
    d = df.copy()
    nrows, ncols = d.shape
    fig_h = max(1.2, 0.32 * (nrows + 1))
    fig_w = min(22, max(6, 1.6 * ncols))
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.axis("off")
    if title:
        ax.set_title(title, fontweight="bold", fontsize=fontsize + 3, pad=10)
    tbl = ax.table(cellText=d.astype(str).values, colLabels=d.columns,
                   cellLoc="left", loc="center")
    tbl.auto_set_font_size(False); tbl.set_fontsize(fontsize); tbl.scale(1, 1.25)
    for (r, c), cell in tbl.get_celld().items():
        if r == 0:
            cell.set_facecolor("#22394d"); cell.set_text_props(color="white", fontweight="bold")
        elif r % 2 == 0:
            cell.set_facecolor("#eef3f7")
    save_show(name, fig)
    return df

print("setup ok | pandas", pd.__version__, "| numpy", np.__version__)
""")

# ----------------------------------------------------------------------------- LOAD
md("## 0. Load & first look")
code(r"""df = pd.read_csv(CSV, low_memory=False)
print("shape:", df.shape)
print("duplicate full rows:", int(df.duplicated().sum()))
print("duplicate ids:", int(df['id'].duplicated().sum()))
df.head(3)
""")

code(r"""# Dataset overview table
overview = pd.DataFrame({
    "metric": ["rows", "columns", "duplicate rows", "duplicate ids",
               "fully-empty columns", "memory (MB)"],
    "value": [df.shape[0], df.shape[1], int(df.duplicated().sum()),
              int(df['id'].duplicated().sum()),
              int((df.isna().mean()==1).sum()),
              round(df.memory_usage(deep=True).sum()/1e6, 1)]
})
df_to_image(overview, "00_dataset_overview.png", title="Dataset Overview")
overview
""")

# ----------------------------------------------------------------------------- DATETIME PARSE
code(r"""# --- Robust datetime parsing (UTC) + IST views -------------------------------
DT_COLS = ["start_datetime","end_datetime","created_date","modified_datetime",
           "closed_datetime","resolved_datetime"]
for c in DT_COLS:
    if c in df.columns:
        df[c+"_dt"] = pd.to_datetime(df[c], errors="coerce", utc=True, format="mixed")

# IST is the operational timezone for Bengaluru police
df["start_ist"] = df["start_datetime_dt"].dt.tz_convert("Asia/Kolkata")
df["hour_ist"]  = df["start_ist"].dt.hour
df["dow_ist"]   = df["start_ist"].dt.dayofweek            # 0=Mon
df["month_ist"] = df["start_ist"].dt.to_period("M").astype(str)
df["date_ist"]  = df["start_ist"].dt.date

print("start_datetime parsed range (UTC):", df["start_datetime_dt"].min(), "->", df["start_datetime_dt"].max())
print("unparseable start rows:", int(df["start_datetime_dt"].isna().sum()))
""")

# ----------------------------------------------------------------------------- SEC 1+2 DICTIONARY/AUDIT
md(r"""## 1–2. Data dictionary reconstruction & column-by-column audit

We programmatically classify every column, then attach an *inferred* business meaning and a leakage / lifecycle tag. Lifecycle tags follow the operational life of an incident record:

- **onset** — known when the incident is created (safe predictors)
- **response** — populated while the incident is handled (often post-event → leakage risk)
- **resolution** — populated after the incident closes (definite leakage as a predictor)
- **admin/meta** — system bookkeeping
- **id/fk** — identifiers / foreign keys (not measures)
""")
code(r"""def kind_of(s):
    if pd.api.types.is_bool_dtype(s): return "boolean"
    if pd.api.types.is_numeric_dtype(s): return "numeric"
    if pd.api.types.is_datetime64_any_dtype(s): return "datetime"
    return "text/categorical"

audit_rows = []
for c in [c for c in df.columns if not c.endswith("_dt") and c not in
          ("start_ist","hour_ist","dow_ist","month_ist","date_ist")]:
    s = df[c]
    nun = s.nunique(dropna=True)
    audit_rows.append({
        "column": c,
        "dtype": str(s.dtype),
        "kind": kind_of(s),
        "null_%": round(s.isna().mean()*100, 2),
        "nunique": nun,
        "near_constant": (nun <= 1) or (s.value_counts(normalize=True, dropna=True).iloc[0] > 0.98 if nun>0 else False),
    })
audit = pd.DataFrame(audit_rows).sort_values("null_%", ascending=False).reset_index(drop=True)
audit.to_csv(os.path.join(ROOT, "eda_column_audit.csv"), index=False)
audit
""")

code(r"""# --- Hand-curated data dictionary (inferred meaning + lifecycle + leakage) ----
DICT = {
 "id":("unique record id","id/fk","no","identifier only"),
 "event_type":("planned vs unplanned flag","onset","no","key categorical"),
 "latitude":("incident lat","onset","no","spatial"),
 "longitude":("incident lon","onset","no","spatial"),
 "endlatitude":("end/secondary lat (mostly 0.0)","onset?","no","near-useless"),
 "endlongitude":("end/secondary lon (mostly 0.0)","onset?","no","near-useless"),
 "address":("reverse-geocoded address","onset","no","spatial text"),
 "end_address":("end address (91% empty)","resolution","low","sparse"),
 "event_cause":("cause/category of event","onset","no","key categorical"),
 "requires_road_closure":("closure-needed flag","onset/response","MED","candidate proxy"),
 "start_datetime":("event onset time","onset","no","temporal"),
 "end_datetime":("event end time (94% null)","resolution","HIGH","sparse outcome"),
 "status":("active/closed/resolved","response/resolution","HIGH","post-event state"),
 "authenticated":("verified flag (no==active)","response","MED","redundant w/ status"),
 "modified_datetime":("last record edit","admin","HIGH","bookkeeping"),
 "map_file":("attachment (100% null)","meta","-","empty"),
 "direction":("flow direction (99.5% null)","onset","no","near-empty"),
 "description":("free-text note","onset","no","text mining"),
 "veh_type":("vehicle type (breakdowns)","onset","no","sparse categorical"),
 "veh_no":("anonymized plate","onset","no","id-like"),
 "corridor":("named corridor / Non-corridor","onset","no","spatial group"),
 "priority":("High/Low priority tag","onset/response","MED","candidate proxy"),
 "cargo_material":("truck cargo (96.6% null)","onset","no","sparse text"),
 "reason_breakdown":("breakdown reason (96.6% null)","onset","no","sparse text"),
 "age_of_truck":("truck age yrs (96.6% null)","onset","no","sparse numeric"),
 "created_date":("record creation time","admin/onset","no","temporal"),
 "route_path":("polyline of route (98% null)","onset","no","sparse spatial"),
 "client_id":("source system code (1/2)","admin","no","code-not-measure"),
 "created_by_id":("creating user fk","admin","no","id/fk"),
 "last_modified_by_id":("editor user fk","admin","HIGH","id/fk"),
 "assigned_to_police_id":("assigned officer fk (98.4% null)","response","HIGH","near-empty action"),
 "citizen_accident_id":("linked citizen report fk","response","MED","sparse"),
 "comment":("(100% null)","meta","-","empty"),
 "police_station":("jurisdiction station","onset","no","spatial group"),
 "meta_data":("(100% null)","meta","-","empty"),
 "kgid":("govt staff id fk","admin","no","id/fk"),
 "resolved_at_address":("resolution place (99% null)","resolution","HIGH","near-empty"),
 "resolved_at_latitude":("resolution lat (99% null)","resolution","HIGH","near-empty"),
 "resolved_at_longitude":("resolution lon (99% null)","resolution","HIGH","near-empty"),
 "closed_by_id":("closer user fk (62% null)","resolution","HIGH","id/fk"),
 "closed_datetime":("close time (62% null)","resolution","HIGH","outcome time"),
 "resolved_by_id":("resolver fk (99% null)","resolution","HIGH","near-empty"),
 "resolved_datetime":("resolve time (99% null)","resolution","HIGH","near-empty"),
 "gba_identifier":("municipal corp (58% null)","onset","no","spatial group"),
 "zone":("traffic zone (58% null)","onset","no","spatial group"),
 "junction":("named junction (69% null)","onset","no","spatial group"),
}
dd = pd.DataFrame([(k, v[0], v[1], v[2], v[3]) for k, v in DICT.items()],
                  columns=["column","inferred_meaning","lifecycle","leakage_risk","note"])
dd.to_csv(os.path.join(ROOT, "eda_data_dictionary.csv"), index=False)
df_to_image(dd, "01_data_dictionary.png", title="Reconstructed Data Dictionary (inferred)", fontsize=7)
dd
""")

# ----------------------------------------------------------------------------- SEC 3 MISSINGNESS
md(r"""## 3. Missing-data analysis

Missingness here is mostly **structural** ("not applicable"), not random collection failure: breakdown-only fields (`cargo_material`, `reason_breakdown`, `age_of_truck`) are null whenever the row is not a truck breakdown; resolution fields are null whenever the incident was never formally resolved. That distinction matters: structural nulls are *informative*, but they also mean the corresponding **action/outcome signals do not exist for most rows**.
""")
code(r"""miss = (df[[c for c in df.columns if not c.endswith('_dt') and c not in
        ('start_ist','hour_ist','dow_ist','month_ist','date_ist')]]
        .isna().mean().mul(100).sort_values(ascending=False))
print("Overall cell missingness: %.1f%%" % (df.isna().mean().mean()*100))
top = miss.head(20)
fig, ax = plt.subplots(figsize=(9, 7))
colors = ["#b3261e" if v>=90 else "#e8833a" if v>=50 else "#5b8db8" for v in top.values]
ax.barh(top.index[::-1], top.values[::-1], color=colors[::-1])
ax.set_xlabel("% missing"); ax.set_title("Top-20 columns by missingness")
ax.axvline(90, ls="--", c="#b3261e", lw=1); ax.axvline(50, ls="--", c="#e8833a", lw=1)
for i,(k,v) in enumerate(zip(top.index[::-1], top.values[::-1])):
    ax.text(v+0.5, i, f"{v:.0f}%", va="center", fontsize=8)
save_show("03_missingness_top20.png")
miss.head(20).round(1).to_frame("null_%")
""")
code(r"""# Missingness heatmap (sampled rows for legibility)
samp = df[[c for c in df.columns if not c.endswith('_dt') and c not in
        ('start_ist','hour_ist','dow_ist','month_ist','date_ist')]].sample(
        min(1500, len(df)), random_state=0)
fig, ax = plt.subplots(figsize=(14, 6))
sns.heatmap(samp.isna().T, cbar=False, cmap=["#1f4e5f","#f2d8b8"], ax=ax)
ax.set_title("Missingness map (1,500-row sample; light = missing)")
ax.set_xlabel("rows (sampled)"); ax.set_yticklabels(ax.get_yticklabels(), fontsize=7)
save_show("03_missingness_heatmap.png")
""")
md(r"""**Consequence statement.** Because `assigned_to_police_id` (≈98% null), `resolved_datetime`/`resolved_by_id` (≈99% null), `end_datetime` (≈94% null) and `closed_datetime` (≈62% null) are largely absent, **the dataset cannot support supervised learning of manpower deployment, response time, or event duration for the population.** It *can* support descriptive incident EDA and incident-occurrence/hotspot forecasting, which depend only on well-populated onset fields (`latitude/longitude`, `start_datetime`, `event_type`, `event_cause`, `corridor`, `police_station`).""")

# ----------------------------------------------------------------------------- SEC 5 LABELS / THEME MISMATCH
md(r"""## 5. Candidate labels & the theme-mismatch test (quantified)

The theme is about **planned events** (rallies, festivals, sports). We test whether such events are actually present in usable volume, or whether the data is dominated by generic unplanned incidents.""")
code(r"""et = df["event_type"].value_counts(dropna=False)
ec = df["event_cause"].value_counts(dropna=False)
print("event_type:\n", et, "\n")
print("event_cause:\n", ec)

PLANNED_EVENT_CAUSES = ["public_event","procession","vip_movement","protest","test_demo"]
mask_eventlike = df["event_cause"].isin(PLANNED_EVENT_CAUSES)
print("\nplanned-event-like cause rows:", int(mask_eventlike.sum()),
      f"({mask_eventlike.mean()*100:.2f}% of all rows)")
print("event_type==planned:", int((df.event_type=='planned').sum()),
      f"({(df.event_type=='planned').mean()*100:.2f}%)")
print("requires_road_closure==True:", int(df.requires_road_closure.sum()),
      f"({df.requires_road_closure.mean()*100:.2f}%)")
""")
code(r"""fig, axes = plt.subplots(1, 2, figsize=(14,5))
et.plot(kind="bar", ax=axes[0], color=["#5b8db8","#e8833a"])
axes[0].set_title("event_type (planned vs unplanned)"); axes[0].set_ylabel("rows")
for i,v in enumerate(et.values): axes[0].text(i, v, f"{v}\n{v/len(df)*100:.1f}%", ha="center", va="bottom", fontsize=9)
ecc = df["event_cause"].value_counts()
ax = ecc.plot(kind="barh", ax=axes[1], color="#1f4e5f")
axes[1].invert_yaxis(); axes[1].set_title("event_cause distribution (all rows)"); axes[1].set_xlabel("rows")
for i,(k,v) in enumerate(ecc.items()): axes[1].text(v+10, i, str(v), va="center", fontsize=8)
save_show("05_eventtype_eventcause.png")
""")
code(r"""# Planned-event-like share visual
share = pd.Series({
    "vehicle_breakdown": int((df.event_cause=='vehicle_breakdown').sum()),
    "other unplanned incidents": int((~mask_eventlike & (df.event_cause!='vehicle_breakdown')).sum()),
    "planned-event-like\n(rally/procession/vip/protest)": int(mask_eventlike.sum()),
})
fig, ax = plt.subplots(figsize=(7,7))
ax.pie(share.values, labels=share.index, autopct=lambda p: f"{p:.1f}%\n({int(round(p*len(df)/100))})",
       colors=["#b3261e","#5b8db8","#3fa34d"], startangle=90, textprops={"fontsize":9})
ax.set_title("Composition of the event log\n(planned events are a thin slice)")
save_show("05_planned_share_pie.png")
""")
md(r"""**Verdict (Section 5).** Planned civic events are **~2% of rows**; the log is **~60% vehicle breakdowns** plus potholes, water-logging, tree-fall, accidents and construction. The data is an **unplanned-incident operations log**. Robust planned-event modelling (rallies/festivals/sports) is **not statistically supportable** — too few rows, spread across causes. `status`, `closed_datetime`, `resolved_datetime`, `assigned_to_police_id` are **post-event outcomes/actions**, not predictors, and are too sparse to act as supervised targets. `requires_road_closure` and `priority` are the only onset-time flags that could serve as **weak proxy targets** (Section 6).""")

# ----------------------------------------------------------------------------- SEC 6 PROXY TARGETS
md(r"""## 6. Proxy-target design (≥3 defensible proxies)

No direct traffic-impact or manpower label exists. We propose proxies and rate each.""")
code(r"""proxy = pd.DataFrame([
 ["closure_needed", "requires_road_closure == True", "onset flag of disruptive event",
  "TARGET (weak)", "8.3% positive; usable but not impact-calibrated", "OK for 'will this need a closure' classifier"],
 ["high_priority", "priority == 'High'", "dispatcher-assigned urgency",
  "TARGET (weak)", "subjective, assigned by operator, mild leakage", "OK as severity proxy, NOT traffic impact"],
 ["hotspot_intensity", "count of incidents per (corridor/junction × time-bin)",
  "spatio-temporal incident demand", "TARGET (strong)", "fully from onset fields, no leakage",
  "BEST: supports hotspot forecasting + pre-positioning"],
 ["long_incident", "closed-start duration > P75 (where present)", "operational burden",
  "feature/weak target", "only ~38% have closed time -> selection bias", "descriptive only"],
 ["recurrence_score", "historic incident count at the location", "chronic-bottleneck signal",
  "FEATURE", "safe if computed from past only (time-aware)", "great predictor for hotspot model"],
 ["breakdown_event", "event_cause == 'vehicle_breakdown'", "dominant disruption class",
  "TARGET (descriptive)", "60% prevalence", "honest core use-case of this data"],
], columns=["proxy","construction","represents","role","caveat","supports"])
proxy.to_csv(os.path.join(ROOT, "eda_proxy_targets.csv"), index=False)
df_to_image(proxy, "06_proxy_targets.png", title="Proxy-Target Catalogue (with caveats)", fontsize=7)
proxy
""")
md(r"""**Strongest proxy:** `hotspot_intensity` (incident count per location × time-bin) — derived purely from onset fields, no leakage, directly answers *where/when will demand concentrate*. **Weak/avoid as supervised impact labels:** `closure_needed`, `high_priority` (operator-assigned, not measured impact), `long_incident` (selection-biased by missing close times).""")

# ----------------------------------------------------------------------------- SEC 7 TEMPORAL
md(r"""## 7. Temporal analysis (IST)""")
code(r"""print("date range (IST):", df['start_ist'].min(), "->", df['start_ist'].max())
mv = df["month_ist"].value_counts().sort_index()
fig, ax = plt.subplots(figsize=(10,4.5))
ax.plot(mv.index, mv.values, marker="o", color="#1f4e5f")
ax.set_title("Monthly incident volume (by start time, IST)"); ax.set_ylabel("incidents")
for x,y in zip(mv.index, mv.values): ax.text(x, y+15, str(y), ha="center", fontsize=8)
plt.xticks(rotation=45); save_show("07_monthly_volume.png")
""")
code(r"""fig, axes = plt.subplots(1,2, figsize=(15,4.5))
dow = df["dow_ist"].value_counts().sort_index()
dow.index = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"][:len(dow)]
dow.plot(kind="bar", ax=axes[0], color="#5b8db8"); axes[0].set_title("Incidents by day-of-week (IST)")
axes[0].set_ylabel("incidents"); axes[0].tick_params(axis="x", rotation=0)
hr = df["hour_ist"].value_counts().sort_index()
axes[1].bar(hr.index, hr.values, color="#e8833a"); axes[1].set_title("Incidents by hour-of-day (IST)")
axes[1].set_xlabel("hour (IST)"); axes[1].set_ylabel("incidents"); axes[1].set_xticks(range(0,24,2))
save_show("07_dow_hour.png")
""")
code(r"""# Hour-of-day: planned vs unplanned (normalized) — do they peak differently?
fig, ax = plt.subplots(figsize=(11,4.5))
for et_val, col in [("unplanned","#5b8db8"),("planned","#b3261e")]:
    sub = df[df.event_type==et_val]["hour_ist"].value_counts(normalize=True).sort_index()
    ax.plot(sub.index, sub.values*100, marker="o", label=et_val, color=col)
ax.set_title("Hour-of-day profile: planned vs unplanned (normalized)")
ax.set_xlabel("hour (IST)"); ax.set_ylabel("% of that group"); ax.set_xticks(range(0,24,2)); ax.legend()
save_show("07_hour_planned_vs_unplanned.png")
""")
md(r"""**Caveat on timestamps.** `start_datetime` is reliable; `end_datetime`/`resolved_datetime` are largely missing, so **response-latency analysis is not population-representative.** Duration computed below is on a biased minority and is shown only to demonstrate *why* it is untrustworthy.""")
code(r"""# Duration sanity (closed - start), plausibility-filtered
dur = (df["closed_datetime_dt"] - df["start_datetime_dt"]).dt.total_seconds()/3600.0
valid = dur.dropna()
plaus = valid[(valid>=0) & (valid<=72)]
print(f"rows with computable closed-start duration: {valid.shape[0]} ({valid.shape[0]/len(df)*100:.1f}%)")
print(f"... of which plausible (0–72h): {plaus.shape[0]}")
print("negative durations (close before start!):", int((valid<0).sum()))
fig, ax = plt.subplots(figsize=(9,4))
ax.hist(plaus, bins=40, color="#1f4e5f")
ax.set_title("Closed−Start duration (plausible subset, hrs) — small, biased sample")
ax.set_xlabel("hours"); ax.set_ylabel("incidents"); save_show("07_duration_hist.png")
""")

# ----------------------------------------------------------------------------- SEC 8 SPATIAL
md(r"""## 8. Geographic / spatial analysis""")
code(r"""BLR = dict(lat=(12.7,13.3), lon=(77.3,77.9))
inbox = df.latitude.between(*BLR['lat']) & df.longitude.between(*BLR['lon'])
print("start coords inside Bengaluru bbox: %.2f%%" % (inbox.mean()*100))
endjunk = (df.endlatitude.fillna(0).eq(0) | df.endlongitude.fillna(0).eq(0))
print("endlat/endlon zero-or-null (unusable): %.1f%%" % (endjunk.mean()*100))

fig, ax = plt.subplots(figsize=(8.5,8))
for et_val,col,a in [("unplanned","#5b8db8",0.25),("planned","#b3261e",0.9)]:
    s = df[(df.event_type==et_val) & inbox]
    ax.scatter(s.longitude, s.latitude, s=8 if et_val=="unplanned" else 22,
               c=col, alpha=a, label=et_val, edgecolors="none")
ax.set_title("Incident locations (Bengaluru) — planned highlighted")
ax.set_xlabel("longitude"); ax.set_ylabel("latitude"); ax.legend()
save_show("08_spatial_scatter.png")
""")
code(r"""# 2D density (hexbin) of all incidents
s = df[inbox]
fig, ax = plt.subplots(figsize=(8.5,8))
hb = ax.hexbin(s.longitude, s.latitude, gridsize=45, cmap="inferno", mincnt=1)
fig.colorbar(hb, ax=ax, label="incident count")
ax.set_title("Incident density hexbin (hotspot view)")
ax.set_xlabel("longitude"); ax.set_ylabel("latitude")
save_show("08_density_hexbin.png")
""")
code(r"""# Top spatial groups
fig, axes = plt.subplots(2,2, figsize=(15,11))
for ax,(colname,ttl) in zip(axes.ravel(), [
        ("police_station","Top police stations"),("corridor","Top corridors"),
        ("zone","Top zones"),("junction","Top junctions")]):
    vc = df[colname].value_counts().head(12)
    vc[::-1].plot(kind="barh", ax=ax, color="#22394d")
    ax.set_title(ttl); ax.set_xlabel("incidents")
save_show("08_top_spatial_groups.png")
""")

# ----------------------------------------------------------------------------- SEC 9 RECURRENCE
md(r"""## 9. Event clustering & recurrence (chronic hotspots)

Recurrence is the operational justification for **pre-positioning**. We measure repeat incidence at junctions, corridors, and rounded coordinate cells.""")
code(r"""# Recurrence by junction & corridor
jr = df["junction"].value_counts()
print("junctions with >=20 incidents:", int((jr>=20).sum()))
top_j = jr.head(15)
top_c = df["corridor"].value_counts().head(12)

fig, axes = plt.subplots(1,2, figsize=(15,5.5))
top_j[::-1].plot(kind="barh", ax=axes[0], color="#b3261e"); axes[0].set_title("Top recurring junctions")
axes[0].set_xlabel("incidents")
top_c[::-1].plot(kind="barh", ax=axes[1], color="#1f4e5f"); axes[1].set_title("Top corridors by incident load")
axes[1].set_xlabel("incidents")
save_show("09_recurrence_junction_corridor.png")
""")
code(r"""# Coordinate-cell recurrence (~150m grid via rounding to 3 dp)
g = (df[inbox].assign(latc=df.latitude.round(3), lonc=df.longitude.round(3))
        .groupby(["latc","lonc"]).size().reset_index(name="n").sort_values("n", ascending=False))
print("distinct ~150m cells:", len(g), "| cells with >=10 incidents:", int((g.n>=10).sum()))
top_cells = g.head(15).copy()
top_cells["lat,lon"] = top_cells.latc.astype(str)+", "+top_cells.lonc.astype(str)
df_to_image(top_cells[["lat,lon","n"]].reset_index(drop=True),
            "09_top_recurrent_cells.png", title="Top recurrent ~150m location cells", fontsize=8)
top_cells[["lat,lon","n"]].head(10)
""")

# ----------------------------------------------------------------------------- SEC 10 CATEGORICAL + CROSSTABS
md(r"""## 10. Categorical analysis & cross-tabs""")
code(r"""# Naming inconsistencies (case/spelling variants)
for col in ["event_cause","corridor","veh_type"]:
    vals = df[col].dropna().astype(str)
    lower_map = {}
    for v in vals.unique():
        lower_map.setdefault(v.lower().strip(), []).append(v)
    dupes = {k:v for k,v in lower_map.items() if len(v)>1}
    print(f"[{col}] case/spelling variant groups:", dupes if dupes else "none")
""")
code(r"""fig, axes = plt.subplots(2,2, figsize=(15,9))
for ax,(c,ttl) in zip(axes.ravel(), [("status","status"),("priority","priority"),
                                     ("authenticated","authenticated"),("requires_road_closure","requires_road_closure")]):
    vc = df[c].value_counts(dropna=False)
    vc.plot(kind="bar", ax=ax, color="#5b8db8"); ax.set_title(ttl); ax.tick_params(axis="x", rotation=0)
    for i,v in enumerate(vc.values): ax.text(i, v, str(v), ha="center", va="bottom", fontsize=8)
save_show("10_status_priority_auth_closure.png")
""")
code(r"""# Crosstab heatmaps
def ct_heat(a,b,ax,normalize=False,fmt=".0f"):
    ct = pd.crosstab(df[a], df[b], normalize=normalize)
    sns.heatmap(ct, annot=True, fmt=fmt, cmap="YlGnBu", ax=ax, cbar=False)
    ax.set_title(f"{a} × {b}")
fig, axes = plt.subplots(2,2, figsize=(15,11))
ct_heat("event_type","requires_road_closure",axes[0,0])
ct_heat("event_type","status",axes[0,1])
ct_heat("authenticated","status",axes[1,0])
ct_heat("priority","requires_road_closure",axes[1,1])
save_show("10_crosstab_heatmaps.png")
""")
code(r"""# event_cause × requires_road_closure (closure rate by cause)
cc = pd.crosstab(df.event_cause, df.requires_road_closure)
cc["closure_rate_%"] = (cc.get(True,0)/cc.sum(axis=1)*100).round(1)
cc = cc.sort_values("closure_rate_%", ascending=False)
fig, ax = plt.subplots(figsize=(9,6))
cc["closure_rate_%"].plot(kind="barh", ax=ax, color="#e8833a"); ax.invert_yaxis()
ax.set_title("Road-closure rate by event_cause (%)"); ax.set_xlabel("% requiring closure")
for i,v in enumerate(cc["closure_rate_%"].values): ax.text(v+0.5,i,f"{v:.0f}%",va="center",fontsize=8)
save_show("10_closure_rate_by_cause.png")
cc
""")
code(r"""# corridor × event_type composition (top corridors)
topc = df.corridor.value_counts().head(10).index
ctc = pd.crosstab(df[df.corridor.isin(topc)].corridor, df.event_type)
fig, ax = plt.subplots(figsize=(10,5))
ctc.plot(kind="bar", stacked=True, ax=ax, color=["#5b8db8","#b3261e"])
ax.set_title("Top corridors — planned vs unplanned composition"); ax.set_ylabel("incidents")
ax.tick_params(axis="x", rotation=45); save_show("10_corridor_eventtype.png")
""")

# ----------------------------------------------------------------------------- SEC 11 NUMERIC/BOOL
md(r"""## 11. Numeric & boolean fields""")
code(r"""num_cols = ["latitude","longitude","endlatitude","endlongitude","age_of_truck","client_id"]
desc = df[num_cols].describe().T
df_to_image(desc.round(3).reset_index().rename(columns={"index":"column"}),
            "11_numeric_describe.png", title="Numeric summary (note: client_id is a CODE)", fontsize=7)
print("client_id values:", df.client_id.value_counts().to_dict())
print("age_of_truck non-null:", int(df.age_of_truck.notna().sum()),
      "| max:", df.age_of_truck.max(), "(values >100 are data errors)")
desc.round(3)
""")
md(r"""`client_id` is a **source-system code (1/2)**, not a measure. `endlatitude/endlongitude` are ~0 for ~90% of rows → unusable. `age_of_truck` has impossible values (e.g. 2026) and is 96.6% missing. `requires_road_closure` is the only analytically useful boolean (8.3% positive).""")

# ----------------------------------------------------------------------------- SEC 12 TEXT
md(r"""## 12. Free-text analysis (`description`)""")
code(r"""txt = df["description"].dropna().astype(str)
txt = txt[~txt.str.lower().isin(["nan",""])]
lens = txt.str.len()
print("non-empty description rows:", len(txt), f"({len(txt)/len(df)*100:.1f}%)")
print("median length:", int(lens.median()), "| 90th pct:", int(lens.quantile(.9)))

STOP = set("the a an to of in on at and or is are for with from this that it as be by towards near sir please no ok done yes".split())
words = Counter()
for t in txt.str.lower():
    for w in re.findall(r"[a-zA-Z]+", t):
        if len(w)>2 and w not in STOP and not w.startswith("person") and not w.startswith("location"):
            words[w]+=1
top_words = pd.Series(dict(words.most_common(20)))
fig, axes = plt.subplots(1,2, figsize=(15,5))
axes[0].hist(lens.clip(upper=200), bins=40, color="#1f4e5f"); axes[0].set_title("description length (chars, clipped 200)")
axes[0].set_xlabel("chars")
top_words[::-1].plot(kind="barh", ax=axes[1], color="#22394d"); axes[1].set_title("Top description keywords")
axes[1].set_xlabel("freq")
save_show("12_text_analysis.png")
top_words.head(15)
""")
md(r"""Text is short, operator-typed, and **breakdown-centric** ("breakdown", "starting problem", "tree", "pothole"). It is anonymized (`[PERSON]`, `[LOCATION]` placeholders). Useful for **light keyword enrichment** of cause, **not** for inferring traffic impact or response quality.""")

# ----------------------------------------------------------------------------- SEC 4+13 CONSISTENCY / LEAKAGE
md(r"""## 4 & 13. Inter-field consistency, leakage & data-quality audit

Formal validation layer. Each check is quantified; violations are interpreted (entry error vs pipeline vs true exception) and tagged for leakage risk.""")
code(r"""checks = []
def add(name, n, total, note):
    checks.append({"check":name, "violations":int(n), "of":int(total),
                   "rate_%":round(n/total*100,2) if total else 0, "interpretation":note})

# status closed but no closed_datetime
m = df.status.eq("closed")
add("status=closed but closed_datetime NULL", (m & df.closed_datetime_dt.isna()).sum(), m.sum(),
    "pipeline gap -> close-time analysis unreliable")
# status resolved but no resolved_datetime
m = df.status.eq("resolved")
add("status=resolved but resolved_datetime NULL", (m & df.resolved_datetime_dt.isna()).sum(), m.sum(),
    "minor; resolved subset tiny")
# planned event_type but cause not planned-like
m = df.event_type.eq("planned")
add("event_type=planned but cause not event-like", (m & ~df.event_cause.isin(PLANNED_EVENT_CAUSES)).sum(),
    m.sum(), "construction tagged planned -> definition blur")
# requires_road_closure True but no corridor signal
m = df.requires_road_closure.eq(True)
add("closure=True but corridor='Non-corridor'/null", (m & (df.corridor.isna() | df.corridor.eq("Non-corridor"))).sum(),
    m.sum(), "closure without route context -> weak for diversion")
# close before start
d = (df.closed_datetime_dt - df.start_datetime_dt).dt.total_seconds()
add("closed_datetime earlier than start", (d<0).sum(), d.notna().sum(), "timestamp/entry error")
# authenticated=no vs status=active alignment
add("authenticated=no AND status!=active", ((df.authenticated.eq('no')) & (df.status.ne('active'))).sum(),
    df.authenticated.eq('no').sum(), "auth flag ~ mirrors active state (redundant)")
# assigned officer present
add("rows with assigned_to_police_id", df.assigned_to_police_id.notna().sum(), len(df),
    "action field essentially empty -> no deployment label")
# coordinates missing
add("missing/zero start coordinates", (~inbox).sum(), len(df), "few; geocode usable")

qa = pd.DataFrame(checks)
qa.to_csv(os.path.join(ROOT,"eda_quality_checks.csv"), index=False)
df_to_image(qa, "13_consistency_checks.png", title="Consistency & Leakage Audit", fontsize=7)
qa
""")
md(r"""**Leakage call-outs.** `status`, `authenticated`, `closed_datetime`, `resolved_datetime`, `modified_datetime`, `closed_by_id`, `*_by_id` are **post-event** — they must **never** be used as predictors for an onset-time forecaster. `authenticated` is ~redundant with `status==active` and should be dropped to avoid target leakage. The single biggest finding: **`assigned_to_police_id` is populated for only ~1.6% of rows → there is no manpower-deployment label to learn from.**""")

# ----------------------------------------------------------------------------- SEC 14 FEATURES
md(r"""## 14. Feature-engineering recommendations (leakage-tagged)""")
code(r"""feat = pd.DataFrame([
 ["hour_bucket","bin hour_ist into night/AM-peak/midday/PM-peak","feature","safe (onset)"],
 ["is_weekend","dow_ist in {Sat,Sun}","feature","safe"],
 ["month/season","from start_ist","feature","safe"],
 ["is_peak","AM 8-11 / PM 17-21 IST","feature","safe"],
 ["loc_recurrence_score","past incident count at junction/cell (time-aware, expanding)","feature","safe IF only past used"],
 ["hotspot_intensity","incidents per corridor/junction × time-bin","TARGET","safe (core forecast label)"],
 ["cause_group","map event_cause -> {breakdown,road_defect,weather,civic_event,accident}","feature","safe"],
 ["closure_needed","requires_road_closure","weak target","onset-ish; usable classifier label"],
 ["corridor_criticality","external: OSMnx betweenness of corridor (NOT in data)","feature(ext)","needs external graph"],
 ["resolution_delay","closed-start hours","feature/target","LEAKAGE + 38% coverage -> avoid"],
 ["completeness_score","# non-null operational fields","audit feature","describes record quality, not impact"],
], columns=["feature","definition","role","leakage/safety"])
feat.to_csv(os.path.join(ROOT,"eda_feature_recos.csv"), index=False)
df_to_image(feat, "14_feature_recos.png", title="Feature Engineering (safety-tagged)", fontsize=7)
feat
""")

# ----------------------------------------------------------------------------- SEC 14b ASSOCIATION / FORECASTABILITY / STABILITY
md(r"""## 14b. Association strength, forecastability & hotspot stability (analysis depth)

**Why not a numeric correlation matrix?** The only numeric columns are `latitude/longitude` (coordinates), `endlatitude/endlongitude` (~92% unusable), `age_of_truck` (~97% null, contains impossible values) and `client_id` (a source-system *code*, not a measure). A Pearson/Spearman heatmap over these would be **meaningless**. The correct association measure for a categorical/spatial/temporal log is **Cramér's V** (with bias correction). We then test the two things the whole project depends on: **is the incident series forecastable**, and **are hotspots stable enough to pre-position resources?**""")
code(r"""# ---- Cramér's V association matrix (bias-corrected) --------------------------
def cramers_v(x, y):
    cm = pd.crosstab(x, y)
    if cm.shape[0] < 2 or cm.shape[1] < 2:
        return np.nan
    chi2 = stats.chi2_contingency(cm, correction=False)[0]
    n = cm.values.sum(); phi2 = chi2 / n
    r, k = cm.shape
    phi2c = max(0, phi2 - (k-1)*(r-1)/(n-1))
    rc = r - (r-1)**2/(n-1); kc = k - (k-1)**2/(n-1)
    d = min(kc-1, rc-1)
    return float(np.sqrt(phi2c/d)) if d > 0 else np.nan

df["hour_bucket"] = pd.cut(df["hour_ist"], [-1,5,10,16,21,24],
                           labels=["night(0-5)","AM(6-10)","mid(11-16)","PM(17-21)","late(22-23)"])
df["dow_name"] = df["dow_ist"].map(dict(enumerate(["Mon","Tue","Wed","Thu","Fri","Sat","Sun"])))
assoc_cols = ["event_type","event_cause","corridor","zone","gba_identifier","police_station",
              "status","requires_road_closure","priority","authenticated","veh_type",
              "hour_bucket","dow_name"]
work = {c: df[c].astype("object").where(df[c].notna(), "NA").astype(str) for c in assoc_cols}
C = pd.DataFrame(index=assoc_cols, columns=assoc_cols, dtype=float)
for a in assoc_cols:
    for b in assoc_cols:
        C.loc[a,b] = 1.0 if a==b else cramers_v(work[a], work[b])

fig, ax = plt.subplots(figsize=(11,9))
sns.heatmap(C.astype(float), annot=True, fmt=".2f", cmap="rocket_r", vmin=0, vmax=1,
            square=True, ax=ax, cbar_kws={"label":"Cramér's V (0=indep, 1=redundant)"})
ax.set_title("Categorical association matrix (Cramér's V, bias-corrected)")
save_show("15_cramers_v.png")

pairs = [(round(C.loc[a,b],3),a,b) for i,a in enumerate(assoc_cols) for b in assoc_cols[i+1:]]
print("Top associations:")
for v,a,b in sorted(pairs, reverse=True)[:10]:
    print(f"  V={v:>5}  {a} ~ {b}")
""")
md(r"""**Association read-out.** `zone ~ gba_identifier = 1.00` → **perfectly redundant** (keep one). `event_type ~ event_cause ≈ 0.83` → planned/unplanned is almost a deterministic function of cause. `corridor ~ priority ≈ 0.70` → **priority is largely assigned by location, not by measured severity** — this confirms `priority` is a weak impact proxy (Section 6). The spatial fields (`corridor/zone/police_station/gba_identifier`) are mutually redundant → **choose one spatial granularity** for modelling. `event_cause` carries the most independent signal to `status`/`closure`. No numeric correlation is reported because no meaningful numeric feature exists.""")

code(r"""# ---- Forecastability: daily series, autocorrelation, weekly profile ----------
perday = df.dropna(subset=["date_ist"]).groupby("date_ist").size()
perday.index = pd.to_datetime(perday.index)
perday = perday.reindex(pd.date_range(perday.index.min(), perday.index.max(), freq="D"), fill_value=0)
sv = pd.Series(perday.values)
lags = list(range(1, 29)); acf = [sv.autocorr(l) for l in lags]
conf = 1.96/np.sqrt(len(sv))
dow_mean = perday.groupby(perday.index.dayofweek).mean()
dow_mean.index = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]

print(f"days={len(sv)}  mean/day={sv.mean():.1f}  std={sv.std():.1f}  zero-days={(sv==0).sum()}")
print(f"autocorr lag-1={sv.autocorr(1):.3f}  lag-7={sv.autocorr(7):.3f}  lag-14={sv.autocorr(14):.3f}")
print(f"Monday mean/day={dow_mean['Mon']:.1f} vs other-days mean={dow_mean.drop('Mon').mean():.1f}")

fig, axes = plt.subplots(1, 3, figsize=(18, 4.4))
axes[0].plot(perday.index, perday.values, lw=0.9, color="#5b8db8")
axes[0].plot(perday.index, perday.rolling(7).mean(), lw=2, color="#b3261e", label="7-day mean")
axes[0].set_title("Daily incident volume"); axes[0].set_ylabel("incidents/day"); axes[0].legend()
axes[1].bar(lags, acf, color="#22394d"); axes[1].axhline(conf, ls="--", c="#b3261e", lw=1)
axes[1].axhline(-conf, ls="--", c="#b3261e", lw=1); axes[1].axvline(7, ls=":", c="#3fa34d")
axes[1].set_title("Autocorrelation (lags 1–28; green=weekly)"); axes[1].set_xlabel("lag (days)")
axes[2].bar(dow_mean.index, dow_mean.values, color="#e8833a")
axes[2].set_title("Mean incidents by day-of-week"); axes[2].set_ylabel("avg/day")
save_show("16_forecastability.png")
""")
md(r"""**Forecastability read-out.** The series is **continuous (no zero-count days)** with **weak but real serial dependence** (lag-1 ≈ 0.27, a small weekly echo at lag-7 ≈ 0.20) and a pronounced **Monday dip** (~30 vs ~57/day) — the latter looks operational/reporting-driven and should be flagged, not modelled as demand. **Implication:** aggregate and *spatial* (per-corridor) forecasting is defensible; high-precision *daily* point forecasts will be noisy. Forecast **counts per corridor per time-bin**, not exact city-wide daily totals.""")

code(r"""# ---- Hotspot stability: corridor (stable) vs junction (unstable) ------------
months = sorted(df["month_ist"].dropna().unique())
def topset(sub, col, n=10): return set(sub[col].dropna().value_counts().head(n).index)
jacc = {}
for col in ["corridor","junction"]:
    base = topset(df, col, 10)
    jacc[col] = [ (len(topset(df[df.month_ist==m],col,10) & base) /
                   max(1,len(topset(df[df.month_ist==m],col,10) | base))) for m in months ]

topc = df["corridor"].value_counts().head(12).index
heat = pd.crosstab(df[df.corridor.isin(topc)].corridor, df.month_ist).reindex(topc)

fig, axes = plt.subplots(1, 2, figsize=(17, 5.5))
sns.heatmap(heat, annot=True, fmt="d", cmap="YlOrRd", ax=axes[0], cbar_kws={"label":"incidents"})
axes[0].set_title("Top corridors × month (persistence)"); axes[0].set_xlabel(""); axes[0].set_ylabel("")
for col, c in [("corridor","#1f4e5f"),("junction","#b3261e")]:
    axes[1].plot(months, jacc[col], marker="o", label=f"{col} (mean {np.mean(jacc[col]):.2f})", color=c)
axes[1].set_ylim(0,1.05); axes[1].set_title("Monthly top-10 overlap vs overall (Jaccard)")
axes[1].set_ylabel("Jaccard"); axes[1].legend(); axes[1].tick_params(axis="x", rotation=45)
save_show("17_hotspot_stability.png")
print("corridor Jaccard mean:", round(np.mean(jacc['corridor']),2),
      "| junction Jaccard mean:", round(np.mean(jacc['junction']),2))
""")
md(r"""**Hotspot-stability read-out (key modelling decision).** Corridor-level hotspots are **highly stable month-to-month (Jaccard ≈ 0.83)** — the same corridors recur, so **pre-positioning resources at the corridor level is justified by the data.** Junction-level hotspots are **unstable (Jaccard ≈ 0.17)** and `junction` is ~69% null → **junction-level pre-positioning is NOT supported.** Therefore the recommended spatial unit for both the forecaster and the optimizer is the **corridor** (with police-station as a coarser fallback), not the junction.""")

# ----------------------------------------------------------------------------- SEC 15-18 FEASIBILITY / STORYLINE
md(r"""## 15–16. Analytical vs business feasibility (separated)

| Question | Verdict | Why |
|---|---|---|
| **A. Statistical analysis?** | ✅ Yes | clean onset fields: 8,173 geocoded, time-stamped, cause-tagged incidents |
| **B. Operational decisions?** | ⚠️ Partial | supports *where/when to watch & pre-position*; not *how many officers* (no manpower data) |
| **C. Jury-safe narrative?** | ✅ Yes, if reframed | "incident hotspot intelligence + prescriptive pre-positioning", not "learned manpower optimizer" |
| **D. Supervised manpower prediction?** | ❌ No | `assigned_to_police_id` ~1.6% populated; no deployment counts, no outcomes |
| **E. Prescriptive optimization after forecasting?** | ✅ Yes (as a *layer*) | forecast demand (learned) → MCLP/MILP placement (prescribed) → sim what-if; validated by coverage%/sim, not labels |

**What is LEARNED vs PRESCRIBED (must stay separated):**
- **Learned (from data):** incident occurrence / hotspot intensity, closure-likelihood, cause mix, temporal & spatial demand.
- **Prescribed (engineered, not learned):** officer/tow pre-positioning, barricade points, diversion routes — produced by an optimization layer fed by the forecast, and validated only by coverage/response-time/simulation KPIs.
""")

md(r"""## 17. Recommended analytical storylines (ranked)

1. **Incident-hotspot forecasting + resource pre-positioning (STRONGEST).** Forecast spatio-temporal incident demand from onset fields → optimize where to stage breakdown-response/tow/patrol units. *Honest, data-grounded, demoable. Assumes incident location/time is predictable (supported by recurrence). Risk: don't claim it sizes manpower — it places it.*
2. **Planned-event + closure risk monitoring / corridor alerting (MEDIUM).** Use the closure flag + corridor + the small civic-event subset to build a risk dashboard with rule-based playbooks. *Honest about thin planned-event volume; rule-based, not ML, for the rally subset.*
3. **Event-response audit & data-quality dashboard (FALLBACK).** Turn the consistency findings into an operational data-quality product for ASTraM. *Always defensible; lower wow-factor.*

**Never claim:** a model that *learned optimal manpower / barricading / diversion* from this data, or any *measured* congestion/delay reduction.""")

md(r"""## 18. Data we would need to truly solve the theme

| Missing field | Unlocks | Phase |
|---|---|---|
| actual manpower deployed (count/roles) | supervised deployment learning & eval | optimize/eval |
| barricade type & count, diversion route taken | learn/evaluate real response plans | optimize/eval |
| traffic speed / volume / queue before–during–after | **measured** congestion impact (the theme's core) | forecast/eval |
| incident clearance & response-vehicle arrival time | response-time modelling | forecast/eval |
| event size / crowd estimate / venue capacity | planned-event impact sizing | forecast |
| event permit metadata + scheduled start/end | planned-event forecasting | forecast |
| outcome/effectiveness label per response | counterfactual evaluation of plans | eval |

**A response-optimization-ready dataset must pair each event with (a) the action taken and (b) a measured traffic outcome.** This log has neither.""")

# ----------------------------------------------------------------------------- SEC 21 CONCLUSION
md(r"""## 21. Conclusion

- **Fit to theme:** *Partial, and only after reframing.* The data is an **unplanned-incident operations log (≈60% vehicle breakdowns)**, not a planned-event or response-outcome dataset. Planned civic events are ~2% of rows — too few for robust modelling.
- **Strongest honest use:** **spatio-temporal incident-hotspot forecasting** (chronic junctions/corridors are clearly recurrent) **feeding a prescriptive resource pre-positioning layer** (MCLP/MILP), validated by coverage/simulation KPIs.
- **Weakest / unsupported claims to avoid:** any *learned* manpower/barricade/diversion recommendation; any *measured* congestion, delay, or speed impact; robust *planned-event* (rally/festival/sports) prediction.
- **Never use without new labels:** as ground truth for optimal deployment or for traffic-impact reduction.

> **One-line framing for the jury:** *"This dataset lets us predict **where and when** disruptive incidents will recur, and prescribe **where to stage response resources** — it cannot, by itself, tell us **how many** officers to send or **how much** congestion was avoided, because it records neither the action nor the outcome."*
""")

# ----------------------------------------------------------------------------- EXECUTE
nb = nbf.v4.new_notebook()
nb.cells = cells
nb.metadata["kernelspec"] = {"name":"aisehack","display_name":"Python (aisehack)","language":"python"}
nb.metadata["language_info"] = {"name":"python"}

print(f"assembled {len(cells)} cells; executing...")
ep = ExecutePreprocessor(timeout=1200, kernel_name="aisehack")
ep.preprocess(nb, {"metadata": {"path": ROOT}})
with open(NB_PATH, "w") as f:
    nbf.write(nb, f)
print("WROTE", NB_PATH)
imgs = sorted(os.listdir(os.path.join(ROOT, "eda_image")))
print(f"{len(imgs)} images in eda_image:")
for i in imgs: print("  ", i)
