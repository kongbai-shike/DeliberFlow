<template>
  <div class="stance-shell">
    <div v-if="availableRounds.length" class="stance-toolbar">
      <div class="stance-mode-tabs" role="tablist" aria-label="立场图表视图">
        <button
          type="button"
          role="tab"
          class="stance-mode"
          :class="{ active: viewMode === 'role' }"
          :aria-selected="viewMode === 'role'"
          @click="setViewMode('role')"
        >角色分布</button>
        <button
          type="button"
          role="tab"
          class="stance-mode"
          :class="{ active: viewMode === 'evolution' }"
          :aria-selected="viewMode === 'evolution'"
          @click="setViewMode('evolution')"
        >轮次演变</button>
      </div>
      <div v-if="viewMode === 'role' && availableRounds.length > 1" class="stance-rounds" role="group" aria-label="选择轮次">
        <button
          v-for="item in availableRounds"
          :key="item.round"
          type="button"
          class="stance-round"
          :class="{ active: !followLatest && Number(pickedRound) === Number(item.round) }"
          @click="pickRound(item.round)"
        >{{ roundShortLabel(item.round) }}</button>
        <button type="button" class="stance-round" :class="{ active: followLatest }" @click="latest">最新</button>
      </div>
    </div>
    <div class="stance-stage">
      <div ref="host" class="stance-chart" :style="{ height: `${height}px` }"></div>
      <p v-if="emptyNote" class="stance-empty">{{ emptyNote }}</p>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { getRoleColor } from '../utils/roleColor'

const props = defineProps({
  rounds: { type: Array, default: () => [] },
  stanceOptions: { type: Array, default: () => [] },
  agents: { type: Array, default: () => [] },
  height: { type: Number, default: 208 },
})

const host = ref(null)
let chart = null
let resizeObserver = null

const viewMode = ref('role')
const followLatest = ref(true)
const pickedRound = ref(null)

const STANCE_COLORS = ['#38BDF8', '#10B981', '#F59E0B', '#A855F7', '#2DD4BF', '#F472B6', '#60A5FA', '#FB923C']

function isObject(value) {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}

