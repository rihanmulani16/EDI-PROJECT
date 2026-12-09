/** Hex mirror of tokens.css for canvas renderers (cytoscape, d3, fx layer). */
export const COLORS = {
  paper: "#F4F6FA",
  surface: "#FFFFFF",
  surface2: "#EDF1F7",
  ink: "#16202E",
  inkSoft: "#5A6B85",
  rule: "#D8DFEA",
  alert: "#C8323F",
  caution: "#A96B0B",
  safe: "#1E7A4E",
  neon: "#2F6FB0",
  banks: {
    A: "#2F6FB0",
    B: "#7A5BB5",
    C: "#1F8A8A",
    D: "#B5833A",
    E: "#6B7F3A",
    F: "#8A4F6B",
  } as Record<string, string>,
};

export function bankHex(bank: string): string {
  return COLORS.banks[bank] ?? COLORS.inkSoft;
}
