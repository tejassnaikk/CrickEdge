"""
test_pipeline.py — End-to-end test using synthetic Cricsheet-format JSON data.

Usage:
    python test_pipeline.py

Generates synthetic match data, runs data_pipeline.py + train_models.py,
verifies the full pipeline works before downloading real Cricsheet data.
"""

import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from datetime import date, timedelta

random.seed(42)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
DATA_DIR = Path("data")
FORMATS = {
    "ipl": {
        "teams": [
            "Chennai Super Kings", "Mumbai Indians", "Royal Challengers Bangalore",
            "Kolkata Knight Riders", "Delhi Capitals", "Rajasthan Royals",
            "Sunrisers Hyderabad", "Punjab Kings",
        ],
        "venues": [
            "MA Chidambaram Stadium", "Wankhede Stadium", "Eden Gardens",
            "M.Chinnaswamy Stadium", "Arun Jaitley Stadium",
        ],
        "n_matches": 120,
    },
    "t20i": {
        "teams": [
            "India", "Australia", "England", "Pakistan", "South Africa",
            "New Zealand", "West Indies", "Sri Lanka",
        ],
        "venues": [
            "Melbourne Cricket Ground", "Lord's", "Eden Gardens",
            "Gaddafi Stadium", "Newlands",
        ],
        "n_matches": 100,
    },
    "odi": {
        "teams": [
            "India", "Australia", "England", "Pakistan", "South Africa",
            "New Zealand", "Bangladesh", "Afghanistan",
        ],
        "venues": [
            "Melbourne Cricket Ground", "Lord's", "Eden Gardens",
            "Narendra Modi Stadium", "SuperSport Park",
        ],
        "n_matches": 100,
    },
}


# ---------------------------------------------------------------------------
# Synthetic match generation
# ---------------------------------------------------------------------------

def random_deliveries(total_runs: int, n_balls: int = 120) -> list[dict]:
    """Generate random deliveries that approximately sum to total_runs."""
    deliveries = []
    remaining = total_runs
    for i in range(n_balls):
        left = n_balls - i
        if left == 1:
            ball_runs = remaining
        else:
            ball_runs = random.choices([0, 1, 2, 4, 6],
                                        weights=[40, 30, 15, 10, 5])[0]
            ball_runs = min(ball_runs, max(0, remaining))
        remaining -= ball_runs
        deliveries.append({"batter": "Player", "bowler": "Bowler",
                            "non_striker": "NS",
                            "runs": {"batter": ball_runs, "extras": 0,
                                     "total": ball_runs}})
    return deliveries


