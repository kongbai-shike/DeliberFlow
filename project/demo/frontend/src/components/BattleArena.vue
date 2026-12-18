<template>
  <section class="battle-arena" :data-active-strike="activeFrame?.label || ''">
    <div class="arena-stepper df-card">
      <div class="stepper-head">
        <div class="stepper-title">
          <span class="stepper-kicker">BATTLE REPLAY</span>
          <span class="stepper-name">
            逐击对战舞台
            <b v-if="activeFrame" class="df-mono stepper-current">{{ activeFrame.label }}</b>
            <span v-if="activeFrame" class="stepper-sub">
              / {{ activeFrame.roundLabel }} · {{ activeFrame.meta.name }} · {{ activeFrame.skill.label }}
            </span>
          </span>
        </div>
        <div class="stepper-controls" role="group" aria-label="逐击回放控制">
          <button
            type="button"
            class="df-btn df-btn-sm step-btn"
            :disabled="total <= 0 || activeIndex <= 0"
            @click="selectIndex(activeIndex - 1)"
          >◀ 上一击</button>
          <button
            type="button"
            class="df-btn df-btn-sm step-btn play-btn"
            :class="{ playing }"
            :disabled="total <= 1"
            :aria-pressed="playing"
            @click="togglePlay"
          >{{ playing ? '⏸ 暂停演武' : '▶ 自动演武回放' }}</button>
          <button
            type="button"
            class="df-btn df-btn-sm step-btn"
            :disabled="total <= 0 || activeIndex >= total - 1"
            @click="selectIndex(activeIndex + 1)"
          >下一击 ▶</button>
        </div>
      </div>

      <div class="stepper-position">
        <span class="pos-label df-mono">{{ total ? activeIndex + 1 : 0 }}</span>
        <span class="pos-total">/ {{ total }} 击</span>
        <span class="pos-bar" aria-hidden="true">
          <span class="pos-fill" :style="{ width: progressPct + '%' }"></span>
        </span>
        <span v-if="running" class="live-chip"><i class="live-dot"></i>实时跟随</span>
        <span v-else-if="model.roundCount === 1" class="round-chip">单轮记录</span>
      </div>

      <div class="strike-strip" role="tablist" aria-label="逐击时间轴">
        <button
          v-for="(f, i) in frames"
          :key="f.key"
          type="button"
          role="tab"
          class="strike-chip"
          :class="{ active: i === activeIndex }"
          :style="{ '--agent-color': f.meta.color }"
          :aria-selected="i === activeIndex"
          :title="`${f.label} · ${f.roundLabel} · ${f.meta.name}`"
          @click="selectIndex(i)"
        >
          <span class="chip-dot" aria-hidden="true"></span>
          <span class="chip-label df-mono">{{ f.label }}</span>
          <span class="chip-agent">{{ f.meta.name }}</span>
        </button>
        <span v-if="!frames.length" class="strip-empty df-muted">等待第一击发言……</span>
      </div>

      <div v-if="model.notice" class="arena-notice" role="note">
        <span class="notice-icon" aria-hidden="true">ⓘ</span>
        <span class="notice-text">{{ model.notice }}</span>
      </div>
    </div>

    <div v-if="frames.length" class="arena-grid">
      <BattleRoster :roster="roster" @select="focusAgent" />
      <ConsensusCore :frame="activeFrame" :running="running" />
      <StrikeDetail
        :frame="activeFrame"
        :frames="frames"
        @select-strike="selectIndex"
        @jump-speech="$emit('jump-speech', $event)"
      />
    </div>

    <div v-else class="arena-wait df-card">
      <span class="wait-ring" aria-hidden="true"></span>
      <p class="wait-title">{{ running ? '演武回放准备中' : '暂无可回放的逐击记录' }}</p>
      <p class="wait-sub df-muted">
        {{ running ? '第一击发言抵达后，共识核心与战报舞台会自动启动。' : '本场暂无逐条发言数据，可查看下方存档区的结构化输出。' }}
      </p>
    </div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import BattleRoster from './BattleRoster.vue'
import ConsensusCore from './ConsensusCore.vue'
import StrikeDetail from './StrikeDetail.vue'
import { buildBattleModel } from '../utils/battle.js'

