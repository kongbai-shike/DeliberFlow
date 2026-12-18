<template>
  <section class="core-card df-card" aria-label="共识核心">
    <header class="df-card-head core-head">
      <span class="df-card-title">
        <span class="reticle" aria-hidden="true"></span>
        共识核心 · 多方观点实时饼图
      </span>
      <span
        v-if="frame"
        class="core-status df-tag"
        :class="'status-' + frame.status.key"
        role="status"
      >{{ frame.status.label }}</span>
    </header>

    <div v-if="!frame" class="core-empty df-muted">等待第一击出招数据……</div>

    <div v-else class="core-body">
      <div
        ref="stageRef"
        class="core-stage"
        :class="['status-' + frame.status.key, { 'is-hit': hitActive }]"
        :style="{
          '--beam-color': fxColor,
          '--status-color': statusColor,
          '--hero-color': hero?.color || fxColor,
        }"
        :data-hit-seq="hitSeq"
      >
        <div class="orb-aura" aria-hidden="true"></div>
        <div class="orb-pedestal" aria-hidden="true">
          <span class="pedestal-shadow"></span>
          <span class="pedestal-ticks"></span>
          <span class="pedestal-ring"></span>
        </div>

        <div class="orb-rings" aria-hidden="true">
          <span class="orb-ring ring-a"></span>
          <span class="orb-ring ring-b"></span>
        </div>

        <div class="orb-shell" :class="{ 'is-hit': hitActive }">
          <span class="orb-glow" aria-hidden="true"></span>
          <div ref="host" class="core-chart"></div>
          <svg class="orb-facets" viewBox="0 0 200 200" aria-hidden="true">
            <path d="M100 8 L152 32 L184 82 L176 140 L136 178 L84 188 L36 154 L16 98 L34 44 Z" />
            <path d="M100 8 L100 100 M152 32 L100 100 M184 82 L100 100 M176 140 L100 100 M136 178 L100 100 M84 188 L100 100 M36 154 L100 100 M16 98 L100 100 M34 44 L100 100" />
            <path d="M34 44 L100 8 L152 32 M16 98 L84 188 L136 178 M184 82 L176 140 L84 188" />
            <circle cx="100" cy="100" r="66" />
            <circle cx="100" cy="100" r="42" />
          </svg>
          <span class="orb-mask specular" aria-hidden="true"></span>
          <span class="orb-mask fresnel" aria-hidden="true"></span>
          <span class="orb-mask shade" aria-hidden="true"></span>
          <span class="orb-sheen" aria-hidden="true"></span>
          <span class="orb-glint glint-a" aria-hidden="true"></span>
          <span class="orb-glint glint-b" aria-hidden="true"></span>

          <div class="core-center" aria-live="polite">
            <span class="core-center-label">综合共识</span>
            <strong class="core-center-value df-num">{{ combinedPct }}<small>%</small></strong>
            <span class="core-center-sub">阈值 {{ thresholdPct }}% · {{ frame.status.label }}</span>
          </div>
        </div>

        <div v-if="hitActive" :key="'burst-' + hitSeq" class="impact-burst" aria-hidden="true">
          <span></span>
          <span></span>
          <span></span>
        </div>

        <span
          v-if="deltaJump"
          :key="'core-delta-' + hitSeq"
          class="core-delta-jump"
          :class="deltaJump.direction"
        >{{ deltaJump.text }} <i>{{ deltaJump.arrow }}</i></span>

        <div class="jump-layer" aria-hidden="true">
          <span
            v-for="j in jumpItems"
            :key="j.id"
            class="jump-label"
            :class="j.direction === 'up' ? 'delta-heal' : 'delta-damage'"
            :data-delta-pct="j.deltaPct"
            :style="{ left: j.x + 'px', top: j.y + 'px' }"
          >
            <span class="jump-name">{{ j.name }}</span>
            <span class="jump-value df-num">{{ j.text }} <i>{{ j.arrow }}</i></span>
          </span>
        </div>

        <div class="attacker-tag" :style="{ borderColor: attackerColor }">
          <span class="tag-who">
            <span class="tag-dot" :style="{ background: attackerColor }"></span>
            <span class="tag-name">{{ attackerName }}</span>
          </span>
          <span v-if="hero" class="tag-skill hero-skill-tag">
            {{ hero.glyph }} {{ hero.skillName }}
          </span>
          <span v-else class="tag-skill" :class="'tone-' + frame.skill.tone">
            {{ frame.skill.glyph }} {{ frame.skill.label }}
          </span>
        </div>

        <div class="impact-tag" :class="frame.impact.direction">
          <span class="impact-kicker">击中核心</span>
          <b class="df-num">{{ frame.impact.text }}</b>
          <i class="impact-arrow">{{ frame.impact.arrow }}</i>
        </div>
      </div>

      <div class="core-headline">
        <span class="headline-label df-mono">{{ frame.label }}</span>
        <span class="headline-attacker">{{ frame.meta.name }} 出招</span>
        <span class="headline-move">
          前 <b class="df-num">{{ prevPct }}%</b>
          <i>→</i>
          后 <b class="df-num">{{ combinedPct }}%</b>
        </span>
        <span class="headline-delta" :class="frame.impact.direction">
          <b class="df-num">{{ frame.impact.text }}</b>
          <i>{{ frame.impact.arrow }}</i>
        </span>
      </div>

      <div class="core-submetrics">
        <span>分布共识 <b class="df-num">{{ pct(frame.distConsensus) }}</b></span>
        <span>裁判共识 <b class="df-num">{{ frame.judge == null ? '—' : pct(frame.judge) }}</b></span>
        <span class="sub-threshold">阈值 {{ thresholdPct }}% · {{ frame.status.label }}</span>
      </div>

      <ul class="share-list" aria-label="各方案实时占比与涨跌">
        <li v-for="s in frame.shares" :key="s.option" class="share-row">
          <span class="share-swatch" :style="{ background: s.color }"></span>
          <span class="share-name" :title="s.option">{{ s.option }}</span>
          <span class="share-track" aria-hidden="true">
            <span class="share-fill" :style="{ width: s.sharePct + '%', background: s.color }"></span>
          </span>
          <b class="share-pct df-num">{{ s.sharePct.toFixed(1) }}%</b>
          <span class="share-delta" :class="s.direction">
            <span class="df-num">{{ s.deltaText }}</span>
            <i>{{ s.arrow }}</i>
          </span>
        </li>
      </ul>

      <p class="core-foot">
        切片 = 每位角色最新立场分布的均值 · 外环 = 综合共识度（分布 × 裁判）· 刻度线 = 破局阈值
      </p>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  frame: { type: Object, default: null },
  running: { type: Boolean, default: false },
  hitSeq: { type: Number, default: 0 },
  hero: { type: Object, default: null },
  attacker: { type: Object, default: null },
})

