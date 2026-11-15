/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        navy: { DEFAULT: '#0B2F6B', 700: '#0F3A7D', 900: '#082350' },
        brand: { DEFAULT: '#0E9F6E', 600: '#0B8A5F', 50: '#ECFAF4', 100: '#D6F4E6' },
        ink: '#10264F',
        mist: '#F3FBF8',
      },
      fontFamily: {
        sans: ['Poppins', 'Inter', 'system-ui', 'sans-serif'],
        hand: ['Caveat', 'cursive'],
      },
      boxShadow: {
        card: '0 10px 30px -12px rgba(11,47,107,0.18)',
        soft: '0 4px 18px -6px rgba(11,47,107,0.12)',
      },
    },
  },
  plugins: [],
}
