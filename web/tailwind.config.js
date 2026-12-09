/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "var(--paper)",
        surface: "var(--surface)",
        ink: "var(--ink)",
        "ink-soft": "var(--ink-soft)",
        rule: "var(--rule)",
        alert: "var(--alert)",
        caution: "var(--caution)",
        safe: "var(--safe)",
        "bank-A": "var(--bank-A)",
        "bank-B": "var(--bank-B)",
        "bank-C": "var(--bank-C)",
        "bank-D": "var(--bank-D)",
        "bank-E": "var(--bank-E)",
        "bank-F": "var(--bank-F)",
      },
      fontFamily: {
        grotesk: ["'Schibsted Grotesk'", "system-ui", "sans-serif"],
        news: ["Newsreader", "Georgia", "serif"],
        mono: ["'JetBrains Mono'", "ui-monospace", "monospace"],
      },
      borderRadius: {
        data: "2px",
        ctl: "6px",
      },
    },
  },
  plugins: [],
};
