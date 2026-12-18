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
        class="core-stage"
        :class="'status-' + frame.status.key"
        :style="{ '--beam-color': frame.meta.color, '--status-color': statusColor }"
      >
        <div ref="host" class="core-chart"></div>

        <svg class="attack-beam" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <path :key="'p' + frame.index" class="beam-path" d="M 6 24 Q 23 35 50 50" />
          <path :key="'g' + frame.index" class="beam-glow" d="M 6 24 Q 23 35 50 50" />
        </svg>

        <div :key="'burst' + frame.index" class="impact-burst" aria-hidden="true">
          <span></span>
          <span></span>
          <span></span>
        </div>

        <div class="attacker-tag" :style="{ borderColor: frame.meta.color }">
          <span class="tag-dot" :style="{ background: frame.meta.color }"></span>
          <span class="tag-name">{{ frame.meta.name }}</span>
          <span class="tag-skill" :class="'tone-' + frame.skill.tone">
            {{ frame.skill.glyph }} {{ frame.skill.label }}
          </span>
        </div>

        <div class="impact-tag" :class="frame.impact.direction">
          <span class="impact-kicker">击中核心</span>
          <b class="df-num">{{ frame.impact.text }}</b>
          <i class="impact-arrow">{{ frame.impact.arrow }}</i>
        </div>

        <div class="core-center" aria-live="polite">
          <span class="core-center-label">综合共识</span>
          <strong class="core-center-value df-num">{{ combinedPct }}<small>%</small></strong>
          <span class="core-center-sub">阈值 {{ thresholdPct }}% · {{ frame.status.label }}</span>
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
})

const host = ref(null)
let chart = null
let observer = null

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
    animationDurationUpdate: 380,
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
  if (observer) {
    observer.disconnect()
    observer = null
  }
  if (chart) {
    chart.dispose()
    chart = null
  }
})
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
}

.core-chart {
  position: relative;
  z-index: 1;
  width: 100%;
  height: 100%;
}

.attack-beam {
  position: absolute;
  inset: 0;
  z-index: 2;
  width: 100%;
  height: 100%;
  pointer-events: none;
}

.beam-path,
.beam-glow {
  fill: none;
  vector-effect: non-scaling-stroke;
}

.beam-glow {
  stroke: var(--beam-color);
  stroke-width: 8;
  stroke-linecap: round;
  opacity: 0.16;
  filter: blur(4px);
}

.beam-path {
  stroke: var(--beam-color);
  stroke-width: 1.6;
  stroke-linecap: round;
  stroke-dasharray: 5 5;
  filter: drop-shadow(0 0 4px var(--beam-color));
  animation: beam-flow 0.8s linear infinite;
}

@keyframes beam-flow {
  to {
    stroke-dashoffset: -20;
  }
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
  border: 1px solid var(--beam-color);
  border-radius: 50%;
  opacity: 0;
  animation: impact-ring 1.15s ease-out infinite;
}

.impact-burst span:nth-child(2) {
  animation-delay: 0.32s;
}

.impact-burst span:nth-child(3) {
  animation-delay: 0.64s;
}

@keyframes impact-ring {
  0% {
    transform: scale(0.35);
    opacity: 0.7;
  }
  100% {
    transform: scale(1.65);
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
    max-width: calc(58% - 10px);
    padding: 3px 7px;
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
}
</style>
