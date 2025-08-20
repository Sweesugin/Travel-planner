import os
import re
import joblib
import pandas as pd
from pathlib import Path
from sklearn.preprocessing import OneHotEncoder, StandardScaler, MultiLabelBinarizer
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import f1_score, classification_report

# Paths
REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_XLSX = REPO_ROOT / "data" / "india_travel_reco_dataset_enhanced.xlsx"
SHEET = "POIs"
MODEL_PATH = REPO_ROOT / "models" / "mood_model.joblib"

# Utilities

def parse_moods(s: str):
    if s is None:
        return []
    txt = str(s)
    parts = re.split(r"[,/;|]", txt)
    return [p.strip() for p in parts if p and p.strip()]


def main():
    assert DATA_XLSX.exists(), f"Dataset not found: {DATA_XLSX}"
    df = pd.read_excel(DATA_XLSX, sheet_name=SHEET, engine="openpyxl")

    # Build numeric-friendly safety score
    def to_safety_num(v):
        if pd.isna(v):
            return 5.0
        try:
            return float(v)
        except Exception:
            txt = str(v).lower()
            if "high" in txt or "safe" in txt:
                return 8.0
            if "moderate" in txt or "medium" in txt:
                return 5.0
            if "low" in txt:
                return 2.0
            return 5.0

    if "Safety_Score" in df.columns:
        df["Safety_Score_num"] = df["Safety_Score"].apply(to_safety_num)

    # Ensure numeric costs
    for c in ["Travel_Cost", "Stay_Cost", "Food_Cost", "Activities_Cost", "Recommended_Duration_Nights", "Rating_Avg", "Popularity_Score"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    # Feature columns (categorical + numeric)
    cat_cols = [c for c in ["State", "City", "Category", "Subcategory"] if c in df.columns]
    num_cols = [
        c for c in [
            "Popularity_Score",
            "Rating_Avg",
            "Safety_Score_num",
            "Travel_Cost",
            "Stay_Cost",
            "Food_Cost",
            "Activities_Cost",
            "Recommended_Duration_Nights",
        ] if c in df.columns
    ]

    # Targets
    if "Mood_Tags" not in df.columns:
        raise RuntimeError("Mood_Tags column not found in dataset")
    Y_list = df["Mood_Tags"].apply(parse_moods)

    # Filter rows with at least one mood
    mask = Y_list.apply(lambda x: len(x) > 0)
    X = df.loc[mask, cat_cols + num_cols].copy()
    Y_list = Y_list.loc[mask]

    # Multi-label binarization
    mlb = MultiLabelBinarizer()
    Y = mlb.fit_transform(Y_list)

    # Preprocessor
    pre = ColumnTransformer(
        transformers=[
            ("cat", Pipeline(steps=[
                ("imp", SimpleImputer(strategy="most_frequent")),
                ("ohe", OneHotEncoder(handle_unknown="ignore")),
            ]), cat_cols),
            ("num", Pipeline(steps=[
                ("imp", SimpleImputer(strategy="median")),
                ("scl", StandardScaler()),
            ]), num_cols),
        ],
        remainder="drop",
    )

    # Classifier (One-vs-Rest Logistic Regression) with class balancing
    clf = OneVsRestClassifier(LogisticRegression(max_iter=1000, class_weight="balanced"))

    pipe = Pipeline(steps=[("pre", pre), ("clf", clf)])

    X_train, X_val, Y_train, Y_val = train_test_split(X, Y, test_size=0.2, random_state=42)

    pipe.fit(X_train, Y_train)

    # Evaluate
    from sklearn.metrics import f1_score
    import numpy as np
    Y_pred = pipe.predict(X_val)
    micro_f1 = float(f1_score(Y_val, Y_pred, average="micro"))
    macro_f1 = float(f1_score(Y_val, Y_pred, average="macro"))

    # Compute per-label probability thresholds maximizing F1 on validation
    thresholds = {}
    try:
        Y_proba = pipe.predict_proba(X_val)  # shape (n_samples, n_labels)
        if isinstance(Y_proba, list):
            # Some versions return list of (n_samples,) arrays
            Y_proba = np.vstack([arr if arr.ndim == 1 else arr[:, 1] for arr in Y_proba]).T
        for i, lbl in enumerate(mlb.classes_):
            y_true = Y_val[:, i]
            p = Y_proba[:, i]
            best_f1, best_t = 0.5, 0.5
            # sweep thresholds
            for t in np.linspace(0.2, 0.8, 25):
                y_hat = (p >= t).astype(int)
                f1 = f1_score(y_true, y_hat, zero_division=0)
                if f1 > best_f1:
                    best_f1, best_t = f1, float(t)
            thresholds[str(lbl).strip().lower()] = float(best_t)
    except Exception:
        # Fallback: default 0.5 for all labels
        thresholds = {str(lbl).strip().lower(): 0.5 for lbl in mlb.classes_}

    print("Mood model metrics:")
    print({
        "micro_f1": micro_f1,
        "macro_f1": macro_f1,
        "n_train": int(len(X_train)),
        "n_val": int(len(X_val)),
        "thresholds": thresholds,
    })

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({
        "pipeline": pipe,
        "labels": mlb.classes_.tolist(),
        "cat_cols": cat_cols,
        "num_cols": num_cols,
        "thresholds": thresholds,
        "metrics": {"micro_f1": micro_f1, "macro_f1": macro_f1},
    }, MODEL_PATH)
    print(f"Saved mood model to {MODEL_PATH}")


if __name__ == "__main__":
    main()