const props = defineProps({
  blocks: { type: Array, default: () => [] },
  agents: { type: Array, default: () => [] },
  facts: { type: Object, default: () => ({}) },
  config: { type: Object, default: () => ({}) },
  options: { type: Array, default: () => [] },
  running: { type: Boolean, default: false },
  flashSpeechId: { type: String, default: '' },
})

const emit = defineEmits(['jump-speech', 'active-change'])

const model = computed(() =>
  buildBattleModel({
    blocks: props.blocks || [],
    agents: props.agents || [],
    options: props.options || [],
    config: props.config || {},
    facts: props.facts || {},
    running: props.running,
  }),
)

const frames = computed(() => model.value.frames)
const total = computed(() => frames.value.length)
const activeIndex = ref(0)
const playing = ref(false)
let playTimer = null

const activeFrame = computed(() => {
  const list = frames.value
  if (!list.length) return null
  return list[Math.min(Math.max(activeIndex.value, 0), list.length - 1)] || null
})

const progressPct = computed(() => (total.value ? ((activeIndex.value + 1) / total.value) * 100 : 0))

function stopPlay() {
  if (playTimer) {
    clearInterval(playTimer)
    playTimer = null
  }
  playing.value = false
}

function selectIndex(index) {
  const count = total.value
  if (index < 0 || index >= count) return
  stopPlay()
  activeIndex.value = index
}

function togglePlay() {
  if (playing.value) {
    stopPlay()
    return
  }
  if (total.value <= 1) return
  if (activeIndex.value >= total.value - 1) activeIndex.value = 0
  playing.value = true
  playTimer = setInterval(() => {
    if (activeIndex.value >= total.value - 1) {
      stopPlay()
      return
    }
    activeIndex.value += 1
  }, 1000)
}

function focusSpeech(speechId) {
  const id = String(speechId || '').trim()
  if (!id) return false
  const index = frames.value.findIndex((frame) => frame.speechId === id)
  if (index < 0) return false
  selectIndex(index)
  return true
}

function goLatest() {
  if (!total.value) return
  selectIndex(total.value - 1)
}

function toConfidence(value) {
  const n = Number(value)
  if (!Number.isFinite(n) || n <= 0) return null
  return n > 1 ? Math.min(1, n / 100) : Math.min(1, n)
}

const roster = computed(() => {
  const list = frames.value
  const active = activeFrame.value
  const idx = active ? active.index : -1
  const factsById = new Map()
  for (const item of props.facts?.agents || []) {
    if (item && item.id) factsById.set(String(item.id), item)
  }
  return (model.value.agentList || []).map((meta) => {
    let count = 0
    let latest = null
    for (let i = 0; i < list.length; i++) {
      if (list[i].agent !== meta.id) continue
      if (idx >= 0 && i > idx) break
      count += 1
      latest = list[i]
    }
    let confidence = null
    if (latest) confidence = toConfidence(latest.turn?.confidence)
    if (confidence == null) {
      for (let i = Math.min(idx, list.length - 1); i >= 0; i--) {
        if (list[i].agent === meta.id) {
          const c = toConfidence(list[i].turn?.confidence)
          if (c != null) {
            confidence = c
            break
          }
        }
      }
    }
    if (confidence == null) confidence = toConfidence(factsById.get(meta.id)?.confidence)
    if (confidence == null) confidence = toConfidence(meta.confidence)
    const activeNow = Boolean(active && active.agent === meta.id)
    let stateLabel = '待命'
    if (activeNow) stateLabel = '出招中'
    else if (count > 0) stateLabel = '已交锋'
    return {
      id: meta.id,
      name: meta.name,
      role: meta.role,
      position:
        latest?.turn?.position ||
        factsById.get(meta.id)?.position ||
        meta.position ||
        '',
      color: meta.color,
      initial: meta.initial,
      active: activeNow,
      count,
      stateLabel,
      confidencePct: confidence == null ? null : Math.round(confidence * 100),
      lastLabel: latest?.label || '',
      latestSkill: latest?.skill || null,
    }
  })
})

