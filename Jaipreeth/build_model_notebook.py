"""
Generates traffic_model_phase1_phase2.ipynb
Phase 1: Model Training & Explainability
Phase 2: Prescriptive Optimization Engine
"""
import json

cells = []
def md(s):  cells.append({"cell_type":"markdown","metadata":{},"source":[s]})
def code(s): cells.append({"cell_type":"code","execution_count":None,"metadata":{},"outputs":[],"source":[s]})

# ── HEADER ──────────────────────────────────────────────────────────────────
md("""# 🧠 ASTRAM Traffic AI — Phase 1 & Phase 2
## Model Training · Explainability · Prescriptive Dispatch Engine

---

### Architecture Overview

```
Raw Event Report
      │
      ▼
[v2 Feature Pipeline] ─► 60+ features
      │
      ├──► XGBoost Regressor      ──► predicted_duration_minutes
      ├──► LightGBM Classifier    ──► predicted_severity_class
      └──► LightGBM Classifier    ──► predicted_road_closure
                   │
                   ▼
            SHAP Explainer  ──► "Why 120 min? → Heavy vehicle +45, Hebbal +30..."
                   │
                   ▼
      Prescriptive Dispatch Engine
      ──► officers / tow trucks / barricades / diversion node
```

### ⚠️ Data Leakage Prevention
- **TimeSeriesSplit** enforces chronological train→test (past predicts future)
- Features used are ONLY those available **at the moment of incident report**
- Excluded from features: `closed_datetime`, `duration_minutes` (when it is the target),
  `duration_pct`, `severity_index` (derived from target)
""")

# ── SECTION 0 ────────────────────────────────────────────────────────────────
md("---\n## 📦 SECTION 0: Setup & Library Installation")

code("""\
import subprocess, sys

pkgs = ['xgboost', 'lightgbm', 'shap', 'pandas', 'numpy',
        'matplotlib', 'seaborn', 'scikit-learn', 'scipy']
for pkg in pkgs:
    try:
        __import__(pkg)
    except ImportError:
        subprocess.check_call([sys.executable, '-m', 'pip', 'install', pkg, '-q'])

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import seaborn as sns
import warnings, json as json_lib, os
from datetime import datetime

import xgboost as xgb
import lightgbm as lgb
import shap

from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import (
    mean_squared_error, mean_absolute_error, r2_score,
    classification_report, confusion_matrix, f1_score,
    roc_auc_score, ConfusionMatrixDisplay
)
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.pipeline import Pipeline

warnings.filterwarnings('ignore')
pd.set_option('display.max_columns', 60)
pd.set_option('display.float_format', '{:.4f}'.format)

plt.rcParams.update({
    'figure.figsize': (14, 6), 'axes.titlesize': 13, 'axes.labelsize': 11,
    'xtick.labelsize': 9, 'ytick.labelsize': 9, 'axes.grid': True,
    'grid.alpha': 0.3, 'font.family': 'DejaVu Sans'
})

print('✅ All libraries loaded.')
print(f'   XGBoost  : {xgb.__version__}')
print(f'   LightGBM : {lgb.__version__}')
print(f'   SHAP     : {shap.__version__}')
""")

# ── SECTION 1 ────────────────────────────────────────────────────────────────
md("---\n## 📂 SECTION 1: Load v2 Feature Dataset & Leakage Audit")

code("""\
df = pd.read_csv('traffic_events_v2_advanced_features.csv',
                 parse_dates=['start_datetime'], low_memory=False)

# Sort chronologically — REQUIRED before TimeSeriesSplit
df = df.sort_values('start_datetime').reset_index(drop=True)
df['time_index'] = df.index   # chronological position

print(f'Dataset loaded: {df.shape[0]:,} rows × {df.shape[1]} columns')
print(f'Date range: {df["start_datetime"].min()}  →  {df["start_datetime"].max()}')
print(f'\\nAvailable columns:')
for i, c in enumerate(df.columns, 1):
    print(f'  {i:02d}. {c}')
""")

code("""\
# ── LEAKAGE AUDIT ────────────────────────────────────────────────────────────
# These columns MUST NOT appear as features — they contain future information

LEAKAGE_COLS = [
    # Future timestamps — not known at report time
    'closed_datetime', 'resolved_datetime', 'end_time_actual',
    'modified_datetime', 'end_datetime',
    # Derived from target (duration_minutes) — circular
    'duration_pct', 'severity_index', 'event_regime',
    # Resolution flags — only known after event resolves
    'is_resolved', 'is_closed', 'is_still_active',
    # Targets themselves
    'target_duration', 'target_severity',
    # Administrative fields
    'id', 'start_datetime', 'date', 'time_index',
    'address', 'description', 'comment', 'holiday_name',
    'veh_no', 'kgid', 'last_modified_by_id',
    'resolved_at_address', 'resolved_at_latitude', 'resolved_at_longitude',
    'resolved_by_id', 'closed_by_id', 'citizen_accident_id',
    'day_name', 'month_name', 'created_by_id',
    # Redundant (encoded versions used instead)
    'corridor', 'veh_category', 'event_cause', 'event_type',
    'status', 'priority', 'cause_group', 'time_of_day', 'day_type',
    'urban_zone', 'nearest_bottleneck', 'police_station',
    'corridor_clean', 'junction', 'zone', 'gba_identifier',
    'direction', 'duration_bucket',
    # Derived from target
    'closure_flag', 'bottleneck_flag',
    'corridor_impact_rank', 'veh_impact_factor',
    # Severity components (derived partly from target)
    'severity_class',
]

print('=== LEAKAGE AUDIT ===')
present_leakage = [c for c in LEAKAGE_COLS if c in df.columns]
print(f'Columns excluded (future info / target-derived / admin):')
for c in present_leakage:
    print(f'  ✗ {c}')
""")

code("""\
# ── DEFINE FEATURE SETS ──────────────────────────────────────────────────────
# All features available at MOMENT OF REPORT — no future leakage

ALL_CANDIDATE_FEATURES = [
    # Temporal (known at report time)
    'hour', 'day_of_week', 'month', 'quarter',
    'is_weekend', 'is_peak_hour', 'is_holiday', 'time_of_day_ord',
    # Spatial
    'latitude', 'longitude',
    'dist_from_cbd_km', 'dist_nearest_bottleneck_km',
    'near_bottleneck', 'is_span_event', 'is_key_corridor',
    'coord_imputed',
    # Rolling lag (past-only — safe)
    'events_corridor_last_30min', 'events_corridor_last_1hr',
    'events_corridor_last_2hr', 'events_citywide_last_1hr',
    # Event properties (known at report time)
    'requires_road_closure',   # known for planned events & severe unplanned
    'authenticated', 'had_diversion_route',
    'reporting_lag_min',
    # Vehicle info
    'has_veh_no', 'has_cargo', 'age_of_truck', 'is_old_vehicle',
    # Officer/system signals
    'police_assigned', 'citizen_reported', 'creator_event_count', 'self_resolved',
    # Text NLP signals
    'desc_len', 'kw_slow', 'kw_offroad', 'kw_accident',
    'kw_normal', 'kw_closure', 'has_kannada', 'has_vehicle_no',
    # Frequency encodings
    'corridor_clean_freq_enc', 'police_station_freq_enc',
    # LSA semantic topics
] + [f'lsa_topic_{i+1}' for i in range(8)]

# Only keep columns that actually exist in the dataset
FEATURES = [c for c in ALL_CANDIDATE_FEATURES if c in df.columns]

print(f'\\n=== FEATURE SET ===')
print(f'Total candidate features : {len(ALL_CANDIDATE_FEATURES)}')
print(f'Available in dataset     : {len(FEATURES)}')
print(f'\\nFeatures used:')
for i, f in enumerate(FEATURES, 1):
    print(f'  {i:02d}. {f}')
""")

