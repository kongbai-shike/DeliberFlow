<template>
  <aside class="roster-card df-card" :class="{ 'is-compact': compact }" aria-label="参战阵容">
    <header class="df-card-head roster-head">
      <span class="df-card-title">
        <span class="hud-dot"></span>
        参战阵容
      </span>
      <span class="df-tag roster-count df-num">{{ roster.length }} 席</span>
    </header>

    <div ref="listEl" class="roster-list">
      <button
        v-for="row in roster"
        :key="row.id"
        type="button"
        class="roster-item"
        :class="{
          active: row.active,
          spoked: row.count > 0,
          dim: row.dim,
          focused: row.active,
          attacking: row.id === attackAgent && (phase === 'lunge' || phase === 'return'),
          'phase-focus': row.id === attackAgent && phase === 'focus',
          'phase-lunge': row.id === attackAgent && phase === 'lunge',
          'phase-return': row.id === attackAgent && phase === 'return',
        }"
        :data-agent-id="row.id"
        :data-hero-id="row.hero.id"
        :data-attack-seq="attackSeq"
        :data-phase="row.id === attackAgent ? phase : 'idle'"
        :style="{
          '--agent-color': row.color,
          '--hero-color': row.hero.color,
          '--hero-glow': row.hero.glow,
          '--hero-accent': row.hero.accent,
          '--lunge-x': row.id === attackAgent ? lungeX + 'px' : '0px',
          '--lunge-y': row.id === attackAgent ? lungeY + 'px' : '0px',
        }"
        :aria-pressed="row.active"
        :title="`${row.name}${row.role ? ' · ' + row.role : ''}`"
        @click="$emit('select', row.id)"
      >
        <span class="roster-portrait">
          <span class="roster-chibi">
            <span class="chibi-bob">
              <ChibiSprite :hero="row.hero" :size="heroSize" :active="row.active" />
            </span>
            <span
              v-if="row.id === attackAgent && (phase === 'focus' || phase === 'lunge')"
              :key="'ring-' + attackSeq"
              class="hero-charge-ring"
              aria-hidden="true"
            ></span>
          </span>
          <span class="roster-class-badge" :title="`${row.hero.name} · ${row.hero.skillName}`">
            <i aria-hidden="true">{{ row.hero.glyph }}</i>{{ row.hero.title }}
          </span>
        </span>
        <span class="roster-main">
          <span class="roster-top">
            <span class="roster-name">{{ row.name }}</span>
            <span class="roster-state" :class="{ active: row.active }">
              <i class="state-dot"></i>{{ row.stateLabel }}
            </span>
          </span>
          <span class="roster-role">{{ row.role || '参战角色' }}</span>

          <span class="roster-energy">
            <span class="energy-head">
              <span>信心能量</span>
              <b class="df-num">{{ row.confidencePct == null ? '—' : row.confidencePct + '%' }}</b>
            </span>
            <span class="energy-track" aria-hidden="true">
              <span
                class="energy-fill"
                :style="{ width: (row.confidencePct || 0) + '%' }"
              ></span>
            </span>
          </span>

          <span class="roster-meta">
            <span class="roster-strikes">已出招 <b class="df-num">{{ row.count }}</b> 次</span>
            <span v-if="row.lastLabel" class="roster-last df-mono">{{ row.lastLabel }}</span>
          </span>
          <span v-if="row.latestSkill" class="roster-skill" :class="'tone-' + row.latestSkill.tone">
            {{ row.latestSkill.glyph }} {{ row.latestSkill.label }}
          </span>
          <span v-if="row.position" class="roster-position" :title="row.position">{{ row.position }}</span>
        </span>
        <span v-if="row.id === attackAgent && phase === 'lunge'" :key="'pulse-' + attackSeq" class="roster-strike-flash" aria-hidden="true"></span>
      </button>
    </div>

    <p v-if="!roster.length" class="roster-empty df-muted">本场没有记录到参战角色。</p>
  </aside>
</template>

<script setup>
import { computed, ref } from 'vue'
import ChibiSprite from './ChibiSprite.vue'

const props = defineProps({
  roster: { type: Array, default: () => [] },
  attackAgent: { type: String, default: '' },
  attackSeq: { type: Number, default: 0 },
  phase: { type: String, default: 'idle' },
  lungeX: { type: Number, default: 0 },
  lungeY: { type: Number, default: 0 },
})
defineEmits(['select'])