function toNumber(value) {
  if (value === null || value === undefined || value === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

function formatPercent(value, digits = 0) {
  if (value === null || value === undefined) return '—'
  const n = Number(value)
  if (!Number.isFinite(n)) return '—'
  return `${(n * 100).toFixed(digits)}%`
}

function roundLabel(round) {
  return Number(round) === 0 ? '开场' : `第 ${round} 轮`
}

function roundShortLabel(round) {
  return Number(round) === 0 ? '开场' : `第${round}轮`
}

const availableRounds = computed(() => (Array.isArray(props.rounds) ? props.rounds : [])
  .map((round, index) => {
    if (!round || typeof round !== 'object') return null
    const n = Number(round.round)
    return { ...round, round: Number.isFinite(n) ? n : index }
  })
  .filter(Boolean))

const current = computed(() => {
  const rounds = availableRounds.value
  if (!rounds.length) return null
  if (followLatest.value) return rounds[rounds.length - 1]
  return rounds.find((item) => Number(item.round) === Number(pickedRound.value)) || rounds[rounds.length - 1]
})

function normalizeStanceList(list) {
  return (Array.isArray(list) ? list : [])
    .map((item) => {
      if (item && typeof item === 'object') {
        const id = String(item.id ?? item.value ?? item.name ?? '')
        const label = String(item.label ?? item.name ?? id)
        return { id, label, short_label: String(item.short_label ?? item.label ?? id) }
      }
      const text = String(item ?? '')
      return { id: text, label: text, short_label: text }
    })
    .filter((item) => item.id)
}

const stanceList = computed(() => {
  if (Array.isArray(props.stanceOptions) && props.stanceOptions.length) {
    return normalizeStanceList(props.stanceOptions)
  }
  const fromRounds = availableRounds.value
    .map((item) => item.stance_options)
    .find((list) => Array.isArray(list) && list.length)
  if (fromRounds) return normalizeStanceList(fromRounds)

  const ids = []
  const seen = new Set()
  for (const round of availableRounds.value) {
    for (const source of [round.mean_stance, round.stance_dist]) {
      if (!isObject(source)) continue
      for (const id of Object.keys(source)) {
        if (!seen.has(id)) {
          seen.add(id)
          ids.push(id)
        }
      }
    }
    if (isObject(round.agent_stances)) {
      for (const dist of Object.values(round.agent_stances)) {
        if (!isObject(dist)) continue
        for (const id of Object.keys(dist)) {
          if (!seen.has(id)) {
            seen.add(id)
            ids.push(id)
          }
        }
      }
    }
  }
  return ids.map((id) => ({ id, label: id, short_label: id }))
})

const agentRows = computed(() => {
  let source = Array.isArray(props.agents) ? props.agents : []
  if (!source.length && Array.isArray(current.value?.agents)) source = current.value.agents
  if (!source.length && isObject(current.value?.agent_stances)) source = Object.keys(current.value.agent_stances)
  return source
    .map((agent, index) => {
      if (agent && typeof agent === 'object') {
        const id = String(agent.id ?? agent.agent_id ?? `agent-${index}`)
        return { key: id, label: String(agent.name || agent.role || id), color: getRoleColor(id) }
      }
      const id = String(agent ?? `agent-${index}`)
      return { key: id, label: id, color: getRoleColor(id) }
    })
    .filter((row) => row.key)
})

const hasData = computed(() => {
  const record = current.value
  if (!record || !isObject(record.agent_stances)) return false
  const keys = Object.keys(record.agent_stances)
  if (!keys.length) return false
  if (!agentRows.value.length) return false
  return agentRows.value.some((row) => Object.prototype.hasOwnProperty.call(record.agent_stances, row.key))
})

function meanValue(record, stanceId) {
  const mean = isObject(record?.mean_stance) ? record.mean_stance : null
  if (mean && Object.prototype.hasOwnProperty.call(mean, stanceId)) return toNumber(mean[stanceId])
  const dist = isObject(record?.stance_dist) ? record.stance_dist : null
  if (dist && Object.prototype.hasOwnProperty.call(dist, stanceId)) return toNumber(dist[stanceId])
  return null
}

const evolutionData = computed(() => {
  const rounds = availableRounds.value
  if (!rounds.length) return null

  // 1) 优先 mean_stance / stance_dist
  if (stanceList.value.length) {
    const usedNames = new Set()
    const series = stanceList.value
      .map((stance, index) => {
        const values = rounds.map((round) => meanValue(round, stance.id))
        if (!values.some((value) => value !== null)) return null
        let name = String(stance.short_label || stance.label || stance.id)
        if (usedNames.has(name)) name = `${name}·${stance.id}`
        usedNames.add(name)
        return {
          name,
          fullName: String(stance.label || stance.id),
          color: STANCE_COLORS[index % STANCE_COLORS.length],
          values,
        }
      })
      .filter(Boolean)
    if (series.length) {
      return { labels: rounds.map((round) => roundLabel(round.round)), series }
    }
  }

  // 2) 旧存档兜底：option_dist 的方案支持率轨迹
  const optionKeys = []
  const seenOptions = new Set()
  for (const round of rounds) {
    if (!isObject(round.option_dist)) continue
    for (const key of Object.keys(round.option_dist)) {
      if (!seenOptions.has(key)) {
        seenOptions.add(key)
        optionKeys.push(key)
      }
    }
  }
  if (!optionKeys.length) return null
  const usedNames = new Set()
  const series = optionKeys
    .map((key, index) => {
      const values = rounds.map((round) => (isObject(round.option_dist) ? toNumber(round.option_dist[key]) : null))
      if (!values.some((value) => value !== null)) return null
      let name = String(key)
      if (usedNames.has(name)) name = `${name}·${index + 1}`
      usedNames.add(name)
      return {
        name,
        fullName: String(key),
        color: STANCE_COLORS[index % STANCE_COLORS.length],
        values,
      }
    })
    .filter(Boolean)
  if (!series.length) return null
  return { labels: rounds.map((round) => roundLabel(round.round)), series }
})

const emptyNote = computed(() => {
  if (!availableRounds.value.length) return '等待第 1 轮评估数据…'
  if (viewMode.value === 'role') {
    if (!hasData.value) return '该历史存档为旧版数据，未记录细粒度立场选项占比；可切换到「轮次演变」查看方案支持率轨迹（若有）。'
    return ''
  }
  if (!evolutionData.value) return '本场没有记录可用的立场支持率或方案支持率轨迹（旧版存档缺少 mean_stance / stance_dist / option_dist）。'
  return ''
})

function ensureChart() {
  if (!host.value) return null
  if (!chart) {
    chart = echarts.init(host.value)
    resizeObserver = new ResizeObserver(() => chart?.resize())
    resizeObserver.observe(host.value)
  }
  return chart
}

function setViewMode(mode) {
  if (viewMode.value === mode) return
  viewMode.value = mode
}

function pickRound(round) {
  followLatest.value = false
  pickedRound.value = round
}

function latest() {
  followLatest.value = true
  pickedRound.value = null
}

function uniqueSeriesName(base, used) {
  let name = String(base || '立场')
  let suffix = 2
  while (used.has(name)) {
    name = `${base}·${suffix}`
    suffix += 1
  }
  used.add(name)
  return name
}

function renderRole(instance) {
  const record = current.value
  const defs = stanceList.value
  const rows = agentRows.value
  if (!record || !defs.length || !rows.length) {
    instance.clear()
    return
  }
  const agentStances = isObject(record.agent_stances) ? record.agent_stances : {}
  const teamSource = isObject(record.mean_stance)
    ? record.mean_stance
    : (isObject(record.stance_dist) ? record.stance_dist : {})
  let teamValues = defs.map((def) => toNumber(teamSource[def.id]))
  if (teamValues.every((value) => value === null)) {
    teamValues = defs.map((def) => {
      const values = rows
        .map((row) => (isObject(agentStances[row.key]) ? toNumber(agentStances[row.key][def.id]) : null))
        .filter((value) => value !== null)
      return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : 0
    })
  } else {
    teamValues = teamValues.map((value) => value ?? 0)
  }

  const barRows = [
    { key: '__team__', label: '团队均值', color: '#3B82F6', values: teamValues },
    ...rows.map((row) => {
      const dist = isObject(agentStances[row.key]) ? agentStances[row.key] : {}
      return { ...row, values: defs.map((def) => toNumber(dist[def.id]) ?? 0) }
    }),
  ]
  const categories = barRows.map((row) => row.label)

  const usedNames = new Set()
  const fullLabelBySeries = new Map()
  const series = defs.map((def, index) => {
    const name = uniqueSeriesName(def.short_label || def.label || def.id, usedNames)
    fullLabelBySeries.set(name, def.label || def.id)
    return {
      name,
      type: 'bar',
      stack: 'stance',
      barWidth: 18,
      z: 3,
      data: barRows.map((row) => row.values[index] ?? 0),
      itemStyle: {
        color: STANCE_COLORS[index % STANCE_COLORS.length],
        borderRadius: index === 0 ? [4, 0, 0, 4] : (index === defs.length - 1 ? [0, 4, 4, 0] : 0),
      },
      label: {
        show: true,
        position: 'inside',
        color: '#04121F',
        fontSize: 10,
        fontWeight: 600,
        formatter: (params) => {
          const value = Number(params.value)
          return Number.isFinite(value) && value >= 0.12 ? formatPercent(value) : ''
        },
      },
      emphasis: { focus: 'series' },
      animationDuration: 360,
    }
  })

  const option = {
    animationDuration: 400,
    animationDurationUpdate: 200,
    tooltip: {
      trigger: 'axis',
      confine: true,
      backgroundColor: '#0B1120',
      borderColor: 'rgba(148, 163, 184, 0.3)',
      borderWidth: 1,
      padding: [9, 11],
      textStyle: { color: '#E5EDF7', fontSize: 11.5 },
      extraCssText: 'box-shadow: 0 10px 28px rgba(0,0,0,0.55); border-radius: 8px;',
      axisPointer: { type: 'shadow', shadowStyle: { color: 'rgba(56, 189, 248, 0.08)' } },
      formatter: (params) => {
        const items = Array.isArray(params) ? params : [params]
        const index = items[0]?.dataIndex ?? 0
        const row = barRows[index]
        if (!row) return ''
        const lines = items.map((item) => {
          const full = fullLabelBySeries.get(item.seriesName) || item.seriesName
          const value = Number(item.value)
          return `${item.marker}${full} <b style="color:#E5EDF7">${Number.isFinite(value) ? formatPercent(value, 1) : '—'}</b>`
        }).join('<br/>')
        return `<div style="min-width:168px;font-size:11.5px;line-height:1.75;color:#C7D2E0">
          <div style="font-weight:700;color:#E5EDF7;margin-bottom:4px">${row.label}${index === 0 ? '（团队均值）' : ''}</div>
          ${lines}
        </div>`
      },
    },
    legend: {
      bottom: 0,
      left: 0,
      right: 0,
      type: 'scroll',
      icon: 'roundRect',
      itemWidth: 9,
      itemHeight: 9,
      itemGap: 10,
      textStyle: { color: '#94A3B8', fontSize: 10.5 },
      pageIconColor: '#38BDF8',
      pageIconInactiveColor: '#475569',
      pageTextStyle: { color: '#94A3B8', fontSize: 9.5 },
    },
    grid: { left: 4, right: 16, top: 8, bottom: 38, containLabel: true },
    xAxis: {
      type: 'value',
      min: 0,
      max: 1,
      show: false,
      splitLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.12)' } },
    },
    yAxis: {
      type: 'category',
      inverse: true,
      data: categories,
      axisTick: { show: false },
      axisLine: { show: false },
      axisLabel: { color: '#A7B4C8', fontSize: 11, interval: 0, margin: 10 },
    },
    series,
  }
  instance.setOption(option, { notMerge: true })
}

function renderEvolution(instance, data) {
  if (!data) {
    instance.clear()
    return
  }
  const single = data.labels.length <= 1
  const series = data.series.map((item) => ({
    name: item.name,
    type: 'line',
    smooth: single ? false : 0.3,
    symbol: 'circle',
    symbolSize: single ? 10 : 6,
    showSymbol: true,
    connectNulls: false,
    z: 3,
    data: item.values,
    lineStyle: { width: 2.2, color: item.color },
    itemStyle: { color: item.color, borderColor: '#0B1120', borderWidth: 1.5 },
    areaStyle: {
      color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
        { offset: 0, color: `${item.color}22` },
        { offset: 1, color: `${item.color}03` },
      ]),
    },
    emphasis: { focus: 'series' },
  }))
  const fullNameBySeries = new Map(data.series.map((item) => [item.name, item.fullName || item.name]))

  const option = {
    animationDuration: 440,
    animationDurationUpdate: 220,
    tooltip: {
      trigger: 'axis',
      confine: true,
      backgroundColor: '#0B1120',
      borderColor: 'rgba(148, 163, 184, 0.3)',
      borderWidth: 1,
      padding: [9, 11],
      textStyle: { color: '#E5EDF7', fontSize: 11.5 },
      extraCssText: 'box-shadow: 0 10px 28px rgba(0,0,0,0.55); border-radius: 8px;',
      axisPointer: { type: 'line', lineStyle: { color: '#475569', type: 'dashed', width: 1 } },
      formatter: (params) => {
        const items = Array.isArray(params) ? params : [params]
        const index = items[0]?.dataIndex ?? 0
        const head = data.labels[index] || ''
        const lines = items.map((item) => {
          const full = fullNameBySeries.get(item.seriesName) || item.seriesName
          const value = toNumber(item.value)
          return `${item.marker}${full} <b style="color:#E5EDF7">${formatPercent(value, 1)}</b>`
        }).join('<br/>')
        return `<div style="min-width:172px;font-size:11.5px;line-height:1.75;color:#C7D2E0">
          <div style="font-weight:700;color:#E5EDF7;margin-bottom:4px">${head}</div>
          ${lines}
        </div>`
      },
    },
    legend: {
      bottom: 0,
      left: 0,
      right: 0,
      type: 'scroll',
      icon: 'roundRect',
      itemWidth: 9,
      itemHeight: 9,
      itemGap: 10,
      textStyle: { color: '#94A3B8', fontSize: 10.5 },
      pageIconColor: '#38BDF8',
      pageIconInactiveColor: '#475569',
      pageTextStyle: { color: '#94A3B8', fontSize: 9.5 },
    },
    grid: { left: 42, right: 18, top: 14, bottom: 48, containLabel: false },
    xAxis: {
      type: 'category',
      boundaryGap: single,
      data: data.labels,
      axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.28)' } },
      axisTick: { show: false },
      axisLabel: { color: '#64748B', fontSize: 10, interval: 'auto', hideOverlap: true },
    },
    yAxis: {
      type: 'value',
      min: 0,
      max: 1,
      interval: 0.2,
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.12)' } },
      axisLabel: { color: '#64748B', fontSize: 9.5, formatter: (v) => `${Math.round(v * 100)}%` },
    },
    series,
  }
  instance.setOption(option, { notMerge: true })
}