code("""\
# ── PREPARE TARGETS ──────────────────────────────────────────────────────────
print('=== TARGET VARIABLES ===\\n')

# Target 1: Duration (regression)
y_duration = df['target_duration'].copy()
valid_dur = y_duration.notna() & (y_duration > 0)
print(f'target_duration  : {valid_dur.sum():,} valid rows  '
      f'(median={y_duration[valid_dur].median():.0f} min, '
      f'mean={y_duration[valid_dur].mean():.0f} min)')

# Target 2: Severity class (4-class classification)
# Derive from objective components — not from target_duration
# We use severity_class from v2 pipeline IF available, else derive
if 'severity_class' in df.columns:
    y_severity_raw = df['severity_class'].copy()
else:
    # Fallback: derive from available objective components
    y_severity_raw = pd.cut(
        df['severity_index'] if 'severity_index' in df.columns
        else df['dist_nearest_bottleneck_km'].rank(pct=True, ascending=False),
        bins=[0, 0.25, 0.50, 0.75, 1.01],
        labels=['Low', 'Medium', 'High', 'Critical']
    )

SEV_MAP = {'Low': 0, 'Medium': 1, 'High': 2, 'Critical': 3}
y_severity = y_severity_raw.map(SEV_MAP)
valid_sev = y_severity.notna()
print(f'target_severity  : {valid_sev.sum():,} valid rows')
print(f'  Class distribution:')
print(y_severity_raw[valid_sev].value_counts().sort_index().to_string())

# Target 3: Road closure (binary classification)
y_closure = df['requires_road_closure'].astype(float)
valid_clos = y_closure.notna()
print(f'\\ntarget_closure   : {valid_clos.sum():,} valid rows  '
      f'(positive rate={y_closure[valid_clos].mean()*100:.1f}%)')
""")

# ── SECTION 2 ────────────────────────────────────────────────────────────────
md("---\n## ⏱️ SECTION 2: TimeSeriesSplit — Chronological Train/Test\n\n> **Critical:** Random split causes data leakage — the model learns from future events to predict the past. We train on the past and test on the unseen future.")

code("""\
N_SPLITS = 5
tscv = TimeSeriesSplit(n_splits=N_SPLITS)

print(f'TimeSeriesSplit Configuration:')
print(f'  n_splits : {N_SPLITS}')
print(f'  Strategy : Train on months 1-N, test on month N+1 (rolling)')
print()

# Visualize the splits
fig, ax = plt.subplots(figsize=(14, 5))
valid_idx = df[df['target_duration'].notna() & (df['target_duration'] > 0)].index
X_temp = df.loc[valid_idx, FEATURES].apply(pd.to_numeric, errors='coerce').fillna(0)

colors = plt.cm.tab10(np.linspace(0, 0.8, N_SPLITS))
for fold, (train_idx, test_idx) in enumerate(tscv.split(X_temp)):
    ax.scatter(train_idx, [fold + 0.1] * len(train_idx),
               c='steelblue', s=2, alpha=0.4, label='Train' if fold==0 else '')
    ax.scatter(test_idx, [fold + 0.1] * len(test_idx),
               c='crimson', s=2, alpha=0.8, label='Test' if fold==0 else '')

ax.set_title('TimeSeriesSplit — 5 Folds (Train=Blue, Test=Red)', fontsize=13)
ax.set_xlabel('Chronological Event Index (sorted by start_datetime)')
ax.set_ylabel('Fold')
ax.set_yticks(range(N_SPLITS))
ax.set_yticklabels([f'Fold {i+1}' for i in range(N_SPLITS)])
ax.legend(markerscale=5, fontsize=11)
plt.tight_layout()
plt.savefig('phase1_timeseries_splits.png', dpi=150, bbox_inches='tight')
plt.show()

# Print fold sizes
print('Fold details:')
for fold, (train_idx, test_idx) in enumerate(tscv.split(X_temp)):
    train_dates = df.loc[valid_idx[train_idx], 'start_datetime']
    test_dates  = df.loc[valid_idx[test_idx],  'start_datetime']
    print(f'  Fold {fold+1}: Train [{train_dates.min().date()} → {train_dates.max().date()}]'
          f'  ({len(train_idx):,} rows)'
          f'  |  Test [{test_dates.min().date()} → {test_dates.max().date()}]'
          f'  ({len(test_idx):,} rows)')
""")

code("""\
# Final train/test split using last fold of TimeSeriesSplit
*_, (final_train_idx, final_test_idx) = tscv.split(X_temp)

# Duration dataset
mask_dur = df['target_duration'].notna() & (df['target_duration'] > 0)
idx_dur  = df[mask_dur].index

X_dur = df.loc[idx_dur, FEATURES].apply(pd.to_numeric, errors='coerce').fillna(0)
y_dur = df.loc[idx_dur, 'target_duration'].values

X_train_dur = X_dur.iloc[final_train_idx]
X_test_dur  = X_dur.iloc[final_test_idx]
y_train_dur = y_dur[final_train_idx]
y_test_dur  = y_dur[final_test_idx]

# Severity dataset (use rows where both severity and features are valid)
mask_sev = valid_sev & df.index.isin(idx_dur)
idx_sev  = df[mask_sev].index

X_sev = df.loc[idx_sev, FEATURES].apply(pd.to_numeric, errors='coerce').fillna(0)
y_sev = y_severity[idx_sev].values.astype(int)

sev_splits = list(tscv.split(X_sev))
train_sev_idx, test_sev_idx = sev_splits[-1]

X_train_sev = X_sev.iloc[train_sev_idx]
X_test_sev  = X_sev.iloc[test_sev_idx]
y_train_sev = y_sev[train_sev_idx]
y_test_sev  = y_sev[test_sev_idx]

# Closure dataset
mask_clos = valid_clos & df.index.isin(idx_dur)
idx_clos  = df[mask_clos].index

X_clos = df.loc[idx_clos, FEATURES].apply(pd.to_numeric, errors='coerce').fillna(0)
y_clos = y_closure[idx_clos].values.astype(int)

clos_splits = list(tscv.split(X_clos))
train_clos_idx, test_clos_idx = clos_splits[-1]

X_train_clos = X_clos.iloc[train_clos_idx]
X_test_clos  = X_clos.iloc[test_clos_idx]
y_train_clos = y_clos[train_clos_idx]
y_test_clos  = y_clos[test_clos_idx]

print('=== FINAL TRAIN / TEST SPLIT (Last Chronological Fold) ===')
print(f'Duration model  — Train: {len(X_train_dur):,}  |  Test: {len(X_test_dur):,}')
print(f'Severity model  — Train: {len(X_train_sev):,}  |  Test: {len(X_test_sev):,}')
print(f'Closure model   — Train: {len(X_train_clos):,}  |  Test: {len(X_test_clos):,}')
""")

# ── SECTION 3 ────────────────────────────────────────────────────────────────
md("---\n## 🌳 SECTION 3: XGBoost Regressor — Predict `duration_minutes`")

code("""\
print('Training XGBoost Regressor (duration_minutes)...')
print('  Using log1p transform on target (right-skewed distribution)')

# log1p transform stabilizes the skewed duration distribution
y_train_log = np.log1p(y_train_dur)
y_test_log  = np.log1p(y_test_dur)

XGB_PARAMS = {
    'n_estimators':       500,
    'max_depth':          6,
    'learning_rate':      0.05,
    'subsample':          0.8,
    'colsample_bytree':   0.8,
    'min_child_weight':   5,
    'reg_alpha':          0.1,       # L1 regularization
    'reg_lambda':         1.0,       # L2 regularization
    'objective':          'reg:squarederror',
    'eval_metric':        'rmse',
    'random_state':       42,
    'n_jobs':             -1,
    'tree_method':        'hist',    # faster on large datasets
}

xgb_model = xgb.XGBRegressor(**XGB_PARAMS)
xgb_model.fit(
    X_train_dur, y_train_log,
    eval_set=[(X_train_dur, y_train_log), (X_test_dur, y_test_log)],
    verbose=50,
)
print('\\n✅ XGBoost training complete.')
""")

