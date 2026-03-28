import ValueBadge from "./ValueBadge.jsx";

function ProbBar({ team1, team2, team1Prob, team2Prob, winner }) {
  const t1Pct = Math.round(team1Prob * 100);
  const t2Pct = Math.round(team2Prob * 100);

  return (
    <div className="mt-4">
      <div className="flex justify-between text-xs text-gray-400 mb-1">
        <span className={winner === team1 ? "text-pitch-400 font-semibold" : ""}>{team1}</span>
        <span className={winner === team2 ? "text-pitch-400 font-semibold" : ""}>{team2}</span>
      </div>
      <div className="flex h-2.5 rounded-full overflow-hidden bg-gray-800">
        <div
          className="bg-pitch-500 transition-all duration-700"
          style={{ width: `${t1Pct}%` }}
        />
        <div
          className="bg-red-500/70 transition-all duration-700"
          style={{ width: `${t2Pct}%` }}
        />
      </div>
      <div className="flex justify-between text-xs mt-1">
        <span className="text-pitch-400 font-medium">{t1Pct}%</span>
        <span className="text-red-400 font-medium">{t2Pct}%</span>
      </div>
    </div>
  );
}

function OddsRow({ odds }) {
  if (!odds) return null;
  return (
    <div className="mt-3 flex gap-3 text-xs">
      <div className="flex-1 bg-gray-800/60 rounded-lg px-3 py-2 text-center">
        <div className="text-gray-400 mb-0.5">Odds</div>
        <div className="font-semibold text-gray-200">{odds.team1_odds?.toFixed(2)}</div>
        <div className="text-gray-500 text-[10px]">{(odds.team1_implied_prob * 100).toFixed(0)}% implied</div>
      </div>
      <div className="flex items-center text-gray-600 text-[10px]">vs</div>
      <div className="flex-1 bg-gray-800/60 rounded-lg px-3 py-2 text-center">
        <div className="text-gray-400 mb-0.5">Odds</div>
        <div className="font-semibold text-gray-200">{odds.team2_odds?.toFixed(2)}</div>
        <div className="text-gray-500 text-[10px]">{(odds.team2_implied_prob * 100).toFixed(0)}% implied</div>
      </div>
    </div>
  );
}

export default function MatchCard({ match }) {
  const { team1, team2, venue, date, prediction, odds, value_bet } = match;
  const { predicted_winner, team1_win_prob, team2_win_prob, reasons } = prediction;

  const formattedDate = new Date(date).toLocaleDateString("en-GB", {
    weekday: "short", day: "numeric", month: "short",
  });

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-2xl p-5 hover:border-pitch-700/50 transition-colors duration-200 flex flex-col gap-4">
      {/* Header */}
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="text-xs text-gray-500 mb-1">{formattedDate}</div>
          <h3 className="text-sm font-bold text-gray-100 leading-snug">
            {team1}
            <span className="text-gray-500 font-normal"> vs </span>
            {team2}
          </h3>
          <div className="text-xs text-gray-500 mt-0.5 truncate">{venue}</div>
        </div>
        <ValueBadge valueBet={value_bet} />
      </div>

      {/* Winner call */}
      <div className="bg-pitch-600/10 border border-pitch-600/20 rounded-xl px-4 py-3 text-center">
        <div className="text-[10px] text-pitch-400 uppercase tracking-widest mb-1">Predicted Winner</div>
        <div className="text-base font-bold text-pitch-300">{predicted_winner}</div>
      </div>

      {/* Probability bar */}
      <ProbBar
        team1={team1}
        team2={team2}
        team1Prob={team1_win_prob}
        team2Prob={team2_win_prob}
        winner={predicted_winner}
      />

      {/* Reasons */}
      {reasons && reasons.length > 0 && (
        <div className="space-y-1.5">
          <div className="text-[10px] text-gray-500 uppercase tracking-wider">Key Factors</div>
          {reasons.map((r, i) => (
            <div key={i} className="flex items-start gap-2 text-xs text-gray-300">
              <span className="text-pitch-500 mt-0.5 shrink-0">•</span>
              <span>{r.text}</span>
            </div>
          ))}
        </div>
      )}

      {/* Odds */}
      <OddsRow odds={odds} />

      {/* Value bet explanation */}
      {value_bet?.is_value && (
        <div className="text-xs text-amber-400/80 bg-amber-400/5 border border-amber-400/10 rounded-lg px-3 py-2 leading-relaxed">
          {value_bet.explanation}
        </div>
      )}
    </div>
  );
}
