import { NavLink, Route, Routes } from "react-router-dom";
import AccountPage from "./pages/AccountPage";
import CasesPage from "./pages/CasesPage";
import RingCaseView from "./pages/RingCaseView";
import RingQueue from "./pages/RingQueue";
import SimulatePage from "./pages/SimulatePage";
import TrustPage from "./pages/TrustPage";

const navCls = ({ isActive }: { isActive: boolean }) =>
  `px-3 py-2 rounded-ctl text-sm ${isActive ? "bg-ink text-surface" : "text-ink hover:bg-surface"}`;

export default function App() {
  return (
    <div className="min-h-full">
      <header
        style={{ borderBottom: "var(--hairline)" }}
        className="px-6 py-3 flex items-center gap-6 bg-surface sticky top-0 z-50"
      >
        <div className="flex items-baseline gap-3">
          <span className="font-news text-xl">FraudMesh</span>
          <span className="text-xs text-ink-soft">cross-bank mule ring triage</span>
        </div>
        <nav className="flex items-center gap-1">
          <NavLink to="/" end className={navCls}>
            Ring queue
          </NavLink>
          <NavLink to="/cases" className={navCls}>
            Cases
          </NavLink>
          <NavLink to="/trust" className={navCls}>
            Trust and evaluation
          </NavLink>
          <NavLink to="/simulate" className={navCls}>
            Simulate
          </NavLink>
        </nav>
        <div className="ml-auto text-xs text-ink-soft tnum">Federated across SBI, HDFC, ICICI, PNB</div>
      </header>
      <main className="p-6" style={{ padding: "var(--pad-outer)" }}>
        <Routes>
          <Route path="/" element={<RingQueue />} />
          <Route path="/rings/:ringId" element={<RingCaseView />} />
          <Route path="/accounts/:accountId" element={<AccountPage />} />
          <Route path="/cases" element={<CasesPage />} />
          <Route path="/trust" element={<TrustPage />} />
          <Route path="/simulate" element={<SimulatePage />} />
        </Routes>
      </main>
    </div>
  );
}