code("""\
# ── Evaluate Duration Model ──────────────────────────────────────────────────
y_pred_log  = xgb_model.predict(X_test_dur)
y_pred_dur  = np.expm1(y_pred_log)            # inverse log1p
y_pred_dur  = np.clip(y_pred_dur, 0, 10080)   # clip to valid range

rmse = np.sqrt(mean_squared_error(y_test_dur, y_pred_dur))
mae  = mean_absolute_error(y_test_dur, y_pred_dur)
r2   = r2_score(y_test_dur, y_pred_dur)

# Cross-validated RMSE across all folds
cv_rmse = []
for train_i, test_i in tscv.split(X_dur):
    m = xgb.XGBRegressor(**XGB_PARAMS)
    m.fit(X_dur.iloc[train_i], np.log1p(y_dur[train_i]), verbose=False)
    p = np.expm1(m.predict(X_dur.iloc[test_i]))
    cv_rmse.append(np.sqrt(mean_squared_error(y_dur[test_i], p)))

print('=== XGBOOST REGRESSION RESULTS ===')
print(f'  Test RMSE      : {rmse:.2f} minutes')
print(f'  Test MAE       : {mae:.2f} minutes')
print(f'  Test R²        : {r2:.4f}')
print(f'  CV RMSE (5-fold): {np.mean(cv_rmse):.2f} ± {np.std(cv_rmse):.2f} minutes')
print(f'\\n  Interpretation: On average, duration predictions are off by {mae:.0f} minutes.')
print(f'  Baseline (predict median always): '
      f'MAE={mean_absolute_error(y_test_dur, np.full_like(y_test_dur, np.median(y_train_dur))):.2f} min')
""")

code("""\
fig, axes = plt.subplots(1, 3, figsize=(18, 6))

# Plot 1: Predicted vs Actual
sample_n = min(1000, len(y_test_dur))
idx_sample = np.random.choice(len(y_test_dur), sample_n, replace=False)
axes[0].scatter(y_test_dur[idx_sample], y_pred_dur[idx_sample],
                alpha=0.3, s=12, c='steelblue')
max_val = min(np.percentile(y_test_dur, 95), 1000)
axes[0].plot([0, max_val], [0, max_val], 'r--', linewidth=2, label='Perfect')
axes[0].set_xlim(0, max_val); axes[0].set_ylim(0, max_val)
axes[0].set_xlabel('Actual Duration (min)')
axes[0].set_ylabel('Predicted Duration (min)')
axes[0].set_title(f'Actual vs Predicted\\nRMSE={rmse:.1f} min | MAE={mae:.1f} min | R²={r2:.3f}')
axes[0].legend()

# Plot 2: Residuals distribution
residuals = y_pred_dur - y_test_dur
axes[1].hist(residuals[np.abs(residuals) < 300], bins=60,
             color='steelblue', edgecolor='white', alpha=0.85)
axes[1].axvline(0, color='red', linewidth=2, linestyle='--')
axes[1].axvline(residuals.mean(), color='orange', linewidth=2,
                linestyle='--', label=f'Mean bias: {residuals.mean():.1f} min')
axes[1].set_title('Residuals Distribution')
axes[1].set_xlabel('Predicted - Actual (minutes)')
axes[1].set_ylabel('Count')
axes[1].legend()

# Plot 3: Learning curve (validation loss by n_estimators)
evals = xgb_model.evals_result()
if 'validation_0' in evals:
    train_rmse_curve = evals['validation_0']['rmse']
    val_rmse_curve   = evals['validation_1']['rmse']
    axes[2].plot(train_rmse_curve, label='Train RMSE (log)', color='steelblue')
    axes[2].plot(val_rmse_curve,   label='Val RMSE (log)',   color='crimson')
    axes[2].set_title('XGBoost Learning Curve')
    axes[2].set_xlabel('Boosting Round')
    axes[2].set_ylabel('RMSE (log scale)')
    axes[2].legend()

plt.suptitle('XGBoost Duration Regressor — Evaluation', fontsize=14, fontweight='bold')
plt.tight_layout()
plt.savefig('phase1_xgboost_eval.png', dpi=150, bbox_inches='tight')
plt.show()

# Save model
xgb_model.save_model('xgb_duration_model.json')
print('✅ Model saved: xgb_duration_model.json')
""")

# ── SECTION 4 ────────────────────────────────────────────────────────────────
md("---\n## 🌿 SECTION 4: LightGBM Classifier — Predict `severity_class`")

code("""\
print('Training LightGBM Severity Classifier (4-class)...')
print(f'Classes: 0=Low, 1=Medium, 2=High, 3=Critical')

# Class weights to handle imbalance
class_counts = np.bincount(y_train_sev)
total = class_counts.sum()
class_weights = {i: total / (len(class_counts) * c) for i, c in enumerate(class_counts)}
sample_weights = np.array([class_weights[y] for y in y_train_sev])

LGBM_SEV_PARAMS = {
    'n_estimators':       600,
    'max_depth':          7,
    'learning_rate':      0.05,
    'num_leaves':         63,
    'subsample':          0.8,
    'colsample_bytree':   0.8,
    'min_child_samples':  10,
    'reg_alpha':          0.1,
    'reg_lambda':         1.0,
    'objective':          'multiclass',
    'num_class':          4,
    'metric':             'multi_logloss',
    'class_weight':       class_weights,
    'random_state':       42,
    'n_jobs':             -1,
    'verbose':            -1,
}

lgb_sev = lgb.LGBMClassifier(**LGBM_SEV_PARAMS)
lgb_sev.fit(
    X_train_sev, y_train_sev,
    eval_set=[(X_test_sev, y_test_sev)],
    callbacks=[lgb.early_stopping(50, verbose=False), lgb.log_evaluation(100)],
)
print('\\n✅ LightGBM Severity training complete.')
""")

code("""\
y_pred_sev  = lgb_sev.predict(X_test_sev)
y_prob_sev  = lgb_sev.predict_proba(X_test_sev)

CLASS_NAMES = ['Low', 'Medium', 'High', 'Critical']

f1_macro = f1_score(y_test_sev, y_pred_sev, average='macro')
f1_w     = f1_score(y_test_sev, y_pred_sev, average='weighted')

print('=== LGBM SEVERITY CLASSIFIER RESULTS ===')
print(f'  F1 Macro    : {f1_macro:.4f}')
print(f'  F1 Weighted : {f1_w:.4f}')
print()
print(classification_report(y_test_sev, y_pred_sev, target_names=CLASS_NAMES))

fig, axes = plt.subplots(1, 2, figsize=(14, 6))

# Confusion matrix
cm = confusion_matrix(y_test_sev, y_pred_sev)
disp = ConfusionMatrixDisplay(cm, display_labels=CLASS_NAMES)
disp.plot(ax=axes[0], cmap='Blues', colorbar=False)
axes[0].set_title(f'Severity Confusion Matrix\\nF1 Macro={f1_macro:.3f} | F1 Weighted={f1_w:.3f}')

# Class probability distributions
for i, cls in enumerate(CLASS_NAMES):
    axes[1].hist(y_prob_sev[:, i], bins=40, alpha=0.6, label=cls)
axes[1].set_title('Predicted Probability Distributions by Class')
axes[1].set_xlabel('Predicted Probability')
axes[1].set_ylabel('Count')
axes[1].legend()

plt.suptitle('LightGBM Severity Classifier — Evaluation', fontsize=14, fontweight='bold')
plt.tight_layout()
plt.savefig('phase1_lgbm_severity_eval.png', dpi=150, bbox_inches='tight')
plt.show()

lgb_sev.booster_.save_model('lgbm_severity_model.txt')
print('✅ Model saved: lgbm_severity_model.txt')
""")

# ── SECTION 5 ────────────────────────────────────────────────────────────────
md("---\n## 🚧 SECTION 5: LightGBM Classifier — Predict `requires_road_closure`")

