"""
main.py — CrickEdge FastAPI backend.

Endpoints:
  GET /health
  GET /matches?format=ipl
  GET /predict?team1=...&team2=...&venue=...&format=ipl
  GET /odds?format=ipl
"""

import json
import os
import pickle
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

import httpx

from predictor import predict_match
from odds import fetch_odds, get_mock_odds, detect_value_bet, match_odds_to_prediction, SPORT_KEYS, ODDS_API_BASE

load_dotenv()

ODDS_API_KEY = os.getenv("ODDS_API_KEY", "")
MODELS_DIR = Path("../models")

app = FastAPI(title="CrickEdge API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten to frontend URL in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Model registry — lazy-loaded per format
# ---------------------------------------------------------------------------
_models: dict[str, dict] = {}  # format -> {model, explainer, meta}


def load_format(fmt: str) -> dict:
    """Load model, explainer, meta for a format. Cached after first load."""
    if fmt in _models:
        return _models[fmt]

    model_path = MODELS_DIR / f"{fmt}_model.pkl"
    explainer_path = MODELS_DIR / f"{fmt}_explainer.pkl"
    meta_path = MODELS_DIR / f"{fmt}_meta.json"

    if not model_path.exists():
        raise HTTPException(
            status_code=503,
            detail=f"Model for '{fmt}' not found. Run train_models.py first.",
        )

    with open(model_path, "rb") as f:
        model = pickle.load(f)
    with open(explainer_path, "rb") as f:
        explainer = pickle.load(f)
    with open(meta_path, "r") as f:
        meta = json.load(f)

    _models[fmt] = {"model": model, "explainer": explainer, "meta": meta}
    return _models[fmt]


# ---------------------------------------------------------------------------
# Fallback fixtures — used when Odds API key is not set
# IPL 2026 schedule (10 teams)
# ---------------------------------------------------------------------------
UPCOMING_MATCHES = {
    "ipl": [
        {"id": "ipl_001", "team1": "Chennai Super Kings", "team2": "Mumbai Indians",
         "venue": "MA Chidambaram Stadium", "days_from_now": 1},
        {"id": "ipl_002", "team1": "Royal Challengers Bengaluru", "team2": "Kolkata Knight Riders",
         "venue": "M.Chinnaswamy Stadium", "days_from_now": 2},
        {"id": "ipl_003", "team1": "Delhi Capitals", "team2": "Rajasthan Royals",
         "venue": "Arun Jaitley Stadium", "days_from_now": 3},
        {"id": "ipl_004", "team1": "Sunrisers Hyderabad", "team2": "Punjab Kings",
         "venue": "Rajiv Gandhi International Stadium", "days_from_now": 4},
        {"id": "ipl_005", "team1": "Gujarat Titans", "team2": "Lucknow Super Giants",
         "venue": "Narendra Modi Stadium", "days_from_now": 5},
        {"id": "ipl_006", "team1": "Mumbai Indians", "team2": "Delhi Capitals",
         "venue": "Wankhede Stadium", "days_from_now": 6},
        {"id": "ipl_007", "team1": "Rajasthan Royals", "team2": "Chennai Super Kings",
         "venue": "Sawai Mansingh Stadium", "days_from_now": 7},
        {"id": "ipl_008", "team1": "Kolkata Knight Riders", "team2": "Sunrisers Hyderabad",
         "venue": "Eden Gardens", "days_from_now": 8},
        {"id": "ipl_009", "team1": "Punjab Kings", "team2": "Gujarat Titans",
         "venue": "Maharaja Yadavindra Singh Stadium", "days_from_now": 9},
        {"id": "ipl_010", "team1": "Lucknow Super Giants", "team2": "Royal Challengers Bengaluru",
         "venue": "BRSABV Ekana Cricket Stadium", "days_from_now": 10},
        {"id": "ipl_011", "team1": "Chennai Super Kings", "team2": "Delhi Capitals",
         "venue": "MA Chidambaram Stadium", "days_from_now": 11},
        {"id": "ipl_012", "team1": "Mumbai Indians", "team2": "Kolkata Knight Riders",
         "venue": "Wankhede Stadium", "days_from_now": 12},
    ],
    "t20i": [
        {"id": "t20i_001", "team1": "India", "team2": "Australia",
         "venue": "Eden Gardens", "days_from_now": 2},
        {"id": "t20i_002", "team1": "England", "team2": "Pakistan",
         "venue": "Lord's", "days_from_now": 4},
        {"id": "t20i_003", "team1": "South Africa", "team2": "New Zealand",
         "venue": "Newlands", "days_from_now": 6},
        {"id": "t20i_004", "team1": "India", "team2": "England",
         "venue": "Wankhede Stadium", "days_from_now": 8},
        {"id": "t20i_005", "team1": "Australia", "team2": "West Indies",
         "venue": "Melbourne Cricket Ground", "days_from_now": 10},
        {"id": "t20i_006", "team1": "Pakistan", "team2": "Sri Lanka",
         "venue": "Gaddafi Stadium", "days_from_now": 12},
        {"id": "t20i_007", "team1": "New Zealand", "team2": "Bangladesh",
         "venue": "Eden Park", "days_from_now": 14},
        {"id": "t20i_008", "team1": "South Africa", "team2": "India",
         "venue": "SuperSport Park", "days_from_now": 16},
        {"id": "t20i_009", "team1": "Afghanistan", "team2": "Ireland",
         "venue": "Sharjah Cricket Stadium", "days_from_now": 18},
        {"id": "t20i_010", "team1": "Australia", "team2": "England",
         "venue": "Sydney Cricket Ground", "days_from_now": 20},
    ],
    "odi": [
        {"id": "odi_001", "team1": "India", "team2": "South Africa",
         "venue": "Narendra Modi Stadium", "days_from_now": 3},
        {"id": "odi_002", "team1": "Australia", "team2": "England",
         "venue": "Melbourne Cricket Ground", "days_from_now": 5},
        {"id": "odi_003", "team1": "Pakistan", "team2": "New Zealand",
         "venue": "Gaddafi Stadium", "days_from_now": 7},
        {"id": "odi_004", "team1": "India", "team2": "New Zealand",
         "venue": "Rajiv Gandhi International Stadium", "days_from_now": 10},
        {"id": "odi_005", "team1": "England", "team2": "West Indies",
         "venue": "Lord's", "days_from_now": 12},
        {"id": "odi_006", "team1": "South Africa", "team2": "Bangladesh",
         "venue": "Wanderers Stadium", "days_from_now": 14},
        {"id": "odi_007", "team1": "Sri Lanka", "team2": "Afghanistan",
         "venue": "R.Premadasa Stadium", "days_from_now": 16},
        {"id": "odi_008", "team1": "Australia", "team2": "Pakistan",
         "venue": "Adelaide Oval", "days_from_now": 18},
        {"id": "odi_009", "team1": "India", "team2": "England",
         "venue": "Eden Gardens", "days_from_now": 21},
        {"id": "odi_010", "team1": "New Zealand", "team2": "Sri Lanka",
         "venue": "Basin Reserve", "days_from_now": 24},
    ],
}


# ---------------------------------------------------------------------------
# Fetch real upcoming events from The Odds API
# ---------------------------------------------------------------------------
async def fetch_upcoming_events(format_type: str, api_key: str) -> list[dict]:
    """
    Fetch upcoming match events from The Odds API.
    Returns list of {id, team1, team2, venue, date} dicts.
    """
    sport_key = SPORT_KEYS.get(format_type)
    if not sport_key:
        return []

    url = f"{ODDS_API_BASE}/{sport_key}/events"
    params = {"apiKey": api_key}

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            events = resp.json()
        except Exception as e:
            print(f"Events API error: {e}")
            return []

    results = []
    for i, ev in enumerate(events[:14]):  # cap at 14 matches
        teams = ev.get("away_team", ""), ev.get("home_team", "")
        team1 = ev.get("away_team", "")
        team2 = ev.get("home_team", "")
        if not team1 or not team2:
            continue
        commence = ev.get("commence_time", "")
        # Parse ISO datetime to date string
        match_date = commence[:10] if commence else str(date.today())
        results.append({
            "id": ev.get("id", f"{format_type}_{i:03d}"),
            "team1": team1,
            "team2": team2,
            "venue": f"{team2} home",  # Odds API doesn't provide venue
            "date": match_date,
        })
    return results


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/matches")
async def get_matches(format: str = Query("ipl", regex="^(ipl|t20i|odi)$")):
    """Return upcoming matches with predictions and odds."""
    try:
        loaded = load_format(format)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    model = loaded["model"]
    explainer = loaded["explainer"]
    meta = loaded["meta"]

    # Try to get real upcoming events from Odds API
    live_fixtures = []
    odds_list = []
    if ODDS_API_KEY:
        try:
            live_fixtures = await fetch_upcoming_events(format, ODDS_API_KEY)
            odds_list = await fetch_odds(format, ODDS_API_KEY)
        except Exception:
            pass

    # Build fixture list: real events if available, else hardcoded fallback
    today = date.today()
    if live_fixtures:
        fixture_list = live_fixtures
    else:
        fixture_list = [
            {
                "id": f["id"],
                "team1": f["team1"],
                "team2": f["team2"],
                "venue": f["venue"],
                "date": str(today + timedelta(days=f["days_from_now"])),
            }
            for f in UPCOMING_MATCHES.get(format, [])
        ]

    results = []

    for fixture in fixture_list:
        team1 = fixture["team1"]
        team2 = fixture["team2"]
        venue = fixture["venue"]
        match_date = fixture["date"]

        # Prediction
        try:
            pred = predict_match(model, explainer, meta, team1, team2, venue)
        except Exception as e:
            pred = {
                "predicted_winner": team1,
                "team1_win_prob": 0.5,
                "team2_win_prob": 0.5,
                "confidence": 0.5,
                "reasons": [{"text": f"Prediction unavailable: {e}", "favors": team1}],
            }

        # Odds
        matched_odds = match_odds_to_prediction(odds_list, team1, team2)
        if not matched_odds:
            matched_odds = get_mock_odds(team1, team2)

        # Value bet
        t1_implied = matched_odds["team1_implied_prob"]
        t2_implied = matched_odds["team2_implied_prob"]
        t1_model_prob = pred["team1_win_prob"]
        t2_model_prob = pred["team2_win_prob"]

        vb_t1 = detect_value_bet(t1_model_prob, t1_implied, team1)
        vb_t2 = detect_value_bet(t2_model_prob, t2_implied, team2)

        if vb_t1["is_value"] and (not vb_t2["is_value"] or vb_t1["edge"] >= vb_t2["edge"]):
            value_bet = vb_t1
        elif vb_t2["is_value"]:
            value_bet = vb_t2
        else:
            value_bet = {"is_value": False, "edge": max(vb_t1["edge"], vb_t2["edge"]),
                         "edge_team": None, "explanation": "No significant edge found"}

        results.append({
            "id": fixture["id"],
            "format": format,
            "team1": team1,
            "team2": team2,
            "venue": venue,
            "date": match_date,
            "prediction": pred,
            "odds": matched_odds,
            "value_bet": value_bet,
        })

    return {"matches": results}


@app.get("/predict")
async def predict(
    team1: str = Query(...),
    team2: str = Query(...),
    venue: str = Query(...),
    format: str = Query("ipl", regex="^(ipl|t20i|odi)$"),
    toss_winner: Optional[str] = Query(None),
    toss_decision: Optional[str] = Query(None),
):
    """Custom match prediction."""
    try:
        loaded = load_format(format)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    try:
        pred = predict_match(
            loaded["model"], loaded["explainer"], loaded["meta"],
            team1, team2, venue, toss_winner, toss_decision,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Prediction error: {e}")

    return {
        "team1": team1,
        "team2": team2,
        "venue": venue,
        "format": format,
        "prediction": pred,
    }


@app.get("/odds")
async def get_odds(format: str = Query("ipl", regex="^(ipl|t20i|odi)$")):
    """Fetch live odds for a format."""
    if not ODDS_API_KEY:
        return {"odds": [], "message": "ODDS_API_KEY not set — using mock odds in /matches"}

    try:
        odds = await fetch_odds(format, ODDS_API_KEY)
        return {"odds": odds, "count": len(odds)}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Odds API error: {e}")
