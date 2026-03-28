"""
data_pipeline.py — Parse Cricsheet JSON files and engineer match-level features.

Usage:
    python data_pipeline.py

Reads:
    data/ipl/     → data/ipl_processed.csv
    data/t20i/    → data/t20i_processed.csv
    data/odi/     → data/odi_processed.csv
"""

import json
import os
import glob
import pandas as pd
import numpy as np
from pathlib import Path

DATA_DIR = Path("data")
FORMATS = {
    "ipl": DATA_DIR / "ipl",
    "t20i": DATA_DIR / "t20i",
    "odi": DATA_DIR / "odi",
}


def parse_match(filepath: str) -> dict | None:
    """Extract match-level stats from a single Cricsheet JSON file."""
    with open(filepath, "r") as f:
        data = json.load(f)

    info = data.get("info", {})
    innings_data = data.get("innings", [])

    # Basic match info
    teams = info.get("teams", [])
    if len(teams) < 2:
        return None

    team1, team2 = teams[0], teams[1]
    venue = info.get("venue", "Unknown")
    date_str = info.get("dates", [""])[0]
    outcome = info.get("outcome", {})

    # Determine winner
    winner = outcome.get("winner", None)
    if winner is None:
        return None  # no result, D/L, etc.

    team1_win = 1 if winner == team1 else 0

    # Toss info
    toss = info.get("toss", {})
    toss_winner = toss.get("winner", "")
    toss_decision = toss.get("decision", "")
    team1_won_toss = 1 if toss_winner == team1 else 0
    toss_elect_bat = 1 if toss_decision == "bat" else 0

    # Parse innings runs and powerplay runs
    innings_runs = {}
    innings_pp_runs = {}

    for inning in innings_data:
        bat_team = inning.get("team", "")
        overs = inning.get("overs", [])
        total_runs = 0
        pp_runs = 0

        for over_data in overs:
            over_num = over_data.get("over", 0)
            deliveries = over_data.get("deliveries", [])
            for ball in deliveries:
                runs = ball.get("runs", {}).get("total", 0)
                total_runs += runs
                if over_num < 6:  # powerplay overs 0-5
                    pp_runs += runs

        innings_runs[bat_team] = total_runs
        innings_pp_runs[bat_team] = pp_runs

    return {
        "team1": team1,
        "team2": team2,
        "venue": venue,
        "date": date_str,
        "team1_win": team1_win,
        "team1_won_toss": team1_won_toss,
        "toss_elect_bat": toss_elect_bat,
        "team1_runs": innings_runs.get(team1, 0),
        "team2_runs": innings_runs.get(team2, 0),
        "team1_pp_runs": innings_pp_runs.get(team1, 0),
        "team2_pp_runs": innings_pp_runs.get(team2, 0),
    }