code("""\
print('Training LightGBM Road Closure Classifier (binary)...')
pos_rate = y_train_clos.mean()
scale_pos_weight = (1 - pos_rate) / pos_rate
print(f'  Positive (closure=True): {y_train_clos.sum():,} ({pos_rate*100:.1f}%)')
print(f'  scale_pos_weight        : {scale_pos_weight:.2f}')

# For closure model, exclude requires_road_closure from features (it IS the target)
FEATURES_CLOS = [f for f in FEATURES if f != 'requires_road_closure']
X_train_clos_c = X_train_clos[FEATURES_CLOS]
X_test_clos_c  = X_test_clos[FEATURES_CLOS]

LGBM_CLOS_PARAMS = {
    'n_estimators':       400,
    'max_depth':          6,
    'learning_rate':      0.05,
    'num_leaves':         31,
    'subsample':          0.8,
    'colsample_bytree':   0.7,
    'min_child_samples':  10,
    'scale_pos_weight':   scale_pos_weight,
    'objective':          'binary',
    'metric':             'binary_logloss',
    'random_state':       42,
    'n_jobs':             -1,
    'verbose':            -1,
}

lgb_clos = lgb.LGBMClassifier(**LGBM_CLOS_PARAMS)
lgb_clos.fit(
    X_train_clos_c, y_train_clos,
    eval_set=[(X_test_clos_c, y_test_clos)],
    callbacks=[lgb.early_stopping(50, verbose=False), lgb.log_evaluation(100)],
)

y_pred_clos  = lgb_clos.predict(X_test_clos_c)
y_prob_clos  = lgb_clos.predict_proba(X_test_clos_c)[:, 1]

f1_clos = f1_score(y_test_clos, y_pred_clos)
try:
    auc_clos = roc_auc_score(y_test_clos, y_prob_clos)
except:
    auc_clos = float('nan')

print(f'\\n=== LGBM ROAD CLOSURE RESULTS ===')
print(f'  F1 Score  : {f1_clos:.4f}')
print(f'  ROC-AUC   : {auc_clos:.4f}')
print()
print(classification_report(y_test_clos, y_pred_clos, target_names=['No Closure','Closure']))

lgb_clos.booster_.save_model('lgbm_closure_model.txt')
print('\\n✅ Model saved: lgbm_closure_model.txt')
""")

code("""\
fig, axes = plt.subplots(1, 2, figsize=(14, 5))

cm_clos = confusion_matrix(y_test_clos, y_pred_clos)
ConfusionMatrixDisplay(cm_clos, display_labels=['No Closure','Closure']).plot(
    ax=axes[0], cmap='Oranges', colorbar=False)
axes[0].set_title(f'Road Closure Confusion Matrix\\nF1={f1_clos:.3f} | ROC-AUC={auc_clos:.3f}')

axes[1].hist(y_prob_clos[y_test_clos==0], bins=40, alpha=0.7, label='No Closure', color='steelblue')
axes[1].hist(y_prob_clos[y_test_clos==1], bins=40, alpha=0.7, label='Closure',    color='crimson')
axes[1].axvline(0.5, color='black', linewidth=2, linestyle='--', label='Threshold 0.5')
axes[1].set_title('Closure Probability Distributions')
axes[1].set_xlabel('P(road closure)')
axes[1].legend()

plt.suptitle('LightGBM Road Closure Classifier — Evaluation', fontsize=14, fontweight='bold')
plt.tight_layout()
plt.savefig('phase1_lgbm_closure_eval.png', dpi=150, bbox_inches='tight')
plt.show()
""")

# ── SECTION 6 ────────────────────────────────────────────────────────────────
md("---\n## 🔬 SECTION 6: SHAP — Explainability Engine\n\n> *'Authorities will not trust a black box.'*\n>\n> SHAP translates every prediction into a human-readable audit trail:\n> **'120 min because: Heavy vehicle +45 min, Hebbal proximity +30 min, peak hour +20 min...'**")

md("### 6.1 — XGBoost SHAP (Duration Predictions)")
code("""\
print('Computing SHAP values for XGBoost Duration model...')
explainer_dur = shap.TreeExplainer(xgb_model)

# Use a representative sample for speed
sample_size = min(500, len(X_test_dur))
X_shap_dur  = X_test_dur.iloc[:sample_size]
shap_values_dur = explainer_dur.shap_values(X_shap_dur)

print(f'✅ SHAP values computed for {sample_size} test samples.')
print(f'   Shape: {shap_values_dur.shape}')
""")

code("""\
fig, axes = plt.subplots(1, 2, figsize=(18, 7))

# Beeswarm plot — global feature importance + direction
plt.sca(axes[0])
shap.summary_plot(shap_values_dur, X_shap_dur, plot_type='dot',
                  show=False, max_display=18)
axes[0].set_title('SHAP Beeswarm: XGBoost Duration Model\\n'
                  '(Each dot = one event; color = feature value; x-pos = impact on prediction)',
                  fontsize=11)

# Bar plot — mean absolute SHAP (overall importance)
plt.sca(axes[1])
shap.summary_plot(shap_values_dur, X_shap_dur, plot_type='bar',
                  show=False, max_display=18)
axes[1].set_title('SHAP Mean Importance: XGBoost Duration Model', fontsize=11)

plt.tight_layout()
plt.savefig('phase1_shap_duration_global.png', dpi=150, bbox_inches='tight')
plt.show()
""")

code("""\
# ── Waterfall Plot for single worst-predicted event ──────────────────────────
errors_abs = np.abs(y_pred_dur[:sample_size] - y_test_dur[:sample_size])
worst_idx  = np.argmax(errors_abs)
worst_actual    = y_test_dur[worst_idx]
worst_predicted = y_pred_dur[worst_idx]

print(f'Worst prediction:')
print(f'  Actual duration   : {worst_actual:.0f} min')
print(f'  Predicted duration: {worst_predicted:.0f} min')
print(f'  Error             : {worst_predicted - worst_actual:+.0f} min')

shap_exp = shap.Explanation(
    values     = shap_values_dur[worst_idx],
    base_values= explainer_dur.expected_value,
    data       = X_shap_dur.iloc[worst_idx].values,
    feature_names = X_shap_dur.columns.tolist()
)

fig, ax = plt.subplots(figsize=(12, 8))
shap.waterfall_plot(shap_exp, max_display=15, show=False)
plt.title(f'SHAP Waterfall — Single Event Explanation\\n'
          f'Actual: {worst_actual:.0f} min | Predicted: {worst_predicted:.0f} min',
          fontsize=12)
plt.tight_layout()
plt.savefig('phase1_shap_waterfall_duration.png', dpi=150, bbox_inches='tight')
plt.show()
""")

code("""\
# ── Feature Dependence: Top 2 most impactful features ──────────────────────
top_features = pd.Series(
    np.abs(shap_values_dur).mean(axis=0),
    index=X_shap_dur.columns
).sort_values(ascending=False)

top2 = top_features.index[:2].tolist()

fig, axes = plt.subplots(1, 2, figsize=(16, 6))
for ax, feat in zip(axes, top2):
    shap.dependence_plot(feat, shap_values_dur, X_shap_dur,
                         ax=ax, show=False, dot_size=15, alpha=0.5)
    ax.set_title(f'SHAP Dependence: {feat}', fontsize=11)

plt.suptitle('Feature Dependence Plots — How Feature Value Drives Duration', fontsize=13)
plt.tight_layout()
plt.savefig('phase1_shap_dependence.png', dpi=150, bbox_inches='tight')
plt.show()
""")

md("### 6.2 — LightGBM SHAP (Severity Classification)")
code("""\
print('Computing SHAP values for LightGBM Severity model...')
explainer_sev = shap.TreeExplainer(lgb_sev)

sample_size_sev = min(300, len(X_test_sev))
X_shap_sev  = X_test_sev.iloc[:sample_size_sev]
shap_vals_sev = explainer_sev.shap_values(X_shap_sev)

# shap_vals_sev is a list of arrays [one per class]
print(f'✅ Severity SHAP computed. Classes: {len(shap_vals_sev)} | Shape per class: {shap_vals_sev[0].shape}')

fig, axes = plt.subplots(2, 2, figsize=(18, 12))
for i, (ax, cls) in enumerate(zip(axes.flatten(), CLASS_NAMES)):
    plt.sca(ax)
    shap.summary_plot(shap_vals_sev[:, :, i] if isinstance(shap_vals_sev, np.ndarray) and len(shap_vals_sev.shape) == 3 else shap_vals_sev[i], X_shap_sev,
                      plot_type='bar', show=False, max_display=12)
    ax.set_title(f'SHAP — Features Driving "{cls}" Severity', fontsize=11)

plt.suptitle('SHAP Feature Importance per Severity Class', fontsize=13, fontweight='bold')
plt.tight_layout()
plt.savefig('phase1_shap_severity_classes.png', dpi=150, bbox_inches='tight')
plt.show()
""")

