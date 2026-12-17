/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "Inter",
          "Segoe UI Variable",
          "Segoe UI",
          "system-ui",
          "sans-serif",
        ],
        mono: ["JetBrains Mono", "Cascadia Code", "Consolas", "monospace"],
      },
      colors: {
        canvas: "#090A0F",
        surface: "#11131A",
        elevated: "#181B24",
        border: "#252936",
        accent: "#6366F1",
        accentGlow: "#818CF8",
      },
    },
  },
  plugins: [],
};