def compute_rolling_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add rolling window features per team for last 5 and 10 matches.
    Uses shift(1) to prevent data leakage.
    """
    df = df.sort_values("date").reset_index(drop=True)

    # Per-team match history indexed by match index
    team_history: dict[str, list[dict]] = {}

    rows = []
    for _, row in df.iterrows():
        t1, t2 = row["team1"], row["team2"]

        def get_stats(team, n):
            history = team_history.get(team, [])
            recent = history[-n:]
            if not recent:
                return 0.0, 0.0, 0.0
            avg_runs = np.mean([h["runs"] for h in recent])
            win_rate = np.mean([h["win"] for h in recent])
            avg_pp = np.mean([h["pp_runs"] for h in recent])
            return avg_runs, win_rate, avg_pp

        t1_avg5, t1_wr5, t1_pp5 = get_stats(t1, 5)
        t1_avg10, t1_wr10, _ = get_stats(t1, 10)
        t2_avg5, t2_wr5, t2_pp5 = get_stats(t2, 5)
        t2_avg10, t2_wr10, _ = get_stats(t2, 10)

        row = row.copy()
        row["team1_avg_runs_5"] = t1_avg5
        row["team2_avg_runs_5"] = t2_avg5
        row["team1_avg_runs_10"] = t1_avg10
        row["team2_avg_runs_10"] = t2_avg10
        row["team1_win_rate_5"] = t1_wr5
        row["team2_win_rate_5"] = t2_wr5
        row["team1_win_rate_10"] = t1_wr10
        row["team2_win_rate_10"] = t2_wr10
        row["team1_avg_pp_runs"] = t1_pp5
        row["team2_avg_pp_runs"] = t2_pp5

        rows.append(row)

        # Update history AFTER using (shift(1) equivalent)
        team_history.setdefault(t1, []).append({
            "runs": row["team1_runs"],
            "win": row["team1_win"],
            "pp_runs": row["team1_pp_runs"],
        })
        team_history.setdefault(t2, []).append({
            "runs": row["team2_runs"],
            "win": 1 - row["team1_win"],
            "pp_runs": row["team2_pp_runs"],
        })

    return pd.DataFrame(rows)


def compute_h2h(df: pd.DataFrame) -> pd.DataFrame:
    """Head-to-head win rate for team1 vs team2 (all-time, no leakage)."""
    h2h: dict[tuple, list] = {}
    h2h_rates = []

    for _, row in df.iterrows():
        key = tuple(sorted([row["team1"], row["team2"]]))
        history = h2h.get(key, [])
        if history:
            t1_wins = sum(1 for w in history if w == row["team1"])
            rate = t1_wins / len(history)
        else:
            rate = 0.5
        h2h_rates.append(rate)

        # Update after reading
        winner = row["team1"] if row["team1_win"] == 1 else row["team2"]
        h2h.setdefault(key, []).append(winner)

    df = df.copy()
    df["h2h_team1_win_rate"] = h2h_rates
    return df


def compute_venue_features(df: pd.DataFrame) -> pd.DataFrame:
    """Venue-specific win rate for team1 (no leakage)."""
    venue_hist: dict[tuple, list] = {}
    venue_matches = []
    venue_win_rates = []

    for _, row in df.iterrows():
        key = (row["team1"], row["venue"])
        history = venue_hist.get(key, [])
        venue_matches.append(len(history))
        if history:
            venue_win_rates.append(np.mean(history))
        else:
            venue_win_rates.append(0.5)

        venue_hist.setdefault(key, []).append(row["team1_win"])

    df = df.copy()
    df["team1_venue_matches"] = venue_matches
    df["team1_venue_win_rate"] = venue_win_rates
    return df


def target_encode(df: pd.DataFrame, col: str, target: str = "team1_win",
                  smooth: int = 10) -> tuple[pd.Series, dict]:
    """
    Target-encode a categorical column using smoothed mean.
    Returns encoded series + mapping dict for inference.
    """
    global_mean = df[target].mean()
    stats = df.groupby(col)[target].agg(["sum", "count"])
    smoothed = (stats["sum"] + smooth * global_mean) / (stats["count"] + smooth)
    mapping = smoothed.to_dict()
    encoded = df[col].map(mapping).fillna(global_mean)
    return encoded, mapping


def process_format(format_name: str, data_dir: Path) -> pd.DataFrame | None:
    """Parse all JSON files for a format, engineer features, return DataFrame."""
    json_files = glob.glob(str(data_dir / "*.json"))
    if not json_files:
        print(f"  No JSON files found in {data_dir}")
        return None

    print(f"  Parsing {len(json_files)} files...")
    records = []
    for fp in json_files:
        try:
            rec = parse_match(fp)
            if rec:
                records.append(rec)
        except Exception as e:
            print(f"    Skipping {fp}: {e}")

    if not records:
        print(f"  No valid records parsed.")
        return None

    df = pd.DataFrame(records)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])
    df = df.sort_values("date").reset_index(drop=True)

    print(f"  {len(df)} valid matches. Engineering features...")

    df = compute_rolling_features(df)
    df = compute_h2h(df)
    df = compute_venue_features(df)

    # Target encode team and venue columns
    df["team1_encoded"], team1_map = target_encode(df, "team1")
    df["team2_encoded"], team2_map = target_encode(df, "team2")
    df["venue_encoded"], venue_map = target_encode(df, "venue")

    return df, {"team1_map": team1_map, "team2_map": team2_map, "venue_map": venue_map}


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


def main():
    for format_name, data_dir in FORMATS.items():
        print(f"\nProcessing {format_name.upper()}...")
        if not data_dir.exists():
            print(f"  Directory {data_dir} does not exist. Skipping.")
            continue

        result = process_format(format_name, data_dir)
        if result is None:
            continue

        df, encodings = result
        out_path = DATA_DIR / f"{format_name}_processed.csv"
        df.to_csv(out_path, index=False)
        print(f"  Saved {len(df)} rows → {out_path}")

    print("\nDone.")


if __name__ == "__main__":
    main()
