/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        cat: {
          yellow: '#FFCD00', // Pantone 123 C -- Caterpillar Yellow
          black: '#111111',
          charcoal: '#1a1a1a',
          dark: '#1e1e1e',
          gray: '#2d2d2d',
          light: '#e2e8f0',
        }
      },
      fontFamily: {
        sans: ['Outfit', 'Inter', 'sans-serif'],
      },
      boxShadow: {
        'glow': '0 0 15px rgba(255, 205, 0, 0.15)',
        'glow-lg': '0 0 25px rgba(255, 205, 0, 0.25)',
      }
    },
  },
  plugins: [],
}
