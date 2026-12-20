/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        nexus: {
          bg: "#090b10",
          panel: "#10141d",
          border: "#1d2433",
          accent: "#3b82f6",
          accentHover: "#2563eb",
        },
      },
    },
  },
  plugins: [],
};
