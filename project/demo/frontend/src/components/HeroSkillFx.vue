<template>
  <span
    class="hero-skill-fx"
    :class="'skill-' + hero.fxType"
    :style="{ '--fx-color': hero.color, '--fx-glow': hero.glow, '--fx-accent': hero.accent }"
    aria-hidden="true"
  >
    <svg class="hero-skill-svg" viewBox="0 0 120 96" preserveAspectRatio="xMidYMid meet">
      <defs>
        <radialGradient :id="gid('core')" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stop-color="#FFFFFF" />
          <stop offset="45%" :stop-color="hero.accent" />
          <stop offset="100%" :stop-color="hero.color" stop-opacity="0.1" />
        </radialGradient>
        <linearGradient :id="gid('metal')" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#FFFFFF" />
          <stop offset="48%" :stop-color="hero.accent" />
          <stop offset="100%" :stop-color="hero.glow" />
        </linearGradient>
        <filter :id="gid('glow')" x="-60%" y="-60%" width="220%" height="220%">
          <feGaussianBlur stdDeviation="3" result="blur" />
          <feMerge>
            <feMergeNode in="blur" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      <!-- 1 圣剑勇者：金色弧光剑气斩 -->
      <g v-if="hero.fxType === 'sword'" :filter="`url(#${gid('glow')})`">
        <path d="M8 80 Q48 4 114 22 Q78 30 48 50 Q26 66 8 80 Z" :fill="hero.color" opacity="0.82" />
        <path d="M14 74 Q52 14 108 26 Q74 36 46 54 Q28 66 14 74 Z" :fill="`url(#${gid('metal')})`" />
        <path d="M22 68 Q56 24 100 28" fill="none" stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" opacity="0.95" />
        <path d="M62 14 L66 24 L76 28 L66 32 L62 42 L58 32 L48 28 L58 24 Z" fill="#FFF7D6" opacity="0.9" />
      </g>

      <!-- 2 星界法师：青蓝奥术星弹 -->
      <g v-else-if="hero.fxType === 'star'" :filter="`url(#${gid('glow')})`">
        <circle cx="60" cy="48" r="27" :fill="hero.color" opacity="0.26" />
        <circle cx="60" cy="48" r="17" :fill="`url(#${gid('core')})`" />
        <ellipse cx="60" cy="48" rx="42" ry="13" fill="none" :stroke="hero.accent" stroke-width="2" opacity="0.8" />
        <ellipse cx="60" cy="48" rx="14" ry="36" fill="none" :stroke="hero.color" stroke-width="1.8" opacity="0.85" />
        <path d="M60 27 L66.5 42.5 L83 44 L70.5 55 L74.5 71 L60 62.5 L45.5 71 L49.5 55 L37 44 L53.5 42.5 Z" fill="#FFFFFF" />
        <circle cx="83" cy="26" r="2.6" fill="#E0F2FE" />
        <circle cx="34" cy="70" r="2" fill="#BAE6FD" />
      </g>

      <!-- 3 铁壁盾卫：翡翠圣盾震荡波 -->
      <g v-else-if="hero.fxType === 'shield'" :filter="`url(#${gid('glow')})`">
        <circle cx="60" cy="48" r="38" fill="none" :stroke="hero.accent" stroke-width="2.4" stroke-dasharray="14 8" opacity="0.85" />
        <circle cx="60" cy="48" r="28" fill="none" :stroke="hero.color" stroke-width="4" opacity="0.85" />
        <path d="M60 16 L84 26 L84 50 Q82 72 60 82 Q38 72 36 50 L36 26 Z" fill="#064E3B" :stroke="hero.accent" stroke-width="3" />
        <path d="M60 25 L76 32 L76 49 Q75 65 60 72 Q45 65 44 49 L44 32 Z" fill="none" :stroke="hero.color" stroke-width="2" />
        <path d="M60 34 L67 48 L60 62 L53 48 Z" fill="#D1FAE5" />
        <path d="M22 48 L14 48 M30 24 L24 16 M90 24 L96 16 M98 48 L106 48" :stroke="hero.color" stroke-width="2.6" stroke-linecap="round" />
      </g>

      <!-- 4 影刃刺客：绯红十字影袭斩 -->
      <g v-else-if="hero.fxType === 'dagger'" :filter="`url(#${gid('glow')})`">
        <path d="M16 18 L102 78 L94 86 L10 28 Z" fill="#E2E8F0" :stroke="hero.color" stroke-width="1.6" />
        <path d="M104 18 L18 78 L26 86 L110 28 Z" fill="#F1F5F9" :stroke="hero.color" stroke-width="1.6" />
        <path d="M14 20 L42 38 M106 20 L78 38" stroke="#FFFFFF" stroke-width="2" opacity="0.9" />
        <path d="M22 34 L42 48 M98 34 L78 48" :stroke="hero.color" stroke-width="3" opacity="0.8" />
        <path d="M60 8 L64 22 L78 26 L64 30 L60 44 L56 30 L42 26 L56 22 Z" :fill="hero.accent" />
        <circle cx="18" cy="48" r="2.2" fill="#FECDD3" />
        <circle cx="104" cy="54" r="2.2" fill="#FECDD3" />
      </g>

      <!-- 5 炼金术士：琥珀抛物线魔药爆弹 -->
      <g v-else-if="hero.fxType === 'potion'" :filter="`url(#${gid('glow')})`">
        <path d="M50 20 L70 20 L70 40 L88 62 Q94 80 74 86 L46 86 Q26 80 32 62 L50 40 Z" fill="#E0F2FE" fill-opacity="0.42" :stroke="hero.accent" stroke-width="3" />
        <path d="M37 66 Q60 58 83 66 Q88 82 72 84 L48 84 Q32 82 37 66 Z" fill="#F59E0B" opacity="0.92" />
        <rect x="47" y="12" width="26" height="10" rx="5" fill="#B45309" :stroke="hero.accent" stroke-width="1.6" />
        <circle cx="54" cy="72" r="4" fill="#FEF3C7" />
        <circle cx="66" cy="67" r="2.8" fill="#FEF3C7" />
        <circle cx="72" cy="77" r="2.2" fill="#FDE68A" />
        <circle cx="28" cy="30" r="4" fill="none" :stroke="hero.color" stroke-width="2" />
        <circle cx="92" cy="40" r="5" fill="none" :stroke="hero.color" stroke-width="2" />
        <path d="M60 4 L64 14 L74 18 L64 22 L60 32 L56 22 L46 18 L56 14 Z" :fill="hero.accent" />
      </g>

      <!-- 6 逐风游侠：翠绿破风箭矢 -->
      <g v-else-if="hero.fxType === 'arrow'" :filter="`url(#${gid('glow')})`">
        <path d="M8 48 L88 48 L104 48" :stroke="hero.color" stroke-width="3" stroke-linecap="round" opacity="0.75" />
        <path d="M20 58 L70 58 M12 38 L62 38" :stroke="hero.accent" stroke-width="1.8" stroke-linecap="round" opacity="0.6" />
        <path d="M86 48 L110 48 L102 36 L118 48 L102 60 Z" fill="#ECFDF5" :stroke="hero.color" stroke-width="1.8" />
        <path d="M20 48 L36 48 L34 34 L22 38 Z" fill="#DCFCE7" :stroke="hero.color" stroke-width="1.6" />
        <path d="M20 48 L36 48 L34 62 L22 58 Z" fill="#BBF7D0" :stroke="hero.color" stroke-width="1.6" />
        <circle cx="114" cy="48" r="3" fill="#FFFFFF" />
        <path d="M42 22 L74 22" :stroke="hero.accent" stroke-width="1.6" stroke-linecap="round" opacity="0.7" />
        <path d="M52 76 L84 76" :stroke="hero.accent" stroke-width="1.6" stroke-linecap="round" opacity="0.7" />
      </g>

      <!-- 7 发条技师：电光脉冲激光束 -->
      <g v-else-if="hero.fxType === 'laser'" :filter="`url(#${gid('glow')})`">
        <rect x="6" y="38" width="108" height="20" rx="10" :fill="hero.color" opacity="0.4" />
        <rect x="10" y="43" width="100" height="10" rx="5" :fill="hero.accent" />
        <path d="M14 48 L100 48" stroke="#FFFFFF" stroke-width="3.4" stroke-linecap="round" />
        <path d="M20 30 L30 40 L24 48 L34 58 L28 68 M58 18 L52 34 L62 42 L56 58 L66 76 M92 24 L84 36 L94 44 L88 58 L98 68" fill="none" :stroke="hero.color" stroke-width="2.6" stroke-linejoin="round" />
        <circle cx="14" cy="48" r="11" fill="#164E63" :stroke="hero.accent" stroke-width="2" />
        <circle cx="14" cy="48" r="5" fill="#FFFFFF" />
        <circle cx="108" cy="48" r="9" fill="none" :stroke="hero.color" stroke-width="2.4" stroke-dasharray="4 4" />
      </g>

      <!-- 8 圣光祭司：金白共鸣圣愈光柱 -->
      <g v-else-if="hero.fxType === 'holy'" :filter="`url(#${gid('glow')})`">
        <rect x="46" y="4" width="28" height="88" rx="14" :fill="hero.color" opacity="0.3" />
        <rect x="53" y="8" width="14" height="80" rx="7" fill="#FFFBEB" opacity="0.9" />
        <path d="M60 12 L60 84 M36 36 L84 36" :stroke="hero.accent" stroke-width="5" stroke-linecap="round" />
        <path d="M60 22 L60 72 M42 40 L78 40" stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" />
        <circle cx="60" cy="44" r="24" fill="none" :stroke="hero.color" stroke-width="2.4" opacity="0.8" />
        <circle cx="60" cy="44" r="32" fill="none" :stroke="hero.accent" stroke-width="1.8" stroke-dasharray="3 7" opacity="0.8" />
        <path d="M18 52 Q28 40 38 46 M102 52 Q92 40 82 46" fill="none" :stroke="hero.color" stroke-width="3" stroke-linecap="round" />
        <path d="M26 16 L34 26 M94 16 L86 26 M26 82 L34 72 M94 82 L86 72" :stroke="hero.accent" stroke-width="2.2" stroke-linecap="round" />
      </g>

      <!-- 9 雷霆枪骑：紫电雷枪突刺 -->
      <g v-else-if="hero.fxType === 'thunder'" :filter="`url(#${gid('glow')})`">
        <path d="M6 60 L58 48 L106 40" :stroke="hero.color" stroke-width="2.4" stroke-dasharray="10 6" opacity="0.8" />
        <path d="M68 50 L116 30 L106 46 L114 52 L96 50 L104 66 L88 54 L74 66 Z" fill="#EDE9FE" :stroke="hero.color" stroke-width="2" />
        <path d="M14 68 L28 56 L22 48 L38 40 L30 30 L48 26 L40 14" fill="none" :stroke="hero.accent" stroke-width="3" stroke-linejoin="round" />
        <path d="M54 78 L64 68 L58 58 L72 46" fill="none" :stroke="hero.color" stroke-width="3" stroke-linejoin="round" />
        <circle cx="46" cy="58" r="2.8" :fill="hero.accent" />
        <circle cx="80" cy="64" r="2.2" fill="#DDD6FE" />
        <path d="M30 80 L34 72 M88 76 L94 70" :stroke="hero.accent" stroke-width="2" stroke-linecap="round" />
      </g>

      <!-- 10 时空占星：星银裁决法阵光印 -->
      <g v-else :filter="`url(#${gid('glow')})`">
        <circle cx="60" cy="48" r="36" fill="none" :stroke="hero.color" stroke-width="2.4" opacity="0.9" />
        <circle cx="60" cy="48" r="29" fill="none" :stroke="hero.accent" stroke-width="2" stroke-dasharray="5 5" opacity="0.85" />
        <path d="M60 8 L71 34 L98 34 L76 50 L85 76 L60 60 L35 76 L44 50 L22 34 L49 34 Z" fill="none" :stroke="hero.accent" stroke-width="2.4" />
        <path d="M60 22 L84 64 L36 64 Z M60 74 L36 32 L84 32 Z" fill="none" :stroke="hero.color" stroke-width="1.8" opacity="0.9" />
        <circle cx="60" cy="48" r="10" :fill="`url(#${gid('core')})`" />
        <circle cx="60" cy="48" r="3" fill="#FFFFFF" />
        <circle cx="88" cy="20" r="2.6" fill="#EDE9FE" />
        <circle cx="28" cy="24" r="2" fill="#C4B5FD" />
        <circle cx="94" cy="74" r="2.2" fill="#FDE68A" />
        <circle cx="24" cy="72" r="1.8" fill="#E0E7FF" />
      </g>
    </svg>
  </span>