const host = ref(null)
const stageRef = ref(null)
const hitActive = ref(false)
const jumpItems = ref([])
const deltaJump = ref(null)
let chart = null
let observer = null
let hitTimer = null
let jumpTimer = null

const SKILL_FX_COLORS = {
  assault: '#FBBF24',
  counter: '#FB7185',
  merge: '#34D399',
  pin: '#C4B5FD',
  contract: '#38BDF8',
}

const attackerName = computed(() => props.attacker?.name || props.frame?.meta?.name || '')
const attackerColor = computed(
  () => props.attacker?.color || props.frame?.meta?.color || '#E2E8F0',
)

const fxColor = computed(() => {
  if (props.hero?.color) return props.hero.color
  const id = props.frame?.skill?.id
  return SKILL_FX_COLORS[id] || props.frame?.meta?.color || '#38BDF8'
})

const statusColor = computed(() => {
  const key = props.frame?.status?.key
  if (key === 'breakthrough') return '#34D399'
  if (key === 'standoff') return '#FBBF24'
  return '#F87171'
})

const combinedPct = computed(() =>
  props.frame ? (props.frame.combined * 100).toFixed(1) : '0.0',
)
const prevPct = computed(() =>
  props.frame ? (props.frame.prevCombined * 100).toFixed(1) : '0.0',
)
const thresholdPct = computed(() =>
  Math.round((props.frame?.threshold ?? 0.78) * 100),
)

function buildJumpItems(frame, seq) {
  const w = stageRef.value?.clientWidth || host.value?.clientWidth || 360
  const h = stageRef.value?.clientHeight || host.value?.clientHeight || 300
  const cx = w / 2
  const cy = h / 2
  const radius = Math.min(w, h) * 0.335
  const narrow = w < 520
  const halfW = narrow ? 44 : 52
  const halfH = narrow ? 15 : 17
  // 顶部留给阵营/战损标签和核心状态跳字，避免跳字盖住它们
  const minY = narrow ? 72 : 84
  const maxY = Math.max(minY, h - halfH - 8)
  const minX = halfW + 6
  const maxX = Math.max(minX, w - halfW - 6)
  let acc = 0
  const raw = []
  for (const s of frame?.shares || []) {
    const frac = Number(s.share) || 0
    const mid = acc + frac / 2
    acc += frac
    if (s.direction !== 'up' && s.direction !== 'down') continue
    const theta = ((90 - mid * 360) * Math.PI) / 180
    raw.push({
      id: `${seq}-${s.index ?? raw.length}`,
      name: s.option,
      text: s.deltaText,
      arrow: s.arrow,
      direction: s.direction,
      deltaPct: s.deltaPct,
      x: Math.min(maxX, Math.max(minX, cx + Math.cos(theta) * radius)),
      y: Math.min(maxY, Math.max(minY, cy - Math.sin(theta) * radius)),
    })
  }
  raw.sort((a, b) => a.y - b.y)
  const count = raw.length
  // 窄屏：固定 6 个环绕槽位（上二、中二、下二），彻底避开球心文字与顶部标签
  if (narrow && count <= 5) {
    const side = Math.max(54, Math.min(64, Math.round(w * 0.16)))
    const topY = minY
    const midY = Math.round(cy)
    const bottomY = Math.max(midY + 40, h - 46)
    const slots = [
      { x: side, y: topY },
      { x: w - side, y: topY },
      { x: side, y: midY },
      { x: w - side, y: midY },
      { x: side, y: bottomY },
      { x: w - side, y: bottomY },
    ]
    const used = new Set()
    for (const item of raw) {
      let best = 0
      let bestDist = Infinity
      for (let i = 0; i < slots.length; i += 1) {
        if (used.has(i)) continue
        const d = (slots[i].x - item.x) ** 2 + (slots[i].y - item.y) ** 2
        if (d < bestDist) {
          bestDist = d
          best = i
        }
      }
      used.add(best)
      item.x = slots[best].x
      item.y = slots[best].y
    }
    return raw
  }
  const gapX = narrow ? (count >= 5 ? 98 : 104) : (count >= 5 ? 112 : 122)
  const gapY = narrow ? (count >= 5 ? 35 : 40) : (count >= 5 ? 42 : 46)
  const placed = []
  for (const item of raw) {
    const baseX = item.x
    const baseY = item.y
    let pick = null
    // 以极坐标为起点做环形搜索：先下方/上方平移，再左右错列，直到找到不与已放标签重叠的位置
    for (let ring = 0; ring <= 12 && !pick; ring += 1) {
      for (let dyStep = -ring; dyStep <= ring; dyStep += 1) {
        for (let dxStep = -ring; dxStep <= ring; dxStep += 1) {
          if (Math.max(Math.abs(dxStep), Math.abs(dyStep)) !== ring) continue
          const x = baseX + dxStep * gapX
          const y = baseY + dyStep * gapY
          if (x < minX || x > maxX || y < minY || y > maxY) continue
          const hit = placed.some(
            (p) => Math.abs(p.x - x) < gapX && Math.abs(p.y - y) < gapY,
          )
          if (hit) continue
          const score = Math.abs(dyStep) * 3 + Math.abs(dxStep)
          if (!pick || score < pick.score) pick = { x, y, score }
        }
      }
    }
    const useX = pick ? pick.x : baseX
    const useY = pick ? pick.y : baseY
    item.x = Math.round(useX)
    item.y = Math.round(useY)
    placed.push(item)
  }
  return raw
}

