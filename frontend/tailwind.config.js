export default {
  darkMode: 'class', content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: { extend: {
    colors: {
      primary: { DEFAULT: 'var(--primary)', hover: 'var(--primary-hover)', tint: 'var(--primary-tint)' },
      gold: { DEFAULT: 'var(--gold)', tint: 'var(--gold-tint)' },
      career: { DEFAULT: 'var(--career)', tint: 'var(--career-tint)' },
      ok: { DEFAULT: 'var(--ok)', bg: 'var(--ok-bg)' }, warn: { DEFAULT: 'var(--warn)', bg: 'var(--warn-bg)' },
      danger: { DEFAULT: 'var(--danger)', bg: 'var(--danger-bg)' }, info: { DEFAULT: 'var(--info)', bg: 'var(--info-bg)' },
      page: 'var(--page)', card: 'var(--card)', surface: 'var(--surface)', line: 'var(--border)',
      ink: { DEFAULT: 'var(--text)', soft: 'var(--text-soft)' }, navy: '#0B1B3A' },
    fontFamily: { display: ['"Bricolage Grotesque"', 'sans-serif'], sans: ['"Plus Jakarta Sans"', 'sans-serif'], mono: ['"JetBrains Mono"', 'monospace'] },
    borderRadius: { ctl: '12px', card: '16px', hero: '24px' },
    boxShadow: { card: '0 1px 2px rgba(11,27,58,.06),0 4px 20px rgba(11,27,58,.08)', lift: '0 2px 4px rgba(11,27,58,.08),0 12px 32px rgba(11,27,58,.14)', gold: '0 8px 24px rgba(255,180,0,.35)' } } } }
