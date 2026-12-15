<template>
  <div class="consensus-chart" :style="{ height: height + 'px' }">
    <!-- 画布容器必须永远挂着、且不交给 Vue 管：echarts.init 会清空容器，
         若这里还有 v-if 占位注释，Vue 下次 patch 会拿着已脱离文档的注释节点崩溃。 -->
    <div ref="host" class="chart-host"></div>
    <div v-if="!points.length" class="chart-empty">
      <span>等待第 1 轮评估数据…</span>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  rounds: { type: Array, default: () => [] },
  threshold: { type: Number, default: 0.78 },
  height: { type: Number, default: 224 },
})

const host = ref(null)
let chart = null
let ro = null

const COLORS = {
  combined: '#2563EB',
  distribution: '#059669',
  judge: '#7C3AED',
  threshold: '#E11D48',
  axis: '#CBD5E1',
  grid: '#F1F5F9',
  label: '#475569',
}

const points = computed(() =>
  (props.rounds || [])
    .filter((r) => r && r.round !== undefined)
    .map((r) => ({
      round: r.round,
      consensus: Number(r.consensus) || 0,
      distribution: Number(r.distribution_consensus) || 0,
      judge: Number(r.judge_consensus) || 0,
      movement: r.movement === null || r.movement === undefined ? null : Number(r.movement),
      status: r.status || '',
    })),
)

function roundTick(value) {
  return value === '0' || value === 0 ? '开场' : `R${value}`
}

function render() {
  if (!host.value) return
  if (!chart) {
    chart = echarts.init(host.value, null, { renderer: 'canvas' })
    ro = new ResizeObserver(() => chart && chart.resize())
    ro.observe(host.value)
  }
  const data = points.value
  if (!data.length) {
    chart.clear()
    return
  }
  chart.setOption(
    {
      animationDuration: 260,
      textStyle: { fontFamily: '"Inter","PingFang SC","Microsoft YaHei",sans-serif', fontSize: 11.5, color: COLORS.label },
      grid: { left: 34, right: 44, top: 18, bottom: 26 },
      tooltip: {
        trigger: 'axis',
        confine: true,
        backgroundColor: '#FFFFFF',
        borderColor: '#E2E8F0',
        borderWidth: 1,
        textStyle: { fontSize: 11.5, color: '#0F172A' },
        formatter: (items) => {
          const idx = items[0]?.dataIndex ?? 0
          const p = data[idx] || {}
          const head = p.round === 0 ? '开场轮' : `第 ${p.round} 轮`
          const movement = p.movement === null ? '—' : p.movement.toFixed(3)
          return [
            head,
            `综合共识 ${Number(p.consensus).toFixed(3)}`,
            `分布共识 ${Number(p.distribution).toFixed(3)}`,
            `裁判共识 ${Number(p.judge).toFixed(3)}`,
            `位移 ${movement}`,
          ].join('<br/>')
        },
      },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: data.map((p) => roundTick(p.round)),
        axisLine: { lineStyle: { color: COLORS.axis } },
        axisTick: { show: false },
        axisLabel: { color: COLORS.label, fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 1,
        interval: 0.2,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: '#94A3B8', fontSize: 10.5, formatter: (v) => v.toFixed(1) },
        splitLine: { lineStyle: { color: COLORS.grid, type: 'dashed' } },
      },
      series: [
        {
          name: '综合共识',
          type: 'line',
          smooth: 0.25,
          symbol: 'circle',
          symbolSize: 5,
          data: data.map((p) => p.consensus),
          lineStyle: { width: 2.5, color: COLORS.combined },
          itemStyle: { color: COLORS.combined, borderColor: '#fff', borderWidth: 1.5 },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: 'rgba(37, 99, 235, 0.14)' },
              { offset: 1, color: 'rgba(37, 99, 235, 0)' },
            ]),
          },
          markLine: {
            silent: true,
            symbol: 'none',
            label: {
              formatter: `阈值 ${Number(props.threshold).toFixed(2)}`,
              fontSize: 10,
              color: COLORS.threshold,
              position: 'insideEndTop',
            },
            lineStyle: { color: COLORS.threshold, type: 'dashed', width: 1 },
            data: [{ yAxis: Number(props.threshold) || 0 }],
          },
          endLabel: {
            show: true,
            formatter: (p) => Number(p.value).toFixed(2),
            fontSize: 11,
            fontWeight: 600,
            color: COLORS.combined,
            offset: [2, 0],
          },
        },
        {
          name: '分布共识',
          type: 'line',
          symbol: 'none',
          data: data.map((p) => p.distribution),
          lineStyle: { width: 1.8, color: COLORS.distribution, type: 'dashed' },
          itemStyle: { color: COLORS.distribution },
        },
        {
          name: '裁判共识',
          type: 'line',
          symbol: 'none',
          data: data.map((p) => p.judge),
          lineStyle: { width: 1.8, color: COLORS.judge, type: [4, 3] },
          itemStyle: { color: COLORS.judge },
        },
      ],
    },
    { notMerge: true },
  )
}

function exportPng() {
  if (!chart) return
  const url = chart.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: '#FFFFFF' })
  const a = document.createElement('a')
  a.href = url
  a.download = `共识走势-${new Date().toISOString().slice(0, 10)}.png`
  a.click()
}

watch(points, () => nextTick(render), { deep: true })
watch(() => props.threshold, () => nextTick(render))
onMounted(() => nextTick(render))
onBeforeUnmount(() => {
  ro?.disconnect()
  chart?.dispose()
  chart = null
})

defineExpose({ exportPng })
</script>

<style scoped>
.consensus-chart { width: 100%; position: relative; }
.chart-host { width: 100%; height: 100%; }
.chart-empty {
  position: absolute;
  inset: 0;
  height: 100%;
  display: grid;
  place-items: center;
  color: var(--df-text-muted);
  font-size: 12px;
  background: repeating-linear-gradient(0deg, transparent, transparent 27px, var(--df-grid, #F1F5F9) 27px, var(--df-grid, #F1F5F9) 28px);
  border-radius: 6px;
}
</style>
