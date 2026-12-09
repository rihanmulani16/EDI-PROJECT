/** D3 Money Trail — directed arcs sized by paise, dwell labels per node, time scrubber. */
import * as d3 from "d3";
import { useEffect, useMemo, useRef } from "react";
import type { RingEdge, RingMember } from "../lib/api";
import { formatDuration, formatINR, shortToken } from "../lib/api";
import { COLORS, bankHex } from "../lib/tokens";
import { useConsoleStore } from "../store/useConsoleStore";

interface Props {
  members: RingMember[];
  edges: RingEdge[];
  width?: number;
  height?: number;
}

export default function MoneyTrail({ members, edges, width = 920, height = 320 }: Props) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const { selectedNodeToken, selectedEdgeId, setNode, setEdge, timeScrubEpoch, setTimeScrub, highlightedReasonId } =
    useConsoleStore();

  const scrubBounds = useMemo(() => {
    const epochs = edges.map((e) => e.ts_epoch);
    return { min: Math.min(...epochs), max: Math.max(...epochs) };
  }, [edges]);

  useEffect(() => {
    const svg = d3.select(svgRef.current!);
    svg.selectAll("*").remove();

    const margin = { top: 42, right: 28, bottom: 28, left: 28 };
    const innerW = width - margin.left - margin.right;
    const innerH = height - margin.top - margin.bottom;

    const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);

    // x: first transaction timestamp; y: rank by first_ts so flows read left→right
    const ordered = [...members].sort((a, b) => Date.parse(a.first_ts) - Date.parse(b.first_ts));
    const x = d3
      .scaleTime()
      .domain([
        new Date(Math.min(...members.map((m) => Date.parse(m.first_ts))) - 120_000),
        new Date(Math.max(...members.map((m) => Date.parse(m.last_ts))) + 120_000),
      ])
      .range([0, innerW]);
    const y = d3.scalePoint().domain(ordered.map((m) => m.token)).range([0, innerH]).padding(0.5);
    const thickness = d3
      .scaleSqrt()
      .domain([0, d3.max(edges, (e) => e.amount_paise) ?? 1])
      .range([2, 16]);

    const pos = (token: string) => ({ x: x(new Date((ordered.find((m) => m.token === token) ?? ordered[0]).first_ts)), y: y(token) ?? 0 });

    const scrub = timeScrubEpoch ?? scrubBounds.max;
    const visibleEdges = edges.filter((e) => e.ts_epoch <= scrub);

    // arc paths — quadratic bezier through a control point above the chord
    g.selectAll("path.flow")
      .data(visibleEdges, (e: any) => e.edge_id)
      .join("path")
      .attr("class", "flow")
      .attr("fill", "none")
      .attr("stroke", (d: RingEdge) =>
        d.edge_id === selectedEdgeId ? COLORS.neon : d.is_suspicious ? COLORS.alert : COLORS.inkSoft,
      )
      .attr("stroke-opacity", (d: RingEdge) => {
        const relatesToSelection =
          !selectedNodeToken || d.token_u === selectedNodeToken || d.token_v === selectedNodeToken;
        const dimByReason = !!highlightedReasonId; // evidence highlight context
        return relatesToSelection ? (dimByReason ? 0.85 : 0.7) : 0.18;
      })
      .attr("stroke-width", (d: RingEdge) => thickness(d.amount_paise))
      .attr("d", (d: RingEdge) => {
        const a = pos(d.token_u);
        const b = pos(d.token_v);
        const midX = (a.x + b.x) / 2;
        const midY = Math.min(a.y, b.y) - 40;
        return `M${a.x},${a.y} Q${midX},${midY} ${b.x},${b.y}`;
      })
      .attr("aria-label", (d: RingEdge) => `${formatINR(d.amount_paise)} from ${shortToken(d.token_u)} to ${shortToken(d.token_v)}`)
      .style("cursor", "pointer")
      .on("mouseenter", function (_event: unknown, d: RingEdge) {
        d3.select(this).attr("stroke", COLORS.neon).attr("stroke-opacity", 1);
      })
      .on("mouseleave", function (_event: unknown, d: RingEdge) {
        d3.select(this)
          .attr("stroke", d.is_suspicious ? COLORS.alert : COLORS.inkSoft)
          .attr("stroke-opacity", 0.7);
      })
      .on("click", (_event: unknown, d: RingEdge) => {
        setEdge(d.edge_id);
        setNode(null);
      })
      .append("title")
      .text((d: RingEdge) => `${formatINR(d.amount_paise)} · ${d.channel} · ${d.ts_iso}`);

    // nodes
    const nodes = g
      .selectAll("g.node")
      .data(ordered)
      .join("g")
      .attr("class", "node")
      .attr("transform", (m: RingMember) => `translate(${pos(m.token).x},${pos(m.token).y})`)
      .style("cursor", "pointer")
      .on("click", (_e: unknown, m: RingMember) => setNode(m.token));

    nodes
      .append("circle")
      .attr("r", (m: RingMember) => 6 + Math.min(8, Math.sqrt(m.in_degree + m.out_degree)))
      .attr("fill", (m: RingMember) => bankHex(m.bank_id))
      .attr("stroke", (m: RingMember) => (m.token === selectedNodeToken ? COLORS.neon : COLORS.rule))
      .attr("stroke-width", (m: RingMember) => (m.token === selectedNodeToken ? 2.5 : 1.5));

    nodes
      .append("text")
      .attr("y", -14)
      .attr("text-anchor", "middle")
      .attr("font-size", 11)
      .attr("fill", COLORS.ink)
      .text((m: RingMember) => shortToken(m.token));

    nodes
      .append("text")
      .attr("y", 26)
      .attr("text-anchor", "middle")
      .attr("font-size", 10)
      .attr("fill", COLORS.inkSoft)
      .text((m: RingMember) => (m.median_dwell_sec > 0 ? `dwell ${formatDuration(m.median_dwell_sec)}` : "cash-out terminal"));

    // per-edge amount labels at arc midpoints
    g.selectAll("text.flow-label")
      .data(visibleEdges, (e: any) => e.edge_id)
      .join("text")
      .attr("class", "flow-label")
      .attr("font-size", 10)
      .attr("fill", COLORS.inkSoft)
      .attr("text-anchor", "middle")
      .attr("x", (d: RingEdge) => (pos(d.token_u).x + pos(d.token_v).x) / 2)
      .attr("y", (d: RingEdge) => (Math.min(pos(d.token_u).y, pos(d.token_v).y) + Math.max(pos(d.token_u).y, pos(d.token_v).y)) / 2 - 8)
      .text((d: RingEdge) => formatINR(d.amount_paise));
  }, [members, edges, width, height, selectedNodeToken, selectedEdgeId, timeScrubEpoch, highlightedReasonId, scrubBounds]);

  return (
    <div>
      <svg
        ref={svgRef}
        width={width}
        height={height}
        role="img"
        aria-label="Money trail: directed arcs sized by transfer amount between ring accounts"
        style={{
          background: "linear-gradient(170deg, rgba(13,20,32,0.9), rgba(8,12,20,0.9))",
          border: "var(--hairline)",
          borderRadius: 3,
          boxShadow: "0 12px 34px rgba(0,0,0,0.5), inset 0 1px 0 rgba(0,224,255,0.07)",
        }}
      />
      <div className="flex items-center gap-3 mt-2 text-xs text-ink-soft">
        <label htmlFor="time-scrubber" className="flex items-center gap-2">
          Time scrubber
          <input
            id="time-scrubber"
            type="range"
            min={scrubBounds.min}
            max={scrubBounds.max}
            value={timeScrubEpoch ?? scrubBounds.max}
            onChange={(e) => {
              const v = Number(e.target.value);
              setTimeScrub(v >= scrubBounds.max ? null : v);
            }}
            style={{ width: 240 }}
            aria-label="Move the time scrubber to slice the money trail at a moment"
          />
        </label>
        <span className="tnum">
          {new Date((timeScrubEpoch ?? scrubBounds.max) * 1000).toISOString().replace(".000Z", "Z")}
        </span>
        {timeScrubEpoch !== null && (
          <button className="btn" style={{ padding: "2px 8px" }} onClick={() => setTimeScrub(null)}>
            Reset time
          </button>
        )}
      </div>
    </div>
  );
}
