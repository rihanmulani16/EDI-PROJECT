/** ShapBars — diverging horizontal bars for SHAP feature attributions.
 *  Positive values push the account toward fraud (red); negative values push
 *  away (green). Values are printed exactly as returned by the API. */

export interface ShapRow {
  feature: string;
  value: number;
  shap_value: number;
}

export default function ShapBars({
  rows,
  title = "SHAP feature attribution",
}: {
  rows: ShapRow[];
  title?: string;
}) {
  const sorted = [...rows].sort((a, b) => Math.abs(b.shap_value) - Math.abs(a.shap_value));
  const max = Math.max(...sorted.map((r) => Math.abs(r.shap_value)), 0.01);

  return (
    <div data-testid="shap-bars">
      <h3 className="text-sm font-medium mb-3">{title}</h3>
      <ul className="flex flex-col gap-2.5">
        {sorted.map((r) => {
          const positive = r.shap_value >= 0;
          const color = positive ? "var(--alert)" : "var(--safe)";
          const widthPct = (Math.abs(r.shap_value) / max) * 100;
          return (
            <li key={r.feature} className="flex items-center gap-3">
              <span
                className="mono-token text-xs text-right"
                style={{ width: "150px", color: "var(--ink)", overflow: "hidden", textOverflow: "ellipsis" }}
                title={r.feature}
              >
                {r.feature}
              </span>
              <div style={{ width: "46%" }} className="flex justify-end">
                {!positive && (
                  <div
                    style={{
                      width: `${widthPct}%`,
                      height: "16px",
                      background: `color-mix(in srgb, ${color} 22%, transparent)`,
                      border: `1px solid ${color}`,
                      borderRadius: "2px",
                    }}
                    title={`${r.shap_value}`}
                  />
                )}
              </div>
              <div style={{ width: "2px", height: "18px", background: "var(--rule)" }} aria-hidden />
              <div style={{ width: "46%" }}>
                {positive && (
                  <div
                    style={{
                      width: `${widthPct}%`,
                      height: "16px",
                      background: `color-mix(in srgb, ${color} 22%, transparent)`,
                      border: `1px solid ${color}`,
                      borderRadius: "2px",
                    }}
                    title={`+${r.shap_value}`}
                  />
                )}
              </div>
              <span className="tnum text-xs" style={{ width: "58px", color }}>
                {positive ? "+" : ""}
                {r.shap_value.toFixed(2)}
              </span>
              <span className="tnum text-xs" style={{ color: "var(--ink-soft)", width: "58px" }}>
                v={r.value}
              </span>
            </li>
          );
        })}
      </ul>
      <div className="flex justify-between text-xs mt-2" style={{ color: "var(--ink-soft)" }}>
        <span>← evidence against fraud</span>
        <span>evidence toward fraud →</span>
      </div>
    </div>
  );
}
