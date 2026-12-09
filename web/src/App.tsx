import { NavLink, Route, Routes } from "react-router-dom";
import FxBackground from "./components/FxBackground";
import AccountPage from "./pages/AccountPage";
import CasesPage from "./pages/CasesPage";
import ExplainPage from "./pages/ExplainPage";
import HomePage from "./pages/HomePage";
import RingCaseView from "./pages/RingCaseView";
import RingQueue from "./pages/RingQueue";
import SimulatePage from "./pages/SimulatePage";
import TrustPage from "./pages/TrustPage";

const navCls = ({ isActive }: { isActive: boolean }) =>
  `px-3 py-2 rounded-ctl text-sm transition-all duration-150 ${
    isActive
      ? "bg-[color:var(--neon-soft)] text-[color:var(--neon)] border border-[color:var(--neon-dim)] font-medium"
      : "text-[color:var(--ink-soft)] hover:text-[color:var(--ink)] hover:bg-[color:var(--surface-2)]"
  }`;

export default function App() {
  return (
    <div className="fx-root">
      <FxBackground />
      <div className="fx-vignette" aria-hidden />
      <div className="fx-scanlines" aria-hidden />

      <div className="fx-layer">
        <header
          style={{ borderBottom: "1px solid var(--rule)", background: "rgba(255, 255, 255, 0.86)", backdropFilter: "blur(10px)" }}
          className="px-6 py-3 flex items-center gap-6 sticky top-0 z-50"
        >
          <div className="flex items-baseline gap-3">
            <NavLink to="/" className="brand-word text-xl">
              FRAUDMESH
            </NavLink>
            <span className="text-xs hidden lg:inline" style={{ color: "var(--ink-soft)" }}>
              <span className="mono-token" style={{ color: "var(--safe)" }}>$</span> federated-mule-grid
              <span className="term-cursor" />
            </span>
          </div>
          <nav className="flex items-center gap-1">
            <NavLink to="/" end className={navCls}>
              home
            </NavLink>
            <NavLink to="/rings" end className={navCls}>
              ring queue
            </NavLink>
            <NavLink to="/explain" className={navCls}>
              explainability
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
          <div className="ml-auto text-xs hidden xl:block" style={{ color: "var(--ink-soft)" }}>
            <span className="mono-token" style={{ color: "var(--safe)" }}>
              ●
            </span>{" "}
            linked: SBI · HDFC · ICICI · PNB
          </div>
        </header>

        <main style={{ padding: "var(--pad-outer)" }}>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/rings" element={<RingQueue />} />
            <Route path="/rings/:ringId" element={<RingCaseView />} />
            <Route path="/explain" element={<ExplainPage />} />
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
