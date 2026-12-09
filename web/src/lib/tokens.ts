/** Hex mirror of tokens.css for canvas renderers (cytoscape, d3). */
export const COLORS = {
  paper: "#EDF0F4",
  surface: "#FAFBFC",
  ink: "#16202E",
  inkSoft: "#5A6677",
  rule: "#CDD4DE",
  alert: "#C4234F",
  caution: "#C77B12",
  safe: "#2F7D6B",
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
