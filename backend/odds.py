"""
odds.py — The Odds API integration + value bet detection.
Caches results for 1 hour to protect the free tier (500 req/month).
"""

import time
import httpx
from typing import Optional

# Sport keys for The Odds API
SPORT_KEYS = {
    "ipl": "cricket_ipl",
    "t20i": "cricket_international_t20",
    "odi": "cricket_odi",
}

ODDS_API_BASE = "https://api.the-odds-api.com/v4/sports"

# In-memory cache: {format -> {"data": [...], "fetched_at": timestamp}}
_cache: dict[str, dict] = {}
CACHE_TTL = 3600  # 1 hour in seconds

VALUE_BET_THRESHOLD = 0.05  # 5% edge


def get_implied_probability(decimal_odds: float) -> float:
    """Convert decimal odds to implied probability."""
    if decimal_odds <= 0:
        return 0.0
    return round(1.0 / decimal_odds, 4)


def detect_value_bet(
    model_prob: float,
    implied_prob: float,
    team: str,
    threshold: float = VALUE_BET_THRESHOLD,
) -> dict:
    """Determine if a value bet exists."""
    edge = round(model_prob - implied_prob, 4)
    is_value = edge > threshold
    explanation = (
        f"Model says {model_prob:.0%} but odds imply {implied_prob:.0%} "
        f"— {'edge of ' + str(round(edge * 100, 1)) + '% on ' + team if is_value else 'no significant edge'}"
    )
    return {
        "is_value": is_value,
        "edge": edge,
        "edge_team": team if is_value else None,
        "explanation": explanation,
    }


def _is_cache_valid(fmt: str) -> bool:
    entry = _cache.get(fmt)
    if not entry:
        return False
    return (time.time() - entry["fetched_at"]) < CACHE_TTL


async def fetch_odds(format_type: str, api_key: str) -> list[dict]:
    """
    Fetch live odds from The Odds API for the given format.
    Returns a list of match odds dicts.
    Caches results for 1 hour.
    """
    if _is_cache_valid(format_type):
        return _cache[format_type]["data"]

    sport_key = SPORT_KEYS.get(format_type)
    if not sport_key:
        return []

    url = f"{ODDS_API_BASE}/{sport_key}/odds"
    params = {
        "apiKey": api_key,
        "regions": "uk,us,au",
        "markets": "h2h",
        "oddsFormat": "decimal",
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            raw = resp.json()
        except httpx.HTTPStatusError as e:
            print(f"Odds API error {e.response.status_code}: {e.response.text}")
            return []
        except Exception as e:
            print(f"Odds API fetch failed: {e}")
            return []

    results = []
    for event in raw:
        teams = event.get("teams", [])
        if len(teams) < 2:
            continue

        bookmakers = event.get("bookmakers", [])
        if not bookmakers:
            continue

        # Use first available bookmaker
        bm = bookmakers[0]
        markets = bm.get("markets", [])
        h2h = next((m for m in markets if m.get("key") == "h2h"), None)
        if not h2h:
            continue

        outcomes = {o["name"]: o["price"] for o in h2h.get("outcomes", [])}
        team1, team2 = teams[0], teams[1]
        t1_odds = outcomes.get(team1, 2.0)
        t2_odds = outcomes.get(team2, 2.0)

        results.append({
            "event_id": event.get("id", ""),
            "team1": team1,
            "team2": team2,
            "commence_time": event.get("commence_time", ""),
            "team1_odds": t1_odds,
            "team2_odds": t2_odds,
            "team1_implied_prob": get_implied_probability(t1_odds),
            "team2_implied_prob": get_implied_probability(t2_odds),
            "source": bm.get("title", "The Odds API"),
        })

    _cache[format_type] = {"data": results, "fetched_at": time.time()}
    return results


def get_mock_odds(team1: str, team2: str) -> dict:
    """Return mock odds when Odds API key is not set."""
    import random
    random.seed(hash(team1 + team2) % 1000)
    t1_odds = round(random.uniform(1.6, 2.8), 2)
    t2_odds = round(random.uniform(1.6, 2.8), 2)
    return {
        "team1_odds": t1_odds,
        "team2_odds": t2_odds,
        "team1_implied_prob": get_implied_probability(t1_odds),
        "team2_implied_prob": get_implied_probability(t2_odds),
        "source": "Mock (no API key)",
    }


def match_odds_to_prediction(
    odds_list: list[dict],
    team1: str,
    team2: str,
) -> Optional[dict]:
    """Find odds for a specific match from the fetched odds list."""
    for entry in odds_list:
        t1 = entry["team1"]
        t2 = entry["team2"]
        if (t1 == team1 and t2 == team2) or (t1 == team2 and t2 == team1):
            # Re-orient so team1/team2 match the prediction
            if t1 == team1:
                return entry
            else:
                return {
                    **entry,
                    "team1": team1,
                    "team2": team2,
                    "team1_odds": entry["team2_odds"],
                    "team2_odds": entry["team1_odds"],
                    "team1_implied_prob": entry["team2_implied_prob"],
                    "team2_implied_prob": entry["team1_implied_prob"],
                }
    return None