async function triggerHit(seq) {
  if (!props.frame) return
  if (hitTimer) clearTimeout(hitTimer)
  if (jumpTimer) clearTimeout(jumpTimer)
  hitActive.value = false
  jumpItems.value = []
  deltaJump.value = null
  await nextTick()
  if (seq !== props.hitSeq) return
  hitActive.value = true
  jumpItems.value = buildJumpItems(props.frame, seq)
  const impact = props.frame.impact
  deltaJump.value =
    impact && impact.direction !== 'flat'
      ? { text: impact.text, arrow: impact.arrow, direction: impact.direction }
      : null
  hitTimer = setTimeout(() => {
    hitActive.value = false
    hitTimer = null
  }, 940)
  jumpTimer = setTimeout(() => {
    jumpItems.value = []
    deltaJump.value = null
    jumpTimer = null
  }, 1280)
}

watch(
  () => props.hitSeq,
  (seq) => {
    if (!seq) return
    triggerHit(seq)
  },
  { flush: 'post' },
)

function getStageRect() {
  return stageRef.value ? stageRef.value.getBoundingClientRect() : null
}

function pct(value) {
  return value == null || !Number.isFinite(Number(value))
    ? '—'
    : `${(Number(value) * 100).toFixed(1)}%`
}

function buildOption(frame) {
  const color = statusColor.value
  const threshold = Math.min(1, Math.max(0, Number(frame.threshold) || 0.78))
  const tick = 0.012
  const first = Math.max(0, threshold - tick / 2)
  const last = Math.max(0, 1 - first - tick)

  return {
    animation: true,
    animationDuration: 520,
    animationDurationUpdate: 680,
    animationEasingUpdate: 'cubicOut',
    backgroundColor: 'transparent',
    tooltip: {
      trigger: 'item',
      confine: true,
      backgroundColor: 'rgba(7, 11, 20, 0.94)',
      borderColor: 'rgba(56, 189, 248, 0.35)',
      borderWidth: 1,
      padding: [8, 12],
      textStyle: { color: '#E6EEF9', fontSize: 12 },
      extraCssText: 'border-radius:8px;box-shadow:0 12px 30px rgba(0,0,0,.5);',
      formatter(params) {
        const item = Array.isArray(params) ? params[0] : params
        if (!item) return ''
        if (item.seriesId !== 'shares') return ''
        return `${item.marker || ''} ${item.name}<br/><b style="font-size:15px">${Number(item.percent || 0).toFixed(1)}%</b>`
      },
    },
    series: [
      {
        id: 'shares',
        type: 'pie',
        radius: ['45%', '65%'],
        center: ['50%', '50%'],
        startAngle: 90,
        minAngle: 4,
        avoidLabelOverlap: true,
        label: { show: false },
        labelLine: { show: false },
        emphasis: {
          scale: true,
          scaleSize: 5,
          itemStyle: { shadowBlur: 18, shadowColor: 'rgba(0,0,0,.45)' },
        },
        itemStyle: {
          borderColor: '#0B1120',
          borderWidth: 2,
          borderRadius: 4,
        },
        data: frame.shares.map((s) => ({
          name: s.option,
          value: s.share,
          itemStyle: { color: s.color },
        })),
      },
      {
        id: 'ring',
        type: 'pie',
        radius: ['77%', '84%'],
        center: ['50%', '50%'],
        startAngle: 90,
        silent: true,
        label: { show: false },
        labelLine: { show: false },
        tooltip: { show: false },
        itemStyle: { borderColor: 'transparent', borderWidth: 0 },
        data: [
          { value: Math.max(0, frame.combined), itemStyle: { color } },
          {
            value: Math.max(0, 1 - frame.combined),
            itemStyle: { color: 'rgba(148, 163, 184, 0.16)' },
          },
        ],
      },
      {
        id: 'tick',
        type: 'pie',
        radius: ['88%', '92%'],
        center: ['50%', '50%'],
        startAngle: 90,
        silent: true,
        animation: false,
        label: { show: false },
        labelLine: { show: false },
        tooltip: { show: false },
        itemStyle: { borderWidth: 0 },
        data: [
          { value: first, itemStyle: { color: 'rgba(0,0,0,0)' } },
          { value: tick, itemStyle: { color: '#E2E8F0' } },
          { value: last, itemStyle: { color: 'rgba(0,0,0,0)' } },
        ],
      },
    ],
  }
}

function ensureChart() {
  if (!host.value) return null
  if (!chart) {
    chart = echarts.init(host.value, null, { renderer: 'canvas' })
    if (typeof ResizeObserver !== 'undefined') {
      observer = new ResizeObserver(() => {
        if (chart) chart.resize()
      })
      observer.observe(host.value)
    }
  }
  return chart
}

function paint() {
  if (!props.frame) {
    if (chart) chart.clear()
    return
  }
  const instance = ensureChart()
  if (!instance) return
  instance.setOption(buildOption(props.frame), { notMerge: false, lazyUpdate: false })
}

onMounted(() => {
  nextTick(paint)
})

watch(
  () => props.frame,
  () => {
    nextTick(paint)
  },
)

onBeforeUnmount(() => {
  if (hitTimer) {
    clearTimeout(hitTimer)
    hitTimer = null
  }
  if (jumpTimer) {
    clearTimeout(jumpTimer)
    jumpTimer = null
  }
  if (observer) {
    observer.disconnect()
    observer = null
  }
  if (chart) {
    chart.dispose()
    chart = null
  }
})

defineExpose({ getStageRect })
</script>

<style scoped>
.core-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.core-head {
  gap: 8px;
}

.reticle {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 7px;
  border: 1px solid var(--df-cyan);
  border-radius: 2px;
  box-shadow: 0 0 9px rgba(56, 189, 248, 0.75), inset 0 0 3px rgba(56, 189, 248, 0.6);
  transform: rotate(45deg);
  vertical-align: middle;
}