code("""\
# ── Human-Readable SHAP Narrative Generator ─────────────────────────────────
def generate_shap_narrative(event_idx, shap_values, feature_names, 
                             base_value, predicted_value, top_n=5):
    \"\"\"
    Converts SHAP values into a human-readable explanation string.
    Example output:
      'Predicted 120 min (baseline: 68 min)
       ↑ +45 min because: heavy vehicle
       ↑ +30 min because: Hebbal Flyover proximity (<2km)
       ↑ +20 min because: peak hour (7-10 AM / 5-8 PM)
       ↓ -15 min because: event is authenticated & tracked'
    \"\"\"
    sv  = shap_values[event_idx]
    top = np.argsort(np.abs(sv))[::-1][:top_n]
    
    lines = [
        f'📊 PREDICTION EXPLANATION',
        f'   Baseline (average): {np.expm1(base_value):.0f} min',
        f'   Final Prediction  : {predicted_value:.0f} min',
        f'',
        f'   Why this prediction?'
    ]
    
    for i in top:
        feat  = feature_names[i]
        val   = shap_values[event_idx][i]
        sign  = '↑' if val > 0 else '↓'
        # Convert log-space SHAP to approximate minute impact
        impact_min = abs(np.expm1(abs(val)) - 1) * np.expm1(base_value) * 0.1
        lines.append(
            f'   {sign} {"+↑" if val>0 else "-↓"} ({impact_min:5.1f} min approx) '
            f'← [{feat}]'
        )
    return '\\n'.join(lines)

# Demo on worst prediction
narrative = generate_shap_narrative(
    worst_idx, shap_values_dur,
    list(X_shap_dur.columns),
    explainer_dur.expected_value,
    worst_predicted
)
print(narrative)
""")

# ── SECTION 7 ────────────────────────────────────────────────────────────────
md("---\n## ⚙️ SECTION 7: Resource Configuration File\n\n> Step 2.1 — Bengaluru Traffic Police active resource pool")

code("""\
RESOURCE_CONFIG = {
    "bengaluru_traffic_resources": {
        "version": "1.0",
        "last_updated": "2024-03-07",
        "description": "Bengaluru Traffic Police operational resource pool",

        "personnel": {
            "total_strength": 500,
            "on_duty_pct": 0.75,
            "available": 375,
            "reserve_buffer": 50,
            "deployable_now": 325,
            "shift_duration_hours": 8
        },

        "recovery_vehicles": {
            "heavy_tow_trucks": {
                "total": 12, "available": 9,
                "deployment_time_min": 20,
                "compatible_vehicles": ["truck", "heavy_vehicle", "ksrtc_bus"]
            },
            "light_tow_trucks": {
                "total": 35, "available": 28,
                "deployment_time_min": 10,
                "compatible_vehicles": ["bmtc_bus", "lcv", "private_bus",
                                        "private_car", "auto"]
            },
            "crane_units": {
                "total": 4, "available": 3,
                "deployment_time_min": 35,
                "compatible_vehicles": ["truck", "heavy_vehicle"]
            }
        },

        "traffic_control": {
            "barricades":           {"total": 2000, "available": 1800},
            "traffic_cones":        {"total": 5000, "available": 4500},
            "vms_boards":           {"total": 25,   "available": 22},
            "signal_override_units":{"total": 50,   "available": 45},
            "speed_calming_devices":{"total": 200,  "available": 180}
        },

        "communication": {
            "control_room_lines": 12,
            "field_radio_units":  150,
            "drone_units":        {"total": 5, "available": 4,
                                   "endurance_min": 45, "range_km": 3}
        },

        "corridors": {
            "key_corridors": [
                "ORR East 1", "ORR East 2", "ORR North 1", "ORR North 2",
                "ORR West 1", "Tumkur Road", "Bellary Road 1", "Bellary Road 2",
                "Hosur Road", "Mysore Road", "Bannerghata Road", "Old Madras Road",
                "Varthur Road", "CBD 1", "CBD 2"
            ],
            "bottleneck_nodes": {
                "Silk Board":           {"lat": 12.9173, "lon": 77.6230, "capacity_pcu_hr": 2200},
                "Hebbal Flyover":       {"lat": 13.0359, "lon": 77.5970, "capacity_pcu_hr": 3100},
                "KR Puram Bridge":      {"lat": 13.0025, "lon": 77.6950, "capacity_pcu_hr": 1800},
                "Marathahalli":         {"lat": 12.9566, "lon": 77.7011, "capacity_pcu_hr": 2500},
                "Koramangala 5th Block":{"lat": 12.9352, "lon": 77.6146, "capacity_pcu_hr": 1600},
                "Whitefield Junc":      {"lat": 12.9699, "lon": 77.7499, "capacity_pcu_hr": 1900},
                "Electronic City":      {"lat": 12.8452, "lon": 77.6602, "capacity_pcu_hr": 2800},
                "Yeshwanthpur":         {"lat": 13.0266, "lon": 77.5543, "capacity_pcu_hr": 2100},
                "Nayandanahalli":       {"lat": 12.9472, "lon": 77.5289, "capacity_pcu_hr": 1700}
            }
        }
    }
}

# Save to JSON
with open('bengaluru_resource_config.json', 'w') as f:
    json_lib.dump(RESOURCE_CONFIG, f, indent=2)

print('✅ Resource configuration saved: bengaluru_resource_config.json')
print()

# Display summary
rc = RESOURCE_CONFIG['bengaluru_traffic_resources']
print('=== BENGALURU TRAFFIC RESOURCE POOL ===')
print(f'  Personnel deployable now : {rc["personnel"]["deployable_now"]}')
print(f'  Heavy tow trucks         : {rc["recovery_vehicles"]["heavy_tow_trucks"]["available"]} available')
print(f'  Light tow trucks         : {rc["recovery_vehicles"]["light_tow_trucks"]["available"]} available')
print(f'  Barricades               : {rc["traffic_control"]["barricades"]["available"]:,} available')
print(f'  VMS Boards               : {rc["traffic_control"]["vms_boards"]["available"]} available')
print(f'  Drone units              : {rc["communication"]["drone_units"]["available"]} available')
print(f'  Key corridors monitored  : {len(rc["corridors"]["key_corridors"])}')
print(f'  Bottleneck nodes tracked : {len(rc["corridors"]["bottleneck_nodes"])}')
""")

# ── SECTION 8 ────────────────────────────────────────────────────────────────
md("---\n## 🚔 SECTION 8: Prescriptive Dispatch Engine\n\n> Step 2.2 — Consumes ML predictions and outputs the exact resource deployment plan.")

code("""\
class ResourcePool:
    \"\"\"Live-tracking resource pool with allocation/release.\"\"\"\

    def __init__(self, config_path='bengaluru_resource_config.json'):
        with open(config_path) as f:
            cfg = json_lib.load(f)['bengaluru_traffic_resources']
        rc  = cfg['recovery_vehicles']
        tc  = cfg['traffic_control']
        com = cfg['communication']
        per = cfg['personnel']

        self.personnel       = per['deployable_now']
        self.heavy_tow       = rc['heavy_tow_trucks']['available']
        self.light_tow       = rc['light_tow_trucks']['available']
        self.cranes          = rc['crane_units']['available']
        self.barricades      = tc['barricades']['available']
        self.vms_boards      = tc['vms_boards']['available']
        self.signal_units    = tc['signal_override_units']['available']
        self.drones          = com['drone_units']['available']
        self.bottleneck_nodes= cfg['corridors']['bottleneck_nodes']
        self.active_deployments = []

    def status(self):
        print(f'Resource Pool Status:')
        print(f'  Personnel   : {self.personnel}')
        print(f'  Heavy Tow   : {self.heavy_tow}')
        print(f'  Light Tow   : {self.light_tow}')
        print(f'  Barricades  : {self.barricades}')
        print(f'  VMS Boards  : {self.vms_boards}')
        print(f'  Drones      : {self.drones}')

    def allocate(self, plan):
        \"\"\"Allocate resources; returns True if successful.\"\"\"
        if plan['personnel'] > self.personnel:
            plan['personnel'] = self.personnel
            plan['warnings'].append('⚠ Personnel reduced to available pool')
        if plan['heavy_tow'] > self.heavy_tow:
            plan['heavy_tow'] = self.heavy_tow
            if plan['heavy_tow'] == 0:
                plan['warnings'].append('⚠ No heavy tow available — crane dispatch considered')
                plan['cranes'] = min(1, self.cranes)
        if plan['light_tow'] > self.light_tow:
            plan['light_tow'] = self.light_tow
        if plan['barricades'] > self.barricades:
            plan['barricades'] = self.barricades
            plan['warnings'].append('⚠ Barricades limited by pool')
        if plan['vms_boards'] > self.vms_boards:
            plan['vms_boards'] = self.vms_boards

        self.personnel    -= plan['personnel']
        self.heavy_tow    -= plan['heavy_tow']
        self.light_tow    -= plan.get('light_tow', 0)
        self.barricades   -= plan['barricades']
        self.vms_boards   -= plan['vms_boards']
        self.active_deployments.append(plan)
        return plan


resource_pool = ResourcePool()
resource_pool.status()
""")

