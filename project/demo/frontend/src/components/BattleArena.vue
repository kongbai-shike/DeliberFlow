<template>
  <section class="battle-arena" :data-active-strike="activeFrame?.label || ''" :data-phase="phase">
    <div class="arena-stepper df-card">
      <div class="stepper-head">
        <div class="stepper-title">
          <span class="stepper-kicker">BATTLE REPLAY</span>
          <span class="stepper-name">
            逐击对战舞台
            <b v-if="activeFrame" class="df-mono stepper-current">{{ activeFrame.label }}</b>
            <span v-if="activeFrame" class="stepper-sub">
              / {{ activeFrame.roundLabel }} · {{ activeFrame.meta.name }} · {{ displaySkillText }}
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

    <div v-if="frames.length" ref="gridEl" class="arena-grid">
      <BattleRoster
        ref="rosterRef"
        :roster="roster"
        :attack-agent="attackAgent"
        :attack-seq="fx ? fx.seq : 0"
        :phase="phase"
        :lunge-x="lungeX"
        :lunge-y="lungeY"
        @select="focusAgent"
      />
      <ConsensusCore
        ref="coreRef"
        :frame="coreFrame"
        :running="running"
        :hit-seq="hitSeq"
        :hero="coreHero"
        :attacker="activeFrame?.meta || null"
      />
      <StrikeDetail
        :frame="activeFrame"
        :frames="frames"
        :hero="activeHero"
        @select-strike="selectIndex"
        @jump-speech="$emit('jump-speech', $event)"
      />

      <div class="arena-fx-layer" :data-fx-seq="fx ? fx.seq : ''" aria-hidden="true">
        <template v-if="fx">
          <svg
            class="fx-trail-svg"
            :viewBox="`0 0 ${fx.width} ${fx.height}`"
            preserveAspectRatio="none"
          >
            <defs>
              <linearGradient
                :id="fx.gradientId"
                gradientUnits="userSpaceOnUse"
                :x1="fx.from.x"
                :y1="fx.from.y"
                :x2="fx.to.x"
                :y2="fx.to.y"
              >
                <stop offset="0%" :stop-color="fx.palette.accent" stop-opacity="0.12" />
                <stop offset="55%" :stop-color="fx.palette.color" stop-opacity="0.9" />
                <stop offset="100%" :stop-color="fx.palette.color" stop-opacity="1" />
              </linearGradient>
              <filter :id="fx.glowId" x="-60%" y="-120%" width="220%" height="340%">
                <feGaussianBlur stdDeviation="4" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
              <linearGradient :id="fx.bladeGradientId" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" :stop-color="fx.palette.accent" stop-opacity="0.4" />
                <stop offset="45%" :stop-color="fx.palette.color" />
                <stop offset="100%" stop-color="#ffffff" />
              </linearGradient>
            </defs>
            <path class="fx-trail-glow" :d="fx.pathD" :stroke="fx.palette.glow" pathLength="1" />
            <path
              class="fx-trail"
              :d="fx.pathD"
              :stroke="'url(#' + fx.gradientId + ')'"
              pathLength="1"
            />
            <circle
              class="fx-origin-spark"
              :cx="fx.from.x"
              :cy="fx.from.y"
              r="3"
              :fill="fx.palette.color"
            />
          </svg>

          <div
            ref="weaponEl"
            class="fx-weapon fx-projectile"
            :class="'fx-' + (fx.hero?.fxType || fx.variant)"
            :style="{
              '--fx-color': fx.palette.color,
              '--fx-glow': fx.palette.glow,
              '--fx-accent': fx.palette.accent,
            }"
            :data-fx-seq="fx.seq"
            :data-fx-type="fx.hero?.fxType || fx.variant"
            :data-hero-id="fx.hero?.id || ''"
          >
            <HeroSkillFx :hero="fx.hero" />
          </div>

          <div
            ref="bulletLabelEl"
            class="fx-bullet-label"
            :style="{ '--fx-color': fx.palette.color, '--fx-glow': fx.palette.glow }"
            :data-fx-seq="fx.seq"
          >{{ fx.label }}</div>
        </template>
      </div>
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
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import BattleRoster from './BattleRoster.vue'
import ConsensusCore from './ConsensusCore.vue'
import StrikeDetail from './StrikeDetail.vue'
import HeroSkillFx from './HeroSkillFx.vue'
import { buildBattleModel } from '../utils/battle.js'
import { assignHeroes, heroForAgentMeta } from '../utils/chibiHeroes.js'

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

