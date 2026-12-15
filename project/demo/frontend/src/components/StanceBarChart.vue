<template>
  <div class="stance-wrap">
    <div v-if="availableRounds.length > 1" class="stance-switch">
      <button
        v-for="item in availableRounds"
        :key="item.round"
        class="stance-round"
        :class="{ active: !followLatest && pickedRound === item.round }"
        type="button"
        @click="pickRound(item.round)"
      >
        {{ item.round === 0 ? '开场' : `R${item.round}` }}
      </button>
      <button
        class="stance-round stance-follow"
        :class="{ active: followLatest }"
        type="button"
        @click="followLatestMode"
      >
        跟随最新
      </button>
    </div>

    <div
      ref="host"
      class="stance-chart"
      :style="{ height: emptyNote ? '0px' : height + 'px' }"
    ></div>
    <div v-if="emptyNote" class="stance-empty">{{ emptyNote }}</div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  rounds: { type: Array, default: () => [] },
  stanceOptions: { type: Array, default: () => [] },
  agents: { type: Array, default: () => [] },
  height: { type: Number, default: 208 },
})

const STANCE_PALETTE = ['#3B82F6', '#10B981', '#F59E0B', '#8B5CF6', '#EC4899']

const host = ref(null)
const followLatest = ref(true)
const pickedRound = ref(null)
let chart = null
let ro = null

const availableRounds = computed(() =>
  (props.rounds || []).filter((r) => r && r.round !== undefined),
)

const current = computed(() => {
  const list = availableRounds.value
  if (!list.length) return null
  if (followLatest.value) return list[list.length - 1]
  return list.find((r) => r.round === pickedRound.value) || list[list.length - 1]
})

const stanceList = computed(() => {
  const list = props.stanceOptions || []
  if (list.length) return list
  // 兜底：老存档没有 stance_options 时，从当前轮数据里反推 id 顺序。
  const record = current.value
  return Object.keys(record?.stance_dist || {}).map((id) => ({ id, label: id }))
})

const agentRows = computed(() => props.agents || [])

const hasData = computed(() => {
  const r = current.value
  if (!r) return false
  return Boolean(r.agent_stances && Object.keys(r.agent_stances).length)
})

const emptyNote = computed(() => {
  if (!availableRounds.value.length) return '等待第 1 轮评估数据…'
  if (!hasData.value) {
    return '该历史存档为旧版数据，未记录细粒度立场选项占比（共识走势与异议溯源仍可正常查看）'
  }
  return ''
})

function prevRecord(record) {
  const list = availableRounds.value
  const idx = list.findIndex((r) => r.round === record.round)
  return idx > 0 ? list[idx - 1] : null
}

function changeText(stanceId, roleKey, record) {
  const prev = prevRecord(record)
  if (!prev) return '首次记录'
  const nowVal =
    roleKey === '__team__'
      ? Number((record.mean_stance || record.stance_dist || {})[stanceId] || 0)
      : Number(record.agent_stances?.[roleKey]?.[stanceId] || 0)
  const prevVal =
    roleKey === '__team__'
      ? Number((prev.mean_stance || prev.stance_dist || {})[stanceId] || 0)
      : Number(prev.agent_stances?.[roleKey]?.[stanceId] || 0)
  const delta = Math.round((nowVal - prevVal) * 100)
  if (delta === 0) return '较上一轮持平'
  return `较上一轮 ${delta > 0 ? '+' : ''}${delta}%`
}

