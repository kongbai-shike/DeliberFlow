<template>
  <div class="chart-shell">
    <div ref="host" class="chart-box" :style="{ height: `${height}px` }"></div>
    <p v-if="!points.length" class="chart-empty">等待第 1 轮评估数据…</p>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  rounds: { type: Array, default: () => [] },
  threshold: { type: Number, default: 0.78 },
  height: { type: Number, default: 236 },
})

const host = ref(null)
let chart = null
let resizeObserver = null

const COLORS = {
  combined: '#2563EB',
  distribution: '#0D9488',
  judge: '#D97706',
  movement: '#7C3AED',
  threshold: '#059669',
  reached: '#059669',
}

const STATUS_LABELS = {
  continue: '继续辩论',
  converged: '达成收敛',
  stable_partial: '部分稳定',
  deadlock: '僵持',
  max_rounds: '达到轮数上限',
  voted: '投票收束',
}

const LEGEND_NAMES = ['综合共识', '分布共识', '裁判共识', '观点位移']
const hiddenSeries = new Set()

function toNumber(value) {
  if (value === null || value === undefined || value === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

function formatValue(value, digits = 3) {
  return value === null || value === undefined ? '—' : Number(value).toFixed(digits)
}

function roundLabel(round) {
  return Number(round) === 0 ? '开场' : `第 ${round} 轮`
}

const points = computed(() => (Array.isArray(props.rounds) ? props.rounds : [])
  .filter((r) => r && typeof r === 'object')
  .map((r, index) => ({
    index,
    round: r.round ?? index,
    consensus: toNumber(r.consensus),
    distribution: toNumber(r.distribution_consensus),
    judge: toNumber(r.judge_consensus),
    movement: toNumber(r.movement),
    statusLabel: r.status_label || STATUS_LABELS[r.status] || (r.status ? String(r.status) : ''),
  })))

const thresholdValue = computed(() => {
  const n = Number(props.threshold)
  if (!Number.isFinite(n)) return 0.78
  return Math.min(1, Math.max(0, n))
})

function ensureChart() {
  if (!host.value) return null
  if (!chart) {
    chart = echarts.init(host.value)
    chart.on('legendselectchanged', (params) => {
      const selected = params?.selected || {}
      for (const name of LEGEND_NAMES) {
        if (selected[name] === false) hiddenSeries.add(name)
        else if (selected[name] === true) hiddenSeries.delete(name)
      }
    })
    resizeObserver = new ResizeObserver(() => chart?.resize())
    resizeObserver.observe(host.value)
  }
  return chart
}

function tooltipDelta(current, previous) {
  if (current === null || current === undefined || previous === null || previous === undefined) return ''
  const diff = current - previous
  const color = diff >= 0 ? '#059669' : '#E11D48'
  return `<span style="margin-left:5px;color:${color};font-weight:600">${diff >= 0 ? '+' : ''}${diff.toFixed(3)}</span>`
}

function tooltipDot(color) {
  return `<span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:${color};margin-right:5px"></span>`
}

function buildTooltip(pointsList) {
  return (params) => {
    const items = Array.isArray(params) ? params : [params]
    const index = items[0]?.dataIndex ?? 0
    const point = pointsList[index]
    if (!point) return ''
    const previous = pointsList[index - 1] || null
    const header = `${roundLabel(point.round)}${point.statusLabel ? ` · ${point.statusLabel}` : ''}`
    const rows = [
      `${tooltipDot(COLORS.combined)}综合共识 <b>${formatValue(point.consensus)}</b>${tooltipDelta(point.consensus, previous?.consensus)}`,
      `${tooltipDot(COLORS.distribution)}分布共识 <b>${formatValue(point.distribution)}</b>${tooltipDelta(point.distribution, previous?.distribution)}`,
      `${tooltipDot(COLORS.judge)}裁判共识 <b>${formatValue(point.judge)}</b>${tooltipDelta(point.judge, previous?.judge)}`,
      `${tooltipDot(COLORS.movement)}观点位移 <b>${formatValue(point.movement)}</b>${tooltipDelta(point.movement, previous?.movement)}`,
    ]
    return `<div style="min-width:184px;font-size:11.5px;line-height:1.75;color:#334155">
      <div style="font-weight:700;color:#0F172A;margin-bottom:4px">${header}</div>
      ${rows.join('<br/>')}
    </div>`
  }
}

function render() {
  const instance = ensureChart()
  if (!instance) return
  const data = points.value
  if (!data.length) {
    instance.clear()
    return
  }
  const threshold = thresholdValue.value
  const many = data.length > 1
  const labels = data.map((p) => roundLabel(p.round))
  const reachedFlags = data.map((p) => p.consensus !== null && p.consensus >= threshold)
  const selected = {}
  for (const name of LEGEND_NAMES) selected[name] = !hiddenSeries.has(name)

  const option = {
    animationDuration: 420,
    animationDurationUpdate: 220,
    tooltip: {
      trigger: 'axis',
      confine: true,
      backgroundColor: 'rgba(255,255,255,0.97)',
      borderColor: '#E2E8F0',
      borderWidth: 1,
      padding: [9, 11],
      textStyle: { color: '#334155', fontSize: 11.5 },
      axisPointer: { type: 'line', lineStyle: { color: '#CBD5E1', type: 'dashed', width: 1 } },
      formatter: buildTooltip(data),
    },
    legend: {
      top: 0,
      left: 0,
      right: 0,
      data: LEGEND_NAMES,
      selected,
      icon: 'roundRect',
      itemWidth: 13,
      itemHeight: 6,
      itemGap: 13,
      textStyle: { color: '#475569', fontSize: 10.5 },
      inactiveColor: '#CBD5E1',
      inactiveBorderColor: '#CBD5E1',
    },
    grid: { left: 40, right: 46, top: 46, bottom: 28, containLabel: false },
    xAxis: {
      type: 'category',
      boundaryGap: true,
      data: labels,
      axisLine: { lineStyle: { color: '#E2E8F0' } },
      axisTick: { show: false },
      axisLabel: { color: '#64748B', fontSize: 10, margin: 10, hideOverlap: true },
    },
    yAxis: [
      {
        type: 'value',
        min: 0,
        max: 1,
        interval: 0.2,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: '#F1F5F9' } },
        axisLabel: { color: '#94A3B8', fontSize: 9.5, formatter: (v) => v.toFixed(1) },
      },
      {
        type: 'value',
        min: 0,
        max: 1,
        interval: 0.25,
        position: 'right',
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: { show: false },
      },
    ],
    series: [
      {
        name: '__阈值与收敛区__',
        type: 'line',
        yAxisIndex: 0,
        data: data.map(() => null),
        silent: true,
        showSymbol: false,
        z: 1,
        tooltip: { show: false },
        markLine: {
          silent: true,
          symbol: 'none',
          precision: 2,
          lineStyle: { color: COLORS.threshold, type: 'dashed', width: 1.2 },
          label: {
            show: true,
            position: 'insideStartTop',
            distance: 5,
            formatter: `阈值 ${threshold.toFixed(2)}`,
            color: '#047857',
            fontSize: 9.5,
            fontWeight: 600,
            backgroundColor: 'rgba(236, 253, 245, 0.9)',
            borderRadius: 3,
            padding: [2, 4],
          },
          data: [{ yAxis: threshold }],
        },
        markArea: {
          silent: true,
          itemStyle: { color: 'rgba(5, 150, 105, 0.07)' },
          label: {
            show: true,
            position: 'insideTopLeft',
            distance: 5,
            formatter: '达标收敛区',
            color: '#059669',
            fontSize: 9.5,
          },
          data: [[{ yAxis: threshold }, { yAxis: 1 }]],
        },
      },
      {
        name: '观点位移',
        type: 'bar',
        yAxisIndex: 1,
        data: data.map((p) => p.movement),
        barMaxWidth: 14,
        z: 2,
        itemStyle: { color: 'rgba(124, 58, 237, 0.16)', borderRadius: [3, 3, 0, 0] },
        emphasis: { itemStyle: { color: 'rgba(124, 58, 237, 0.30)' } },
        animationDuration: 300,
      },
      {
        name: '分布共识',
        type: 'line',
        yAxisIndex: 0,
        data: data.map((p) => p.distribution),
        smooth: many ? 0.28 : false,
        symbol: 'circle',
        symbolSize: 5,
        showSymbol: true,
        connectNulls: false,
        z: 3,
        lineStyle: { width: 1.8, color: COLORS.distribution, type: [5, 4] },
        itemStyle: { color: COLORS.distribution, borderColor: '#FFFFFF', borderWidth: 1 },
        emphasis: { focus: 'series' },
      },
      {
        name: '裁判共识',
        type: 'line',
        yAxisIndex: 0,
        data: data.map((p) => p.judge),
        smooth: many ? 0.28 : false,
        symbol: 'diamond',
        symbolSize: 6,
        showSymbol: true,
        connectNulls: false,
        z: 3,
        lineStyle: { width: 1.8, color: COLORS.judge, type: [6, 3, 2, 3] },
        itemStyle: { color: COLORS.judge, borderColor: '#FFFFFF', borderWidth: 1 },
        emphasis: { focus: 'series' },
      },
      {
        name: '综合共识',
        type: 'line',
        yAxisIndex: 0,
        data: data.map((p, idx) => ({
          value: p.consensus,
          symbolSize: !many ? 12 : (reachedFlags[idx] ? 9 : 6),
          itemStyle: reachedFlags[idx]
            ? { color: COLORS.reached, borderColor: '#FFFFFF', borderWidth: 2 }
            : { color: COLORS.combined, borderColor: '#FFFFFF', borderWidth: 1.5 },
        })),
        smooth: many ? 0.28 : false,
        symbol: 'circle',
        showSymbol: true,
        connectNulls: false,
        z: 4,
        lineStyle: { width: 2.5, color: COLORS.combined },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(37, 99, 235, 0.17)' },
            { offset: 1, color: 'rgba(37, 99, 235, 0.01)' },
          ]),
        },
        endLabel: {
          show: true,
          color: COLORS.combined,
          fontSize: 10,
          fontWeight: 700,
          offset: [2, 0],
          formatter: (params) => formatValue(params.value),
        },
        emphasis: { focus: 'series' },
      },
    ],
  }
  instance.setOption(option, { notMerge: true })
}

function exportPng(filename = '共识走势.png') {
  const instance = ensureChart()
  if (!instance) return
  const url = instance.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: '#FFFFFF' })
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
}

onMounted(() => {
  ensureChart()
  render()
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
  chart?.dispose()
  chart = null
})

watch([points, thresholdValue], render, { deep: true })

defineExpose({ exportPng })
</script>

<style scoped>
.chart-shell {
  position: relative;
  width: 100%;
}

.chart-box {
  width: 100%;
}

.chart-empty {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0;
  color: var(--df-muted, #94A3B8);
  font-size: 12px;
  pointer-events: none;
}
</style>