const heroMap = computed(() => assignHeroes(model.value.agentList || []))

function heroForFrame(frame) {
  if (!frame) return null
  const key = String(frame.agent ?? frame.meta?.id ?? '')
  const assigned = heroMap.value.get(key)
  if (assigned) return assigned
  return heroForAgentMeta(frame.meta || { id: key })
}

function heroForMeta(meta) {
  const key = String(meta?.id ?? '')
  return heroMap.value.get(key) || heroForAgentMeta(meta || { id: key })
}

const activeFrame = computed(() => {
  const list = frames.value
  if (!list.length) return null
  return list[Math.min(Math.max(activeIndex.value, 0), list.length - 1)] || null
})

const progressPct = computed(() => (total.value ? ((activeIndex.value + 1) / total.value) * 100 : 0))

const activeHero = computed(() => heroForFrame(activeFrame.value))
const displaySkillText = computed(() => {
  if (!activeFrame.value) return ''
  const hero = activeHero.value
  return hero ? `${hero.name} · ${hero.skillName}` : activeFrame.value.skill?.label || ''
})

const FLIGHT_MS = 420
const PLAY_INTERVAL_MS = 2950
const FOCUS_MS = 280
const LUNGE_MS = 280
const LUNGE_FLIGHT_DELAY_MS = 190
const RETURN_MS = 420
const FX_PALETTES = {
  assault: { color: '#FBBF24', glow: '#F59E0B', accent: '#FDE68A' },
  counter: { color: '#FB7185', glow: '#E11D48', accent: '#FECDD3' },
  merge: { color: '#34D399', glow: '#10B981', accent: '#A7F3D0' },
  pin: { color: '#C4B5FD', glow: '#A855F7', accent: '#FCD34D' },
  contract: { color: '#38BDF8', glow: '#22D3EE', accent: '#BAE6FD' },
}

const coreFrame = ref(activeFrame.value)
// 攻击标签跟随当前出招者（飞行途中球体仍展示上一击结果，但标签应先亮出正在出手的职业）
const coreHero = computed(() => heroForFrame(activeFrame.value))
const hitSeq = ref(0)
const phase = ref('idle')
const lungeX = ref(0)
const lungeY = ref(0)
const attackAgent = computed(() => fx.value?.agentId || activeFrame.value?.agent || '')
const gridEl = ref(null)
const rosterRef = ref(null)
const coreRef = ref(null)
const weaponEl = ref(null)
const bulletLabelEl = ref(null)
const fx = ref(null)
let fxSeq = 0
let fxReady = false
let fxTimers = []
let fxAnimations = []

function clampNum(value, min, max) {
  return Math.min(max, Math.max(min, value))
}

function shortenText(text, max) {
  const s = String(text || '')
    .replace(/\s+/g, ' ')
    .trim()
  return s.length > max ? `${s.slice(0, max)}…` : s
}

function fxPalette(frame, hero) {
  if (hero) return { color: hero.color, glow: hero.glow, accent: hero.accent }
  return FX_PALETTES[frame?.skill?.id] || FX_PALETTES.assault
}