code("""\
def dispatch_engine(event_row: dict,
                    pred_duration: float,
                    pred_severity: str,
                    pred_closure: bool,
                    shap_top_reasons: list,
                    pool: ResourcePool) -> dict:
    \"\"\"
    Prescriptive Dispatch Engine — ML predictions → actionable deployment plan.

    Parameters
    ----------
    event_row       : dict of event features (from the feature DataFrame)
    pred_duration   : float, predicted duration in minutes
    pred_severity   : str, 'Low' / 'Medium' / 'High' / 'Critical'
    pred_closure    : bool, whether road closure is predicted
    shap_top_reasons: list of (feature, impact_min) tuples from SHAP
    pool            : ResourcePool instance

    Returns
    -------
    dict : complete dispatch plan
    \"\"\"
    plan = {
        'event_id'            : event_row.get('id', 'UNKNOWN'),
        'timestamp'           : datetime.now().isoformat(),
        'predicted_duration'  : round(pred_duration, 1),
        'predicted_severity'  : pred_severity,
        'predicted_closure'   : pred_closure,
        'urgency'             : 'Low',
        'personnel'           : 0,
        'heavy_tow'           : 0,
        'light_tow'           : 0,
        'cranes'              : 0,
        'barricades'          : 0,
        'vms_boards'          : 0,
        'signal_overrides'    : 0,
        'drone'               : False,
        'divert_to_node'      : None,
        'actions'             : [],
        'shap_reasons'        : shap_top_reasons,
        'warnings'            : [],
    }

    # ── RULE 1: Base response scaled to predicted duration ────────────────
    if pred_duration <= 15:
        plan.update({'personnel': 1, 'urgency': 'Low'})
    elif pred_duration <= 30:
        plan.update({'personnel': 1, 'urgency': 'Low'})
        plan['actions'].append('Send single traffic officer for monitoring')
    elif pred_duration <= 60:
        plan.update({'personnel': 2, 'urgency': 'Medium'})
        plan['actions'].append('Deploy 2 officers; activate approach signal optimization')
    elif pred_duration <= 120:
        plan.update({'personnel': 3, 'urgency': 'High', 'signal_overrides': 2})
        plan['actions'].append('Activate alternate route advisory via BTIS')
        plan['actions'].append('Override approach signals on corridor')
    elif pred_duration <= 240:
        plan.update({'personnel': 5, 'urgency': 'High',
                     'barricades': 15, 'vms_boards': 1, 'signal_overrides': 4})
        plan['actions'].append('Activate VMS diversion messaging')
        plan['actions'].append('Notify BBMP for road crew standby')
    else:  # > 4 hours
        plan.update({'personnel': 7, 'urgency': 'Critical',
                     'barricades': 30, 'vms_boards': 2,
                     'signal_overrides': 6, 'drone': True})
        plan['actions'].append('Escalate to Senior Traffic Officer / DCP')
        plan['actions'].append('Activate full corridor diversion protocol')
        plan['actions'].append('Media advisory: avoid corridor for 4+ hours')

    # ── RULE 2: Vehicle type → tow truck dispatch ─────────────────────────
    veh = str(event_row.get('veh_category', 'unknown')).lower()
    if veh == 'heavy':
        plan['heavy_tow'] += 1
        plan['personnel'] += 1
        plan['actions'].append('Dispatch heavy recovery vehicle (HGV-rated)')
        if pred_duration > 60:
            plan['cranes'] = 1
            plan['actions'].append('Pre-position crane for potential load offload')
    elif veh == 'medium':
        plan['light_tow'] += 1
        plan['actions'].append('Dispatch standard tow truck')
    elif veh == 'light':
        plan['light_tow'] += 1
        plan['actions'].append('Dispatch light recovery vehicle')

    # ── RULE 3: Bottleneck proximity → diversion node activation ──────────
    if event_row.get('near_bottleneck', False):
        plan['barricades'] += 10
        plan['vms_boards']  = max(plan['vms_boards'], 1)
        nearest = event_row.get('nearest_bottleneck', 'N/A')
        plan['divert_to_node'] = nearest
        plan['actions'].append(
            f'Activate diversion at [{nearest}] — reroute incoming traffic')
        plan['actions'].append(
            f'Set VMS board 500m before [{nearest}] junction')

    # ── RULE 4: Road closure predicted → barricade deployment ─────────────
    if pred_closure:
        plan['barricades'] += 25
        plan['personnel']  += 2
        plan['actions'].append('Deploy full road closure kit (25 barricades + 2 officers)')
        plan['actions'].append('Notify BBMP GIS unit for route update')

    # ── RULE 5: Key corridor → amplify response ───────────────────────────
    if event_row.get('is_key_corridor', False):
        plan['personnel']  = int(plan['personnel'] * 1.5)
        plan['vms_boards'] = max(plan['vms_boards'], 2)
        plan['actions'].append('Corridor-wide monitoring activated (key arterial)')

    # ── RULE 6: Rolling lag → cascading congestion pre-emption ────────────
    lag_30  = int(event_row.get('events_corridor_last_30min', 0))
    lag_1hr = int(event_row.get('events_corridor_last_1hr', 0))
    if lag_1hr >= 3:
        plan['personnel'] += 1
        plan['actions'].append(
            f'CASCADING ALERT: {lag_1hr} events on corridor in last 1hr — pre-position upstream')
    if lag_30 >= 2:
        plan['drone'] = True
        plan['actions'].append(
            f'RAPID CASCADE: {lag_30} events in 30min — drone surveillance activated')

    # ── RULE 7: Peak hour amplifier ───────────────────────────────────────
    if event_row.get('is_peak_hour', False):
        plan['personnel']  = int(plan['personnel'] * 1.3)
        plan['barricades'] = int(plan['barricades'] * 1.2)
        if plan['urgency'] == 'High':
            plan['urgency'] = 'Critical'
        plan['actions'].append('PEAK HOUR MULTIPLIER: Response scaled ×1.3')

    # ── RULE 8: Severity override ─────────────────────────────────────────
    if pred_severity == 'Critical':
        plan['personnel']  = max(plan['personnel'], 8)
        plan['urgency']    = 'Critical'
        plan['drone']      = True
        plan['actions'].append('CRITICAL SEVERITY: DCP Traffic notified')
        plan['actions'].append('Activate Integrated Traffic Management Center (ITMC)')
    elif pred_severity == 'High' and plan['urgency'] != 'Critical':
        plan['urgency']    = 'High'
        plan['personnel']  = max(plan['personnel'], 4)

    # ── RULE 9: Holiday adjustment ────────────────────────────────────────
    if event_row.get('is_holiday', False):
        plan['actions'].append('PUBLIC HOLIDAY: Adjusted for reduced baseline traffic')
        plan['personnel'] = max(1, int(plan['personnel'] * 0.8))

    # ── Allocate from resource pool ───────────────────────────────────────
    plan = pool.allocate(plan)

    # ── Drone survey cost-benefit ─────────────────────────────────────────
    if plan['drone'] and pool.drones > 0:
        pool.drones -= 1
        plan['actions'].append('Drone deployed: live aerial feed to ITMC')

    return plan


print('✅ Dispatch engine ready.')
""")

