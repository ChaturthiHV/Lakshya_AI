export default function StudentIllustration({ className = '' }) {
  return (
    <svg
      viewBox="0 0 280 200"
      className={className}
      role="img"
      aria-label="A student working on a laptop beside a plant"
    >
      <defs>
        <linearGradient id="si-leaf" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#4FBF88" />
          <stop offset="1" stopColor="#1E8F5E" />
        </linearGradient>
      </defs>

      <ellipse cx="140" cy="108" rx="125" ry="88" fill="#fff" opacity=".6" />

      {/* plant */}
      <g>
        <path d="M232 150c-24-6-34-34-22-64 18 12 28 34 22 64z" fill="url(#si-leaf)" />
        <path d="M236 150c4-34 22-54 40-60 4 30-12 52-40 60z" fill="#2E9F69" />
        <path d="M234 150c-14-18-14-40 4-62 10 22 8 44-4 62z" fill="#3AAE7A" />
        <path d="M232 150c-30-6-50-22-52-46 28 2 48 20 52 46z" fill="#44B27C" />
        <path d="M222 152h30l-4 30h-22z" fill="#F4F7F8" />
        <path d="M222 152h30l-1 6h-28z" fill="#DCE6EA" />
      </g>

      {/* desk */}
      <rect x="10" y="172" width="270" height="10" rx="3" fill="#CFA06A" />

      {/* books */}
      <rect x="18" y="154" width="64" height="9" rx="2" fill="#0B7A55" />
      <rect x="22" y="145" width="60" height="9" rx="2" fill="#E7822E" />
      <rect x="16" y="136" width="62" height="9" rx="2" fill="#2F6FDB" />

      {/* girl */}
      <g>
        <path d="M96 172c-4-30 2-60 26-70l30 4c14 14 18 44 14 66z" fill="#58C28F" />
        <path d="M124 104l-6 26 22 6 8-24z" fill="#4AB783" />
        <rect x="124" y="84" width="16" height="22" rx="6" fill="#E3A878" />
        <ellipse cx="134" cy="72" rx="22" ry="25" fill="#EDB88C" />
        <path
          d="M112 74c-4-26 12-40 28-38 16 2 26 14 22 36-6-10-10-16-18-20-10 8-20 14-32 22z"
          fill="#1E1A24"
        />
        <path d="M112 76c-6 18 0 38 12 44l-2-26z" fill="#1E1A24" />
        <circle cx="152" cy="78" r="1.800" fill="#2A1B14" />
        <path d="M150 88q4 3 8 0" stroke="#B5543E" strokeWidth="1.500" fill="none" strokeLinecap="round" />
        <path d="M160 126c18 6 32 16 44 30l-6 6c-20-4-34-12-46-22z" fill="#58C28F" />
        <path d="M200 156c6 2 10 6 12 10l-8 2z" fill="#EDB88C" />
      </g>

      {/* laptop */}
      <path d="M176 118l40-6 6 54-44 4z" fill="#1B2A4A" />
      <path d="M180 122l32-5 4 44-34 3z" fill="#EAF3FB" />
      <path d="M172 166l56-4 6 8-62 4z" fill="#C7CFDC" />

      {/* handwriting */}
      <g
        transform="rotate(-12 110 30)"
        fill="#0B2F6B"
        fontFamily="Caveat, cursive"
        fontWeight="700"
        fontSize="24"
      >
        <text x="82" y="30">
          Your Goals.
        </text>
        <text x="92" y="54">
          Our Support.
        </text>
        <path
          d="M96 62c24-6 46-10 70-18"
          stroke="#0E9F6E"
          strokeWidth="3"
          fill="none"
          strokeLinecap="round"
        />
      </g>
    </svg>
  )
}
