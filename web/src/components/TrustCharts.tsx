/** Four D3 evaluation charts + per-bank uplift table on the Trust page. */
import * as d3 from "d3";
import { useEffect, useRef } from "react";
import type { EvaluationMetrics } from "../lib/api";
import { COLORS } from "../lib/tokens";

function useSvg(width: number, height: number) {
  const ref = useRef<SVGSVGElement | null>(null);
  useEffect(() => {
    d3.select(ref.current!).selectAll("*").remove();
  });
  return ref;
}

function ChartFrame({ title, note, children }: { title: string; note: string; children: React.ReactNode }) {
  return (
    <div className="data-surface tilt p-4">
      <h3 className="text-sm font-medium">{title}</h3>
      <p className="text-xs text-ink-soft mb-2">{note}</p>
      {children}
    </div>
  );
}

const ARM_COLORS: Record<string, string> = {
  A_isolated: COLORS.inkSoft,
  B_fedavg: COLORS.banks.A,
  C_fraudmesh_robust_dp: COLORS.safe,
};

/** 1 — grouped bars: ring recall by banks spanned, per arm */
export function ThreeArmChart({ metrics }: { metrics: EvaluationMetrics }) {
  const ref = useSvg(460, 280);
  useEffect(() => {
    const svg = d3.select(ref.current!);
    svg.selectAll("*").remove();
    const width = 460,
      height = 280,
      margin = { top: 16, right: 12, bottom: 40, left: 40 };
    const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);
    const innerW = width - margin.left - margin.right;
    const innerH = height - margin.top - margin.bottom;

    const arms = metrics.three_arm.arms;
    const spans = ["1", "2", "3+"] as const;
    const x0 = d3.scaleBand().domain(spans as unknown as string[]).range([0, innerW]).padding(0.18);
    const x1 = d3
      .scaleBand()
      .domain(arms.map((a) => a.arm))
      .range([0, x0.bandwidth()])
      .padding(0.08);
    const y = d3.scaleLinear().domain([0, 1]).range([innerH, 0]);

    g.append("g").attr("transform", `translate(0,${innerH})`).call(d3.axisBottom(x0).tickFormat((d) => `${d} banks`));
    g.append("g").call(d3.axisLeft(y).ticks(5));

    arms.forEach((arm) => {
      spans.forEach((span) => {
        const stat = arm.ring_recall.by_banks_spanned[span];
        const bar = g
          .append("rect")
          .attr("x", x0(span)! + x1(arm.arm)!)
          .attr("width", x1.bandwidth())
          .attr("y", y(stat.mean))
          .attr("height", innerH - y(stat.mean))
          .attr("fill", ARM_COLORS[arm.arm] ?? COLORS.ink)
          .attr("aria-label", `${arm.arm} recall ${stat.mean.toFixed(2)} at ${span} banks`);
        bar.append("title").text(`${arm.arm}: recall ${stat.mean.toFixed(2)} ± ${stat.std.toFixed(2)}`);
        // error bars
        const cx = x0(span)! + x1(arm.arm)! + x1.bandwidth() / 2;
        g.append("line")
          .attr("x1", cx)
          .attr("x2", cx)
          .attr("y1", y(stat.mean - stat.std))
          .attr("y2", y(stat.mean + stat.std))
          .attr("stroke", COLORS.ink)
          .attr("stroke-width", 1);
      });
    });

    // legend
    const legend = svg.append("g").attr("transform", `translate(${margin.left},${height - 14})`);
    arms.forEach((arm, i) => {
      const lg = legend.append("g").attr("transform", `translate(${i * 150},0)`);
      lg.append("rect").attr("width", 10).attr("height", 10).attr("fill", ARM_COLORS[arm.arm] ?? COLORS.ink);
      lg.append("text")
        .attr("x", 14)
        .attr("y", 9)
        .attr("font-size", 10)
        .attr("fill", COLORS.ink)
        .text(`${arm.arm.replaceAll("_", " ")} (AUROC ${arm.auroc.mean.toFixed(3)})`);
    });
  }, [metrics]);
  return (
    <ChartFrame
      title="Three-arm experiment: ring recall by banks spanned"
      note="Isolated banks collapse on 3+ bank rings; FedAvg gains breadth; FraudMesh (FedTrimmedAvg + Two-Tier DP) holds recall where it matters."
    >
      <svg ref={ref} width={460} height={280} role="img" aria-label="Grouped bar chart of ring recall by banks spanned per arm" />
    </ChartFrame>
  );
}