const listEl = ref(null)
const compact = computed(() => props.roster.length >= 6)
const heroSize = computed(() => (compact.value ? 36 : 58))

function findAgentEl(agentId) {
  const root = listEl.value
  if (!root) return null
  const items = root.querySelectorAll('.roster-item')
  for (const el of items) {
    if (el.dataset.agentId === String(agentId)) return el
  }
  return null
}

function getAgentRect(agentId) {
  const el = findAgentEl(agentId)
  return el ? el.getBoundingClientRect() : null
}

function getHeroRect(agentId) {
  const el = findAgentEl(agentId)
  const sprite = el ? el.querySelector('.chibi-sprite') : null
  const target = sprite || el
  return target ? target.getBoundingClientRect() : null
}

defineExpose({ getAgentRect, getHeroRect })
</script>

<style scoped>
.roster-card {
  position: relative;
  z-index: 3;
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: visible;
}

.roster-head {
  gap: 8px;
}

.hud-dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  margin-right: 7px;
  border-radius: 50%;
  background: var(--df-cyan);
  box-shadow: 0 0 10px var(--df-cyan);
  vertical-align: middle;
}

.roster-count {
  font-size: 11px;
  letter-spacing: 0.06em;
}

.roster-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px;
  overflow: visible;
}

.roster-item {
  --agent-color: var(--df-cyan);
  --hero-color: var(--agent-color);
  --hero-glow: var(--agent-color);
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 9px 9px 8px;
  border: 1px solid var(--df-border);
  border-radius: 10px;
  background: rgba(17, 25, 40, 0.55);
  color: var(--df-text);
  text-align: left;
  font-family: inherit;
  cursor: pointer;
  transform-origin: 50% 50%;
  will-change: transform;
  transition: border-color 0.18s ease, background 0.18s ease, transform 0.28s ease,
    opacity 0.2s ease, filter 0.2s ease, box-shadow 0.18s ease;
}

.roster-item:hover {
  border-color: var(--df-border-strong);
  background: rgba(22, 32, 51, 0.8);
}

.roster-item:focus-visible {
  outline: 2px solid var(--df-cyan);
  outline-offset: 2px;
}

.roster-item.active {
  border-color: var(--hero-color, var(--agent-color));
  background: linear-gradient(135deg, rgba(56, 189, 248, 0.09), rgba(17, 25, 40, 0.85));
  box-shadow: 0 0 0 1px color-mix(in srgb, var(--hero-color, var(--agent-color)) 35%, transparent),
    0 0 22px -8px var(--hero-color, var(--agent-color));
}

.roster-item.dim {
  opacity: 0.52;
  filter: saturate(0.7) brightness(0.86);
  transform: scale(0.972);
}

.roster-item.dim:hover {
  opacity: 0.86;
  filter: none;
}

.roster-item.attacking {
  border-color: var(--hero-color, var(--agent-color));
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--hero-color, var(--agent-color)) 55%, transparent),
    0 0 30px -6px var(--hero-color, var(--agent-color));
}