function focusAgent(agentId) {
  const list = frames.value
  if (!list.length) return
  const current = activeFrame.value?.index ?? list.length - 1
  let target = -1
  for (let i = Math.min(current, list.length - 1); i >= 0; i--) {
    if (list[i].agent === agentId) {
      target = i
      break
    }
  }
  if (target < 0) target = list.findIndex((frame) => frame.agent === agentId)
  if (target >= 0) selectIndex(target)
}

watch(total, (count) => {
  if (!count) {
    stopPlay()
    activeIndex.value = 0
    return
  }
  if (props.running) {
    stopPlay()
    activeIndex.value = count - 1
    return
  }
  if (activeIndex.value > count - 1) activeIndex.value = count - 1
})

watch(
  () => props.running,
  (isRunning) => {
    stopPlay()
    if (isRunning) activeIndex.value = Math.max(0, total.value - 1)
  },
)

watch(
  () => props.flashSpeechId,
  (id) => {
    if (id) focusSpeech(id)
  },
)

watch(activeFrame, (frame) => {
  emit('active-change', frame)
})

onMounted(() => {
  if (props.running) activeIndex.value = Math.max(0, total.value - 1)
  emit('active-change', activeFrame.value)
})

onBeforeUnmount(stopPlay)

defineExpose({ focusSpeech, goLatest, selectIndex, togglePlay })
</script>

<style scoped>
.battle-arena {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.arena-stepper {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 11px 14px 10px;
  min-width: 0;
}

.stepper-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 14px;
  min-width: 0;
}

.stepper-title {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.stepper-kicker {
  font-size: 9px;
  line-height: 1.4;
  letter-spacing: 0.2em;
  color: var(--df-text-dim);
}

.stepper-name {
  display: block;
  font-size: 14px;
  line-height: 1.5;
  font-weight: 700;
  color: var(--df-text-strong);
  min-width: 0;
}

.stepper-current {
  display: inline-block;
  margin-left: 6px;
  padding: 1px 7px;
  border: 1px solid var(--df-primary-border);
  border-radius: 6px;
  background: var(--df-cyan-soft);
  color: var(--df-cyan);
  font-size: 11px;
  font-weight: 700;
  vertical-align: 1px;
}

.stepper-sub {
  display: inline;
  margin-left: 2px;
  font-size: 11.5px;
  font-weight: 500;
  color: var(--df-text-soft);
}

.stepper-controls {
  display: grid;
  grid-template-columns: repeat(3, auto);
  gap: 6px;
  flex: 0 0 auto;
}

.step-btn {
  padding: 5px 10px;
  font-size: 11.5px;
  line-height: 1.5;
  white-space: nowrap;
  cursor: pointer;
}

.step-btn:disabled {
  opacity: 0.42;
  cursor: not-allowed;
}

.play-btn {
  min-width: 116px;
}

.play-btn.playing {
  border-color: rgba(251, 191, 36, 0.5);
  background: var(--df-amber-soft);
  color: #FCD34D;
}

.stepper-position {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 16px;
  font-size: 10.5px;
  color: var(--df-text-dim);
}

.pos-label {
  font-size: 11.5px;
  font-weight: 700;
  color: var(--df-cyan);
}

.pos-bar {
  flex: 1;
  height: 3px;
  min-width: 24px;
  margin: 0 2px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.16);
  overflow: hidden;
}

.pos-fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--df-cyan), var(--df-violet));
  box-shadow: 0 0 8px rgba(56, 189, 248, 0.55);
  transition: width 0.3s ease;
}

.live-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: 0 0 auto;
  font-size: 10px;
  color: #6EE7B7;
  white-space: nowrap;
}

.live-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #34D399;
  box-shadow: 0 0 8px #34D399;
  animation: live-pulse 1s ease-in-out infinite;
}

@keyframes live-pulse {
  50% {
    opacity: 0.3;
  }
}

.round-chip {
  flex: 0 0 auto;
  padding: 1px 6px;
  border: 1px solid rgba(251, 191, 36, 0.3);
  border-radius: 999px;
  background: var(--df-amber-soft);
  color: #FCD34D;
  font-size: 9.5px;
  white-space: nowrap;
}

.strike-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  min-width: 0;
}

