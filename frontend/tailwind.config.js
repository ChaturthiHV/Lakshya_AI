/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        navy: { DEFAULT: '#1B2652', 700: '#25367A', 900: '#111B3F' },
        brand: { DEFAULT: '#4A63B8', 600: '#25367A', 50: '#F3F5FB', 100: '#E4E9F6' },
        ink: '#1F2A4D',
        lk: { navy: '#1B2652', btn: '#25367A', blue: '#4A63B8', sky: '#EDF1FA', deep: '#111B3F' },
        mist: '#F6F8FC',
      },
      fontFamily: {
        sans: ['Poppins', 'Inter', 'system-ui', 'sans-serif'],
        hand: ['Caveat', 'cursive'],
        ui: ['Inter', 'system-ui', 'sans-serif'],
        serif: ['"Playfair Display"', 'Georgia', 'serif'],
      },
      keyframes: {
        fadeUp: { '0%': { opacity: 0, transform: 'translateY(10px)' }, '100%': { opacity: 1, transform: 'none' } },
      },
      animation: { 'fade-up': 'fadeUp .4s ease-out both' },
      boxShadow: {
        card: '0 12px 30px -14px rgba(27,38,82,0.18)',
        soft: '0 3px 14px -6px rgba(27,38,82,0.10)',
        tile: '0 6px 22px -12px rgba(27,38,82,0.16), 0 1px 2px rgba(27,38,82,0.05)',
      },
    },
  },
  plugins: [],
}