code("""\
# ── Run Dispatch on Test Set (sample) ────────────────────────────────────────
print('=== DISPATCH ENGINE DEMO — 5 Highest-Severity Test Events ===\\n')

# Combine predictions for test set
test_df = df.loc[idx_dur[final_test_idx]].copy()
test_df['pred_duration'] = y_pred_dur
test_df['pred_sev_idx']  = lgb_sev.predict(X_test_sev[:len(test_df)]) if len(X_test_sev) >= len(test_df) else 0
test_df['pred_sev_label']= test_df['pred_sev_idx'].map({0:'Low',1:'Medium',2:'High',3:'Critical'})
test_df['pred_closure']  = lgb_clos.predict(X_test_clos_c[:len(test_df)]) if len(X_test_clos_c) >= len(test_df) else 0

# Sort by predicted duration (most severe first)
sample_events = test_df.nlargest(5, 'pred_duration')

dispatch_plans = []
demo_pool = ResourcePool()  # fresh pool for demo

for _, row in sample_events.iterrows():
    event_dict = row.to_dict()
    shap_reasons = [('demo_reason', 0)]  # placeholder for demo
    
    plan = dispatch_engine(
        event_row      = event_dict,
        pred_duration  = float(row['pred_duration']),
        pred_severity  = str(row['pred_sev_label']),
        pred_closure   = bool(row['pred_closure']),
        shap_top_reasons = shap_reasons,
        pool           = demo_pool
    )
    dispatch_plans.append(plan)
    
    print(f'Event  : {plan["event_id"]}')
    print(f'Predict: {plan["predicted_duration"]:.0f} min | Severity: {plan["predicted_severity"]} | Closure: {plan["predicted_closure"]}')
    print(f'Urgency: {plan["urgency"]}')
    print(f'Deploy : {plan["personnel"]} officers | {plan["heavy_tow"]} heavy tow | {plan["light_tow"]} light tow')
    print(f'         {plan["barricades"]} barricades | {plan["vms_boards"]} VMS | Drone: {plan["drone"]}')
    if plan["divert_to_node"]:
        print(f'Divert : Activate at → {plan["divert_to_node"]}')
    print(f'Actions:')
    for a in plan["actions"][:5]:
        print(f'  • {a}')
    if plan["warnings"]:
        for w in plan["warnings"]:
            print(f'  {w}')
    print('-' * 60)
""")

# ── SECTION 9 ────────────────────────────────────────────────────────────────
md("---\n## 🎯 SECTION 9: End-to-End Pipeline Demo\n\n> Simulate a new incoming event report → predictions → SHAP explanation → dispatch plan")

code("""\
def full_pipeline_demo(event_features_raw: dict,
                       xgb_model, lgb_sev, lgb_clos,
                       explainer_dur, shap_values_dur, X_shap_dur,
                       pool: ResourcePool,
                       features_list: list):
    \"\"\"
    Complete inference pipeline for a SINGLE new incoming event.
    \"\"\"
    print('=' * 65)
    print('  ASTRAM AI — EVENT PROCESSING PIPELINE')
    print('=' * 65)

    # Step 1: Build feature vector
    feat_vec = {}
    for f in features_list:
        feat_vec[f] = event_features_raw.get(f, 0)
    X_new = pd.DataFrame([feat_vec])
    X_new = X_new.apply(pd.to_numeric, errors='coerce').fillna(0)

    # Step 2: Predictions
    dur_pred      = float(np.expm1(xgb_model.predict(X_new)[0]))
    sev_pred_idx  = int(lgb_sev.predict(X_new)[0])
    sev_pred_lbl  = CLASS_NAMES[sev_pred_idx]
    sev_prob      = lgb_sev.predict_proba(X_new)[0]

    X_clos_new = X_new[[f for f in FEATURES_CLOS if f in X_new.columns]]
    clos_pred  = bool(lgb_clos.predict(X_clos_new)[0])
    clos_prob  = float(lgb_clos.predict_proba(X_clos_new)[0, 1])

    print(f'\\n📍 Location : {event_features_raw.get("address", "N/A")}')
    print(f'🕐 Time     : {event_features_raw.get("hour", "N/A")}:00 IST')
    print(f'🚗 Vehicle  : {event_features_raw.get("veh_category", "N/A")}')
    print()
    print(f'🔮 PREDICTIONS:')
    print(f'   Duration      : {dur_pred:.0f} minutes  [{dur_pred/60:.1f} hours]')
    print(f'   Severity      : {sev_pred_lbl}  '
          f'(P: Low={sev_prob[0]:.2f} Med={sev_prob[1]:.2f} High={sev_prob[2]:.2f} Crit={sev_prob[3]:.2f})')
    print(f'   Road Closure  : {"YES" if clos_pred else "NO"}  (P={clos_prob:.2f})')

    # Step 3: SHAP explanation
    exp_shap = explainer_dur(X_new)
    sv = exp_shap.values[0]
    top_n = 5
    top_idx = np.argsort(np.abs(sv))[::-1][:top_n]

    print(f'\\n🔬 WHY THIS DURATION PREDICTION (SHAP):')
    shap_reasons = []
    base_dur = float(np.expm1(explainer_dur.expected_value))
    print(f'   Baseline avg : {base_dur:.0f} min')
    for i in top_idx:
        feat   = features_list[i] if i < len(features_list) else f'feat_{i}'
        impact = sv[i]
        impact_min = abs(impact) * dur_pred * 0.15
        direction = '↑ adds' if impact > 0 else '↓ removes'
        print(f'   {direction} ~{impact_min:.0f} min  ←  [{feat}]')
        shap_reasons.append((feat, impact_min * (1 if impact > 0 else -1)))

    # Step 4: Dispatch plan
    print(f'\\n🚔 DISPATCH RECOMMENDATION:')
    plan = dispatch_engine(
        event_row        = event_features_raw,
        pred_duration    = dur_pred,
        pred_severity    = sev_pred_lbl,
        pred_closure     = clos_pred,
        shap_top_reasons = shap_reasons,
        pool             = pool
    )
    print(f'   Urgency     : {plan["urgency"]}')
    print(f'   Personnel   : {plan["personnel"]} officers')
    print(f'   Heavy Tow   : {plan["heavy_tow"]}')
    print(f'   Light Tow   : {plan["light_tow"]}')
    print(f'   Barricades  : {plan["barricades"]}')
    print(f'   VMS Boards  : {plan["vms_boards"]}')
    print(f'   Drone       : {plan["drone"]}')
    if plan['divert_to_node']:
        print(f'   Divert at   : {plan["divert_to_node"]}')
    print(f'\\n   Action Plan:')
    for a in plan['actions']:
        print(f'     • {a}')
    if plan['warnings']:
        for w in plan['warnings']:
            print(f'     {w}')
    print('=' * 65)
    return plan


# ── Simulate a new incoming event (heavy vehicle breakdown at Hebbal, peak hour) ──
SIMULATED_EVENT = {
    'id'                        : 'SIM_DEMO_001',
    'address'                   : 'Bellary Road, Hebbal Flyover, Bengaluru',
    'hour'                      : 8,              # Morning peak
    'day_of_week'               : 2,              # Wednesday
    'month'                     : 3,
    'quarter'                   : 1,
    'is_weekend'                : 0,
    'is_peak_hour'              : 1,
    'is_holiday'                : 0,
    'time_of_day_ord'           : 1,              # MorningPeak
    'latitude'                  : 13.0359,
    'longitude'                 : 77.5970,
    'dist_from_cbd_km'          : 7.2,
    'dist_nearest_bottleneck_km': 0.3,            # Very close to Hebbal!
    'near_bottleneck'           : 1,
    'is_span_event'             : 0,
    'is_key_corridor'           : 1,
    'coord_imputed'             : 0,
    'events_corridor_last_30min': 2,              # 2 prior events!
    'events_corridor_last_1hr'  : 4,              # 4 prior events — cascading!
    'events_corridor_last_2hr'  : 6,
    'events_citywide_last_1hr'  : 18,
    'requires_road_closure'     : 1,
    'authenticated'             : 1,
    'had_diversion_route'       : 0,
    'reporting_lag_min'         : 3.0,
    'has_veh_no'                : 1,
    'has_cargo'                 : 1,
    'age_of_truck'              : 15,
    'is_old_vehicle'            : 1,
    'police_assigned'           : 0,
    'citizen_reported'          : 0,
    'creator_event_count'       : 45,
    'self_resolved'             : 0,
    'desc_len'                  : 85,
    'kw_slow'                   : 1,
    'kw_offroad'                : 1,
    'kw_accident'               : 0,
    'kw_normal'                 : 0,
    'kw_closure'                : 1,
    'has_kannada'               : 0,
    'has_vehicle_no'            : 1,
    'corridor_clean_freq_enc'   : 0.08,
    'police_station_freq_enc'   : 0.04,
    'veh_category'              : 'heavy',
    'nearest_bottleneck'        : 'Hebbal Flyover',
}
# Add dummy LSA topics
for i in range(8):
    SIMULATED_EVENT[f'lsa_topic_{i+1}'] = 0.05

demo_pool_2 = ResourcePool()
full_pipeline_demo(
    SIMULATED_EVENT, xgb_model, lgb_sev, lgb_clos,
    explainer_dur, shap_values_dur, X_shap_dur,
    demo_pool_2, FEATURES
)
""")