.core-status {
  flex: 0 0 auto;
  font-size: 11px;
  letter-spacing: 0.04em;
  white-space: nowrap;
}

.core-status.status-breakthrough {
  border-color: rgba(52, 211, 153, 0.45);
  background: rgba(16, 185, 129, 0.12);
  color: #6EE7B7;
}

.core-status.status-standoff {
  border-color: rgba(251, 191, 36, 0.45);
  background: rgba(245, 158, 11, 0.12);
  color: #FCD34D;
}

.core-status.status-clash {
  border-color: rgba(248, 113, 113, 0.45);
  background: rgba(244, 63, 94, 0.12);
  color: #FDA4AF;
}

.core-empty {
  padding: 28px 16px;
  text-align: center;
  font-size: 12.5px;
}

.core-body {
  display: flex;
  flex-direction: column;
  min-width: 0;
  padding: 10px 14px 12px;
}

.core-stage {
  --beam-color: var(--df-cyan);
  --status-color: var(--df-amber);
  position: relative;
  width: 100%;
  height: 300px;
  min-width: 0;
  overflow: hidden;
  border-radius: 12px;
  background:
    radial-gradient(circle at 50% 50%, rgba(56, 189, 248, 0.08), transparent 58%),
    linear-gradient(180deg, rgba(11, 17, 32, 0.25), rgba(7, 11, 20, 0.55));
  transform-origin: 50% 50%;
  will-change: transform;
}

.core-stage.is-hit {
  animation: core-hit 460ms cubic-bezier(0.36, 0.07, 0.19, 0.97);
}

@keyframes core-hit {
  0% {
    transform: scale(1) rotate(0deg);
    filter: brightness(1);
  }
  16% {
    transform: scale(0.955) rotate(-0.6deg);
    filter: brightness(1.35);
  }
  38% {
    transform: scale(1.028) rotate(0.5deg);
    filter: brightness(1.16);
  }
  58% {
    transform: scale(0.992) rotate(-0.25deg);
  }
  78% {
    transform: scale(1.008) rotate(0.1deg);
  }
  100% {
    transform: scale(1) rotate(0deg);
    filter: brightness(1);
  }
}

.core-stage::after {
  content: '';
  position: absolute;
  inset: 0;
  z-index: 2;
  pointer-events: none;
  opacity: 0;
  background: radial-gradient(
    circle at 50% 50%,
    color-mix(in srgb, var(--beam-color) 48%, transparent) 0%,
    color-mix(in srgb, var(--beam-color) 18%, transparent) 34%,
    transparent 62%
  );
}

.core-stage.is-hit::after {
  animation: core-flash 560ms ease-out;
}

@keyframes core-flash {
  0% {
    opacity: 0;
  }
  18% {
    opacity: 1;
  }
  100% {
    opacity: 0;
  }
}

.core-chart {
  position: relative;
  z-index: 1;
  width: 100%;
  height: 100%;
}

.impact-burst {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 2;
  width: 0;
  height: 0;
  pointer-events: none;
}

.impact-burst span {
  position: absolute;
  left: 0;
  top: 0;
  width: 96px;
  height: 96px;
  margin: -48px 0 0 -48px;
  border: 2px solid var(--beam-color);
  border-radius: 50%;
  opacity: 0;
  animation: impact-ring 780ms ease-out both;
}

.impact-burst span:nth-child(2) {
  animation-delay: 0.09s;
}

.impact-burst span:nth-child(3) {
  animation-delay: 0.18s;
}

@keyframes impact-ring {
  0% {
    transform: scale(0.32);
    opacity: 0.9;
  }
  70% {
    opacity: 0.32;
  }
  100% {
    transform: scale(2.1);
    opacity: 0;
  }
}

.attacker-tag {
  position: absolute;
  left: 8px;
  top: 8px;
  z-index: 4;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: calc(50% - 14px);
  padding: 4px 8px;
  border: 1px solid var(--df-border-strong);
  border-radius: 999px;
  background: rgba(7, 11, 20, 0.82);
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.35);
  backdrop-filter: blur(6px);
  font-size: 11px;
  line-height: 1.4;
}

