import { NavLink, Route, Routes } from "react-router-dom";
import FxBackground from "./components/FxBackground";
import AccountPage from "./pages/AccountPage";
import CasesPage from "./pages/CasesPage";
import RingCaseView from "./pages/RingCaseView";
import RingQueue from "./pages/RingQueue";
import SimulatePage from "./pages/SimulatePage";
import TrustPage from "./pages/TrustPage";

const navCls = ({ isActive }: { isActive: boolean }) =>
  `px-3 py-2 rounded-ctl text-sm transition-all duration-150 ${
    isActive
      ? "bg-transparent text-white border border-[color:var(--neon-dim)] shadow-[0_0_18px_rgba(0,224,255,0.25)]"
      : "text-[color:var(--ink-soft)] hover:text-white hover:border hover:border-[color:var(--rule)]"
  }`;

export default function App() {
  return (
    <div className="fx-root">
      <FxBackground />
      <div className="fx-vignette" aria-hidden />
      <div className="fx-scanlines" aria-hidden />

      <div className="fx-layer">
        <header
          style={{ borderBottom: "1px solid var(--rule)", background: "rgba(8, 12, 20, 0.82)", backdropFilter: "blur(10px)" }}
          className="px-6 py-3 flex items-center gap-6 sticky top-0 z-50"
        >
          <div className="flex items-baseline gap-3">
            <span className="brand-word text-xl">FRAUDMESH</span>
            <span className="text-xs text-[color:var(--ink-soft)] mono-token">
              <span style={{ color: "var(--safe)" }}>$</span> federated-mule-grid
              <span className="term-cursor" />
            </span>
          </div>
          <nav className="flex items-center gap-1">
            <NavLink to="/" end className={navCls}>
              ring queue
            </NavLink>
            <NavLink to="/cases" className={navCls}>
              cases
            </NavLink>
            <NavLink to="/trust" className={navCls}>
              trust and evaluation
            </NavLink>
            <NavLink to="/simulate" className={navCls}>
              simulate
            </NavLink>
          </nav>
          <div className="ml-auto text-xs mono-token text-[color:var(--ink-soft)] tnum">
            <span style={{ color: "var(--safe)" }}>●</span> linked: SBI · HDFC · ICICI · PNB
          </div>
        </header>

        <main style={{ padding: "var(--pad-outer)" }}>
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
    </div>
  );
}
