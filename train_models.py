"""
train_models.py — Train XGBoost models + SHAP explainers for IPL, T20I, ODI.

Usage:
    python train_models.py

Reads:
    data/ipl_processed.csv, data/t20i_processed.csv, data/odi_processed.csv

Saves to models/:
    {format}_model.pkl       — trained XGBoost classifier
    {format}_explainer.pkl   — SHAP TreeExplainer
    {format}_meta.json       — team/venue encodings, rolling stats, team list
"""

import os
import json
import pickle
import warnings
import pandas as pd
import numpy as np
from pathlib import Path
from sklearn.metrics import accuracy_score, roc_auc_score, classification_report
import xgboost as xgb
import shap

warnings.filterwarnings("ignore")

DATA_DIR = Path("data")
MODELS_DIR = Path("models")
MODELS_DIR.mkdir(exist_ok=True)

FEATURE_COLS = [
    "team1_won_toss", "toss_elect_bat",
    "team1_avg_runs_5", "team2_avg_runs_5",
    "team1_avg_runs_10", "team2_avg_runs_10",
    "team1_win_rate_5", "team2_win_rate_5",
    "team1_win_rate_10", "team2_win_rate_10",
    "team1_avg_pp_runs", "team2_avg_pp_runs",
    "h2h_team1_win_rate",
    "team1_venue_matches", "team1_venue_win_rate",
    "team1_encoded", "team2_encoded", "venue_encoded",
]

FORMATS = ["ipl", "t20i", "odi"]


def build_team_stats(df: pd.DataFrame) -> dict:
    """
    Build per-team rolling stats from full dataset (using last 10 matches).
    Used at inference time to look up stats for upcoming matches.
    """
    stats = {}
    for team in set(df["team1"].tolist() + df["team2"].tolist()):
        # Collect all appearances as team1 or team2
        as_t1 = df[df["team1"] == team][["date", "team1_runs", "team1_win",
                                          "team1_pp_runs"]].rename(
            columns={"team1_runs": "runs", "team1_win": "win",
                     "team1_pp_runs": "pp_runs"})
        as_t2 = df[df["team2"] == team][["date", "team2_runs", "team1_win",
                                          "team2_pp_runs"]].copy()
        as_t2["win"] = 1 - as_t2["team1_win"]
        as_t2 = as_t2.rename(
            columns={"team2_runs": "runs", "team2_pp_runs": "pp_runs"}
        )[["date", "runs", "win", "pp_runs"]]

        combined = pd.concat([as_t1, as_t2]).sort_values("date")
        last10 = combined.tail(10)
        last5 = combined.tail(5)

        stats[team] = {
            "avg_runs_5": float(last5["runs"].mean()) if len(last5) else 150.0,
            "avg_runs_10": float(last10["runs"].mean()) if len(last10) else 150.0,
            "win_rate_5": float(last5["win"].mean()) if len(last5) else 0.5,
            "win_rate_10": float(last10["win"].mean()) if len(last10) else 0.5,
            "avg_pp_runs": float(last5["pp_runs"].mean()) if len(last5) else 45.0,
        }
    return stats


def build_venue_stats(df: pd.DataFrame) -> dict:
    """Per-(team, venue) win rate for inference."""
    stats = {}
    for (team, venue), grp in df.groupby(["team1", "venue"]):
        key = f"{team}|||{venue}"
        stats[key] = {
            "matches": len(grp),
            "win_rate": float(grp["team1_win"].mean()),
        }
    return stats


def build_h2h_stats(df: pd.DataFrame) -> dict:
    """All-time head-to-head win rates."""
    stats = {}
    teams = set(df["team1"].tolist() + df["team2"].tolist())
    for t1 in teams:
        for t2 in teams:
            if t1 == t2:
                continue
            mask = ((df["team1"] == t1) & (df["team2"] == t2)) | \
                   ((df["team1"] == t2) & (df["team2"] == t1))
            subset = df[mask]
            if len(subset) == 0:
                stats[f"{t1}|||{t2}"] = 0.5
                continue
            t1_wins = sum(
                (subset["team1"] == t1) & (subset["team1_win"] == 1)
            ) + sum(
                (subset["team2"] == t1) & (subset["team1_win"] == 0)
            )
            stats[f"{t1}|||{t2}"] = float(t1_wins / len(subset))
    return stats


