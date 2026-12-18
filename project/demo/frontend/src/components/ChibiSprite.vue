<template>
  <svg
    class="chibi-sprite"
    :class="'chibi-' + hero.id"
    viewBox="0 0 120 144"
    role="img"
    :aria-label="`${hero.name} · ${hero.skillName}`"
    :style="rootStyle"
  >
    <defs>
      <radialGradient :id="gid('aura')" cx="50%" cy="42%" r="58%">
        <stop offset="0%" :stop-color="hero.accent" stop-opacity="0.72" />
        <stop offset="56%" :stop-color="hero.color" stop-opacity="0.24" />
        <stop offset="100%" :stop-color="hero.color" stop-opacity="0" />
      </radialGradient>
      <linearGradient :id="gid('metal')" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.96" />
        <stop offset="46%" :stop-color="hero.color" />
        <stop offset="100%" :stop-color="hero.glow" />
      </linearGradient>
      <linearGradient :id="gid('blade')" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#FFFFFF" />
        <stop offset="45%" stop-color="#E2E8F0" />
        <stop offset="100%" stop-color="#94A3B8" />
      </linearGradient>
      <filter :id="gid('glow')" x="-60%" y="-60%" width="220%" height="220%">
        <feGaussianBlur stdDeviation="2.2" result="blur" />
        <feMerge>
          <feMergeNode in="blur" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>
    </defs>

    <ellipse class="sprite-aura" cx="60" cy="64" rx="54" ry="58" :fill="`url(#${gid('aura')})`" />
    <ellipse class="sprite-shadow" cx="60" cy="132" rx="34" ry="6" fill="#020617" opacity="0.55" />

    <!-- 1 圣剑勇者 -->
    <g v-if="hero.id === 'paladin'">
      <path d="M36 76 L84 76 L94 120 L74 112 L60 120 L46 112 L26 120 Z" fill="#1D4ED8" stroke="#93C5FD" stroke-width="1.4" />
      <rect x="48" y="102" width="11" height="22" rx="4" fill="#334155" />
      <rect x="62" y="102" width="11" height="22" rx="4" fill="#334155" />
      <rect x="46" y="118" width="15" height="8" rx="3" fill="#FBBF24" stroke="#FEF3C7" stroke-width="1" />
      <rect x="60" y="118" width="15" height="8" rx="3" fill="#FBBF24" stroke="#FEF3C7" stroke-width="1" />
      <path d="M40 78 Q60 68 80 78 L82 104 Q60 113 38 104 Z" fill="#E2E8F0" stroke="#94A3B8" stroke-width="1.5" />
      <path d="M46 79 Q60 74 74 79 L72 96 Q60 103 48 96 Z" fill="#FBBF24" opacity="0.9" />
      <path d="M60 82 L63 89 L70 90 L64 94 L66 101 L60 97 L54 101 L56 94 L50 90 L57 89 Z" fill="#FFFFFF" />
      <path d="M34 84 Q42 88 44 100 L38 106 Q30 94 31 86 Z" fill="#E2E8F0" stroke="#94A3B8" stroke-width="1.2" />
      <circle cx="35" cy="105" r="6" fill="#FBBF24" stroke="#FEF3C7" stroke-width="1" />
      <g>
        <rect x="92" y="92" width="7" height="22" rx="3" transform="rotate(12 95 103)" fill="#92400E" />
        <rect x="86" y="88" width="20" height="5" rx="2.5" transform="rotate(12 96 90)" fill="#FBBF24" />
        <path d="M90 24 L102 32 L99 88 L94 96 L89 88 Z" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.4" />
        <path d="M92 26 L97 30 L94 86 L92 88 Z" fill="#FFFFFF" opacity="0.9" />
        <path d="M90 24 L96 16 L102 32 Z" fill="#FDE68A" />
      </g>
      <circle cx="60" cy="50" r="25" fill="#FFE3C4" stroke="#D6A97A" stroke-width="1.2" />
      <path d="M35 46 Q36 22 60 20 Q84 22 85 46 Q78 34 70 31 Q60 38 50 31 Q42 34 35 46 Z" fill="#FACC15" stroke="#B45309" stroke-width="1.2" />
      <path d="M40 39 L44 27 L52 33 L60 23 L68 33 L76 27 L80 39 Z" fill="#FDE68A" stroke="#D97706" stroke-width="1.1" />
      <circle cx="60" cy="26" r="3" fill="#38BDF8" />
      <ellipse cx="50" cy="51" rx="4.2" ry="5.4" fill="#1E3A8A" />
      <ellipse cx="70" cy="51" rx="4.2" ry="5.4" fill="#1E3A8A" />
      <circle cx="51.4" cy="49.2" r="1.6" fill="#FFFFFF" />
      <circle cx="71.4" cy="49.2" r="1.6" fill="#FFFFFF" />
      <ellipse cx="45" cy="59" rx="4" ry="2" fill="#FDA4AF" opacity="0.7" />
      <ellipse cx="75" cy="59" rx="4" ry="2" fill="#FDA4AF" opacity="0.7" />
      <path d="M55 61 Q60 65 65 61" fill="none" stroke="#B45309" stroke-width="1.6" stroke-linecap="round" />
      <path d="M48 72 Q60 78 72 72" fill="none" stroke="#FBBF24" stroke-width="3" stroke-linecap="round" />
    </g>

    <!-- 2 星界法师 -->
    <g v-else-if="hero.id === 'mage'">
      <path d="M34 78 Q60 72 86 78 L98 126 Q60 136 22 126 Z" fill="#1E1B4B" stroke="#818CF8" stroke-width="1.4" />
      <path d="M46 86 L74 86 L82 126 Q60 132 38 126 Z" fill="#312E81" />
      <path d="M38 116 Q60 126 82 116" fill="none" stroke="#38BDF8" stroke-width="2" />
      <circle cx="52" cy="108" r="1.8" fill="#BAE6FD" />
      <circle cx="68" cy="102" r="1.4" fill="#BAE6FD" />
      <circle cx="60" cy="117" r="1.3" fill="#FDE68A" />
      <path d="M42 82 Q60 74 78 82 L76 106 Q60 112 44 106 Z" fill="#3730A3" stroke="#A5B4FC" stroke-width="1.2" />
      <path d="M60 86 L62 92 L68 94 L62 96 L60 102 L58 96 L52 94 L58 92 Z" fill="#BAE6FD" />
      <path d="M30 90 Q22 92 20 104" fill="none" stroke="#FFE3C4" stroke-width="7" stroke-linecap="round" />
      <path d="M90 90 Q98 94 98 104" fill="none" stroke="#FFE3C4" stroke-width="7" stroke-linecap="round" />
      <g>
        <rect x="16" y="44" width="4" height="84" rx="2" fill="#78350F" />
        <circle cx="18" cy="34" r="13" fill="#38BDF8" opacity="0.22" :filter="`url(#${gid('glow')})`" />
        <path d="M18 20 L24 34 L18 48 L12 34 Z" fill="#E0F2FE" stroke="#38BDF8" stroke-width="1.4" />
        <path d="M18 26 L21 34 L18 42 L15 34 Z" fill="#FFFFFF" />
        <path d="M10 34 L18 30 L26 34 L18 38 Z" fill="#7DD3FC" opacity="0.9" />
      </g>
      <path d="M32 74 Q30 54 38 40 L44 58 Q52 44 60 42 Q68 44 76 58 L82 40 Q90 54 88 74 Z" fill="#C4B5FD" stroke="#7C3AED" stroke-width="1.2" />
      <circle cx="60" cy="52" r="25" fill="#FFE3C4" stroke="#D6A97A" stroke-width="1.2" />
      <path d="M36 48 Q34 28 60 24 Q86 28 84 48 Q74 38 60 36 Q46 38 36 48 Z" fill="#A78BFA" stroke="#6D28D9" stroke-width="1.2" />
      <path d="M36 42 Q60 26 84 42 L80 48 Q60 34 40 48 Z" fill="#4C1D95" />
      <path d="M42 24 L60 -2 L78 24 Q60 36 42 24 Z" fill="#312E81" stroke="#A5B4FC" stroke-width="1.5" />
      <ellipse cx="60" cy="26" rx="38" ry="9" fill="#312E81" stroke="#A5B4FC" stroke-width="1.5" />
      <path d="M48 25 Q60 16 72 25" fill="none" stroke="#38BDF8" stroke-width="2.4" />
      <circle cx="61" cy="7" r="2.6" fill="#FDE68A" />
      <path d="M52 12 L54 18" stroke="#FDE68A" stroke-width="1.4" stroke-linecap="round" />
      <path d="M68 16 L70 10" stroke="#FDE68A" stroke-width="1.4" stroke-linecap="round" />
      <ellipse cx="50" cy="53" rx="4.4" ry="5.6" fill="#0E7490" />
      <ellipse cx="70" cy="53" rx="4.4" ry="5.6" fill="#0E7490" />
      <circle cx="51.6" cy="51" r="1.8" fill="#FFFFFF" />
      <circle cx="71.6" cy="51" r="1.8" fill="#FFFFFF" />
      <path d="M55 64 Q60 68 65 64" fill="none" stroke="#B45309" stroke-width="1.5" stroke-linecap="round" />
      <path d="M40 76 Q60 82 80 76" fill="none" stroke="#38BDF8" stroke-width="3" stroke-linecap="round" />
    </g>

    <!-- 3 铁壁盾卫 -->
    <g v-else-if="hero.id === 'shield'">
      <path d="M36 78 Q60 72 84 78 L88 114 Q60 124 32 114 Z" fill="#047857" stroke="#6EE7B7" stroke-width="1.4" />
      <rect x="42" y="108" width="14" height="20" rx="4" fill="#334155" />
      <rect x="64" y="108" width="14" height="20" rx="4" fill="#334155" />
      <rect x="40" y="122" width="18" height="8" rx="3" fill="#FBBF24" />
      <rect x="62" y="122" width="18" height="8" rx="3" fill="#FBBF24" />
      <path d="M36 82 Q60 72 86 82 L84 108 Q60 118 36 108 Z" fill="#10B981" stroke="#A7F3D0" stroke-width="1.5" />
      <path d="M42 84 L60 78 L78 84 L76 100 Q60 108 44 100 Z" fill="#065F46" />
      <g>
        <path d="M12 68 Q30 58 48 68 L50 108 Q48 128 30 136 Q12 128 10 108 Z" fill="#064E3B" stroke="#FBBF24" stroke-width="2.4" />
        <path d="M16 72 Q30 64 44 72 L45 106 Q43 122 30 129 Q17 122 15 106 Z" fill="none" stroke="#6EE7B7" stroke-width="1.4" opacity="0.85" />
        <circle cx="30" cy="100" r="13" fill="#022C22" stroke="#FBBF24" stroke-width="1.6" />
        <path d="M30 88 L37 96 L34 108 L26 108 L23 96 Z" fill="#FDE68A" />
        <circle cx="30" cy="98" r="3" fill="#34D399" />
      </g>
      <path d="M88 84 Q96 90 96 102 L88 106 Q84 94 82 86 Z" fill="#10B981" stroke="#6EE7B7" stroke-width="1.2" />
      <circle cx="94" cy="105" r="7" fill="#FBBF24" stroke="#FEF3C7" stroke-width="1" />
      <circle cx="60" cy="52" r="25" fill="#FFE3C4" stroke="#D6A97A" stroke-width="1.2" />
      <path d="M34 48 Q30 22 60 20 Q90 22 86 48 Q80 36 60 32 Q40 36 34 48 Z" fill="#FDE68A" stroke="#B45309" stroke-width="1.3" />
      <path d="M36 42 Q60 22 84 42 L80 52 Q60 36 40 52 Z" fill="#F59E0B" stroke="#92400E" stroke-width="1.2" />
      <path d="M48 32 Q40 16 46 8 Q56 18 56 30 Z" fill="#34D399" stroke="#065F46" stroke-width="1.1" />
      <path d="M72 32 Q80 16 74 8 Q64 18 64 30 Z" fill="#34D399" stroke="#065F46" stroke-width="1.1" />
      <ellipse cx="50" cy="54" rx="4.4" ry="5.4" fill="#065F46" />
      <ellipse cx="70" cy="54" rx="4.4" ry="5.4" fill="#065F46" />
      <circle cx="51.6" cy="52" r="1.8" fill="#FFFFFF" />
      <circle cx="71.6" cy="52" r="1.8" fill="#FFFFFF" />
      <path d="M52 64 Q60 68 68 64" fill="none" stroke="#B45309" stroke-width="2" stroke-linecap="round" />
      <path d="M42 74 Q60 80 78 74" fill="none" stroke="#FBBF24" stroke-width="3" stroke-linecap="round" />
    </g>

    <!-- 4 影刃刺客 -->
    <g v-else-if="hero.id === 'assassin'">
      <path d="M30 70 Q14 74 8 64 Q14 88 30 88 Z" fill="#E11D48" opacity="0.9" />
      <path d="M36 80 Q60 72 84 80 L88 112 L76 104 L66 114 L56 104 L46 114 L32 102 Z" fill="#1E1B4B" stroke="#A78BFA" stroke-width="1.2" />
      <rect x="48" y="108" width="11" height="22" rx="4" fill="#111827" />
      <rect x="62" y="108" width="11" height="22" rx="4" fill="#111827" />
      <path d="M38 80 Q60 72 82 80 L80 102 Q60 110 40 102 Z" fill="#312E81" stroke="#C4B5FD" stroke-width="1.3" />
      <path d="M44 88 L76 98 M76 88 L44 98" stroke="#FB7185" stroke-width="2" opacity="0.85" />
      <path d="M50 86 L58 86 L58 96 L54 100 L50 96 Z" fill="#FDE68A" />
      <g>
        <rect x="16" y="76" width="6" height="26" rx="3" transform="rotate(-26 19 89)" fill="#4C1D95" />
        <path d="M10 46 L20 54 L23 82 L14 88 Z" fill="#E2E8F0" stroke="#FB7185" stroke-width="1.4" />
        <path d="M10 46 L14 54 L13 80 L11 74 Z" fill="#FECDD3" />
        <path d="M6 42 L20 48 L14 54 Z" fill="#FB7185" />
      </g>
      <g>
        <rect x="96" y="74" width="6" height="26" rx="3" transform="rotate(26 99 87)" fill="#4C1D95" />
        <path d="M110 46 L100 54 L97 82 L106 88 Z" fill="#E2E8F0" stroke="#FB7185" stroke-width="1.4" />
        <path d="M110 46 L106 54 L107 80 L109 74 Z" fill="#FECDD3" />
        <path d="M114 42 L100 48 L106 54 Z" fill="#FB7185" />
      </g>
      <path d="M34 54 Q30 20 60 18 Q90 20 86 54 L82 72 Q60 78 38 72 Z" fill="#2E1065" stroke="#A78BFA" stroke-width="1.4" />
      <path d="M40 56 Q42 32 60 30 Q78 32 80 56 L74 68 Q60 72 46 68 Z" fill="#0F172A" />
      <circle cx="60" cy="51" r="22" fill="#FFE3C4" stroke="#D6A97A" stroke-width="1.1" />
      <path d="M38 48 Q40 28 60 26 Q80 28 82 48 Q72 38 60 36 Q48 38 38 48 Z" fill="#4C1D95" />
      <path d="M40 56 Q60 66 80 56 L76 72 Q60 78 44 72 Z" fill="#1E1B4B" />
      <path d="M42 54 L54 57 M78 54 L66 57" stroke="#FB7185" stroke-width="1.5" />
      <ellipse cx="50" cy="52" rx="4.2" ry="3.6" fill="#111827" />
      <ellipse cx="70" cy="52" rx="4.2" ry="3.6" fill="#111827" />
      <circle cx="51.4" cy="51" r="1.3" fill="#FB7185" />
      <circle cx="71.4" cy="51" r="1.3" fill="#FB7185" />
      <path d="M55 68 Q60 70 65 68" fill="none" stroke="#9F1239" stroke-width="1.4" stroke-linecap="round" />
      <path d="M44 20 Q60 8 76 20" fill="none" stroke="#C4B5FD" stroke-width="2" opacity="0.7" />
    </g>

    <!-- 5 炼金术士 -->
    <g v-else-if="hero.id === 'alchemist'">
      <path d="M34 80 Q60 72 86 80 L92 120 Q60 130 28 120 Z" fill="#92400E" stroke="#FBBF24" stroke-width="1.3" />
      <path d="M42 82 L78 82 L82 118 L38 118 Z" fill="#F59E0B" stroke="#FDE68A" stroke-width="1.2" />
      <path d="M50 92 L70 92 L68 112 L52 112 Z" fill="#78350F" />
      <circle cx="60" cy="102" r="5" fill="#FDE68A" opacity="0.9" />
      <rect x="46" y="116" width="12" height="16" rx="4" fill="#451A03" />
      <rect x="62" y="116" width="12" height="16" rx="4" fill="#451A03" />
      <path d="M42 78 Q26 82 20 96" fill="none" stroke="#FFE3C4" stroke-width="7" stroke-linecap="round" />
      <path d="M78 78 Q94 82 100 94" fill="none" stroke="#FFE3C4" stroke-width="7" stroke-linecap="round" />
      <g>
        <path d="M94 80 L102 80 L106 100 L112 112 Q106 124 90 124 Q74 124 74 112 L80 100 Z" fill="#E0F2FE" opacity="0.5" stroke="#7DD3FC" stroke-width="2" />
        <path d="M80 104 L100 104 L106 114 Q100 121 90 121 Q80 121 74 114 Z" fill="#F59E0B" opacity="0.92" />
        <circle cx="86" cy="113" r="2.4" fill="#FEF3C7" />
        <circle cx="94" cy="109" r="1.7" fill="#FEF3C7" />
        <rect x="87" y="74" width="14" height="7" rx="2.5" fill="#B45309" stroke="#FDE68A" stroke-width="1.2" />
        <circle cx="88" cy="88" r="2.2" fill="#FDE68A" opacity="0.8" />
        <circle cx="96" cy="92" r="1.6" fill="#FDE68A" opacity="0.7" />
      </g>
      <path d="M32 72 Q28 50 38 36 L44 54 Q52 38 60 36 Q68 38 76 54 L82 36 Q92 50 88 72 Z" fill="#B45309" stroke="#78350F" stroke-width="1.2" />
      <circle cx="60" cy="50" r="25" fill="#FFE3C4" stroke="#D6A97A" stroke-width="1.2" />
      <path d="M36 48 Q32 24 60 22 Q88 24 84 48 Q76 34 60 34 Q44 34 36 48 Z" fill="#78350F" stroke="#451A03" stroke-width="1.2" />
      <path d="M44 20 Q40 10 48 6 Q52 12 50 18 Z" fill="#92400E" />
      <path d="M68 18 Q72 8 80 8 Q80 16 74 22 Z" fill="#92400E" />
      <g>
        <circle cx="49" cy="34" r="7.5" fill="#0E7490" stroke="#FBBF24" stroke-width="2.4" />
        <circle cx="71" cy="34" r="7.5" fill="#0E7490" stroke="#FBBF24" stroke-width="2.4" />
        <path d="M56 34 L64 34" stroke="#FBBF24" stroke-width="2.6" />
        <circle cx="47" cy="32" r="2" fill="#A5F3FC" />
        <circle cx="69" cy="32" r="2" fill="#A5F3FC" />
      </g>
      <ellipse cx="50" cy="52" rx="4.2" ry="5.4" fill="#78350F" />
      <ellipse cx="70" cy="52" rx="4.2" ry="5.4" fill="#78350F" />
      <circle cx="51.4" cy="50.4" r="1.7" fill="#FFFFFF" />
      <circle cx="71.4" cy="50.4" r="1.7" fill="#FFFFFF" />
      <path d="M53 63 Q60 69 67 63" fill="none" stroke="#92400E" stroke-width="1.8" stroke-linecap="round" />
      <path d="M40 76 Q60 82 80 76" fill="none" stroke="#FDE68A" stroke-width="3" stroke-linecap="round" />
    </g>

    <!-- 6 逐风游侠 -->
    <g v-else-if="hero.id === 'ranger'">
      <path d="M34 80 Q60 74 86 80 L90 116 L78 108 L68 118 L58 108 L48 118 L34 108 Z" fill="#166534" stroke="#86EFAC" stroke-width="1.2" />
      <rect x="46" y="108" width="11" height="20" rx="4" fill="#3F3F1A" />
      <rect x="62" y="108" width="11" height="20" rx="4" fill="#3F3F1A" />
      <rect x="44" y="120" width="15" height="8" rx="3" fill="#65A30D" />
      <rect x="60" y="120" width="15" height="8" rx="3" fill="#65A30D" />
      <path d="M40 82 Q60 74 80 82 L78 104 Q60 112 42 104 Z" fill="#22C55E" stroke="#BBF7D0" stroke-width="1.3" />
      <path d="M44 94 L76 94 L74 102 L46 102 Z" fill="#78350F" />
      <circle cx="60" cy="98" r="4" fill="#FBBF24" stroke="#FEF3C7" stroke-width="1" />
      <path d="M36 78 Q26 84 24 96" fill="none" stroke="#FFE3C4" stroke-width="7" stroke-linecap="round" />
      <path d="M84 80 Q94 88 96 98" fill="none" stroke="#FFE3C4" stroke-width="7" stroke-linecap="round" />
      <g>
        <path d="M20 44 Q36 84 26 124" fill="none" stroke="#B45309" stroke-width="4" stroke-linecap="round" />
        <path d="M20 44 L21.2 124" fill="none" stroke="#E2E8F0" stroke-width="1.2" opacity="0.9" />
        <path d="M22 84 L52 84" stroke="#A16207" stroke-width="2.4" opacity="0.9" />
        <path d="M52 78 L58 84 L52 90 Z" fill="#E2E8F0" />
        <path d="M48 84 L52 80 L52 88 Z" fill="#86EFAC" />
      </g>
      <path d="M84 58 L96 48 L100 34 L92 40 L86 34 L84 48 Z" fill="#78350F" stroke="#166534" stroke-width="1" opacity="0.96" />
      <path d="M38 54 Q34 24 60 22 Q86 24 82 54 L78 68 Q60 74 42 68 Z" fill="#15803D" stroke="#86EFAC" stroke-width="1.3" />
      <path d="M34 44 Q60 26 86 44 L82 54 Q60 38 38 54 Z" fill="#166534" stroke="#86EFAC" stroke-width="1.2" />
      <path d="M78 34 Q92 22 102 18 Q96 34 84 42 Z" fill="#FBBF24" stroke="#B45309" stroke-width="1.2" />
      <path d="M84 30 Q86 22 92 20" fill="none" stroke="#FEF3C7" stroke-width="1.4" />
      <circle cx="60" cy="50" r="24" fill="#FFE3C4" stroke="#D6A97A" stroke-width="1.2" />
      <path d="M38 46 Q38 28 60 26 Q82 28 82 46 Q72 36 60 34 Q48 36 38 46 Z" fill="#92400E" />
      <path d="M35 50 Q30 46 32 42 Q38 40 40 46 Z" fill="#FFE3C4" stroke="#D6A97A" stroke-width="1" />
      <path d="M85 50 Q90 46 88 42 Q82 40 80 46 Z" fill="#FFE3C4" stroke="#D6A97A" stroke-width="1" />
      <ellipse cx="50" cy="51" rx="4.4" ry="5.4" fill="#166534" />
      <ellipse cx="70" cy="51" rx="4.4" ry="5.4" fill="#166534" />
      <circle cx="51.6" cy="49.4" r="1.8" fill="#FFFFFF" />
      <circle cx="71.6" cy="49.4" r="1.8" fill="#FFFFFF" />
      <path d="M54 62 Q60 67 66 62" fill="none" stroke="#92400E" stroke-width="1.6" stroke-linecap="round" />
      <path d="M40 76 Q60 82 80 76" fill="none" stroke="#BBF7D0" stroke-width="3" stroke-linecap="round" />
    </g>

    <!-- 7 发条技师 -->
    <g v-else-if="hero.id === 'engineer'">
      <g>
        <circle cx="28" cy="86" r="12" fill="#0E7490" stroke="#67E8F9" stroke-width="1.4" />
        <circle cx="28" cy="86" r="5" fill="#164E63" stroke="#A5F3FC" stroke-width="1.2" />
        <path d="M28 72 L28 76 M28 96 L28 100 M14 86 L18 86 M38 86 L42 86 M18 76 L21 79 M35 93 L38 96 M38 76 L35 79 M21 93 L18 96" stroke="#67E8F9" stroke-width="2" />
      </g>
      <path d="M36 80 Q60 72 84 80 L88 114 Q60 124 32 114 Z" fill="#0F766E" stroke="#99F6E4" stroke-width="1.3" />
      <rect x="46" y="108" width="12" height="20" rx="4" fill="#334155" />
      <rect x="62" y="108" width="12" height="20" rx="4" fill="#334155" />
      <rect x="43" y="122" width="17" height="7" rx="3" fill="#F59E0B" />
      <rect x="60" y="122" width="17" height="7" rx="3" fill="#F59E0B" />
      <path d="M42 82 Q60 74 78 82 L76 104 Q60 112 44 104 Z" fill="#14B8A6" stroke="#CCFBF1" stroke-width="1.2" />
      <g>
        <circle cx="60" cy="94" r="8" fill="#0F172A" stroke="#FBBF24" stroke-width="2" />
        <circle cx="60" cy="94" r="3" fill="#67E8F9" />
      </g>
      <path d="M28 80 Q20 84 18 94" fill="none" stroke="#FFE3C4" stroke-width="7" stroke-linecap="round" />
      <g>
        <rect x="86" y="64" width="28" height="18" rx="6" transform="rotate(-18 100 73)" fill="#475569" stroke="#94A3B8" stroke-width="1.4" />
        <rect x="108" y="58" width="10" height="14" rx="3" transform="rotate(-18 113 65)" fill="#F59E0B" />
        <circle cx="90" cy="78" r="6" fill="#22D3EE" stroke="#E0F2FE" stroke-width="1.3" :filter="`url(#${gid('glow')})`" />
        <rect x="94" y="76" width="5" height="18" rx="2" fill="#64748B" />
      </g>
      <path d="M34 70 Q30 48 40 34 L45 52 Q52 38 60 36 Q68 38 75 52 L80 34 Q90 48 86 70 Z" fill="#EA580C" stroke="#9A3412" stroke-width="1.2" />
      <circle cx="60" cy="50" r="25" fill="#FFE3C4" stroke="#D6A97A" stroke-width="1.2" />
      <path d="M36 48 Q32 24 56 20 Q60 14 64 20 Q88 24 84 48 Q76 34 60 34 Q44 34 36 48 Z" fill="#F97316" stroke="#9A3412" stroke-width="1.2" />
      <path d="M46 16 L44 28 M60 10 L60 26 M74 16 L78 28" stroke="#F97316" stroke-width="4" stroke-linecap="round" />
      <path d="M36 38 Q60 26 84 38 L82 46 Q60 36 38 46 Z" fill="#F59E0B" stroke="#92400E" stroke-width="1.1" />
      <circle cx="47" cy="42" r="6" fill="#0E7490" stroke="#FDE68A" stroke-width="2" />
      <circle cx="73" cy="42" r="6" fill="#0E7490" stroke="#FDE68A" stroke-width="2" />
      <path d="M53 42 L67 42" stroke="#FDE68A" stroke-width="2" />
      <circle cx="45" cy="40" r="1.6" fill="#A5F3FC" />
      <circle cx="71" cy="40" r="1.6" fill="#A5F3FC" />
      <ellipse cx="50" cy="53" rx="4.2" ry="5.4" fill="#7C2D12" />
      <ellipse cx="70" cy="53" rx="4.2" ry="5.4" fill="#7C2D12" />
      <circle cx="51.4" cy="51.4" r="1.7" fill="#FFFFFF" />
      <circle cx="71.4" cy="51.4" r="1.7" fill="#FFFFFF" />
      <path d="M54 64 Q60 69 66 63" fill="none" stroke="#7C2D12" stroke-width="1.7" stroke-linecap="round" />
      <path d="M92 88 L100 84 L106 92 L98 97 Z" fill="#94A3B8" stroke="#E2E8F0" stroke-width="1" />
    </g>

    <!-- 8 圣光祭司 -->
    <g v-else-if="hero.id === 'priest'">
      <path d="M36 74 Q18 62 12 82 Q20 96 34 92 Z" fill="#FFFFFF" opacity="0.78" stroke="#FDE68A" stroke-width="1.2" />
      <path d="M84 74 Q102 62 108 82 Q100 96 86 92 Z" fill="#FFFFFF" opacity="0.78" stroke="#FDE68A" stroke-width="1.2" />
      <path d="M32 80 Q60 72 88 80 L100 126 Q60 138 20 126 Z" fill="#FFFBEB" stroke="#FBBF24" stroke-width="1.5" />
      <path d="M44 86 L76 86 L84 126 Q60 132 36 126 Z" fill="#FEF3C7" />
      <path d="M60 88 L64 100 L76 104 L64 108 L60 122 L56 108 L44 104 L56 100 Z" fill="#F59E0B" opacity="0.92" />
      <path d="M34 82 Q60 74 86 82" fill="none" stroke="#FBBF24" stroke-width="3" />
      <circle cx="32" cy="126" r="0" />
      <g>
        <rect x="98" y="42" width="4" height="86" rx="2" fill="#B45309" />
        <circle cx="100" cy="28" r="16" fill="#FDE68A" opacity="0.38" :filter="`url(#${gid('glow')})`" />
        <circle cx="100" cy="28" r="11" fill="#FFFBEB" stroke="#FBBF24" stroke-width="2" />
        <path d="M100 18 L100 38 M90 28 L110 28" stroke="#F59E0B" stroke-width="3" stroke-linecap="round" />
        <circle cx="100" cy="28" r="3.5" fill="#FDE68A" />
      </g>
      <ellipse cx="60" cy="15" rx="21" ry="6.5" fill="none" stroke="#FDE68A" stroke-width="3" :filter="`url(#${gid('glow')})`" />
      <path d="M32 74 Q30 50 40 36 L45 56 Q52 40 60 38 Q68 40 75 56 L80 36 Q90 50 88 74 Z" fill="#F5F5F4" stroke="#D6D3D1" stroke-width="1.2" />
      <circle cx="60" cy="52" r="25" fill="#FFE3C4" stroke="#D6A97A" stroke-width="1.2" />
      <path d="M36 48 Q34 26 60 22 Q86 26 84 48 Q76 36 60 34 Q44 36 36 48 Z" fill="#E7E5E4" />
      <path d="M42 34 Q50 22 60 20 Q70 22 78 34 L74 38 Q66 30 60 30 Q54 30 46 38 Z" fill="#FDE68A" stroke="#D97706" stroke-width="1.1" />
      <circle cx="60" cy="24" r="4" fill="#F59E0B" stroke="#FFFBEB" stroke-width="1.3" />
      <path d="M46 40 Q50 32 54 40 M74 40 Q70 32 66 40" fill="none" stroke="#D97706" stroke-width="1.8" stroke-linecap="round" />
      <ellipse cx="50" cy="52" rx="4" ry="5" fill="#0E7490" />
      <ellipse cx="70" cy="52" rx="4" ry="5" fill="#0E7490" />
      <circle cx="51.4" cy="50.4" r="1.7" fill="#FFFFFF" />
      <circle cx="71.4" cy="50.4" r="1.7" fill="#FFFFFF" />
      <path d="M54 63 Q60 67 66 63" fill="none" stroke="#B45309" stroke-width="1.6" stroke-linecap="round" />
      <path d="M38 77 Q60 84 82 77" fill="none" stroke="#FDE68A" stroke-width="3" stroke-linecap="round" />
    </g>

    <!-- 9 雷霆枪骑 -->
    <g v-else-if="hero.id === 'lancer'">
      <path d="M34 76 Q18 80 12 112 L28 104 L40 116 Z" fill="#7C3AED" stroke="#C4B5FD" stroke-width="1.2" opacity="0.92" />
      <path d="M36 80 Q60 72 84 80 L88 114 Q60 122 32 114 Z" fill="#4C1D95" stroke="#C4B5FD" stroke-width="1.3" />
      <rect x="46" y="108" width="12" height="20" rx="4" fill="#1E1B4B" />
      <rect x="62" y="108" width="12" height="20" rx="4" fill="#1E1B4B" />
      <rect x="43" y="122" width="17" height="7" rx="3" fill="#A78BFA" />
      <rect x="60" y="122" width="17" height="7" rx="3" fill="#A78BFA" />
      <path d="M40 82 Q60 74 80 82 L78 104 Q60 111 42 104 Z" fill="#6D28D9" stroke="#DDD6FE" stroke-width="1.2" />
      <path d="M50 86 Q60 82 70 86 L67 98 Q60 102 53 98 Z" fill="#F5F3FF" />
      <path d="M52 90 Q56 86 60 90 Q64 94 68 90" fill="none" stroke="#7C3AED" stroke-width="2" stroke-linecap="round" />
      <path d="M32 82 Q24 86 22 96" fill="none" stroke="#C4B5FD" stroke-width="7" stroke-linecap="round" />
      <circle cx="23" cy="101" r="7" fill="#A78BFA" stroke="#EDE9FE" stroke-width="1.2" />
      <g>
        <path d="M92 30 L104 36 L74 128 L66 124 Z" fill="#78350F" stroke="#FDE68A" stroke-width="1.2" />
        <path d="M92 30 L100 34 L70 125 L66 123 Z" fill="#F59E0B" opacity="0.8" />
        <path d="M86 24 L98 16 L104 38 L91 46 L96 34 L84 36 Z" fill="#E9D5FF" stroke="#7C3AED" stroke-width="1.5" />
        <path d="M82 18 L88 10 L92 22 L86 28 Z" fill="#A78BFA" />
        <path d="M92 44 L104 42 L96 54 Z" fill="#DDD6FE" stroke="#7C3AED" stroke-width="1.2" />
      </g>
      <path d="M96 54 Q104 52 108 44" fill="none" stroke="#A78BFA" stroke-width="2" stroke-linecap="round" opacity="0.8" />
      <circle cx="60" cy="52" r="25" fill="#FFE3C4" stroke="#D6A97A" stroke-width="1.2" />
      <path d="M34 46 Q30 22 60 20 Q90 22 86 46 Q78 36 60 34 Q42 36 34 46 Z" fill="#E9D5FF" stroke="#7C3AED" stroke-width="1.3" />
      <path d="M34 40 Q60 20 86 40 L82 52 Q60 32 38 52 Z" fill="#7C3AED" stroke="#DDD6FE" stroke-width="1.2" />
      <path d="M40 34 Q30 18 34 8 Q46 18 48 30 Z" fill="#A78BFA" stroke="#4C1D95" stroke-width="1.1" />
      <path d="M80 34 Q90 18 86 8 Q74 18 72 30 Z" fill="#A78BFA" stroke="#4C1D95" stroke-width="1.1" />
      <path d="M52 12 Q60 2 68 12 L64 20 L56 20 Z" fill="#FB7185" stroke="#BE123C" stroke-width="1.1" />
      <ellipse cx="50" cy="53" rx="4.2" ry="5.2" fill="#4C1D95" />
      <ellipse cx="70" cy="53" rx="4.2" ry="5.2" fill="#4C1D95" />
      <circle cx="51.4" cy="51.4" r="1.7" fill="#FFFFFF" />
      <circle cx="71.4" cy="51.4" r="1.7" fill="#FFFFFF" />
      <path d="M44 46 L55 50 M76 46 L65 50" stroke="#4C1D95" stroke-width="1.6" stroke-linecap="round" />
      <path d="M55 64 L60 62 L65 64" fill="none" stroke="#6D28D9" stroke-width="1.8" stroke-linecap="round" />
      <path d="M38 76 Q60 82 82 76" fill="none" stroke="#C4B5FD" stroke-width="3" stroke-linecap="round" />
    </g>

    <!-- 10 时空占星 -->
    <g v-else>
      <g opacity="0.9">
        <path d="M14 50 L16 56 L22 58 L16 60 L14 66 L12 60 L6 58 L12 56 Z" fill="#EDE9FE" />
        <path d="M106 24 L108 30 L114 32 L108 34 L106 40 L104 34 L98 32 L104 30 Z" fill="#C4B5FD" />
        <circle cx="102" cy="68" r="2.2" fill="#FDE68A" />
        <circle cx="20" cy="86" r="1.8" fill="#E0E7FF" />
      </g>
      <path d="M30 78 Q60 70 90 78 L102 128 Q60 138 18 128 Z" fill="#1E1B4B" stroke="#A5B4FC" stroke-width="1.4" />
      <path d="M40 84 Q60 76 80 84 L86 128 Q60 135 34 128 Z" fill="#312E81" />
      <path d="M46 92 L54 100 L60 90 L66 100 L74 92" fill="none" stroke="#C4B5FD" stroke-width="1.6" />
      <circle cx="42" cy="112" r="2" fill="#FDE68A" />
      <circle cx="58" cy="118" r="1.6" fill="#BAE6FD" />
      <circle cx="76" cy="112" r="1.8" fill="#FDE68A" />
      <circle cx="68" cy="126" r="1.4" fill="#C4B5FD" />
      <path d="M32 80 Q60 72 88 80 L86 102 Q60 110 34 102 Z" fill="#4C1D95" stroke="#C4B5FD" stroke-width="1.2" />
      <path d="M60 84 L62 90 L68 92 L62 94 L60 100 L58 94 L52 92 L58 90 Z" fill="#FDE68A" />
      <g>
        <circle cx="20" cy="102" r="13" fill="#312E81" opacity="0.55" stroke="#C4B5FD" stroke-width="1.4" />
        <circle cx="20" cy="102" r="8" fill="none" stroke="#FDE68A" stroke-width="1.2" stroke-dasharray="2 2" />
        <path d="M20 92 L20 112 M10 102 L30 102" stroke="#A5B4FC" stroke-width="1.2" />
        <circle cx="20" cy="102" r="2.4" fill="#FDE68A" />
      </g>
      <path d="M32 72 Q30 48 42 34 L47 56 Q54 40 60 38 Q66 40 73 56 L78 34 Q90 48 88 72 Z" fill="#C4B5FD" stroke="#8B5CF6" stroke-width="1.2" />
      <path d="M60 18 Q74 22 80 36 Q74 32 68 34 Q66 44 60 48 Q54 44 52 34 Q46 32 40 36 Q46 22 60 18 Z" fill="#1E1B4B" stroke="#A5B4FC" stroke-width="1.5" />
      <path d="M52 28 Q56 20 60 20 Q64 20 68 28" fill="none" stroke="#FDE68A" stroke-width="2" />
      <circle cx="45" cy="39" r="2.2" fill="#FDE68A" />
      <circle cx="75" cy="39" r="2.2" fill="#FDE68A" />
      <circle cx="60" cy="24" r="2.4" fill="#BAE6FD" />
      <circle cx="60" cy="52" r="25" fill="#FFE3C4" stroke="#D6A97A" stroke-width="1.2" />
      <path d="M36 48 Q34 28 60 26 Q86 28 84 48 Q74 38 60 36 Q46 38 36 48 Z" fill="#E0E7FF" />
      <path d="M42 32 Q60 18 78 32 L74 38 Q60 26 46 38 Z" fill="#312E81" stroke="#A5B4FC" stroke-width="1.1" />
      <ellipse cx="50" cy="53" rx="4.4" ry="5.6" fill="#5B21B6" />
      <ellipse cx="70" cy="53" rx="4.4" ry="5.6" fill="#5B21B6" />
      <circle cx="51.6" cy="51.2" r="1.8" fill="#FFFFFF" />
      <circle cx="71.6" cy="51.2" r="1.8" fill="#FFFFFF" />
      <circle cx="53" cy="49.6" r="0.8" fill="#C4B5FD" />
      <circle cx="73" cy="49.6" r="0.8" fill="#C4B5FD" />
      <path d="M55 63 Q60 67 65 63" fill="none" stroke="#6D28D9" stroke-width="1.6" stroke-linecap="round" />
      <path d="M38 76 Q60 82 82 76" fill="none" stroke="#DDD6FE" stroke-width="3" stroke-linecap="round" />
      <path d="M90 98 Q98 90 104 94" fill="none" stroke="#C4B5FD" stroke-width="2" stroke-linecap="round" opacity="0.8" />
    </g>
  </svg>
</template>

<script setup>
import { computed, useId } from 'vue'
import { heroById } from '../utils/chibiHeroes.js'

const props = defineProps({
  hero: { type: Object, default: null },
  size: { type: Number, default: 64 },
  active: { type: Boolean, default: false },
})

const rawUid = useId()
const uid = String(rawUid || 'chibi').replace(/[^a-zA-Z0-9_-]/g, '')
const hero = computed(() => props.hero || heroById(props.hero?.id))

function gid(name) {
  return `chibi-${uid}-${name}`
}

const rootStyle = computed(() => ({
  width: `${props.size}px`,
  height: `${Math.round(props.size * 1.2)}px`,
  '--hero-color': hero.value.color,
  '--hero-glow': hero.value.glow,
  '--hero-accent': hero.value.accent,
}))
</script>

<style scoped>
.chibi-sprite {
  display: block;
  flex: 0 0 auto;
  overflow: visible;
  filter: drop-shadow(0 4px 5px rgba(2, 6, 23, 0.38));
  user-select: none;
  pointer-events: none;
}

.sprite-aura {
  opacity: 0.85;
}

.chibi-sprite:hover .sprite-aura,
.chibi-sprite.active .sprite-aura {
  opacity: 1;
}
</style>