</template>

<script setup>
import { computed, useId } from 'vue'
import { heroById } from '../utils/chibiHeroes.js'

const props = defineProps({
  hero: { type: Object, default: null },
})

const rawUid = useId()
const uid = String(rawUid || 'skill').replace(/[^a-zA-Z0-9_-]/g, '')
const hero = computed(() => props.hero || heroById(props.hero?.id))

function gid(name) {
  return `skill-${uid}-${name}`
}
</script>

<style scoped>
.hero-skill-fx {
  display: block;
  width: 100%;
  height: 100%;
  transform-origin: 50% 50%;
  color: var(--fx-color, #FBBF24);
}

.hero-skill-svg {
  display: block;
  width: 100%;
  height: 100%;
  overflow: visible;
}

.skill-sword {
  animation: skill-sword-sweep 0.44s ease-out both;
}

@keyframes skill-sword-sweep {
  0% {
    transform: rotate(-18deg) scale(0.8);
    opacity: 0.2;
  }
  45% {
    transform: rotate(6deg) scale(1.08);
    opacity: 1;
  }
  100% {
    transform: rotate(0deg) scale(1);
    opacity: 0.95;
  }
}

.skill-star {
  animation: skill-star-pulse 0.72s ease-in-out infinite;
}

@keyframes skill-star-pulse {
  50% {
    transform: scale(1.1) rotate(8deg);
    filter: brightness(1.25);
  }
}

.skill-shield {
  animation: skill-shield-wave 0.78s ease-in-out infinite;
}

@keyframes skill-shield-wave {
  50% {
    transform: scale(1.07);
    filter: brightness(1.18);
  }
}

.skill-dagger {
  animation: skill-dagger-cross 0.46s ease-out both;
}

@keyframes skill-dagger-cross {
  0% {
    transform: scale(0.7) rotate(-16deg);
    opacity: 0.15;
  }
  55% {
    transform: scale(1.12) rotate(4deg);
    opacity: 1;
  }
  100% {
    transform: scale(1) rotate(0deg);
    opacity: 0.95;
  }
}

.skill-potion {
  animation: skill-potion-tumble 0.9s linear infinite;
}

@keyframes skill-potion-tumble {
  0% {
    transform: rotate(-16deg);
  }
  50% {
    transform: rotate(16deg);
  }
  100% {
    transform: rotate(-16deg);
  }
}

.skill-arrow {
  animation: skill-arrow-pierce 0.52s ease-out both;
}

@keyframes skill-arrow-pierce {
  0% {
    transform: translateX(-10px) scale(0.92);
    opacity: 0.35;
  }
  60% {
    transform: translateX(4px) scale(1.06);
    opacity: 1;
  }
  100% {
    transform: translateX(0) scale(1);
    opacity: 0.95;
  }
}

.skill-laser {
  animation: skill-laser-flicker 0.34s steps(2, end) infinite;
}

@keyframes skill-laser-flicker {
  50% {
    opacity: 0.72;
    filter: brightness(1.35);
  }
}

.skill-holy {
  animation: skill-holy-pulse 0.82s ease-in-out infinite;
}

@keyframes skill-holy-pulse {
  50% {
    transform: scale(1.06);
    filter: brightness(1.22);
  }
}

.skill-thunder {
  animation: skill-thunder-jolt 0.3s steps(2, end) infinite;
}

@keyframes skill-thunder-jolt {
  50% {
    transform: translate(2px, -2px) rotate(-2deg);
    filter: brightness(1.3);
  }
}

.skill-astral {
  animation: skill-astral-spin 1.8s linear infinite;
}

@keyframes skill-astral-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (prefers-reduced-motion: reduce) {
  .hero-skill-fx {
    animation: none !important;
  }
}
</style>
