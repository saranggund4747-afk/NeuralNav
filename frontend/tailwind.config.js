import typography from "@tailwindcss/typography";

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
      },
      colors: {
        "nn-text": "#0a0a0a",
        "nn-muted": "#5c5c5c",
        "nn-muted-light": "#8b9199",
      },
    },
  },
  plugins: [typography],
};