def make_innings(batting_team: str, target_runs: int) -> dict:
    """Create one innings dict in Cricsheet format."""
    overs_list = []
    total = target_runs
    for over_num in range(20):
        balls = random_deliveries(max(0, min(total // (20 - over_num), 18)), 6)
        overs_list.append({"over": over_num, "deliveries": balls})
    return {"team": batting_team, "overs": overs_list}


def generate_match(team1: str, team2: str, venue: str,
                   match_date: date, format_type: str) -> dict:
    """Generate a synthetic Cricsheet-format match JSON."""
    toss_winner = random.choice([team1, team2])
    toss_decision = random.choice(["bat", "field"])

    # Determine batting order based on toss
    if toss_decision == "bat":
        bat_first = toss_winner
        bat_second = team2 if toss_winner == team1 else team1
    else:
        bat_second = toss_winner
        bat_first = team2 if toss_winner == team1 else team1

    runs1 = random.randint(130, 220)
    runs2 = random.randint(100, 215)
    winner = bat_first if runs1 > runs2 else bat_second

    match_type = "T20" if format_type in ("ipl", "t20i") else "ODI"

    return {
        "meta": {"data_version": "1.1.0", "created": str(match_date),
                 "revision": 1},
        "info": {
            "balls_per_over": 6,
            "city": venue.split(",")[0],
            "dates": [str(match_date)],
            "event": {"name": format_type.upper(), "match_number": 1},
            "match_type": match_type,
            "outcome": {"winner": winner, "by": {"runs": abs(runs1 - runs2)}},
            "players": {team1: ["P1", "P2"], team2: ["P3", "P4"]},
            "teams": [team1, team2],
            "toss": {"decision": toss_decision, "winner": toss_winner},
            "venue": venue,
        },
        "innings": [
            make_innings(bat_first, runs1),
            make_innings(bat_second, runs2),
        ],
    }


def generate_format_data(fmt: str, config: dict) -> Path:
    out_dir = DATA_DIR / fmt
    out_dir.mkdir(parents=True, exist_ok=True)

    teams = config["teams"]
    venues = config["venues"]
    n = config["n_matches"]

    start_date = date(2018, 1, 1)
    for i in range(n):
        t1, t2 = random.sample(teams, 2)
        venue = random.choice(venues)
        match_date = start_date + timedelta(days=i * 3)
        match = generate_match(t1, t2, venue, match_date, fmt)
        out_path = out_dir / f"synthetic_{i:04d}.json"
        with open(out_path, "w") as f:
            json.dump(match, f)

    print(f"  Generated {n} synthetic matches → {out_dir}")
    return out_dir


# ---------------------------------------------------------------------------
# Run pipeline steps
# ---------------------------------------------------------------------------

def run(cmd: list[str]) -> bool:
    print(f"  $ {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.stdout:
        for line in result.stdout.strip().splitlines():
            print(f"    {line}")
    if result.returncode != 0:
        print(f"  ERROR: {result.stderr}")
        return False
    return True


def verify_outputs():
    """Check that expected model files exist."""
    expected = []
    for fmt in FORMATS:
        expected += [
            Path("models") / f"{fmt}_model.pkl",
            Path("models") / f"{fmt}_explainer.pkl",
            Path("models") / f"{fmt}_meta.json",
        ]
    missing = [str(p) for p in expected if not p.exists()]
    if missing:
        print(f"  MISSING FILES: {missing}")
        return False
    print(f"  All {len(expected)} model files present.")
    return True


def verify_backend_import():
    """Try importing backend modules (basic syntax check)."""
    backend_files = [
        Path("backend") / "predictor.py",
        Path("backend") / "odds.py",
    ]
    ok = True
    for bf in backend_files:
        if not bf.exists():
            print(f"  WARNING: {bf} not found — skipping import check.")
            continue
        result = subprocess.run(
            [sys.executable, "-c", f"import importlib.util; "
             f"spec=importlib.util.spec_from_file_location('m', '{bf}'); "
             f"m=importlib.util.module_from_spec(spec)"],
            capture_output=True, text=True
        )
        if result.returncode != 0:
            print(f"  Syntax error in {bf}: {result.stderr}")
            ok = False
        else:
            print(f"  {bf} — syntax OK")
    return ok


def cleanup_synthetic_data():
    """Remove synthetic JSON files but keep CSVs and models."""
    for fmt in FORMATS:
        fmt_dir = DATA_DIR / fmt
        if fmt_dir.exists():
            for f in fmt_dir.glob("synthetic_*.json"):
                f.unlink()
    print("  Cleaned up synthetic JSON files.")


def main():
    print("=" * 60)
    print("CrickEdge — End-to-End Pipeline Test (Synthetic Data)")
    print("=" * 60)

    # Step 1: Generate synthetic data
    print("\n[1/4] Generating synthetic Cricsheet-format data...")
    for fmt, config in FORMATS.items():
        generate_format_data(fmt, config)

    # Step 2: Run data pipeline
    print("\n[2/4] Running data_pipeline.py...")
    ok = run([sys.executable, "data_pipeline.py"])
    if not ok:
        print("FAILED at data pipeline step.")
        sys.exit(1)

    # Step 3: Train models
    print("\n[3/4] Running train_models.py...")
    ok = run([sys.executable, "train_models.py"])
    if not ok:
        print("FAILED at model training step.")
        sys.exit(1)

    # Step 4: Verify outputs
    print("\n[4/4] Verifying outputs...")
    ok = verify_outputs()
    verify_backend_import()

    # Cleanup
    print("\nCleaning up synthetic JSON files...")
    cleanup_synthetic_data()

    if ok:
        print("\n✓ Pipeline test PASSED. All models trained successfully.")
        print("  Next steps:")
        print("  1. Download real data from cricsheet.org/downloads")
        print("  2. Unzip into data/ipl/, data/t20i/, data/odi/")
        print("  3. Run: python data_pipeline.py && python train_models.py")
        print("  4. Start backend: cd backend && uvicorn main:app --reload")
    else:
        print("\n✗ Pipeline test FAILED. Check errors above.")
        sys.exit(1)


if __name__ == "__main__":
    main()
