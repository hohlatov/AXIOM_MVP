/** @type {import('tailwindcss').Config} */
// Токены — CSS-переменные в app/globals.css (тема – как в системе или по выбору ученика, data-theme). Имена классов (paper/card/ink/indigo/…) сохранены:
// «indigo» теперь означает основной акцент («сигнал»), «sigtext» — акцент для текста.
const c = (name) => `rgb(var(--${name}) / <alpha-value>)`;

module.exports = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: c("paper"),
        card: c("card"),
        raised: c("raised"),
        ink: c("ink"),
        muted: c("muted"),
        hairline: c("hairline"),
        onprimary: c("on-signal"),
        sigtext: c("sigtext"),
        ai: c("ai"),
        indigo: {
          DEFAULT: c("signal"),
          hover: c("signal-hover"),
          soft: c("signal-soft"),
        },
        teal: {
          DEFAULT: c("good"),
          soft: c("good-soft"),
        },
        amber: {
          DEFAULT: c("warn"),
          soft: c("warn-soft"),
        },
        brick: {
          DEFAULT: c("brick"),
          soft: c("brick-soft"),
        },
      },
      fontFamily: {
        display: ["var(--font-display)", "Inter", "system-ui", "Segoe UI", "sans-serif"],
        sans: ["var(--font-inter)", "Inter", "system-ui", "Segoe UI", "Roboto", "Arial", "sans-serif"],
        mono: [
          "var(--font-mono)",
          "JetBrains Mono",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Consolas",
          "monospace",
        ],
      },
      borderRadius: {
        card: "var(--radius-card)",
        lg: "var(--radius-control)", // кнопки, поля, плашки
      },
      backgroundImage: {
        "dot-grid": "radial-gradient(circle, rgb(var(--hairline)) 1px, transparent 1px)",
      },
      backgroundSize: {
        "dot-grid": "22px 22px",
      },
    },
  },
  plugins: [],
};
