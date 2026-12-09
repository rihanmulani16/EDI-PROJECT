/** Account drawer — privacy-aware per-bank profile. Shows the redaction
 *  notice whenever SHAP attribution is withheld. */
import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { Link } from "react-router-dom";
import { api, bankColor, formatDuration, formatINR, shortToken } from "../lib/api";
import { useConsoleStore } from "../store/useConsoleStore";

export default function AccountDrawer() {
  const { accountDrawerToken, openDrawer, lensBank } = useConsoleStore();
  const token = accountDrawerToken;

  const { data, isLoading } = useQuery({
    queryKey: ["account", token, lensBank],
    queryFn: () => api.account(token!, lensBank ?? undefined),
    enabled: !!token,
  });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") openDrawer(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [openDrawer]);

  if (!token) return null;

  return (
    <aside className="account-drawer p-5" data-testid="account-drawer" aria-label={`Account ${shortToken(token)}`}>
      <div className="flex items-start gap-2">
        <div>
          <h3 className="font-news text-lg">Account {shortToken(token)}</h3>
          {data && (
            <div className="flex gap-2 mt-1">
              <span className="chip">
                <span className="bank-dot" style={{ background: bankColor(data.bank_id) }} />
                Bank {data.bank_id}
              </span>
              <span className="chip">{data.role?.replaceAll("_", " ") ?? "unknown role"}</span>
              <span className="chip tnum">risk {Math.round(data.global_score * 100)}/100</span>
            </div>
          )}
        </div>
        <button className="btn ml-auto" onClick={() => openDrawer(null)} aria-label="Close account drawer">
          Close
        </button>
      </div>

      {isLoading && (
        <div className="mt-4">
          <div className="skeleton" style={{ height: 12, width: "70%" }} />
          <div className="skeleton" style={{ height: 12, width: "90%", marginTop: 8 }} />
          <div className="skeleton" style={{ height: 120, marginTop: 12 }} />
        </div>
      )}

      {data && (
        <>
          {data.privacy_redacted && (
            <div
              className="data-surface p-3 mt-4 text-xs"
              style={{ borderColor: "var(--caution)" }}
              data-testid="privacy-notice"
            >
              {data.privacy_notice}
            </div>
          )}

          <div className="grid grid-cols-2 gap-3 mt-4 text-sm">
            <div className="data-surface p-3">
              <div className="text-xs text-ink-soft">Total in</div>
              <div className="tnum">{formatINR(data.total_in_paise)}</div>
            </div>
            <div className="data-surface p-3">
              <div className="text-xs text-ink-soft">Total out</div>
              <div className="tnum">{formatINR(data.total_out_paise)}</div>
            </div>
            <div className="data-surface p-3">
              <div className="text-xs text-ink-soft">First seen</div>
              <div className="tnum">{data.first_ts.replace("T", " ").replace("Z", " UTC")}</div>
            </div>
            <div className="data-surface p-3">
              <div className="text-xs text-ink-soft">Last seen</div>
              <div className="tnum">{data.last_ts.replace("T", " ").replace("Z", " UTC")}</div>
            </div>
          </div>

          <h4 className="text-sm font-medium mt-4 mb-2">SHAP local explanation</h4>
          {data.privacy_redacted ? (
            <p className="text-xs text-ink-soft" data-testid="shap-withheld">
              Attribution is withheld under cross-bank privacy policy. The owning bank (Bank {data.bank_id}) sees the
              full breakdown.
            </p>
          ) : (
            <ul className="flex flex-col gap-1">
              {(data.shap_attribution ?? []).map((s) => (
                <li key={s.feature} className="flex items-center gap-2 text-xs">
                  <span style={{ width: 130 }}>{s.feature.replaceAll("_", " ")}</span>
                  <span
                    style={{
                      height: 8,
                      width: `${Math.abs(s.shap_value) * 160}px`,
                      background: s.shap_value >= 0 ? "var(--alert)" : "var(--safe)",
                      borderRadius: 2,
                    }}
                    title={`SHAP ${s.shap_value.toFixed(3)} on value ${s.value}`}
                  />
                  <span className="tnum text-ink-soft">{s.shap_value.toFixed(3)}</span>
                </li>
              ))}
            </ul>
          )}

          <h4 className="text-sm font-medium mt-4 mb-2">Federation badges</h4>
          <div className="flex flex-wrap gap-1">
            {data.federation_badges.map((b) => (
              <span key={b} className="chip">
                {b.replaceAll("_", " ")}
              </span>
            ))}
          </div>

          <h4 className="text-sm font-medium mt-4 mb-2">Counterparties</h4>
          <ul className="flex flex-col gap-1 text-xs">
            {data.counterparties.map((c: any, i: number) =>
              typeof c === "string" ? (
                <li key={i}>
                  <Link to={`/accounts/${c}`} onClick={() => openDrawer(c)} className="underline">
                    {shortToken(c)}
                  </Link>
                </li>
              ) : (
                <li key={c.stub_id} className="flex items-center gap-2">
                  <span className="mono-token">{c.stub_id}</span>
                  <span className="text-ink-soft">redacted stub · bank {c.bank_id}</span>
                </li>
              ),
            )}
          </ul>

          {data.role === "cash_out" && (
            <p className="text-xs mt-3" style={{ color: "var(--alert)" }}>
              Terminal cash-out role: funds left the ring here.
            </p>
          )}
          <div className="mt-4 text-xs text-ink-soft tnum">
            Median dwell across ring edges: {formatDuration(data.node_features.median_dwell_sec_norm * 86400)}
          </div>
        </>
      )}
    </aside>
  );
}