function render() {
  const instance = ensureChart()
  if (!instance) return
  if (!availableRounds.value.length) {
    instance.clear()
    return
  }
  if (viewMode.value === 'role') {
    if (!hasData.value) {
      instance.clear()
      return
    }
    renderRole(instance)
  } else {
    renderEvolution(instance, evolutionData.value)
  }
}

function exportPng(filename = (viewMode.value === 'evolution' ? '立场演变.png' : '立场分布.png')) {
  const instance = ensureChart()
  if (!instance) return
  const url = instance.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: '#070B14' })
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

watch([current, viewMode, stanceList, agentRows, evolutionData, emptyNote], () => {
  nextTick(render)
}, { deep: true })

defineExpose({ exportPng })
</script>

<style scoped>
.stance-shell {
  width: 100%;
}

.stance-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.stance-mode-tabs {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 2px;
  border: 1px solid var(--df-border, rgba(148, 163, 184, 0.2));
  border-radius: 8px;
  background: var(--df-surface-subtle, #0B1120);
}

.stance-mode {
  border: 0;
  border-radius: 6px;
  padding: 4px 10px;
  background: transparent;
  color: var(--df-text-secondary, #A7B4C8);
  font-family: inherit;
  font-size: 11px;
  line-height: 1.4;
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease, box-shadow 0.15s ease;
}

.stance-mode:hover {
  color: var(--df-primary-ink, #7DD3FC);
}

.stance-mode.active {
  background: var(--df-surface-raised, #16233A);
  color: var(--df-primary-ink, #7DD3FC);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.35);
}

.stance-rounds {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 4px;
}

.stance-round {
  border: 1px solid var(--df-border, rgba(148, 163, 184, 0.2));
  border-radius: 999px;
  padding: 2px 8px;
  background: var(--df-surface-subtle, #0B1120);
  color: var(--df-text-secondary, #A7B4C8);
  font-family: inherit;
  font-size: 10.5px;
  line-height: 1.5;
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}

.stance-round:hover {
  border-color: var(--df-border-strong, rgba(148, 163, 184, 0.4));
  color: var(--df-text, #E5EDF7);
}

.stance-round.active {
  border-color: var(--df-primary-border, rgba(56, 189, 248, 0.45));
  background: var(--df-primary-soft, rgba(56, 189, 248, 0.14));
  color: var(--df-primary-ink, #7DD3FC);
  font-weight: 600;
}

.stance-stage {
  position: relative;
  width: 100%;
}

.stance-chart {
  width: 100%;
  background: transparent;
}

.stance-empty {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0;
  padding: 0 24px;
  color: var(--df-muted, #7C8CA3);
  font-size: 11.5px;
  line-height: 1.65;
  text-align: center;
  pointer-events: none;
}
</style>
