import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["'Plus Jakarta Sans'", "sans-serif"],
        mono: ["'JetBrains Mono'", "monospace"],
      },
      colors: {
        ink: {
          950: "#0d1420",
          900: "#132032",
          800: "#213149",
          700: "#43536f",
        },
        paper: {
          50: "#f5f1e8",
          100: "#ece5d8",
          200: "#ddd1bb",
        },
        seal: {
          500: "#9e6d2d",
          600: "#7b541d",
        },
        success: {
          50: "#eef9f1",
          500: "#2f9e5c",
          600: "#227747",
        },
        warning: {
          50: "#fff6e8",
          500: "#c58a1f",
          600: "#9a6910",
        },
        danger: {
          50: "#fff0ee",
          500: "#d45e4f",
          600: "#a63f35",
        },
      },
      boxShadow: {
        shell: "0 20px 60px rgba(13, 20, 32, 0.14)",
        card: "0 10px 30px rgba(13, 20, 32, 0.08)",
      },
    },
  },
  plugins: [],
};

export default config;
