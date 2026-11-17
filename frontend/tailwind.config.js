/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        navy: { DEFAULT: '#0B1A4F', 700: '#14297A', 900: '#06174D' },
        brand: { DEFAULT: '#1F5FE8', 600: '#14297A', 50: '#EEF3FE', 100: '#DCE7FD' },
        ink: '#0B1A4F',
        lk: { navy: '#0B1A4F', btn: '#14297A', blue: '#1F5FE8', sky: '#E8EEFD', deep: '#06174D' },
        mist: '#F4F7FF',
      },
      fontFamily: {
        sans: ['Poppins', 'Inter', 'system-ui', 'sans-serif'],
        hand: ['Caveat', 'cursive'],
        ui: ['Inter', 'system-ui', 'sans-serif'],
        serif: ['"Playfair Display"', 'Georgia', 'serif'],
      },
      boxShadow: {
        card: '0 10px 30px -12px rgba(11,47,107,0.18)',
        soft: '0 4px 18px -6px rgba(11,47,107,0.12)',
        tile: '0 8px 28px -10px rgba(20,41,122,0.22), 0 1px 3px rgba(20,41,122,0.06)',
      },
    },
  },
  plugins: [],
}