.roster-item.phase-focus {
  transition: border-color 0.18s ease, background 0.18s ease, opacity 0.2s ease,
    filter 0.2s ease, box-shadow 0.18s ease;
  transform: translate3d(0, 0, 0);
  border-color: var(--hero-color, var(--agent-color));
  box-shadow:
    0 0 0 1px color-mix(in srgb, var(--hero-color, var(--agent-color)) 52%, transparent),
    0 0 30px -7px var(--hero-color, var(--agent-color)),
    inset 0 0 26px -18px var(--hero-accent, #ffffff);
  z-index: 4;
}

.roster-item.phase-lunge {
  transform: translate3d(var(--lunge-x, 0px), var(--lunge-y, 0px), 0);
  transition: transform 280ms cubic-bezier(0.18, 0.78, 0.24, 1);
  z-index: 6;
  border-color: var(--hero-color, var(--agent-color));
  box-shadow:
    0 0 0 2px color-mix(in srgb, var(--hero-color, var(--agent-color)) 58%, transparent),
    0 0 34px -5px var(--hero-color, var(--agent-color));
}

.roster-item.phase-return {
  transform: translate3d(0, 0, 0);
  transition: transform 400ms cubic-bezier(0.22, 0.72, 0.28, 1);
  z-index: 5;
}

.roster-item.phase-focus .roster-chibi,
.roster-item.phase-return .roster-chibi,
.roster-item.phase-lunge .roster-chibi {
  transition: none;
}

.chibi-bob {
  position: relative;
  z-index: 1;
  display: block;
  will-change: transform;
}

.roster-item.phase-focus .chibi-bob {
  animation: chibi-charge 300ms cubic-bezier(0.2, 0.8, 0.3, 1) both;
}

.roster-item.phase-lunge .chibi-bob {
  filter: brightness(1.18) drop-shadow(0 0 9px var(--hero-color));
}

.roster-item.phase-return .chibi-bob {
  animation: chibi-settle 400ms ease-out both;
}

@keyframes chibi-charge {
  0% {
    transform: translateY(0) scale(1);
  }
  38% {
    transform: translateY(4px) scale(0.92, 0.96);
  }
  100% {
    transform: translateY(-5px) scale(1.09);
  }
}

@keyframes chibi-settle {
  0% {
    transform: translateY(-4px) scale(1.07);
  }
  100% {
    transform: translateY(0) scale(1);
  }
}

.roster-strike-flash {
  position: absolute;
  inset: 0;
  z-index: 2;
  pointer-events: none;
  border-radius: inherit;
  background:
    radial-gradient(circle at 26% 34%, color-mix(in srgb, var(--agent-color) 60%, transparent), transparent 58%),
    linear-gradient(100deg, transparent 0%, color-mix(in srgb, var(--agent-color) 30%, transparent) 48%, transparent 100%);
  mix-blend-mode: screen;
  animation: roster-flash 520ms ease-out both;
}

@keyframes roster-flash {
  0% {
    opacity: 0;
    transform: translateX(-28%);
  }
  26% {
    opacity: 0.95;
    transform: translateX(0);
  }
  100% {
    opacity: 0;
    transform: translateX(26%);
  }
}

.roster-portrait {
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1px;
  width: 58px;
  min-width: 0;
}

.roster-chibi {
  position: relative;
  display: inline-flex;
  align-items: flex-end;
  justify-content: center;
  transform-origin: 50% 80%;
}

.hero-charge-ring {
  position: absolute;
  left: 50%;
  bottom: -2px;
  z-index: 0;
  width: 68px;
  height: 24px;
  margin-left: -34px;
  border-radius: 50%;
  border: 2px solid color-mix(in srgb, var(--hero-color) 72%, transparent);
  background: conic-gradient(
    from 0deg,
    transparent 0deg 40deg,
    color-mix(in srgb, var(--hero-color) 70%, transparent) 40deg 140deg,
    transparent 140deg 220deg,
    color-mix(in srgb, var(--hero-accent) 80%, transparent) 220deg 320deg,
    transparent 320deg
  );
  box-shadow: 0 0 16px -2px var(--hero-color);
  opacity: 0.95;
  pointer-events: none;
  animation: hero-ring-spin 1.1s linear infinite;
}

@keyframes hero-ring-spin {
  to {
    transform: rotate(360deg) scaleY(0.42);
  }
}

.roster-class-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 2px;
  max-width: 100%;
  padding: 1px 4px;
  border: 1px solid color-mix(in srgb, var(--hero-color) 48%, transparent);
  border-radius: 999px;
  background: color-mix(in srgb, var(--hero-color) 20%, rgba(7, 11, 20, 0.82));
  color: #F8FAFC;
  font-size: 8.5px;
  font-weight: 700;
  line-height: 1.4;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.roster-class-badge i {
  flex: 0 0 auto;
  font-style: normal;
  font-size: 9px;
  line-height: 1;
  color: var(--hero-color);
}

.is-compact .roster-item {
  padding: 4px 7px;
  gap: 7px;
  border-radius: 8px;
}

.is-compact .roster-list {
  gap: 5px;
  padding: 7px;
}

.is-compact .roster-portrait {
  width: 46px;
}

.is-compact .roster-class-badge {
  max-width: 46px;
  padding: 0 3px;
  font-size: 7.8px;
  line-height: 1.35;
}

.is-compact .roster-class-badge i {
  display: none;
}

.is-compact .roster-main {
  gap: 1px;
}

.is-compact .roster-name {
  font-size: 11.5px;
}

.is-compact .roster-role,
.is-compact .roster-position,
.is-compact .roster-last {
  display: none;
}

.is-compact .roster-state {
  font-size: 9px;
}

.is-compact .roster-energy {
  margin-top: 0;
  gap: 1px;
}

.is-compact .energy-head {
  display: none;
}

.is-compact .roster-meta {
  margin-top: 0;
  font-size: 9px;
}

.is-compact .roster-strikes b {
  font-size: 9.5px;
}

.is-compact .roster-skill {
  padding: 0 4px;
  font-size: 8.5px;
  line-height: 1.4;
}

.roster-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.roster-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  min-width: 0;
}