function computeLunge(frame) {
  if (prefersReducedMotion()) return { x: 0, y: 0 }
  const gridRect = gridEl.value?.getBoundingClientRect()
  if (!gridRect || gridRect.width <= 0) return { x: 0, y: 0 }
  const narrow = gridRect.width <= 900
  if (narrow) return { x: 0, y: 30 }
  const heroRect = rosterRef.value?.getHeroRect?.(frame.agent)
  const stageRect = coreRef.value?.getStageRect?.()
  if (!heroRect || heroRect.width <= 0 || !stageRect || stageRect.width <= 0) {
    return { x: 64, y: 12 }
  }
  const fromX = heroRect.left - gridRect.left + heroRect.width * 0.58
  const fromY = heroRect.top - gridRect.top + heroRect.height * 0.48
  const toX = stageRect.left - gridRect.left + stageRect.width / 2
  const toY = stageRect.top - gridRect.top + stageRect.height / 2
  return {
    x: clampNum((toX - fromX) * 0.32, 44, 132),
    y: clampNum((toY - fromY) * 0.26, -18, 40),
  }
}

function buildFxLabel(frame) {
  const name = frame?.meta?.name || '参战者'
  const raw =
    frame?.turn?.position || frame?.turn?.top_stance_label || frame?.turn?.proposal || ''
  const stance = shortenText(raw, 12) || frame?.skill?.label || '出招'
  return `${name} ·「${stance}」`
}

function prefersReducedMotion() {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  )
}

function clearFxTimers() {
  for (const id of fxTimers) clearTimeout(id)
  fxTimers = []
}

function cancelFxAnimations() {
  for (const anim of fxAnimations) {
    try {
      anim.cancel()
    } catch {
      /* ignore */
    }
  }
  fxAnimations = []
}

function measureFx(frame, lunge = { x: 0, y: 0 }) {
  const gridRect = gridEl.value?.getBoundingClientRect()
  const hasGrid = Boolean(gridRect && gridRect.width > 0 && gridRect.height > 0)
  const width = Math.max(1, Math.round(hasGrid ? gridRect.width : 960))
  const height = Math.max(1, Math.round(hasGrid ? gridRect.height : 560))
  const narrow = width <= 900
  const rosterRect =
    rosterRef.value?.getHeroRect?.(frame.agent) || rosterRef.value?.getAgentRect?.(frame.agent)
  let from
  if (hasGrid && rosterRect && rosterRect.width > 0 && rosterRect.height > 0) {
    from = {
      x: clampNum(rosterRect.left - gridRect.left + rosterRect.width * 0.58 + (lunge.x || 0), 8, width - 8),
      y: clampNum(rosterRect.top - gridRect.top + rosterRect.height * 0.48 + (lunge.y || 0), 8, height - 8),
    }
  } else {
    const seat = Math.max(
      0,
      model.value.agentList.findIndex((item) => item.id === frame.agent),
    )
    if (narrow) {
      from = {
        x: width * 0.5,
        y: Math.min(height * 0.14, 48 + seat * 10),
      }
    } else {
      from = {
        x: Math.min(120, width * 0.13),
        y: clampNum(80 + seat * 86, 16, height - 30),
      }
    }
  }
  const stageRect = coreRef.value?.getStageRect?.()
  let to
  if (hasGrid && stageRect && stageRect.width > 0 && stageRect.height > 0) {
    to = {
      x: stageRect.left - gridRect.left + stageRect.width / 2,
      y: stageRect.top - gridRect.top + stageRect.height / 2,
    }
  } else if (narrow) {
    to = { x: width * 0.5, y: height * 0.56 }
  } else {
    to = { x: width * 0.5, y: height * 0.48 }
  }
  const dx = to.x - from.x
  const dy = to.y - from.y
  const len = Math.hypot(dx, dy) || 1
  let nx = -dy / len
  let ny = dx / len
  if (ny > 0) {
    nx = -nx
    ny = -ny
  }
  const bend = narrow ? 26 : Math.min(96, Math.max(42, len * 0.16))
  const ctrl = {
    x: (from.x + to.x) / 2 + nx * bend,
    y: (from.y + to.y) / 2 + ny * bend,
  }
  const pathD = `M ${from.x.toFixed(1)} ${from.y.toFixed(1)} Q ${ctrl.x.toFixed(1)} ${ctrl.y.toFixed(1)} ${to.x.toFixed(1)} ${to.y.toFixed(1)}`
  const hero = heroForFrame(frame)
  const palette = fxPalette(frame, hero)
  return {
    width,
    height,
    narrow,
    from,
    to,
    ctrl,
    pathD,
    palette,
    hero,
    variant: hero?.fxType || frame.skill?.id || 'assault',
    glyph: hero?.glyph || frame.skill?.glyph || '✦',
    label: buildFxLabel(frame),
    gradientId: `fx-trail-grad-${fxSeq}`,
    bladeGradientId: `fx-blade-grad-${fxSeq}`,
    glowId: `fx-glow-${fxSeq}`,
  }
}