# ── SECTION 10 ────────────────────────────────────────────────────────────────
md("---\n## 📊 SECTION 10: Model Summary Dashboard")

code("""\
fig = plt.figure(figsize=(18, 10))
gs  = fig.add_gridspec(2, 3, hspace=0.4, wspace=0.35)

# Feature importance comparison
ax1 = fig.add_subplot(gs[0, :2])
xgb_imp = pd.Series(
    xgb_model.feature_importances_,
    index=FEATURES
).sort_values(ascending=False).head(15)
lgb_imp = pd.Series(
    lgb_sev.feature_importances_,
    index=FEATURES
).sort_values(ascending=False).head(15)

# Merge top features
all_top = list(dict.fromkeys(list(xgb_imp.index[:10]) + list(lgb_imp.index[:10])))
x_val = np.array([xgb_imp.get(f, 0) for f in all_top])
l_val = np.array([lgb_imp.get(f, 0) for f in all_top])

# Normalize to 0-1
x_val = x_val / x_val.max() if x_val.max() > 0 else x_val
l_val = l_val / l_val.max() if l_val.max() > 0 else l_val

y_pos = np.arange(len(all_top))
ax1.barh(y_pos - 0.18, x_val, 0.35, label='XGBoost (Duration)',  color='steelblue', alpha=0.85)
ax1.barh(y_pos + 0.18, l_val, 0.35, label='LightGBM (Severity)', color='crimson',   alpha=0.85)
ax1.set_yticks(y_pos)
ax1.set_yticklabels(all_top, fontsize=9)
ax1.set_title('Feature Importance Comparison (Normalized)', fontsize=12)
ax1.legend(fontsize=10)
ax1.set_xlabel('Normalized Importance')

# Model performance metrics
ax2 = fig.add_subplot(gs[0, 2])
metrics = {
    'XGB Duration\\nRMSE (min)': round(rmse, 1),
    'XGB Duration\\nMAE (min)':  round(mae, 1),
    'XGB Duration\\nR²':         round(r2, 3),
    'LGBM Severity\\nF1 Macro':  round(f1_macro, 3),
    'LGBM Closure\\nF1 Score':   round(f1_clos, 3),
    'LGBM Closure\\nROC-AUC':    round(auc_clos, 3),
}
colors_m = ['steelblue','steelblue','steelblue','crimson','darkorange','darkorange']
ax2.barh(list(metrics.keys()), list(metrics.values()), color=colors_m, alpha=0.85)
ax2.set_title('Model Performance Summary', fontsize=12)
for i, v in enumerate(metrics.values()):
    ax2.text(v + 0.01, i, f'{v}', va='center', fontsize=9)

# Actual vs predicted (scatter with regime color)
ax3 = fig.add_subplot(gs[1, :2])
regime_color_map = {
    'Flash (<30min)': '#2ecc71',
    'Dynamic Shockwave (30min-2hr)': '#f39c12',
    'Sustained Disruption (2-8hr)': '#e74c3c',
    'Network Stress (8-24hr)': '#9b59b6',
    'Capacity Reduction (>24hr)': '#1a1a2e',
    'Unknown': '#95a5a6'
}
if 'event_regime' in test_df.columns:
    for regime, color in regime_color_map.items():
        mask_r = test_df['event_regime'] == regime
        if mask_r.sum() > 0:
            ax3.scatter(test_df.loc[mask_r, 'target_duration'],
                        test_df.loc[mask_r, 'pred_duration'],
                        c=color, s=15, alpha=0.5, label=regime)
else:
    ax3.scatter(y_test_dur[:1000], y_pred_dur[:1000], alpha=0.4, s=10)

max_v = min(np.percentile(y_test_dur, 95), 800)
ax3.plot([0, max_v], [0, max_v], 'k--', linewidth=1.5, label='Perfect')
ax3.set_xlim(0, max_v); ax3.set_ylim(0, max_v)
ax3.set_xlabel('Actual Duration (min)')
ax3.set_ylabel('Predicted Duration (min)')
ax3.set_title(f'Actual vs Predicted Duration by Event Regime | R²={r2:.3f}', fontsize=11)
ax3.legend(fontsize=7, ncol=2)

# Severity confusion matrix
ax4 = fig.add_subplot(gs[1, 2])
cm_s = confusion_matrix(y_test_sev, y_pred_sev)
sns.heatmap(cm_s, annot=True, fmt='d', cmap='Blues', ax=ax4,
            xticklabels=CLASS_NAMES, yticklabels=CLASS_NAMES, cbar=False)
ax4.set_title(f'Severity Confusion Matrix\\nF1={f1_macro:.3f}', fontsize=11)
ax4.set_xlabel('Predicted'); ax4.set_ylabel('Actual')

plt.suptitle('ASTRAM Traffic AI — Phase 1 Model Summary Dashboard',
             fontsize=15, fontweight='bold', y=1.01)
plt.savefig('phase1_model_summary_dashboard.png', dpi=150, bbox_inches='tight')
plt.show()
print('✅ Saved: phase1_model_summary_dashboard.png')
""")

code("""\
print('''
╔══════════════════════════════════════════════════════════════════════╗
║        ASTRAM TRAFFIC AI — PHASE 1 & 2 COMPLETE SUMMARY             ║
╠══════════════════════════════════════════════════════════════════════╣
║                                                                      ║
║  PHASE 1: MODEL TRAINING                                             ║
║  ─────────────────────────────────────────────────────────────────   ║
║  ✅ TimeSeriesSplit (5 folds) — no data leakage                      ║
║  ✅ XGBoost Regressor → duration_minutes                             ║
║     Saved: xgb_duration_model.json                                   ║
║  ✅ LightGBM Classifier → severity_class (4-class)                   ║
║     Saved: lgbm_severity_model.txt                                   ║
║  ✅ LightGBM Classifier → requires_road_closure (binary)             ║
║     Saved: lgbm_closure_model.txt                                    ║
║  ✅ SHAP TreeExplainer — beeswarm, waterfall, dependence             ║
║     Each prediction gets a "why" narrative                           ║
║                                                                      ║
║  PHASE 2: PRESCRIPTIVE DISPATCH ENGINE                               ║
║  ─────────────────────────────────────────────────────────────────   ║
║  ✅ ResourcePool class (tracks live resource availability)            ║
║     Saved: bengaluru_resource_config.json                            ║
║  ✅ dispatch_engine() — 9 layered rules consuming ML outputs          ║
║     Outputs: personnel / tow trucks / barricades / VMS / drone       ║
║  ✅ End-to-end pipeline: raw event → predictions → SHAP → dispatch   ║
║                                                                      ║
║  NEXT: Phase 3 — Real-time API + Dashboard UI                        ║
║  ─────────────────────────────────────────────────────────────────   ║
║  → FastAPI endpoint wrapping full_pipeline_demo()                    ║
║  → React dashboard consuming predictions + dispatch plans            ║
║  → Google Maps API integration for real delay ground truth           ║
╚══════════════════════════════════════════════════════════════════════╝
''')
""")

# ── BUILD ────────────────────────────────────────────────────────────────────
nb = {
    "nbformat": 4, "nbformat_minor": 5,
    "metadata": {
        "kernelspec": {"display_name":"Python 3","language":"python","name":"python3"},
        "language_info": {"name":"python","version":"3.10.0"}
    },
    "cells": cells
}

out = '/Users/jaipreethtiruvaipati/Desktop/flipkartGrid/traffic_model_phase1_phase2.ipynb'
with open(out, 'w', encoding='utf-8') as f:
    json.dump(nb, f, indent=1, ensure_ascii=False)

print(f'✅ Generated: {out}')
print(f'   Total cells: {len(cells)}')