/** 2 — privacy tradeoff lines */
export function PrivacyTradeoffChart({ metrics }: { metrics: EvaluationMetrics }) {
  const ref = useSvg(460, 280);
  useEffect(() => {
    const svg = d3.select(ref.current!);
    svg.selectAll("*").remove();
    const width = 460,
      height = 280,
      margin = { top: 16, right: 20, bottom: 40, left: 44 };
    const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);
    const innerW = width - margin.left - margin.right;
    const innerH = height - margin.top - margin.bottom;

    const data = metrics.privacy_tradeoff.map((d) => ({
      eps: typeof d.epsilon === "number" ? d.epsilon : 16,
      label: String(d.epsilon),
      auroc: d.auroc.mean,
      recall: d.ring_recall_overall.mean,
    }));

    const x = d3.scaleLog().domain([0.9, 18]).range([0, innerW]);
    const y = d3.scaleLinear().domain([0.5, 1]).range([innerH, 0]);

    g.append("g")
      .attr("transform", `translate(0,${innerH})`)
      .call(
        d3
          .axisBottom(x)
          .tickValues([1, 2, 4, 8, 16])
          .tickFormat((d) => (d === 16 ? "inf" : String(d))),
      );
    g.append("g").call(d3.axisLeft(y).ticks(5));

    const series: { key: "auroc" | "recall"; color: string; name: string }[] = [
      { key: "auroc", color: COLORS.banks.A, name: "AUROC" },
      { key: "recall", color: COLORS.caution, name: "Ring recall" },
    ];
    series.forEach((s) => {
      const line = d3
        .line<(typeof data)[number]>()
        .x((d) => x(d.eps))
        .y((d) => y(d[s.key]));
      g.append("path").datum(data).attr("fill", "none").attr("stroke", s.color).attr("stroke-width", 2).attr("d", line);
      g.selectAll(`circle.${s.key}`)
        .data(data)
        .join("circle")
        .attr("cx", (d) => x(d.eps))
        .attr("cy", (d) => y(d[s.key]))
        .attr("r", 3.5)
        .attr("fill", s.color)
        .append("title")
        .text((d) => `${s.name} at ε=${d.label}: ${d[s.key].toFixed(3)}`);
    });

    svg
      .append("text")
      .attr("x", width / 2)
      .attr("y", height - 8)
      .attr("text-anchor", "middle")
      .attr("font-size", 10)
      .attr("fill", COLORS.inkSoft)
      .text("Privacy budget ε (log scale) → more privacy on the left");
  }, [metrics]);
  return (
    <ChartFrame
      title="Privacy–utility tradeoff"
      note="Two-Tier DP sweep over ε ∈ {1, 2, 4, 8, inf}. Utility degrades gracefully; the recommended operating point is ε = 4."
    >
      <svg ref={ref} width={460} height={280} role="img" aria-label="Line chart of AUROC and ring recall against privacy budget epsilon" />
    </ChartFrame>
  );
}

/** 3 — poisoning attack success over rounds */
export function PoisoningChart({ metrics }: { metrics: EvaluationMetrics }) {
  const ref = useSvg(460, 280);
  useEffect(() => {
    const svg = d3.select(ref.current!);
    svg.selectAll("*").remove();
    const width = 460,
      height = 280,
      margin = { top: 16, right: 16, bottom: 40, left: 44 };
    const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);
    const innerW = width - margin.left - margin.right;
    const innerH = height - margin.top - margin.bottom;

    const attack = metrics.poisoning.attacks[0];
    const x = d3.scaleLinear().domain([1, 12]).range([0, innerW]);
    const y = d3.scaleLinear().domain([0, 1]).range([innerH, 0]);
    g.append("g").attr("transform", `translate(0,${innerH})`).call(d3.axisBottom(x).ticks(6));
    g.append("g").call(d3.axisLeft(y).ticks(5));

    const aggColors: Record<string, string> = { fedavg: COLORS.alert, fed_trimmed_avg: COLORS.safe };
    attack.curves.forEach((curve) => {
      const line = d3
        .line<(typeof curve.by_round)[number]>()
        .x((d) => x(d.round))
        .y((d) => y(d.attack_success_rate));
      g.append("path")
        .datum(curve.by_round)
        .attr("fill", "none")
        .attr("stroke", aggColors[curve.aggregation] ?? COLORS.ink)
        .attr("stroke-width", 2)
        .attr("d", line);
      g.selectAll(`circle.${curve.aggregation}`)
        .data(curve.by_round)
        .join("circle")
        .attr("cx", (d) => x(d.round))
        .attr("cy", (d) => y(d.attack_success_rate))
        .attr("r", 3.5)
        .attr("fill", aggColors[curve.aggregation] ?? COLORS.ink)
        .append("title")
        .text((d) => `${curve.aggregation} round ${d.round}: ASR ${d.attack_success_rate}, AUROC ${d.auroc}`);
    });

    // direct labels instead of a legend card
    attack.curves.forEach((curve) => {
      const last = curve.by_round[curve.by_round.length - 1];
      g.append("text")
        .attr("x", x(last.round) - 4)
        .attr("y", y(last.attack_success_rate) - 10)
        .attr("text-anchor", "end")
        .attr("font-size", 10)
        .attr("fill", aggColors[curve.aggregation] ?? COLORS.ink)
        .text(curve.aggregation.replaceAll("_", " "));
    });

    svg
      .append("text")
      .attr("x", width / 2)
      .attr("y", height - 8)
      .attr("text-anchor", "middle")
      .attr("font-size", 10)
      .attr("fill", COLORS.inkSoft)
      .text(`${attack.attack.replaceAll("_", " ")} poisoning from Bank ${metrics.poisoning.compromised_bank} — attack success rate`);
  }, [metrics]);
  return (
    <ChartFrame
      title="Poisoning resilience"
      note="One compromised bank poisons its local updates. FedAvg folds under the attack; FedTrimmedAvg trims the malicious updates and holds."
    >
      <svg ref={ref} width={460} height={280} role="img" aria-label="Line chart of attack success rate over federated rounds" />
    </ChartFrame>
  );
}