function quadPoint(state, t) {
  const mt = 1 - t
  return {
    x: mt * mt * state.from.x + 2 * mt * t * state.ctrl.x + t * t * state.to.x,
    y: mt * mt * state.from.y + 2 * mt * t * state.ctrl.y + t * t * state.to.y,
  }
}

function quadTangent(state, t) {
  const mt = 1 - t
  return {
    x: 2 * mt * (state.ctrl.x - state.from.x) + 2 * t * (state.to.x - state.ctrl.x),
    y: 2 * mt * (state.ctrl.y - state.from.y) + 2 * t * (state.to.y - state.ctrl.y),
  }
}

function buildFlightKeyframes(state, count = 24) {
  const frames = []
  for (let i = 0; i < count; i++) {
    const t = i / (count - 1)
    const p = quadPoint(state, t)
    const tan = quadTangent(state, t)
    const angle = (Math.atan2(tan.y, tan.x) * 180) / Math.PI
    const scale = 0.72 + 0.36 * Math.min(1, t * 4)
    const opacity = t < 0.12 ? t / 0.12 : t > 0.9 ? Math.max(0.35, (1 - t) / 0.1) : 1
    frames.push({
      transform: `translate3d(${p.x.toFixed(1)}px, ${p.y.toFixed(1)}px, 0) rotate(${angle.toFixed(1)}deg) scale(${scale.toFixed(3)})`,
      opacity: Number(opacity.toFixed(2)),
      offset: t,
    })
  }
  return frames
}

function buildLabelKeyframes(state, count = 20) {
  const frames = []
  for (let i = 0; i < count; i++) {
    const t = i / (count - 1)
    const p = quadPoint(state, t)
    const lift = 34 + Math.sin(t * Math.PI) * 10
    const opacity = t < 0.1 ? t / 0.1 : t > 0.88 ? Math.max(0, (1 - t) / 0.12) : 1
    frames.push({
      transform: `translate3d(${p.x.toFixed(1)}px, ${(p.y - lift).toFixed(1)}px, 0) translate(-50%, -50%)`,
      opacity: Number(opacity.toFixed(2)),
      offset: t,
    })
  }
  return frames
}

