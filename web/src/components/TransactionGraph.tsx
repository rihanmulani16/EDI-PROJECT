/** Cytoscape transaction graph — node size by log(in_degree), bank-colored,
 *  suspicious edges in alert red, evidence highlighting dims uncited nodes. */
import cytoscape from "cytoscape";
// @ts-ignore — fcose ships untyped CJS
import fcose from "cytoscape-fcose";
import { useEffect, useRef } from "react";
import type { LensEdge, RingEdge, RingMember } from "../lib/api";
import { COLORS, bankHex } from "../lib/tokens";
import { useConsoleStore } from "../store/useConsoleStore";

try {
  cytoscape.use(fcose);
} catch {
  /* already registered */
}

type AnyEdge = RingEdge | LensEdge;

interface Props {
  members: RingMember[];
  edges: AnyEdge[];
  evidenceTokens?: Set<string>;
  height?: number;
}

export default function TransactionGraph({ members, edges, evidenceTokens, height = 520 }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);
  const {
    selectedNodeToken,
    selectedEdgeId,
    highlightedReasonId,
    setNode,
    setEdge,
    graphFocusToken,
    requestGraphFocus,
  } = useConsoleStore();

  useEffect(() => {
    if (!containerRef.current) return;
    const elements: cytoscape.ElementDefinition[] = [
      ...members.map((m) => ({
        data: {
          id: m.token,
          label: `${m.token.slice(0, 8)}…`,
          bank: m.bank_id,
          role: m.role,
          size: 14 + Math.min(26, Math.sqrt((m.in_degree ?? 1) + (m.out_degree ?? 1)) * 10),
        },
      })),
      ...edges.map((e) => ({
        data: {
          id: e.edge_id,
          source: e.token_u,
          target: e.token_v,
          suspicious: e.is_suspicious,
          amount: (e as RingEdge).amount_paise ?? 0,
        },
      })),
    ];

    const cy = cytoscape({
      container: containerRef.current,
      elements,
      style: [
        {
          selector: "node",
          style: {
            "background-color": (n: any) => bankHex(n.data("bank")),
            label: "data(label)",
            "font-size": 9,
            color: COLORS.ink,
            "text-margin-y": -6,
            width: "data(size)",
            height: "data(size)",
            "border-width": 1.5,
            "border-color": COLORS.surface,
            "text-outline-color": COLORS.surface,
            "text-outline-width": 2,
          } as any,
        },
        {
          selector: "node:selected",
          style: {
            "border-width": 3,
            "border-color": COLORS.neon,
            "text-outline-width": 3,
          },
        },
        {
          selector: "edge",
          style: {
            width: 2,
            "curve-style": "bezier",
            "line-color": COLORS.inkSoft,
            "target-arrow-color": COLORS.inkSoft,
            "target-arrow-shape": "triangle",
            "arrow-scale": 0.8,
            opacity: 0.75,
          },
        },
        {
          selector: "edge[suspicious = true]",
          style: {
            "line-color": COLORS.alert,
            "target-arrow-color": COLORS.alert,
            width: 2.6,
          },
        },
        {
          selector: "edge:selected",
          style: {
            width: 4,
            "line-color": COLORS.neon,
            "target-arrow-color": COLORS.neon,
            opacity: 1,
          },
        },
        {
          selector: ".dimmed",
          style: { opacity: 0.12 },
        },
        {
          selector: ".evidence-focus",
          style: {
            "border-width": 3,
            "border-color": COLORS.caution,
            opacity: 1,
          },
        },
      ],
      layout: {
        name: "fcose",
        animate: false,
        quality: "default",
        randomize: true,
        nodeSeparation: 90,
      } as any,
      wheelSensitivity: 0.25,
    });

    cy.on("tap", "node", (evt) => {
      const token = evt.target.id();
      setNode(token);
      requestGraphFocus(null);
    });
    cy.on("tap", "edge", (evt) => {
      setEdge(evt.target.id());
      setNode(null);
    });
    cy.on("tap", (evt) => {
      if (evt.target === cy) {
        setNode(null);
        setEdge(null);
      }
    });

    cyRef.current = cy;
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [members, edges]);

  // selection + evidence highlight syncing
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().removeClass("dimmed evidence-focus");

    if (highlightedReasonId && evidenceTokens && evidenceTokens.size > 0) {
      cy.nodes().forEach((n) => {
        if (evidenceTokens.has(n.id())) n.addClass("evidence-focus");
        else n.addClass("dimmed");
      });
      cy.edges().forEach((e) => {
        const touches = evidenceTokens.has(e.source().id()) && evidenceTokens.has(e.target().id());
        if (!touches) e.addClass("dimmed");
      });
    }
    if (selectedNodeToken) {
      cy.$id(selectedNodeToken).select();
    }
    if (selectedEdgeId) {
      cy.$id(selectedEdgeId).select();
    }
  }, [selectedNodeToken, selectedEdgeId, highlightedReasonId, evidenceTokens]);

  // programmatic focus request from evidence panel ("Show on graph")
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy || !graphFocusToken) return;
    const n = cy.$id(graphFocusToken);
    if (n.nonempty()) {
      cy.animate({ center: { eles: n }, zoom: 1.4 }, { duration: 250 });
      n.select();
      setNode(graphFocusToken);
    }
    requestGraphFocus(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [graphFocusToken]);

  return (
    <div
      ref={containerRef}
      data-testid="transaction-graph"
      style={{
        height,
        border: "var(--hairline)",
        borderRadius: 2,
        background: "var(--surface)",
      }}
      role="application"
      aria-label="Ring transaction graph. Use the member table for keyboard selection."
    />
  );
}