.strike-chip {
  --agent-color: var(--df-cyan);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-width: 0;
  padding: 3px 7px;
  border: 1px solid var(--df-border);
  border-radius: 7px;
  background: rgba(11, 17, 32, 0.55);
  color: var(--df-text-soft);
  font-family: inherit;
  font-size: 10.5px;
  line-height: 1.5;
  cursor: pointer;
  transition: border-color 0.16s ease, background 0.16s ease, box-shadow 0.16s ease;
}

.strike-chip:hover {
  border-color: var(--df-border-strong);
  background: rgba(22, 32, 51, 0.8);
}

.strike-chip:focus-visible {
  outline: 2px solid var(--df-cyan);
  outline-offset: 1px;
}

.strike-chip.active {
  border-color: var(--agent-color);
  background: color-mix(in srgb, var(--agent-color) 14%, rgba(11, 17, 32, 0.88));
  box-shadow: 0 0 15px -6px var(--agent-color);
}

.chip-dot {
  flex: 0 0 auto;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--agent-color);
  box-shadow: 0 0 6px -1px var(--agent-color);
  opacity: 0.8;
}

.chip-label {
  font-weight: 700;
  white-space: nowrap;
  color: var(--df-text-soft);
}

.strike-chip.active .chip-label {
  color: var(--df-text-strong);
}

.chip-agent {
  max-width: 54px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 9.5px;
  color: var(--df-text-dim);
}

.strip-empty {
  font-size: 11px;
}

.arena-notice {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 7px 9px;
  border: 1px solid rgba(251, 191, 36, 0.26);
  border-radius: 8px;
  background: rgba(245, 158, 11, 0.08);
  color: #FCD34D;
  font-size: 11px;
  line-height: 1.55;
}

.notice-icon {
  flex: 0 0 auto;
  font-size: 12px;
  line-height: 1.45;
}

.notice-text {
  min-width: 0;
}

.arena-grid {
  display: grid;
  grid-template-columns: 238px minmax(0, 1fr) 318px;
  align-items: stretch;
  gap: 12px;
  min-width: 0;
}

.arena-wait {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 38px 16px;
  text-align: center;
}

.wait-ring {
  width: 24px;
  height: 24px;
  margin-bottom: 4px;
  border: 2px solid rgba(56, 189, 248, 0.2);
  border-top-color: var(--df-cyan);
  border-radius: 50%;
  animation: wait-spin 1s linear infinite;
}

@keyframes wait-spin {
  to {
    transform: rotate(360deg);
  }
}

.wait-title {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--df-text-strong);
}

.wait-sub {
  margin: 0;
  max-width: 440px;
  font-size: 11.5px;
  line-height: 1.6;
}

@media (max-width: 1120px) {
  .arena-grid {
    grid-template-columns: 206px minmax(0, 1fr) 280px;
    gap: 10px;
  }
}

@media (max-width: 900px) {
  .arena-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 10px;
  }
}

@media (max-width: 640px) {
  .battle-arena {
    gap: 9px;
  }

  .arena-stepper {
    padding: 9px 10px;
    gap: 7px;
  }

  .stepper-head {
    align-items: stretch;
    gap: 7px;
  }

  .stepper-title {
    width: 100%;
  }

  .stepper-name {
    font-size: 13px;
    line-height: 1.55;
    white-space: normal;
  }

  .stepper-current {
    margin-left: 4px;
    font-size: 10.5px;
    padding: 1px 5px;
  }

  .stepper-sub {
    font-size: 10.5px;
  }

  .stepper-controls {
    width: 100%;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 5px;
  }

  .step-btn {
    width: 100%;
    min-width: 0;
    padding: 5px 3px;
    font-size: 10.5px;
    letter-spacing: -0.01em;
  }

  .play-btn {
    min-width: 0;
  }

  .stepper-position {
    font-size: 10px;
  }

  .strike-strip {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 5px;
  }

  .strike-chip {
    width: 100%;
    padding: 4px 3px;
    gap: 3px;
    font-size: 10px;
  }

  .chip-agent {
    display: none;
  }

  .arena-notice {
    padding: 6px 8px;
    font-size: 10.5px;
  }

  .stepper-kicker {
    font-size: 8.5px;
    letter-spacing: 0.16em;
  }
}
</style>
