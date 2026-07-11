/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"] ,
  theme: {
    extend: {
      colors: {
        app: {
          bg: "#212121",
          sidebar: "#171717",
          hover: "#2A2A2A",
          border: "#303030",
          input: "#2B2B2B",
          accent: "#F97316",
          text: "#ECECEC",
          muted: "#A0A0A0"
        }
      },
      fontFamily: {
        display: ["Space Grotesk", "Manrope", "Segoe UI", "sans-serif"],
        body: ["Manrope", "Segoe UI", "sans-serif"]
      },
      boxShadow: {
        soft: "0 10px 30px rgba(0, 0, 0, 0.25)",
        panel: "0 8px 24px rgba(0, 0, 0, 0.35)"
      }
    }
  },
  plugins: []
}