.tag-who {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.tag-dot {
  flex: 0 0 auto;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  box-shadow: 0 0 8px currentColor;
}

.tag-name {
  min-width: 0;
  color: var(--df-text-strong);
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tag-skill {
  flex: 0 0 auto;
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 10px;
  letter-spacing: 0.03em;
  white-space: nowrap;
}

.tag-skill.tone-amber {
  color: var(--df-amber);
  background: var(--df-amber-soft);
}

.tag-skill.tone-crimson {
  color: #FCA5B5;
  background: var(--df-crimson-soft);
}

.tag-skill.tone-emerald {
  color: #6EE7B7;
  background: var(--df-emerald-soft);
}

.tag-skill.tone-cyan {
  color: var(--df-cyan);
  background: var(--df-cyan-soft);
}

.tag-skill.tone-violet {
  color: #C4B5FD;
  background: var(--df-violet-soft);
}

.impact-tag {
  position: absolute;
  right: 8px;
  top: 8px;
  z-index: 4;
  display: inline-flex;
  align-items: baseline;
  gap: 4px;
  padding: 5px 9px;
  border: 1px solid var(--df-border);
  border-radius: 9px;
  background: rgba(7, 11, 20, 0.82);
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.35);
  backdrop-filter: blur(6px);
  font-size: 11px;
  line-height: 1.2;
}

.impact-kicker {
  color: var(--df-text-dim);
  font-size: 9.5px;
  letter-spacing: 0.08em;
}

.impact-tag b {
  font-size: 14px;
  font-weight: 800;
  color: var(--df-text-strong);
}

.impact-tag i {
  font-style: normal;
  font-size: 10px;
}

.impact-tag.up b,
.impact-tag.up i {
  color: #34D399;
}

.impact-tag.down b,
.impact-tag.down i {
  color: #FB7185;
}

.impact-tag.flat b,
.impact-tag.flat i {
  color: var(--df-text-soft);
}

.core-center {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 3;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1px;
  width: 112px;
  transform: translate(-50%, -50%);
  text-align: center;
  pointer-events: none;
}

.core-center-label {
  font-size: 9.5px;
  letter-spacing: 0.18em;
  color: var(--df-text-dim);
  text-indent: 0.18em;
}

.core-center-value {
  font-size: 29px;
  line-height: 1.05;
  font-weight: 800;
  color: var(--df-text-strong);
  text-shadow: 0 0 18px rgba(56, 189, 248, 0.35);
}

.core-center-value small {
  margin-left: 1px;
  font-size: 12px;
  font-weight: 600;
  color: var(--df-text-soft);
}

.core-center-sub {
  font-size: 9.5px;
  line-height: 1.35;
  color: var(--df-text-soft);
  white-space: nowrap;
}

.center-tick {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 2;
  width: 0;
  height: 0;
  pointer-events: none;
}

.center-tick::before {
  content: '';
  position: absolute;
  left: 50%;
  top: 0;
  width: 14px;
  height: 7px;
  margin-left: -7px;
  border-left: 1px solid rgba(226, 232, 240, 0.75);
  border-right: 1px solid rgba(226, 232, 240, 0.75);
  transform: translateY(-97px);
  opacity: 0.85;
}

.core-delta-jump {
  position: absolute;
  left: 50%;
  top: 8px;
  z-index: 6;
  pointer-events: none;
  font-family: var(--df-mono, ui-monospace, monospace);
  font-size: 18px;
  font-weight: 800;
  line-height: 1;
  letter-spacing: 0.02em;
  white-space: nowrap;
  animation: core-delta-float 1.15s ease-out both;
}

.core-delta-jump i {
  font-style: normal;
  font-size: 12px;
}

.core-delta-jump.up {
  color: #4ADE80;
  text-shadow:
    0 1px 0 #052e1f,
    1px 0 0 #052e1f,
    -1px 0 0 #052e1f,
    0 -1px 0 #052e1f,
    0 0 14px rgba(74, 222, 128, 0.85);
}

.core-delta-jump.down {
  color: #FF4D6D;
  text-shadow:
    0 1px 0 #2b0b12,
    1px 0 0 #2b0b12,
    -1px 0 0 #2b0b12,
    0 -1px 0 #2b0b12,
    0 0 14px rgba(255, 77, 109, 0.85);
}

@keyframes core-delta-float {
  0% {
    opacity: 0;
    transform: translate(-50%, 20%) scale(0.6);
  }
  18% {
    opacity: 1;
    transform: translate(-50%, 0) scale(1.22);
  }
  32% {
    transform: translate(-50%, 0) scale(1);
  }
  72% {
    opacity: 1;
    transform: translate(-50%, 0) scale(1);
  }
  100% {
    opacity: 0;
    transform: translate(-50%, -45%) scale(0.96);
  }
}

.jump-layer {
  position: absolute;
  inset: 0;
  z-index: 5;
  pointer-events: none;
  overflow: hidden;
  border-radius: inherit;
}

.jump-label {
  position: absolute;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1px;
  transform-origin: 50% 50%;
  pointer-events: none;
  will-change: transform, opacity;
  animation-duration: 1.2s;
  animation-timing-function: cubic-bezier(0.2, 0.7, 0.3, 1);
  animation-fill-mode: both;
}

.jump-label.delta-heal {
  animation-name: jump-heal;
}

.jump-label.delta-damage {
  animation-name: jump-damage;
}

.jump-name {
  max-width: 100px;
  padding: 0 5px;
  border-radius: 4px;
  background: rgba(5, 10, 18, 0.74);
  color: #CBD5E1;
  font-size: 9.5px;
  line-height: 1.35;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.jump-value {
  font-size: 19px;
  line-height: 1.05;
  font-weight: 800;
  letter-spacing: -0.01em;
  white-space: nowrap;
}

.jump-value i {
  font-style: normal;
  margin-left: 1px;
  font-size: 13px;
}

.delta-heal .jump-value {
  color: #4ADE80;
  text-shadow:
    0 1px 0 #052e1f,
    1px 0 0 #052e1f,
    -1px 0 0 #052e1f,
    0 -1px 0 #052e1f,
    0 0 14px rgba(74, 222, 128, 0.85);
}

.delta-damage .jump-value {
  color: #FF4D6D;
  text-shadow:
    0 1px 0 #2b0b12,
    1px 0 0 #2b0b12,
    -1px 0 0 #2b0b12,
    0 -1px 0 #2b0b12,
    0 0 14px rgba(255, 77, 109, 0.85);
}

@keyframes jump-heal {
  0% {
    opacity: 0;
    transform: translate(-50%, -44%) scale(0.55);
  }
  12% {
    opacity: 1;
    transform: translate(-50%, -50%) scale(1.12);
  }
  24% {
    transform: translate(-50%, -50%) scale(1);
  }
  70% {
    opacity: 1;
    transform: translate(-50%, -58%) scale(1);
  }
  100% {
    opacity: 0;
    transform: translate(-50%, -76%) scale(0.96);
  }
}

@keyframes jump-damage {
  0% {
    opacity: 0;
    transform: translate(-50%, -44%) scale(0.5) rotate(-2deg);
  }
  12% {
    opacity: 1;
    transform: translate(-50%, -50%) scale(1.12) rotate(1.5deg);
  }
  20% {
    transform: translate(-49%, -50%) scale(1.02) rotate(-1.5deg);
  }
  26% {
    transform: translate(-51%, -50%) scale(1.02) rotate(1deg);
  }
  34% {
    transform: translate(-50%, -50%) scale(1);
  }
  70% {
    opacity: 1;
    transform: translate(-50%, -58%) scale(1);
  }
  100% {
    opacity: 0;
    transform: translate(-50%, -76%) scale(0.94);
  }
}

.core-headline {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 8px;
  min-width: 0;
  padding: 8px 2px 0;
  font-size: 12px;
  line-height: 1.5;
}

.headline-label {
  padding: 1px 6px;
  border: 1px solid var(--df-primary-border);
  border-radius: 5px;
  background: var(--df-cyan-soft);
  color: var(--df-cyan);
  font-size: 10.5px;
  font-weight: 700;
}

.headline-attacker {
  color: var(--df-text-strong);
  font-weight: 700;
  white-space: nowrap;
}

.headline-move {
  color: var(--df-text-soft);
  white-space: nowrap;
}

.headline-move i {
  margin: 0 2px;
  color: var(--df-text-dim);
  font-style: normal;
}

.headline-move b {
  color: var(--df-text-strong);
  font-weight: 700;
}

.headline-delta {
  display: inline-flex;
  align-items: baseline;
  gap: 2px;
  margin-left: auto;
  padding: 1px 7px;
  border-radius: 6px;
  font-size: 12px;
  white-space: nowrap;
  background: rgba(148, 163, 184, 0.1);
}

.headline-delta i {
  font-style: normal;
  font-size: 10px;
}

.headline-delta.up {
  color: #34D399;
  background: rgba(16, 185, 129, 0.12);
}

.headline-delta.down {
  color: #FB7185;
  background: rgba(244, 63, 94, 0.12);
}

.headline-delta.flat {
  color: var(--df-text-soft);
}

.core-submetrics {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 12px;
  padding: 5px 2px 8px;
  font-size: 10.5px;
  color: var(--df-text-dim);
  border-bottom: 1px dashed var(--df-border);
}

.core-submetrics b {
  color: var(--df-text-soft);
  font-weight: 700;
}

.sub-threshold {
  margin-left: auto;
  color: var(--df-text-soft);
}

.share-list {
  list-style: none;
  margin: 0;
  padding: 8px 0 2px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.share-row {
  display: grid;
  grid-template-columns: 8px minmax(64px, 1fr) 46px 50px 62px;
  align-items: center;
  gap: 7px;
  min-width: 0;
  font-size: 11.5px;
  line-height: 1.35;
}

.share-swatch {
  width: 8px;
  height: 8px;
  border-radius: 2px;
  box-shadow: 0 0 7px -1px currentColor;
}

.share-name {
  min-width: 0;
  color: var(--df-text-soft);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.share-track {
  display: block;
  height: 5px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.14);
  overflow: hidden;
}

.share-fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  opacity: 0.85;
  transition: width 0.32s ease;
}

.share-pct {
  text-align: right;
  color: var(--df-text-strong);
  font-weight: 700;
  white-space: nowrap;
}

.share-delta {
  display: inline-flex;
  align-items: baseline;
  justify-content: flex-end;
  gap: 2px;
  padding: 1px 4px;
  border-radius: 5px;
  font-size: 10.5px;
  white-space: nowrap;
}

.share-delta i {
  font-style: normal;
  font-size: 8.5px;
}

.share-delta.up {
  color: #34D399;
  background: rgba(16, 185, 129, 0.1);
}

.share-delta.down {
  color: #FB7185;
  background: rgba(244, 63, 94, 0.1);
}

.share-delta.flat {
  color: var(--df-text-dim);
}

.core-foot {
  margin: 8px 2px 0;
  font-size: 10px;
  line-height: 1.5;
  color: var(--df-text-dim);
}

@media (max-width: 1024px) {
  .core-stage {
    height: 280px;
  }
}

@media (max-width: 640px) {
  .core-body {
    padding: 8px 10px 10px;
  }

  .core-stage {
    height: 252px;
  }

  .core-center {
    width: 96px;
  }

  .core-center-value {
    font-size: 25px;
  }

  .attacker-tag {
    left: 6px;
    top: 6px;
    max-width: calc(42% - 8px);
    padding: 3px 7px;
    flex-wrap: wrap;
    align-items: center;
    row-gap: 2px;
    column-gap: 0;
  }

  .tag-who {
    gap: 5px;
  }

  .impact-tag {
    right: 6px;
    top: 6px;
    padding: 4px 7px;
  }

  .impact-kicker {
    display: none;
  }

  .center-tick::before {
    transform: translateY(-81px);
  }

  .share-row {
    grid-template-columns: 8px minmax(52px, 1fr) 40px 48px 58px;
    gap: 5px;
    font-size: 11px;
  }

  .share-list {
    gap: 5px;
  }

  .core-submetrics {
    gap: 3px 9px;
  }

  .jump-name {
    max-width: 84px;
    font-size: 9px;
  }

  .jump-value {
    font-size: 16px;
  }

  .jump-value i {
    font-size: 11px;
  }

  .core-delta-jump {
    left: 58%;
    top: 5px;
    font-size: 15px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .core-stage.is-hit,
  .core-stage.is-hit::after,
  .impact-burst span {
    animation: none;
  }

  .impact-burst {
    display: none;
  }

  .jump-label {
    animation: none !important;
    opacity: 1;
    transform: translate(-50%, -50%);
  }

  .core-delta-jump {
    animation: none !important;
    opacity: 1;
    transform: translate(-50%, -50%);
  }
}


/* ===== T-018：3D 悬浮能量水晶共识球 ===== */
.core-stage {
  --orb-size: 236px;
  height: 318px;
  background:
    radial-gradient(circle at 50% 46%, rgba(12, 74, 110, 0.34), rgba(7, 11, 20, 0.72) 58%, rgba(2, 6, 23, 0.94) 100%);
}

.core-stage::after {
  z-index: 5;
}

.orb-aura {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 0;
  width: 92%;
  height: 92%;
  transform: translate(-50%, -50%);
  border-radius: 50%;
  background: radial-gradient(
    circle at 50% 50%,
    color-mix(in srgb, var(--beam-color) 26%, transparent) 0%,
    color-mix(in srgb, var(--beam-color) 10%, transparent) 38%,
    transparent 66%
  );
  filter: blur(4px);
  pointer-events: none;
}

.orb-pedestal {
  position: absolute;
  left: 50%;
  bottom: 4px;
  z-index: 1;
  width: 262px;
  height: 58px;
  transform: translateX(-50%);
  pointer-events: none;
}

.pedestal-shadow {
  position: absolute;
  left: 50%;
  bottom: 0;
  width: 86%;
  height: 26px;
  margin-left: -43%;
  border-radius: 50%;
  background: radial-gradient(ellipse at 50% 45%, rgba(2, 6, 23, 0.92), rgba(2, 6, 23, 0.42) 55%, transparent 78%);
  filter: blur(3px);
}

.pedestal-ring {
  position: absolute;
  left: 50%;
  bottom: 8px;
  width: 78%;
  height: 23px;
  margin-left: -39%;
  border-radius: 50%;
  border: 1px solid color-mix(in srgb, var(--beam-color) 68%, transparent);
  background: radial-gradient(
    ellipse at 50% 50%,
    color-mix(in srgb, var(--beam-color) 36%, transparent),
    transparent 72%
  );
  box-shadow:
    0 0 18px -4px var(--beam-color),
    inset 0 0 12px -4px var(--beam-color);
  animation: pedestal-breathe 3.4s ease-in-out infinite;
}

.pedestal-ticks {
  position: absolute;
  left: 50%;
  bottom: 6px;
  width: 94%;
  height: 28px;
  margin-left: -47%;
  border-radius: 50%;
  background: repeating-conic-gradient(
    from 0deg,
    color-mix(in srgb, var(--beam-color) 26%, transparent) 0deg 2deg,
    transparent 2deg 18deg
  );
  opacity: 0.5;
  filter: blur(0.4px);
}

@keyframes pedestal-breathe {
  50% {
    transform: scaleX(1.05);
    opacity: 0.78;
  }
}

.orb-rings {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 3;
  width: 0;
  height: 0;
  pointer-events: none;
}

.orb-ring {
  position: absolute;
  left: 50%;
  top: 50%;
  display: block;
  border-radius: 50%;
  border: 1.5px solid transparent;
  border-top-color: color-mix(in srgb, var(--beam-color) 86%, #ffffff);
  border-right-color: color-mix(in srgb, var(--beam-color) 36%, transparent);
  border-bottom-color: transparent;
  border-left-color: color-mix(in srgb, var(--beam-color) 32%, transparent);
  box-shadow: 0 0 16px -5px var(--beam-color);
  transform-origin: 50% 50%;
  pointer-events: none;
}

.orb-ring.ring-a {
  width: calc(var(--orb-size) + 76px);
  height: calc(var(--orb-size) + 76px);
  animation: orb-orbit-a 15s linear infinite;
}

.orb-ring.ring-b {
  width: calc(var(--orb-size) + 42px);
  height: calc(var(--orb-size) + 42px);
  border-top-color: color-mix(in srgb, var(--beam-color) 45%, #ffffff);
  border-left-color: color-mix(in srgb, var(--beam-color) 55%, transparent);
  opacity: 0.8;
  animation: orb-orbit-b 10.5s linear infinite reverse;
}

@keyframes orb-orbit-a {
  from {
    transform: translate(-50%, -50%) perspective(680px) rotateX(68deg) rotateZ(0deg);
  }
  to {
    transform: translate(-50%, -50%) perspective(680px) rotateX(68deg) rotateZ(360deg);
  }
}

@keyframes orb-orbit-b {
  from {
    transform: translate(-50%, -50%) perspective(680px) rotateX(70deg) rotateY(14deg) rotateZ(0deg);
  }
  to {
    transform: translate(-50%, -50%) perspective(680px) rotateX(70deg) rotateY(14deg) rotateZ(360deg);
  }
}

.orb-shell {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 2;
  width: var(--orb-size);
  height: var(--orb-size);
  transform: translate(-50%, -50%);
  border-radius: 50%;
  background:
    radial-gradient(circle at 50% 42%, color-mix(in srgb, var(--beam-color) 22%, rgba(15, 23, 42, 0.82)) 0%, rgba(7, 11, 24, 0.96) 62%, rgba(2, 6, 16, 1) 100%);
  box-shadow:
    0 0 54px -14px var(--beam-color),
    0 20px 36px rgba(0, 0, 0, 0.55),
    inset 0 0 38px rgba(2, 6, 23, 0.92);
  transform-origin: 50% 50%;
  will-change: transform;
}

.orb-shell.is-hit {
  animation: orb-bounce 580ms cubic-bezier(0.3, 0.1, 0.25, 1);
}

@keyframes orb-bounce {
  0% {
    transform: translate(-50%, -50%) scale(1) rotate(0deg);
  }
  18% {
    transform: translate(-50%, -50%) scale(0.94) rotate(-1.6deg);
  }
  40% {
    transform: translate(-50%, -50%) scale(1.065) rotate(1deg);
  }
  62% {
    transform: translate(-50%, -50%) scale(0.985) rotate(-0.5deg);
  }
  80% {
    transform: translate(-50%, -50%) scale(1.015) rotate(0.2deg);
  }
  100% {
    transform: translate(-50%, -50%) scale(1) rotate(0deg);
  }
}

.orb-glow {
  position: absolute;
  inset: -6%;
  z-index: 0;
  border-radius: 50%;
  background: radial-gradient(
    circle at 50% 50%,
    color-mix(in srgb, var(--beam-color) 28%, transparent) 0%,
    transparent 66%
  );
  filter: blur(6px);
  pointer-events: none;
}

.orb-shell .core-chart {
  position: absolute;
  inset: 0;
  z-index: 1;
  width: 100%;
  height: 100%;
  border-radius: 50%;
}

.orb-facets {
  position: absolute;
  inset: 4%;
  z-index: 2;
  width: 92%;
  height: 92%;
  opacity: 0.34;
  pointer-events: none;
  animation: orb-facets-turn 36s linear infinite;
}

.orb-facets path,
.orb-facets circle {
  fill: none;
  stroke: color-mix(in srgb, var(--beam-color) 58%, #E0F2FE);
  stroke-width: 0.8;
  vector-effect: non-scaling-stroke;
}

@keyframes orb-facets-turn {
  to {
    transform: rotate(360deg);
  }
}

.orb-mask {
  position: absolute;
  inset: 0;
  z-index: 3;
  border-radius: 50%;
  pointer-events: none;
}

.orb-mask.specular {
  background:
    radial-gradient(ellipse at 30% 17%, rgba(255, 255, 255, 0.82) 0%, rgba(255, 255, 255, 0.38) 10%, transparent 30%),
    radial-gradient(ellipse at 75% 84%, rgba(125, 211, 252, 0.2) 0%, transparent 42%);
  mix-blend-mode: screen;
}

.orb-mask.fresnel {
  border: 1px solid rgba(255, 255, 255, 0.24);
  background: radial-gradient(
    circle at 50% 50%,
    transparent 56%,
    color-mix(in srgb, var(--beam-color) 18%, transparent) 80%,
    color-mix(in srgb, var(--beam-color) 46%, transparent) 100%
  );
  box-shadow:
    inset 0 0 30px 5px color-mix(in srgb, var(--beam-color) 52%, transparent),
    inset 12px 12px 26px rgba(255, 255, 255, 0.18),
    inset -12px -14px 32px rgba(2, 6, 23, 0.62);
}

.orb-mask.shade {
  background: radial-gradient(
    circle at 36% 30%,
    transparent 30%,
    rgba(2, 6, 23, 0.22) 56%,
    rgba(2, 6, 23, 0.66) 84%,
    rgba(1, 4, 10, 0.92) 100%
  );
  box-shadow: inset -16px -24px 44px rgba(1, 4, 10, 0.78);
}

.orb-sheen {
  position: absolute;
  inset: 3%;
  z-index: 4;
  border-radius: 50%;
  background: conic-gradient(
    from 210deg,
    transparent 0deg,
    rgba(255, 255, 255, 0.14) 34deg,
    transparent 92deg,
    transparent 252deg,
    color-mix(in srgb, var(--beam-color) 26%, transparent) 312deg,
    transparent 360deg
  );
  filter: blur(1.2px);
  opacity: 0.55;
  pointer-events: none;
  animation: orb-sheen-spin 20s linear infinite;
}

@keyframes orb-sheen-spin {
  to {
    transform: rotate(360deg);
  }
}

.orb-glint {
  position: absolute;
  z-index: 5;
  display: block;
  border-radius: 50%;
  background: #FFFFFF;
  box-shadow: 0 0 14px rgba(255, 255, 255, 0.9);
  pointer-events: none;
  opacity: 0.85;
}

.orb-glint.glint-a {
  left: 25%;
  top: 15%;
  width: 11px;
  height: 5px;
  transform: rotate(-30deg);
}

.orb-glint.glint-b {
  right: 19%;
  bottom: 22%;
  width: 5px;
  height: 3px;
  opacity: 0.55;
}

.orb-shell .core-center {
  z-index: 6;
  width: 128px;
  padding: 12px 8px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(2, 6, 23, 0.7) 0%, rgba(2, 6, 23, 0.32) 56%, transparent 74%);
}

.orb-shell .core-center-value {
  text-shadow:
    0 2px 4px rgba(2, 6, 23, 0.75),
    0 0 20px color-mix(in srgb, var(--beam-color) 62%, transparent);
}

.impact-burst {
  z-index: 4;
}

.impact-burst span {
  width: 118px;
  height: 118px;
  margin: -59px 0 0 -59px;
  border-width: 2.5px;
}

.attacker-tag,
.impact-tag {
  z-index: 6;
}

.hero-skill-tag {
  flex: 0 0 auto;
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 10px;
  letter-spacing: 0.03em;
  white-space: nowrap;
  color: var(--hero-color);
  background: color-mix(in srgb, var(--hero-color) 18%, rgba(7, 11, 20, 0.4));
  border: 1px solid color-mix(in srgb, var(--hero-color) 42%, transparent);
}

.jump-layer {
  z-index: 7;
}

.core-delta-jump {
  z-index: 8;
}

/* 绿色回血跳字更醒目，红色伤害跳字略收敛 */
.jump-label.delta-heal .jump-value {
  font-size: 20px;
  text-shadow:
    0 1px 0 #052e1f,
    1px 0 0 #052e1f,
    -1px 0 0 #052e1f,
    0 -1px 0 #052e1f,
    0 0 18px rgba(74, 222, 128, 0.98),
    0 0 30px rgba(52, 211, 153, 0.5);
}

.jump-label.delta-damage .jump-value {
  font-size: 17px;
}

.jump-label.delta-heal .jump-name {
  color: #BBF7D0;
  border: 1px solid rgba(74, 222, 128, 0.24);
}

.jump-label.delta-heal::after {
  content: '';
  position: absolute;
  left: 50%;
  top: 50%;
  width: 62px;
  height: 62px;
  margin: -31px 0 0 -31px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(74, 222, 128, 0.24) 0%, transparent 68%);
  pointer-events: none;
  z-index: -1;
}

@media (max-width: 1024px) {
  .core-stage {
    --orb-size: 222px;
    height: 302px;
  }
}

@media (max-width: 640px) {
  .core-stage {
    --orb-size: 200px;
    height: 282px;
  }

  .orb-pedestal {
    width: 226px;
    height: 46px;
  }

  .orb-ring.ring-a {
    width: calc(var(--orb-size) + 58px);
    height: calc(var(--orb-size) + 58px);
  }

  .orb-ring.ring-b {
    width: calc(var(--orb-size) + 30px);
    height: calc(var(--orb-size) + 30px);
  }

  .orb-shell .core-center {
    width: 108px;
    padding: 8px 6px;
  }

  .orb-shell .core-center-value {
    font-size: 25px;
  }

  .orb-shell .core-center-sub {
    font-size: 9px;
  }

  .jump-label.delta-heal .jump-value {
    font-size: 17px;
  }

  .jump-label.delta-damage .jump-value {
    font-size: 15px;
  }

  .core-center {
    width: 96px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .orb-shell.is-hit,
  .orb-sheen,
  .orb-facets,
  .orb-ring,
  .pedestal-ring {
    animation: none !important;
  }

  .orb-sheen,
  .orb-facets {
    opacity: 0.28;
  }
}</style>
