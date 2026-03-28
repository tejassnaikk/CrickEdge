"""
predictor.py — Prediction logic using loaded XGBoost model + SHAP explainer.
"""

import numpy as np
import pandas as pd
from typing import Optional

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

# Human-readable templates for SHAP-based reasons
REASON_TEMPLATES = {
    "team1_win_rate_5": ("{team} have won {val:.0%} of their last 5 matches", "positive", "negative"),
    "team2_win_rate_5": ("{team} have won {val:.0%} of their last 5 matches", "negative", "positive"),
    "team1_win_rate_10": ("{team} have a {val:.0%} win rate over last 10 matches", "positive", "negative"),
    "team2_win_rate_10": ("{team} have a {val:.0%} win rate over last 10 matches", "negative", "positive"),
    "h2h_team1_win_rate": ("{team1} win {val:.0%} of head-to-head matches vs {team2}", "positive", "negative"),
    "team1_venue_win_rate": ("{team} have a {val:.0%} win rate at this venue", "positive", "negative"),
    "team1_avg_runs_5": ("{team} average {val:.0f} runs in last 5 matches", "positive", "negative"),
    "team2_avg_runs_5": ("{team} average {val:.0f} runs in last 5 matches", "negative", "positive"),
    "team1_avg_pp_runs": ("{team} average {val:.0f} powerplay runs", "positive", "negative"),
    "team2_avg_pp_runs": ("{team} average {val:.0f} powerplay runs", "negative", "positive"),
    "team1_won_toss": ("{team} won the toss", "positive", "negative"),
    "team1_venue_matches": ("{team} have played {val:.0f} times at this venue", "positive", "negative"),
}


def build_features(
    team1: str,
    team2: str,
    venue: str,
    toss_winner: Optional[str],
    toss_decision: Optional[str],
    meta: dict,
) -> dict:
    """
    Build feature dict for a match using stored meta stats.
    Falls back to global means when data is missing.
    """
    enc = meta.get("target_encodings", {})
    team_stats = meta.get("team_stats", {})
    venue_stats = meta.get("venue_stats", {})
    h2h_stats = meta.get("h2h_stats", {})
    global_runs = meta.get("global_mean_runs", 150.0)
    global_wr = meta.get("global_mean_win_rate", 0.5)

    # Team stats
    t1 = team_stats.get(team1, {})
    t2 = team_stats.get(team2, {})

    # Toss features
    team1_won_toss = 1 if toss_winner == team1 else 0
    toss_elect_bat = 1 if toss_decision == "bat" else 0

    # Head-to-head
    h2h_key = f"{team1}|||{team2}"
    h2h_rate = h2h_stats.get(h2h_key, 0.5)

    # Venue stats for team1
    venue_key = f"{team1}|||{venue}"
    venue_data = venue_stats.get(venue_key, {})

    # Target encodings
    team1_enc = enc.get("team1_map", {}).get(team1,
                enc.get("team2_map", {}).get(team1, global_wr))
    team2_enc = enc.get("team1_map", {}).get(team2,
                enc.get("team2_map", {}).get(team2, global_wr))
    venue_enc = enc.get("venue_map", {}).get(venue, global_wr)

    return {
        "team1_won_toss": float(team1_won_toss),
        "toss_elect_bat": float(toss_elect_bat),
        "team1_avg_runs_5": t1.get("avg_runs_5", global_runs),
        "team2_avg_runs_5": t2.get("avg_runs_5", global_runs),
        "team1_avg_runs_10": t1.get("avg_runs_10", global_runs),
        "team2_avg_runs_10": t2.get("avg_runs_10", global_runs),
        "team1_win_rate_5": t1.get("win_rate_5", global_wr),
        "team2_win_rate_5": t2.get("win_rate_5", global_wr),
        "team1_win_rate_10": t1.get("win_rate_10", global_wr),
        "team2_win_rate_10": t2.get("win_rate_10", global_wr),
        "team1_avg_pp_runs": t1.get("avg_pp_runs", 45.0),
        "team2_avg_pp_runs": t2.get("avg_pp_runs", 45.0),
        "h2h_team1_win_rate": h2h_rate,
        "team1_venue_matches": float(venue_data.get("matches", 0)),
        "team1_venue_win_rate": venue_data.get("win_rate", global_wr),
        "team1_encoded": float(team1_enc),
        "team2_encoded": float(team2_enc),
        "venue_encoded": float(venue_enc),
    }


def generate_reasons(
    shap_values: np.ndarray,
    feature_vals: dict,
    team1: str,
    team2: str,
    top_n: int = 3,
) -> list[dict]:
    """
    Convert top SHAP values into plain-English reason strings.
    Returns list of {text, favors} dicts.
    """
    # shap_values is 1D array aligned with FEATURE_COLS
    reasons = []
    indexed = sorted(
        enumerate(shap_values), key=lambda x: abs(x[1]), reverse=True
    )

    for idx, shap_val in indexed:
        if len(reasons) >= top_n:
            break
        feat = FEATURE_COLS[idx]
        val = feature_vals.get(feat, 0.0)
        template_info = REASON_TEMPLATES.get(feat)
        if template_info is None:
            continue

        template, pos_dir, neg_dir = template_info
        favors_team1 = shap_val > 0

        # Format the text
        try:
            text = template.format(
                team=team1 if favors_team1 else team2,
                team1=team1,
                team2=team2,
                val=val,
            )
        except (KeyError, ValueError):
            continue

        favors = team1 if favors_team1 else team2
        reasons.append({"text": text, "favors": favors})

    # Fallback if no reasons generated
    if not reasons:
        reasons.append({
            "text": f"Model predicts based on historical performance",
            "favors": team1,
        })

    return reasons


def predict_match(
    model,
    explainer,
    meta: dict,
    team1: str,
    team2: str,
    venue: str,
    toss_winner: Optional[str] = None,
    toss_decision: Optional[str] = None,
) -> dict:
    """
    Run prediction + SHAP for a single match.
    Returns full prediction dict.
    """
    features = build_features(team1, team2, venue, toss_winner, toss_decision, meta)
    X = pd.DataFrame([features])[FEATURE_COLS].astype(float)

    # Prediction
    team1_prob = float(model.predict_proba(X)[0][1])
    team2_prob = 1.0 - team1_prob
    predicted_winner = team1 if team1_prob >= 0.5 else team2
    confidence = max(team1_prob, team2_prob)

    # SHAP
    try:
        shap_vals = explainer.shap_values(X)
        if isinstance(shap_vals, list):
            shap_vals = shap_vals[1]  # class 1
        shap_row = shap_vals[0]
    except Exception:
        shap_row = np.zeros(len(FEATURE_COLS))

    reasons = generate_reasons(shap_row, features, team1, team2, top_n=3)

    return {
        "predicted_winner": predicted_winner,
        "team1_win_prob": round(team1_prob, 4),
        "team2_win_prob": round(team2_prob, 4),
        "confidence": round(confidence, 4),
        "reasons": reasons,
    }