.roster-name {
  min-width: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--df-text-strong);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.roster-state {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 10px;
  line-height: 1;
  color: var(--df-text-dim);
  white-space: nowrap;
}

.state-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
  opacity: 0.6;
}

.roster-state.active {
  color: var(--df-amber);
}

.roster-state.active .state-dot {
  background: var(--df-amber);
  box-shadow: 0 0 8px var(--df-amber);
  opacity: 1;
  animation: state-blink 0.9s ease-in-out infinite;
}

@keyframes state-blink {
  50% {
    opacity: 0.25;
  }
}

.roster-role {
  font-size: 10.5px;
  line-height: 1.35;
  color: var(--df-text-dim);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.roster-energy {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-top: 2px;
}

.energy-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px;
  font-size: 10px;
  color: var(--df-text-soft);
}

.energy-head b {
  font-size: 11px;
  color: var(--df-text-strong);
}

.energy-track {
  display: block;
  height: 4px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.18);
  overflow: hidden;
}

.energy-fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--agent-color), color-mix(in srgb, var(--agent-color) 55%, #ffffff));
  box-shadow: 0 0 8px -1px var(--agent-color);
  transition: width 0.35s ease;
}

.roster-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  margin-top: 1px;
  font-size: 10px;
  color: var(--df-text-dim);
}

.roster-strikes b {
  color: var(--df-text-soft);
  font-size: 11px;
}

.roster-last {
  font-size: 10px;
  color: var(--df-cyan);
}

.roster-skill {
  align-self: flex-start;
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 1px 6px;
  border: 1px solid transparent;
  border-radius: 999px;
  font-size: 9.5px;
  line-height: 1.5;
  letter-spacing: 0.03em;
}

.roster-skill.tone-amber {
  color: var(--df-amber);
  background: var(--df-amber-soft);
  border-color: rgba(245, 158, 11, 0.32);
}

.roster-skill.tone-crimson {
  color: #FCA5B5;
  background: var(--df-crimson-soft);
  border-color: rgba(244, 63, 94, 0.35);
}

.roster-skill.tone-emerald {
  color: #6EE7B7;
  background: var(--df-emerald-soft);
  border-color: rgba(16, 185, 129, 0.35);
}

.roster-skill.tone-cyan {
  color: var(--df-cyan);
  background: var(--df-cyan-soft);
  border-color: var(--df-primary-border);
}

.roster-skill.tone-violet {
  color: #C4B5FD;
  background: var(--df-violet-soft);
  border-color: var(--df-violet-border);
}

.roster-position {
  font-size: 10.5px;
  line-height: 1.4;
  color: var(--df-text-soft);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.roster-empty {
  padding: 14px 16px;
  font-size: 12px;
}

@media (max-width: 1024px) {
  .roster-list {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    overflow: visible;
  }
}

@media (max-width: 640px) {
  .roster-list {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 8px 8px 10px;
  }

  .is-compact .roster-list {
    gap: 9px;
    padding: 6px 7px 8px;
  }

  .roster-position {
    -webkit-line-clamp: 1;
  }
}

@media (prefers-reduced-motion: reduce) {
  .roster-item,
  .roster-item.phase-focus,
  .roster-item.phase-lunge,
  .roster-item.phase-return {
    transform: none !important;
    transition: none !important;
  }

  .roster-item.phase-focus .chibi-bob,
  .roster-item.phase-return .chibi-bob,
  .hero-charge-ring,
  .roster-strike-flash {
    animation: none !important;
    display: none;
  }

  .roster-item.dim {
    transform: none;
  }
}
</style>
