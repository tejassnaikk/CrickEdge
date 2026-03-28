export default function Header() {
  return (
    <header className="border-b border-gray-800 bg-gray-900/80 backdrop-blur-sm sticky top-0 z-10">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4 flex items-center gap-3">
        <span className="text-2xl">🏏</span>
        <div>
          <h1 className="text-xl font-bold text-pitch-500 leading-none tracking-tight">
            CrickEdge
          </h1>
          <p className="text-xs text-gray-400 mt-0.5">ML-powered cricket predictions</p>
        </div>
        <div className="ml-auto flex items-center gap-2">
          <span className="hidden sm:inline-flex items-center gap-1.5 text-xs text-gray-500 bg-gray-800 px-2.5 py-1 rounded-full">
            <span className="w-1.5 h-1.5 rounded-full bg-pitch-500 animate-pulse" />
            Live Predictions
          </span>
        </div>
      </div>
    </header>
  );
}
