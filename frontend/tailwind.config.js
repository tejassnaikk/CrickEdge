/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      colors: {
        pitch: {
          50: "#f0faf4",
          100: "#dcf4e6",
          200: "#bbe8cf",
          300: "#8dd4ae",
          400: "#58b887",
          500: "#349b68",
          600: "#1B6B4A",
          700: "#175a3e",
          800: "#154833",
          900: "#133c2b",
        },
      },
    },
  },
  plugins: [],
};