/** 4 — discovery quality bars with Louvain ablation */
export function DiscoveryQualityChart({ metrics }: { metrics: EvaluationMetrics }) {
  const ref = useSvg(460, 240);
  useEffect(() => {
    const svg = d3.select(ref.current!);
    svg.selectAll("*").remove();
    const width = 460,
      height = 240,
      margin = { top: 16, right: 12, bottom: 40, left: 44 };
    const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);
    const innerW = width - margin.left - margin.right;
    const innerH = height - margin.top - margin.bottom;

    const dq = metrics.discovery_quality;
    const rows = [
      { metric: "precision", full: dq.ring_precision, ablated: dq.louvain_ablation.ring_precision },
      { metric: "recall", full: dq.ring_recall, ablated: dq.louvain_ablation.ring_recall },
      { metric: "f1", full: dq.ring_f1, ablated: dq.louvain_ablation.ring_f1 },
      { metric: "member purity", full: dq.member_purity, ablated: dq.louvain_ablation.member_purity },
    ];
    const x0 = d3
      .scaleBand()
      .domain(rows.map((r) => r.metric))
      .range([0, innerW])
      .padding(0.2);
    const x1 = d3.scaleBand().domain(["full", "ablated"]).range([0, x0.bandwidth()]).padding(0.1);
    const y = d3.scaleLinear().domain([0, 1]).range([innerH, 0]);

    g.append("g").attr("transform", `translate(0,${innerH})`).call(d3.axisBottom(x0));
    g.append("g").call(d3.axisLeft(y).ticks(5));

    rows.forEach((r) => {
      (["full", "ablated"] as const).forEach((variant) => {
        const value = variant === "full" ? r.full : r.ablated;
        g.append("rect")
          .attr("x", x0(r.metric)! + x1(variant)!)
          .attr("width", x1.bandwidth())
          .attr("y", y(value))
          .attr("height", innerH - y(value))
          .attr("fill", variant === "full" ? COLORS.safe : COLORS.rule)
          .append("title")
          .text(`${r.metric} ${variant}: ${value.toFixed(2)}`);
      });
    });

    const legend = svg.append("g").attr("transform", `translate(${margin.left},${height - 12})`);
    [
      { label: "with Louvain subdivision", color: COLORS.safe },
      { label: "without (ablation)", color: COLORS.rule },
    ].forEach((item, i) => {
      const lg = legend.append("g").attr("transform", `translate(${i * 200},0)`);
      lg.append("rect").attr("width", 10).attr("height", 10).attr("fill", item.color);
      lg.append("text").attr("x", 14).attr("y", 9).attr("font-size", 10).attr("fill", COLORS.ink).text(item.label);
    });
  }, [metrics]);
  return (
    <ChartFrame
      title="Ring discovery quality"
      note="Flow-pattern ring discovery with Louvain subdivision vs the ablated version — the subdivision recovers precision and member purity on large clusters."
    >
      <svg ref={ref} width={460} height={240} role="img" aria-label="Bar chart of discovery precision, recall, F1 and purity with Louvain ablation" />
    </ChartFrame>
  );
}

export function PerBankUpliftTable({ metrics }: { metrics: EvaluationMetrics }) {
  return (
    <div className="data-surface p-4">
      <h3 className="text-sm font-medium">Per-bank uplift</h3>
      <p className="text-xs text-ink-soft mb-2">
        Federated vs isolated AUROC per participating bank. Smallest banks gain the most from cross-bank signals.
      </p>
      <table className="queue-table">
        <thead>
          <tr>
            <th>Bank</th>
            <th>Accounts</th>
            <th>Fraud rate</th>
            <th>Isolated AUROC</th>
            <th>Federated AUROC</th>
            <th>Uplift</th>
          </tr>
        </thead>
        <tbody>
          {metrics.per_bank_uplift.map((b) => (
            <tr key={b.bank_id}>
              <td>
                <span className="bank-dot" style={{ background: `var(--bank-${b.bank_id})` }} /> {b.bank_name} · Bank{" "}
                {b.bank_id}
              </td>
              <td className="tnum">{b.accounts.toLocaleString("en-IN")}</td>
              <td className="tnum">{(b.fraud_rate * 100).toFixed(2)}%</td>
              <td className="tnum">{b.isolated_auroc.mean.toFixed(3)}</td>
              <td className="tnum">{b.federated_auroc.mean.toFixed(3)}</td>
              <td className="tnum" style={{ color: "var(--safe)" }}>
                +{(b.uplift.mean * 100).toFixed(1)} pts
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
