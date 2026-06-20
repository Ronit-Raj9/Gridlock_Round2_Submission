# Jaipreeth's ML Logic Implementation

This directory contains the machine learning models and analysis pipelines developed for **ASTRAM Traffic AI — Phase 1 & Phase 2**. 

## Architecture Overview

The system processes raw event reports through an advanced feature pipeline to generate predictive and prescriptive insights for traffic management:

```text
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
            SHAP Explainer  ──► Explains prediction (e.g., "Heavy vehicle +45m")
                   │
                   ▼
      Prescriptive Dispatch Engine
      ──► officers / tow trucks / barricades / diversion node
```

## Key Components

### 1. Data Leakage Prevention & Feature Engineering
- **Chronological Split**: Uses `TimeSeriesSplit` to strictly enforce chronological train/test boundaries (training on the past to predict the future).
- **Point-in-Time Features**: Rigorous auditing ensures features used are ONLY those available at the moment the incident is reported. Attributes like `closed_datetime` and `duration_pct` are explicitly excluded.

### 2. Duration Predictor (XGBoost)
- **Task**: Regression model to predict `duration_minutes`.
- **Details**: Applies a `log1p` transformation to the target variable to stabilize the right-skewed duration distribution. Trained with `reg:squarederror` objective.
- **Output**: `xgb_duration_model.json`

### 3. Severity Classifier (LightGBM)
- **Task**: 4-class classification (Low, Medium, High, Critical).
- **Details**: Handles class imbalance using pre-calculated class weights. Evaluated using F1 Macro and Weighted metrics.
- **Output**: `lgbm_severity_model.txt`

### 4. Road Closure Predictor (LightGBM)
- **Task**: Binary classification to predict `requires_road_closure`.
- **Details**: Employs `scale_pos_weight` to address highly imbalanced positive classes. 
- **Output**: `lgbm_closure_model.txt`

### 5. Explainability Engine (SHAP)
- **Task**: Explain model predictions in human-readable terms to build trust with authorities.
- **Details**: Provides a narrative audit trail for why a certain duration or severity was predicted (e.g., "+30 min due to proximity to Hebbal"). Global beeswarm plots and single-event waterfall plots are generated.

### 6. Prescriptive Dispatch Engine
- **Task**: Recommend real-time resource allocations.
- **Details**: Utilizes the predictions from the ML models to allocate Bengaluru Traffic Police resources (e.g., heavy/light tow trucks, officers) efficiently based on predefined configurations (`bengaluru_resource_config.json`).

## Files & Notebooks
- `build_model_notebook.py`: Script to generate the core Phase 1 and Phase 2 notebooks containing the ML logic.
- `build_advanced_notebook.py`: Script to generate the exploratory data analysis and feature engineering notebook.
- **Model Checkpoints**: Text and JSON files for the trained XGBoost and LightGBM models.
- **Visualizations**: PNG files of correlation matrices, SHAP analysis, learning curves, and evaluation metrics.
