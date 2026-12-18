<template>
  <aside class="roster-card df-card" aria-label="参战阵容">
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
        :class="{ active: row.active, spoked: row.count > 0, attacking: row.id === pulseId }"
        :data-agent-id="row.id"
        :data-attack-seq="attackSeq"
        :style="{ '--agent-color': row.color }"
        :aria-pressed="row.active"
        :title="`${row.name}${row.role ? ' · ' + row.role : ''}`"
        @click="$emit('select', row.id)"
      >
        <span class="roster-avatar" :style="{ background: row.color }">{{ row.initial }}</span>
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
        <span v-if="row.id === pulseId" :key="'pulse-' + attackSeq" class="roster-strike-flash" aria-hidden="true"></span>
      </button>
    </div>

    <p v-if="!roster.length" class="roster-empty df-muted">本场没有记录到参战角色。</p>
  </aside>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps({
  roster: { type: Array, default: () => [] },
  attackAgent: { type: String, default: '' },
  attackSeq: { type: Number, default: 0 },
})
defineEmits(['select'])

const listEl = ref(null)
const pulseId = ref('')
let pulseTimer = null

watch(
  () => props.attackSeq,
  async (seq) => {
    if (!seq || !props.attackAgent) return
    if (pulseTimer) clearTimeout(pulseTimer)
    pulseId.value = ''
    await nextTick()
    pulseId.value = props.attackAgent
    pulseTimer = setTimeout(() => {
      pulseId.value = ''
      pulseTimer = null
    }, 560)
  },
)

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

onBeforeUnmount(() => {
  if (pulseTimer) {
    clearTimeout(pulseTimer)
    pulseTimer = null
  }
})

defineExpose({ getAgentRect })
</script>

<style scoped>
.roster-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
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
  overflow-y: auto;
  scrollbar-width: thin;
}

.roster-item {
  --agent-color: var(--df-cyan);
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: flex-start;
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
  transition: border-color 0.18s ease, background 0.18s ease, transform 0.18s ease,
    box-shadow 0.18s ease;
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
  border-color: var(--agent-color);
  background: linear-gradient(135deg, rgba(56, 189, 248, 0.09), rgba(17, 25, 40, 0.85));
  box-shadow: 0 0 0 1px color-mix(in srgb, var(--agent-color) 35%, transparent),
    0 0 22px -8px var(--agent-color);
}

.roster-item.attacking {
  animation: roster-lunge 460ms cubic-bezier(0.2, 0.8, 0.3, 1);
  border-color: var(--agent-color);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--agent-color) 55%, transparent),
    0 0 30px -6px var(--agent-color);
}

@keyframes roster-lunge {
  0% {
    transform: translateX(0) scale(1);
    filter: brightness(1);
  }
  28% {
    transform: translateX(-5px) scale(0.985);
    filter: brightness(1.2);
  }
  52% {
    transform: translateX(8px) scale(1.035);
    filter: brightness(1.4);
  }
  78% {
    transform: translateX(-2px) scale(0.995);
    filter: brightness(1.1);
  }
  100% {
    transform: translateX(0) scale(1);
    filter: brightness(1);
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

.roster-avatar {
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 9px;
  color: #08101c;
  font-size: 14px;
  font-weight: 800;
  box-shadow: 0 0 16px -5px var(--agent-color);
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
    padding: 8px;
  }

  .roster-item {
    align-items: center;
  }

  .roster-position {
    -webkit-line-clamp: 1;
  }
}

@media (prefers-reduced-motion: reduce) {
  .roster-item.attacking,
  .roster-strike-flash {
    animation: none;
  }

  .roster-strike-flash {
    display: none;
  }
}
</style>