function runFlight(state) {
  const reduced = prefersReducedMotion()
  const duration = reduced ? 80 : FLIGHT_MS
  const weapon = weaponEl.value
  const label = bulletLabelEl.value
  if (reduced) {
    if (weapon) {
      weapon.style.opacity = '1'
      weapon.style.transform = `translate3d(${state.to.x.toFixed(1)}px, ${state.to.y.toFixed(1)}px, 0)`
    }
    if (label) {
      label.style.opacity = '1'
      label.style.transform = `translate3d(${state.to.x.toFixed(1)}px, ${(state.to.y - 34).toFixed(1)}px, 0) translate(-50%, -50%)`
    }
    return duration
  }
  if (weapon && typeof weapon.animate === 'function') {
    const anim = weapon.animate(buildFlightKeyframes(state), {
      duration,
      easing: 'cubic-bezier(0.28, 0.08, 0.22, 1)',
      fill: 'forwards',
    })
    fxAnimations.push(anim)
  } else if (weapon) {
    weapon.style.opacity = '1'
    weapon.style.transform = `translate3d(${state.to.x.toFixed(1)}px, ${state.to.y.toFixed(1)}px, 0)`
  }
  if (label && typeof label.animate === 'function') {
    const anim = label.animate(buildLabelKeyframes(state), {
      duration,
      easing: 'cubic-bezier(0.28, 0.08, 0.22, 1)',
      fill: 'forwards',
    })
    fxAnimations.push(anim)
  } else if (label) {
    label.style.opacity = '1'
    label.style.transform = `translate3d(${state.to.x.toFixed(1)}px, ${(state.to.y - 34).toFixed(1)}px, 0) translate(-50%, -50%)`
  }
  return duration
}

async function launchFx(frame) {
  const seq = ++fxSeq
  clearFxTimers()
  cancelFxAnimations()
  fx.value = null
  phase.value = 'idle'
  if (!frame) {
    lungeX.value = 0
    lungeY.value = 0
    return
  }
  if (!coreFrame.value) coreFrame.value = frame
  await nextTick()
  if (seq !== fxSeq || !fxReady) return
  const reduced = prefersReducedMotion()
  const lunge = computeLunge(frame)
  const state = measureFx(frame, lunge)
  lungeX.value = reduced ? 0 : lunge.x
  lungeY.value = reduced ? 0 : lunge.y
  phase.value = 'focus'
  const focusMs = reduced ? 20 : FOCUS_MS
  const lungeDelay = reduced ? 20 : LUNGE_FLIGHT_DELAY_MS

  // 1) 高亮聚焦蓄力 → 2) 前冲突进
  fxTimers.push(
    setTimeout(() => {
      if (seq !== fxSeq) return
      phase.value = 'lunge'
    }, focusMs),
  )

  // 3) 在突进峰值瞬间发射职业专属技能，命中后回位
  fxTimers.push(
    setTimeout(async () => {
      if (seq !== fxSeq || !fxReady) return
      fx.value = {
        seq,
        agentId: frame.agent,
        turnKey: frame.key,
        ...state,
      }
      await nextTick()
      if (seq !== fxSeq) return
      const flightMs = runFlight(fx.value)
      fxTimers.push(
        setTimeout(() => {
          if (seq !== fxSeq) return
          coreFrame.value = frame
          hitSeq.value += 1
          phase.value = 'return'
          fxTimers.push(
            setTimeout(() => {
              if (seq !== fxSeq) return
              phase.value = 'idle'
            }, reduced ? 60 : RETURN_MS),
          )
        }, flightMs),
      )
      fxTimers.push(
        setTimeout(() => {
          if (seq !== fxSeq) return
          cancelFxAnimations()
          fx.value = null
        }, flightMs + 900),
      )
    }, focusMs + lungeDelay),
  )
}

const activeFrameKey = computed(() =>
  activeFrame.value ? `${activeFrame.value.key}#${total.value}` : '',
)

watch(
  activeFrameKey,
  (key) => {
    if (!fxReady) return
    if (!key) {
      clearFxTimers()
      cancelFxAnimations()
      fx.value = null
      phase.value = 'idle'
      lungeX.value = 0
      lungeY.value = 0
      coreFrame.value = null
      return
    }
    if (activeFrame.value) launchFx(activeFrame.value)
  },
  { flush: 'post' },
)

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
  }, PLAY_INTERVAL_MS)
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
      hero: heroForMeta(meta),
      dim: Boolean(active && active.agent !== meta.id),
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

onMounted(async () => {
  if (props.running) activeIndex.value = Math.max(0, total.value - 1)
  await nextTick()
  coreFrame.value = activeFrame.value
  fxReady = true
  emit('active-change', activeFrame.value)
})

