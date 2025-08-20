import os
import re
import json
import math
import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score

REPO_ROOT = r"c:\\Users\\SWEETHA\\Downloads\\travel_planner_fullproject"
DATA_PATH = os.path.join(REPO_ROOT, "data", "india_travel_reco_dataset_enhanced.xlsx")
MODEL_OUT = os.path.join(REPO_ROOT, "models", "budget_model.joblib")

# Clean column names (remove newlines/spaces) to make them stable

def clean_col(name: str) -> str:
    return re.sub(r"\s+", "_", str(name)).strip(" _")

# Map Safety_Score to numeric similar to app's logic

def to_safety_num(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return 5.0
    try:
        return float(v)
    except Exception:
        txt = str(v).lower()
        if "high" in txt or "safe" in txt:
            return 8.0
        if "medium" in txt:
            return 5.0
        if "low" in txt:
            return 2.0
        return 5.0

# Parse mood tags into list of tokens

def parse_moods(s):
    if s is None or (isinstance(s, float) and math.isnan(s)):
        return []
    txt = str(s)
    # split on common separators
    parts = re.split(r"[,/;|]", txt)
    return [p.strip() for p in parts if p.strip()]


def main():
    assert os.path.exists(DATA_PATH), f"Dataset not found: {DATA_PATH}"
    df_raw = pd.read_excel(DATA_PATH)

    # Normalize column names
    df_raw.columns = [clean_col(c) for c in df_raw.columns]

    # Identify columns
    target_col_candidates = [c for c in df_raw.columns if c.lower() in ("pred_total_budget_3d",)]
    if not target_col_candidates:
        # Try fuzzy match
        for c in df_raw.columns:
            if re.fullmatch(r"pred[_]?total[_]?budget[_]?3d", c.lower()):
                target_col_candidates = [c]
                break
    if not target_col_candidates:
        raise RuntimeError("Could not find target column 'Pred_Total_Budget_3d' after cleaning headers.")
    target_col = target_col_candidates[0]

    # Base numeric cost features
    base_cost_cols = ["Travel_Cost", "Stay_Cost", "Food_Cost", "Activities_Cost"]
    for c in base_cost_cols:
        if c not in df_raw.columns:
            df_raw[c] = 0.0
    df_raw[base_cost_cols] = df_raw[base_cost_cols].apply(pd.to_numeric, errors="coerce").fillna(0.0)

    # Safety numeric
    safety_src = "Safety_Score" if "Safety_Score" in df_raw.columns else None
    df_raw["Safety_Score_num"] = df_raw[safety_src].apply(to_safety_num) if safety_src else 5.0

    # Mood features
    mood_src = "Mood_Tags" if "Mood_Tags" in df_raw.columns else None
    all_moods = set()
    if mood_src:
        moods_list = df_raw[mood_src].apply(parse_moods)
        for lst in moods_list:
            all_moods.update(lst)
        # Build columns
        for m in sorted(all_moods):
            col = f"Mood__{m}"
            df_raw[col] = moods_list.apply(lambda lst, m=m: 1 if m in lst else 0)

    # Build final feature list to align with app expectations
    feature_cols = base_cost_cols + ["Safety_Score_num"]
    feature_cols += [c for c in df_raw.columns if c.startswith("Mood__")]

    # Filter rows with target
    df = df_raw.dropna(subset=[target_col]).copy()
    y = pd.to_numeric(df[target_col], errors="coerce")
    mask = y.notna()
    df = df.loc[mask]
    y = y.loc[mask]

    X = df[feature_cols].fillna(0.0)

    # Train/valid split
    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=0.2, random_state=42)

    # Model
    model = RandomForestRegressor(n_estimators=300, random_state=42, n_jobs=-1)
    model.fit(X_train, y_train)

    # Metrics
    pred = model.predict(X_val)
    mae = float(mean_absolute_error(y_val, pred))
    r2 = float(r2_score(y_val, pred))
    metrics = {"mae": mae, "r2": r2, "n_train": int(len(X_train)), "n_val": int(len(X_val))}
    print("Validation:", json.dumps(metrics, indent=2))

    # Save model bundle expected by app
    bundle = {
        "model": model,
        "feature_columns": feature_cols,
        "metrics": metrics,
    }
    os.makedirs(os.path.dirname(MODEL_OUT), exist_ok=True)
    joblib.dump(bundle, MODEL_OUT)
    print(f"Saved model to {MODEL_OUT}")


if __name__ == "__main__":
    main()