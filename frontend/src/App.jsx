import Header from "./components/Header.jsx";
import Dashboard from "./components/Dashboard.jsx";

export default function App() {
  return (
    <div className="min-h-screen bg-gray-950">
      <Header />
      <Dashboard />
      <footer className="text-center text-xs text-gray-700 py-8">
        CrickEdge — predictions are for informational purposes only. Bet responsibly.
      </footer>
    </div>
  );
}
