/** Hex mirror of tokens.css for canvas renderers (cytoscape, d3, fx layer). */
export const COLORS = {
  paper: "#06090F",
  surface: "#0B111B",
  surface2: "#101827",
  ink: "#E4F0FF",
  inkSoft: "#7C8DB0",
  rule: "#1C2A40",
  alert: "#FF2E63",
  caution: "#FFB020",
  safe: "#00FF9C",
  neon: "#00E0FF",
  banks: {
    A: "#4FA3FF",
    B: "#B388FF",
    C: "#00E5D0",
    D: "#FFB454",
    E: "#9BE15D",
    F: "#FF6B9D",
  } as Record<string, string>,
};

export function bankHex(bank: string): string {
  return COLORS.banks[bank] ?? COLORS.inkSoft;
}
