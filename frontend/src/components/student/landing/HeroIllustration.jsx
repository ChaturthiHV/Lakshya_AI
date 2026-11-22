export default function HeroIllustration({ className = '' }) {
  return (
    <svg
      viewBox="0 0 580 330"
      className={className}
      role="img"
      aria-label="A student studying at a desk with a laptop, books on VTU syllabus, exams, skills and career"
    >
      <defs>
        <linearGradient id="hi-blob" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#F1FBF6" />
          <stop offset="1" stopColor="#D9F3E6" />
        </linearGradient>
        <linearGradient id="hi-desk" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#E0A25A" />
          <stop offset="1" stopColor="#B8743A" />
        </linearGradient>
        <linearGradient id="hi-tree" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#58C08B" />
          <stop offset="1" stopColor="#2E9F69" />
        </linearGradient>
        <linearGradient id="hi-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#D6E7F8" />
          <stop offset="1" stopColor="#BCD5EE" />
        </linearGradient>
      </defs>

      {/* soft blob */}
      <path
        d="M40 230C5 160 70 70 175 48c100-22 235-26 320 24 70 42 95 150 50 215L40 300z"
        fill="url(#hi-blob)"
      />
      <circle cx="318" cy="150" r="118" fill="#fff" opacity=".55" />

      {/* skyline */}
      <g fill="url(#hi-sky)">
        <rect x="160" y="150" width="34" height="115" />
        <rect x="200" y="125" width="30" height="140" />
        <rect x="234" y="95" width="94" height="170" />
        <rect x="360" y="120" width="34" height="145" />
        <rect x="398" y="145" width="44" height="120" />
        <rect x="132" y="185" width="30" height="80" opacity=".7" />
        <rect x="446" y="170" width="34" height="95" opacity=".7" />
      </g>
      <g fill="#B2CBE6">
        <rect x="226" y="70" width="110" height="30" rx="2" />
        <path d="M250 70a31 31 0 0 1 62 0z" />
        <rect x="279" y="22" width="4" height="26" />
        <path d="M281 20l-5 8h10z" />
        <rect x="262" y="108" width="6" height="150" />
        <rect x="294" y="108" width="6" height="150" />
      </g>
      <g stroke="#fff" strokeWidth="2" opacity=".75">
        <path d="M168 165v90M178 165v90M208 140v120M218 140v120M368 135v125M378 135v125M408 160v100M420 160v100M432 160v100" />
        <path d="M240 150h82M240 180h82M240 210h82M240 240h82" />
      </g>

      {/* trees */}
      <g>
        <rect x="104" y="215" width="6" height="50" fill="#7A5230" />
        <circle cx="106" cy="196" r="30" fill="url(#hi-tree)" />
        <circle cx="82" cy="218" r="22" fill="#44B27C" />
        <circle cx="130" cy="214" r="22" fill="#3AA872" />
        <rect x="486" y="205" width="6" height="60" fill="#7A5230" />
        <circle cx="490" cy="178" r="34" fill="url(#hi-tree)" />
        <circle cx="520" cy="212" r="24" fill="#3AA872" />
        <circle cx="462" cy="214" r="22" fill="#44B27C" />
      </g>

      {/* desk */}
      <rect x="10" y="262" width="565" height="22" rx="4" fill="url(#hi-desk)" />
      <rect x="10" y="280" width="565" height="8" fill="#9A6230" />
      <rect x="10" y="262" width="565" height="3" fill="#F0BD7E" opacity=".7" />

      {/* books stack */}
      {[
        { y: 160, c: '#0B7A55', t: 'VTU SYLLABUS', x: 10 },
        { y: 187, c: '#2F6FDB', t: 'EXAMS', x: 14 },
        { y: 214, c: '#0B2F6B', t: 'SKILLS', x: 8 },
        { y: 241, c: '#E7822E', t: 'CAREER', x: 12 },
      ].map((b) => (
        <g key={b.t}>
          <rect x={b.x} y={b.y} width="140" height="26" rx="5" fill={b.c} />
          <rect x={b.x + 128} y={b.y + 3} width="12" height="20" rx="2" fill="#FBF2DF" />
          <path
            d={`M${b.x + 130} ${b.y + 8}h9M${b.x + 130} ${b.y + 13}h9M${b.x + 130} ${b.y + 18}h9`}
            stroke="#D9C9A5"
            strokeWidth="1"
          />
          <rect x={b.x + 10} y={b.y + 6} width="108" height="14" rx="3" fill="#fff" opacity=".12" />
          <text
            x={b.x + 18}
            y={b.y + 17}
            fontSize="9.5"
            fontWeight="700"
            fill="#fff"
            fontFamily="Poppins, sans-serif"
            letterSpacing=".6"
          >
            {b.t}
          </text>
        </g>
      ))}

      {/* student (back view) */}
      <g>
        {/* backpack */}
        <rect x="190" y="178" width="54" height="84" rx="16" fill="#0B2250" />
        <rect x="200" y="214" width="34" height="30" rx="8" fill="#14396F" />
        <path d="M206 178c0 18 4 34 14 40" stroke="#0E9F6E" strokeWidth="4" fill="none" />
        {/* torso */}
        <path d="M210 266c-8-40-4-78 14-92 16-12 52-12 70 4 14 14 20 52 16 88z" fill="#1E3C7B" />
        <path
          d="M232 178c14 8 40 8 54 0"
          stroke="#162E63"
          strokeWidth="6"
          fill="none"
          strokeLinecap="round"
        />
        {/* neck + head */}
        <rect x="248" y="150" width="22" height="30" rx="8" fill="#C98E62" />
        <ellipse cx="262" cy="130" rx="29" ry="32" fill="#D19A6C" />
        {/* hair */}
        <path d="M232 128c-4-30 14-44 34-44s38 12 32 42c-4-12-10-18-18-20-10 8-26 10-48 22z" fill="#14161C" />
        <path d="M233 130c-1 14 3 24 10 30l4-20z" fill="#14161C" />
        {/* ear */}
        <ellipse cx="294" cy="134" rx="4.500" ry="7" fill="#C98E62" />
        {/* arm */}
        <path d="M290 200c20 6 34 22 52 38l-10 12c-24-8-44-18-58-34z" fill="#1E3C7B" />
        <path d="M336 242c10 0 20 2 26 6l-4 10c-10-2-22-4-30-8z" fill="#D19A6C" />
      </g>

      {/* laptop */}
      <g>
        <path d="M352 170l108-6 6 92-110 4z" fill="#1B2A4A" />
        <path d="M358 176l96-5 5 80-98 4z" fill="#fff" />
        <image href="/assets/logo-mark.png" x="388" y="182" width="34" height="42" />
        <text
          x="426"
          y="212"
          textAnchor="middle"
          fontSize="13"
          fontWeight="800"
          fill="#0B2F6B"
          fontFamily="Poppins, sans-serif"
          transform="rotate(-2 426 212)"
        >
          Lakshya
        </text>
        <path d="M344 258l124-4 14 12-146 6z" fill="#C7CFDC" />
        <path d="M336 266l146-6 2 6-148 6z" fill="#9AA6BA" />
      </g>

      {/* pencil cup */}
      <g>
        <path
          d="M486 232l8-30M494 232l3-34M502 232l-3-30M509 232l-9-26"
          stroke="#F59E0B"
          strokeWidth="3"
          strokeLinecap="round"
        />
        <path d="M498 198l2-6" stroke="#EF4444" strokeWidth="3" strokeLinecap="round" />
        <path d="M480 226h38l-4 36h-30z" fill="#0B2250" />
        <rect x="480" y="226" width="38" height="5" fill="#14396F" />
      </g>

      {/* water bottle */}
      <g>
        <rect x="531" y="180" width="26" height="9" rx="3" fill="#0E9F6E" />
        <rect x="528" y="188" width="32" height="76" rx="9" fill="#0B2F6B" />
        <rect x="536" y="214" width="16" height="22" rx="3" fill="#fff" opacity=".92" />
        <text
          x="544"
          y="228"
          textAnchor="middle"
          fontSize="6"
          fontWeight="700"
          fill="#0B2F6B"
          fontFamily="Poppins, sans-serif"
        >
          Lakshya
        </text>
      </g>

      {/* foreground leaves */}
      <path d="M6 300c18-20 14-42 40-50-6 22-2 40-40 50z" fill="#3AA872" />
      <path d="M572 296c-16-18-14-34-36-44 2 20 0 34 36 44z" fill="#2E9F69" />

      {/* handwriting */}
      <g transform="rotate(-9 500 50)" fill="#0B2F6B" fontFamily="Caveat, cursive" fontWeight="700">
        <text x="440" y="34" fontSize="27">
          Same You.
        </text>
        <text x="448" y="60" fontSize="27">
          Better Plan.
        </text>
        <text x="454" y="86" fontSize="27">
          Bigger Dreams.
        </text>
        <path
          d="M454 98c36-10 70-14 100-24"
          stroke="#0E9F6E"
          strokeWidth="3"
          fill="none"
          strokeLinecap="round"
        />
      </g>
    </svg>
  )
}
