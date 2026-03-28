export default function ValueBadge({ valueBet }) {
  if (!valueBet) return null;

  const edgePct = valueBet.edge != null ? (valueBet.edge * 100).toFixed(1) : null;

  if (valueBet.is_value && edgePct !== null) {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold bg-amber-400/20 text-amber-300 border border-amber-400/30">
        <span>VALUE BET</span>
        <span className="text-amber-200">+{edgePct}%</span>
      </span>
    );
  }

  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs text-gray-500 bg-gray-800 border border-gray-700">
      No edge
    </span>
  );
}
