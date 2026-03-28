const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

export async function fetchMatches(format) {
  const res = await fetch(`${API_URL}/matches?format=${format}`);
  if (!res.ok) throw new Error("Backend unavailable");
  return res.json();
}

export async function fetchPrediction(team1, team2, venue, format, tossWinner, tossDecision) {
  const params = new URLSearchParams({ team1, team2, venue, format });
  if (tossWinner) params.append("toss_winner", tossWinner);
  if (tossDecision) params.append("toss_decision", tossDecision);
  const res = await fetch(`${API_URL}/predict?${params}`);
  if (!res.ok) throw new Error("Prediction failed");
  return res.json();
}

export async function fetchOdds(format) {
  const res = await fetch(`${API_URL}/odds?format=${format}`);
  if (!res.ok) throw new Error("Odds unavailable");
  return res.json();
}

export async function checkHealth() {
  const res = await fetch(`${API_URL}/health`);
  return res.ok;
}