function render() {
  if (!host.value) return
  if (!chart) {
    chart = echarts.init(host.value, null, { renderer: 'canvas' })
    ro = new ResizeObserver(() => chart && chart.resize())
    ro.observe(host.value)
  }
  const record = current.value
  const list = stanceList.value
  if (!record || !hasData.value || !list.length) {
    chart.clear()
    return
  }

  const rows = []
  for (const agent of agentRows.value) rows.push({ key: agent.id, label: agent.name })
  rows.push({ key: '__team__', label: '团队均值' })

  const yLabels = rows.map((r) => r.label)
  const series = list.map((stance, index) => ({
    name: stance.label || stance.id,
    type: 'bar',
    stack: 'total',
    barWidth: 16,
    itemStyle: { color: STANCE_PALETTE[index % STANCE_PALETTE.length] },
    emphasis: { focus: 'series' },
    data: rows.map((row) => {
      const value =
        row.key === '__team__'
          ? Number((record.mean_stance || record.stance_dist || {})[stance.id] || 0)
          : Number(record.agent_stances?.[row.key]?.[stance.id] || 0)
      return {
        value,
        stanceId: stance.id,
        roleKey: row.key,
        label: {
          show: value >= 0.12,
          position: 'inside',
          formatter: () => `${Math.round(value * 100)}%`,
          fontSize: 10,
          color: '#FFFFFF',
          fontFamily: '"JetBrains Mono", ui-monospace, monospace',
          fontWeight: 600,
        },
      }
    }),
  }))

  chart.setOption(
    {
      animationDuration: 280,
      textStyle: { fontFamily: '"Inter","PingFang SC","Microsoft YaHei",sans-serif', fontSize: 11.5 },
      grid: { left: 58, right: 8, top: 8, bottom: 22 },
      legend: {
        bottom: 0,
        left: 0,
        itemWidth: 8,
        itemHeight: 8,
        itemGap: 10,
        textStyle: { fontSize: 10, color: '#475569' },
        icon: 'roundRect',
      },
      tooltip: {
        trigger: 'item',
        confine: true,
        backgroundColor: '#FFFFFF',
        borderColor: '#E2E8F0',
        borderWidth: 1,
        textStyle: { fontSize: 11.5, color: '#0F172A' },
        formatter: (p) => {
          const item = p.data || {}
          const recordNow = current.value
          return [
            `${p.name}｜${p.marker}${yLabels[p.dataIndex] || ''}`,
            `${Math.round(Number(item.value || 0) * 100)}%`,
            changeText(item.stanceId, item.roleKey, recordNow),
          ].join('<br/>')
        },
      },
      xAxis: {
        type: 'value',
        min: 0,
        max: 1,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { show: false },
        splitLine: { lineStyle: { color: '#F1F5F9' } },
      },
      yAxis: {
        type: 'category',
        inverse: true,
        data: yLabels,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: '#475569', fontSize: 11 },
      },
      series,
    },
    { notMerge: true },
  )
}

function pickRound(round) {
  followLatest.value = false
  pickedRound.value = round
}

function followLatestMode() {
  followLatest.value = true
}

function exportPng() {
  if (!chart) return
  const url = chart.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: '#FFFFFF' })
  const a = document.createElement('a')
  a.href = url
  a.download = `立场分布-${new Date().toISOString().slice(0, 10)}.png`
  a.click()
}

watch([current, stanceList, agentRows], () => nextTick(render), { deep: true })
onMounted(() => nextTick(render))
onBeforeUnmount(() => {
  ro?.disconnect()
  chart?.dispose()
  chart = null
})

defineExpose({ exportPng })
</script>

<style scoped>
.stance-wrap { position: relative; }

.stance-switch {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}

.stance-round {
  height: 22px;
  padding: 0 8px;
  border-radius: 6px;
  border: 1px solid var(--df-border);
  background: var(--df-surface);
  color: var(--df-text-secondary);
  font-family: var(--df-mono);
  font-size: 10.5px;
  cursor: pointer;
}
.stance-round.active {
  border-color: #BFDBFE;
  background: var(--df-primary-soft);
  color: #1D4ED8;
  font-weight: 600;
}
.stance-follow {
  margin-left: auto;
  font-family: var(--df-font);
  font-size: 10.5px;
}

.stance-chart { width: 100%; }

.stance-empty {
  margin-top: 6px;
  padding: 8px 10px;
  border-radius: 6px;
  background: var(--df-surface-subtle);
  border: 1px dashed var(--df-border);
  color: var(--df-text-muted);
  font-size: 11.5px;
  line-height: 1.5;
}
</style>
