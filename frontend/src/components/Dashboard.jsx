import { useEffect, useState } from "react";
import { fetchMatches } from "../api.js";
import MatchCard from "./MatchCard.jsx";

const FORMATS = [
  { key: "ipl", label: "IPL", icon: "🏏" },
  { key: "t20i", label: "T20I", icon: "🌍" },
  { key: "odi", label: "ODI", icon: "🏆" },
];

function Skeleton() {
  return (
    <div className="bg-gray-900 border border-gray-800 rounded-2xl p-5 animate-pulse">
      <div className="h-3 bg-gray-800 rounded w-1/3 mb-3" />
      <div className="h-5 bg-gray-800 rounded w-3/4 mb-2" />
      <div className="h-3 bg-gray-800 rounded w-1/2 mb-6" />
      <div className="h-10 bg-gray-800 rounded-xl mb-4" />
      <div className="h-2.5 bg-gray-800 rounded-full mb-4" />
      <div className="space-y-2">
        <div className="h-3 bg-gray-800 rounded w-full" />
        <div className="h-3 bg-gray-800 rounded w-5/6" />
        <div className="h-3 bg-gray-800 rounded w-4/6" />
      </div>
    </div>
  );
}

export default function Dashboard() {
  const [activeFormat, setActiveFormat] = useState("ipl");
  const [matches, setMatches] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setMatches([]);

    fetchMatches(activeFormat)
      .then((data) => {
        if (!cancelled) {
          setMatches(data.matches || []);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message);
          setLoading(false);
        }
      });

    return () => { cancelled = true; };
  }, [activeFormat]);

  return (
    <main className="max-w-7xl mx-auto px-4 sm:px-6 py-8">
      {/* Format tabs */}
      <div className="flex gap-2 mb-8">
        {FORMATS.map(({ key, label, icon }) => (
          <button
            key={key}
            onClick={() => setActiveFormat(key)}
            className={`flex items-center gap-2 px-5 py-2 rounded-full text-sm font-medium transition-all duration-200 ${
              activeFormat === key
                ? "bg-pitch-600 text-white shadow-lg shadow-pitch-900/40"
                : "bg-gray-800 text-gray-400 hover:bg-gray-700 hover:text-gray-200"
            }`}
          >
            <span>{icon}</span>
            {label}
          </button>
        ))}
      </div>

      {/* Content */}
      {error ? (
        <div className="flex flex-col items-center justify-center py-24 text-center">
          <div className="text-4xl mb-4">🔌</div>
          <h2 className="text-lg font-semibold text-gray-300 mb-2">Backend is sleeping</h2>
          <p className="text-sm text-gray-500 max-w-sm">
            Start your EC2 instance, then refresh. If running locally, run{" "}
            <code className="text-pitch-400 font-mono text-xs bg-gray-800 px-1.5 py-0.5 rounded">
              uvicorn main:app --reload
            </code>{" "}
            in the backend directory.
          </p>
        </div>
      ) : loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {[1, 2, 3].map((n) => <Skeleton key={n} />)}
        </div>
      ) : matches.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-24 text-center">
          <div className="text-4xl mb-4">📭</div>
          <h2 className="text-lg font-semibold text-gray-300 mb-2">No upcoming matches</h2>
          <p className="text-sm text-gray-500">Check back soon for {activeFormat.toUpperCase()} predictions.</p>
        </div>
      ) : (
        <>
          <div className="flex items-center justify-between mb-5">
            <h2 className="text-sm text-gray-400">
              {matches.length} upcoming {activeFormat.toUpperCase()} match{matches.length !== 1 ? "es" : ""}
            </h2>
            <div className="flex items-center gap-2 text-xs text-gray-600">
              <span className="w-2 h-2 rounded-full bg-pitch-600" />
              Model prediction
              <span className="w-2 h-2 rounded-full bg-amber-400 ml-2" />
              Value bet
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
            {matches.map((match) => (
              <MatchCard key={match.id} match={match} />
            ))}
          </div>
        </>
      )}
    </main>
  );
}