onBeforeUnmount(() => {
  stopPlay()
  clearFxTimers()
  cancelFxAnimations()
})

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
  position: relative;
  display: grid;
  grid-template-columns: 238px minmax(0, 1fr) 318px;
  align-items: stretch;
  gap: 12px;
  min-width: 0;
}

.arena-fx-layer {
  position: absolute;
  inset: 0;
  z-index: 40;
  overflow: hidden;
  border-radius: 14px;
  pointer-events: none;
}

.fx-trail-svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  overflow: visible;
  pointer-events: none;
}

.fx-trail-glow,
.fx-trail {
  fill: none;
  stroke-linecap: round;
  vector-effect: non-scaling-stroke;
  stroke-dasharray: 1;
  stroke-dashoffset: 1;
  animation: fx-trail-sweep 1000ms ease-out both;
}

.fx-trail-glow {
  stroke-width: 14;
  opacity: 0.34;
  filter: blur(4px);
}

.fx-trail {
  stroke-width: 3.2;
  filter: drop-shadow(0 0 6px rgba(255, 255, 255, 0.35));
}

@keyframes fx-trail-sweep {
  0% {
    stroke-dashoffset: 1;
    opacity: 0.95;
  }
  40% {
    stroke-dashoffset: 0;
    opacity: 0.95;
  }
  70% {
    stroke-dashoffset: 0;
    opacity: 0.6;
  }
  100% {
    stroke-dashoffset: 0;
    opacity: 0;
  }
}

.fx-origin-spark {
  animation: fx-origin-spark 480ms ease-out both;
}

@keyframes fx-origin-spark {
  0% {
    opacity: 0;
  }
  22% {
    opacity: 0.95;
  }
  100% {
    opacity: 0;
  }
}

.fx-weapon {
  position: absolute;
  left: -48px;
  top: -30px;
  width: 96px;
  height: 60px;
  opacity: 0;
  pointer-events: none;
  will-change: transform, opacity;
  transform-origin: 50% 50%;
  filter: drop-shadow(0 0 11px var(--fx-glow));
}

.fx-weapon svg {
  display: block;
  width: 100%;
  height: 100%;
  overflow: visible;
}

.fx-weapon.fx-assault .fx-blade-svg {
  transform: scale(1.02, 0.96);
}

.fx-weapon.fx-counter .fx-blade-svg {
  transform: scale(1.05, 1.16);
}

.fx-weapon.fx-merge .fx-blade-svg {
  transform: scale(0.92, 1.04);
}

.fx-weapon.fx-pin .fx-blade-svg {
  transform: rotate(-4deg);
}

.fx-weapon.fx-contract .fx-blade-svg {
  transform: scale(1.04);
}

.fx-glyph {
  position: absolute;
  right: 2px;
  top: 2px;
  font-size: 12px;
  line-height: 1;
  font-weight: 800;
  text-shadow: 0 0 10px var(--fx-glow);
  opacity: 0.9;
}

.fx-bullet-label {
  position: absolute;
  left: 0;
  top: 0;
  max-width: 190px;
  padding: 3px 9px;
  border: 1px solid color-mix(in srgb, var(--fx-color) 78%, #ffffff);
  border-radius: 999px;
  background: rgba(6, 10, 20, 0.86);
  color: #F8FAFC;
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1.5;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  opacity: 0;
  pointer-events: none;
  will-change: transform, opacity;
  box-shadow:
    0 0 20px -5px var(--fx-glow),
    0 6px 18px rgba(0, 0, 0, 0.45);
  backdrop-filter: blur(6px);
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

  .fx-bullet-label {
    max-width: 168px;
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

  .arena-fx-layer {
    border-radius: 10px;
  }

  .fx-bullet-label {
    max-width: 148px;
    padding: 3px 7px;
    font-size: 10px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .fx-trail-glow,
  .fx-trail,
  .fx-origin-spark {
    animation: none;
    opacity: 0;
  }
}
</style>