def train_format(format_name: str) -> bool:
    csv_path = DATA_DIR / f"{format_name}_processed.csv"
    if not csv_path.exists():
        print(f"  {csv_path} not found — skipping.")
        return False

    df = pd.read_csv(csv_path, parse_dates=["date"])
    df = df.dropna(subset=FEATURE_COLS + ["team1_win"])
    print(f"  {len(df)} rows loaded.")

    if len(df) < 20:
        print(f"  Too few rows to train reliably.")
        return False

    # Time-based train/test split (80/20)
    split_idx = int(len(df) * 0.8)
    train_df = df.iloc[:split_idx]
    test_df = df.iloc[split_idx:]

    X_train = train_df[FEATURE_COLS].astype(float)
    y_train = train_df["team1_win"].astype(int)
    X_test = test_df[FEATURE_COLS].astype(float)
    y_test = test_df["team1_win"].astype(int)

    # Class balance
    pos = y_train.sum()
    neg = len(y_train) - pos
    scale_pos_weight = neg / pos if pos > 0 else 1.0

    model = xgb.XGBClassifier(
        n_estimators=200,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.8,
        scale_pos_weight=scale_pos_weight,
        use_label_encoder=False,
        eval_metric="logloss",
        random_state=42,
    )
    model.fit(X_train, y_train,
              eval_set=[(X_test, y_test)],
              verbose=False)

    # Evaluate
    y_pred = model.predict(X_test)
    y_prob = model.predict_proba(X_test)[:, 1]
    acc = accuracy_score(y_test, y_pred)
    try:
        auc = roc_auc_score(y_test, y_prob)
    except Exception:
        auc = float("nan")

    print(f"  Accuracy: {acc:.3f} | AUC: {auc:.3f}")
    print(classification_report(y_test, y_pred, zero_division=0))

    # SHAP explainer
    explainer = shap.TreeExplainer(model)

    # Build meta info
    target_encodings = {
        "team1_map": {}, "team2_map": {}, "venue_map": {}
    }
    # Re-extract from processed data if columns have been encoded
    for col, key in [("team1", "team1_map"), ("team2", "team2_map"),
                     ("venue", "venue_map")]:
        if col in df.columns and f"{col}_encoded" in df.columns:
            mapping = df.groupby(col)[f"{col}_encoded"].first().to_dict()
            target_encodings[key] = {k: float(v) for k, v in mapping.items()}

    team_stats = build_team_stats(df)
    venue_stats = build_venue_stats(df)
    h2h_stats = build_h2h_stats(df)

    all_teams = sorted(set(df["team1"].tolist() + df["team2"].tolist()))
    all_venues = sorted(df["venue"].unique().tolist())
    global_mean_runs = float(df["team1_runs"].mean()) if "team1_runs" in df.columns else 150.0
    global_mean_win_rate = float(df["team1_win"].mean())

    meta = {
        "format": format_name,
        "feature_cols": FEATURE_COLS,
        "target_encodings": target_encodings,
        "team_stats": team_stats,
        "venue_stats": venue_stats,
        "h2h_stats": h2h_stats,
        "all_teams": all_teams,
        "all_venues": all_venues,
        "global_mean_runs": global_mean_runs,
        "global_mean_win_rate": global_mean_win_rate,
        "train_size": len(train_df),
        "test_size": len(test_df),
        "accuracy": round(float(acc), 4),
        "auc": round(float(auc), 4) if not np.isnan(auc) else None,
    }

    # Save artifacts
    model_path = MODELS_DIR / f"{format_name}_model.pkl"
    explainer_path = MODELS_DIR / f"{format_name}_explainer.pkl"
    meta_path = MODELS_DIR / f"{format_name}_meta.json"

    with open(model_path, "wb") as f:
        pickle.dump(model, f)
    with open(explainer_path, "wb") as f:
        pickle.dump(explainer, f)
    with open(meta_path, "w") as f:
        json.dump(meta, f, indent=2)

    print(f"  Saved → {model_path}, {explainer_path}, {meta_path}")
    return True


def main():
    for fmt in FORMATS:
        print(f"\nTraining {fmt.upper()} model...")
        train_format(fmt)
    print("\nAll done.")


if __name__ == "__main__":
    main()
