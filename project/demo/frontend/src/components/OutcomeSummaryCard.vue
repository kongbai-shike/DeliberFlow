<template>
  <section v-if="decision" class="outcome-card" :class="`tone-${toneClass}`">
    <div class="outcome-header">
      <div class="outcome-headline-block">
        <div class="outcome-title-row">
          <span class="outcome-kicker">终局决策结果总览</span>
          <span class="verdict-badge" :class="`tone-${toneClass}`">{{ verdictLabel }}</span>
          <span v-if="confidenceLabel" class="confidence-chip">{{ confidenceLabel }}</span>
        </div>
        <h2 class="outcome-headline">{{ headline || '本场会议已形成最终结论' }}</h2>
      </div>
      <div v-if="winnerName" class="winner-card">
        <span class="winner-kicker">主推方案</span>
        <strong class="winner-name">{{ winnerName }}</strong>
        <div class="winner-meta">
          <span v-if="winnerPercent !== null">支持率 <b>{{ winnerPercent }}</b></span>
          <span v-if="gapText">{{ gapText }}</span>
        </div>
      </div>
    </div>

    <div class="outcome-grid">
      <section class="outcome-section support-section">
        <div class="section-head">
          <span class="section-title">各候选方案最终支持率</span>
          <span v-if="supportData.source" class="section-hint">{{ supportData.source }}</span>
        </div>
        <div v-if="supportData.rows.length" class="support-list">
          <div
            v-for="row in supportData.rows"
            :key="row.label"
            class="support-row"
            :class="{ winner: row.isWinner }"
          >
            <div class="support-name">
              <span v-if="row.isWinner" class="support-star" title="胜出方案">★</span>
              <span class="support-text" :title="row.label">{{ row.label }}</span>
            </div>
            <div class="support-track">
              <div class="support-fill" :style="{ width: row.width }"></div>
            </div>
            <span class="support-value">{{ row.percentLabel }}</span>
          </div>
        </div>
        <p v-else class="outcome-empty">本场没有记录到方案支持率分布。</p>
      </section>

      <section class="outcome-section metrics-section">
        <div class="section-head">
          <span class="section-title">核心指标</span>
        </div>
        <div class="metric-grid">
          <div v-for="item in metricItems" :key="item.key" class="metric-item">
            <span class="metric-label">{{ item.label }}</span>
            <strong class="metric-value">{{ item.value }}</strong>
            <span class="metric-sub">{{ item.sub }}</span>
          </div>
        </div>
      </section>
    </div>

    <div v-if="roleDetails.length" class="outcome-roles">
      <div class="role-line">
        <span class="role-key support">支持 <b>{{ supporters.length }}</b></span>
        <div class="role-chips">
          <span v-if="!supporters.length" class="role-none">暂无</span>
          <span
            v-for="row in supporters"
            :key="row.id"
            class="role-chip support"
            :title="row.position ? `${row.name}：${row.position}` : row.name"
          >
            <i class="role-dot" :style="{ background: row.color }"></i>{{ row.name }}
          </span>
        </div>
      </div>
      <div v-if="dissenters.length" class="role-line">
        <span class="role-key dissent">异议 <b>{{ dissenters.length }}</b></span>
        <div class="role-chips">
          <span
            v-for="row in dissenters"
            :key="row.id"
            class="role-chip dissent"
            :title="`${row.name}：${row.position}`"
          >
            <i class="role-dot" :style="{ background: row.color }"></i>{{ row.name }}
            <em v-if="row.position" class="role-position">{{ row.position }}</em>
          </span>
        </div>
      </div>
      <div v-if="undecided.length" class="role-line">
        <span class="role-key neutral">未表态 <b>{{ undecided.length }}</b></span>
        <div class="role-chips">
          <span v-for="row in undecided" :key="row.id" class="role-chip neutral">
            <i class="role-dot" :style="{ background: row.color }"></i>{{ row.name }}
          </span>
        </div>
      </div>
    </div>

    <div v-if="conditions.length || overturn.length" class="outcome-notes">
      <div v-if="conditions.length" class="note-box conditions">
        <div class="note-title">执行前置条件</div>
        <ol class="note-list">
          <li v-for="(item, index) in conditions" :key="`condition-${index}`">{{ item }}</li>
        </ol>
      </div>
      <div v-if="overturn.length" class="note-box overturn">
        <div class="note-title">翻案触发条件</div>
        <ul class="note-list">
          <li v-for="(item, index) in overturn" :key="`overturn-${index}`">{{ item }}</li>
        </ul>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { getRoleColor } from '../utils/roleColor'

const props = defineProps({
  facts: { type: Object, default: () => ({}) },
  rounds: { type: Array, default: () => [] },
})

const TONE_MAP = {
  go: 'go',
  hold: 'hold',
  stop: 'stop',
  flat: 'flat',
  success: 'go',
  warning: 'hold',
  danger: 'stop',
  info: 'go',
  muted: 'flat',
}

const VERDICT_LABELS = {
  decide: '可执行',
  conditional: '有条件执行',
  defer: '暂缓',
  escalate: '升级裁决',
  baseline: '仅作基线',
}

function isObject(value) {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}

function toNumber(value) {
  if (value === null || value === undefined || value === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

function firstNumber(...values) {
  for (const value of values) {
    const n = toNumber(value)
    if (n !== null) return n
  }
  return null
}

function formatScore(value) {
  return value === null || value === undefined ? '—' : Number(value).toFixed(2)
}

function formatRate(value, digits = 1) {
  if (value === null || value === undefined) return '—'
  const n = Number(value)
  if (!Number.isFinite(n)) return '—'
  return `${(n * 100).toFixed(digits)}%`
}

const decision = computed(() => (isObject(props.facts?.decision) ? props.facts.decision : null))

const orderedRounds = computed(() => (Array.isArray(props.rounds) ? props.rounds : [])
  .filter((round) => round && typeof round === 'object'))

const lastRound = computed(() => orderedRounds.value[orderedRounds.value.length - 1] || null)

const verdictLabel = computed(() => {
  const raw = decision.value?.label || VERDICT_LABELS[decision.value?.verdict] || decision.value?.verdict || '决策结果'
  return String(raw)
})

const toneClass = computed(() => {
  const raw = String(decision.value?.tone || '').trim().toLowerCase()
  if (TONE_MAP[raw]) return TONE_MAP[raw]
  const code = String(decision.value?.verdict || '').trim().toLowerCase()
  if (code === 'conditional') return 'hold'
  if (code === 'defer' || code === 'escalate') return 'stop'
  if (code === 'baseline') return 'flat'
  const label = verdictLabel.value
  if (label.includes('条件')) return 'hold'
  if (label.includes('暂缓') || label.includes('升级')) return 'stop'
  if (label.includes('基线')) return 'flat'
  return 'go'
})

const headline = computed(() => String(decision.value?.headline || '').trim())

const confidenceLabel = computed(() => {
  const raw = decision.value?.confidence ?? props.facts?.confidence
  if (raw === null || raw === undefined || raw === '') return ''
  if (typeof raw === 'number' || /^\d+(?:\.\d+)?$/.test(String(raw))) {
    const n = Number(raw)
    if (!Number.isFinite(n)) return ''
    return `置信度 ${n <= 1 ? Math.round(n * 100) : Math.round(n)}%`
  }
  return `置信度 ${raw}`
})

const conditions = computed(() => (Array.isArray(decision.value?.conditions) ? decision.value.conditions : [])
  .filter((item) => item !== null && item !== undefined && String(item).trim())
  .map((item) => String(item)))

const overturn = computed(() => (Array.isArray(decision.value?.overturn) ? decision.value.overturn : [])
  .filter((item) => item !== null && item !== undefined && String(item).trim())
  .map((item) => String(item)))

function collectShares(roundLike) {
  const round = roundLike || {}

  // 1) 末轮方案分布（新版字段优先，兼容历史字段名）
  for (const source of [round.option_dist, round.group_distribution]) {
    if (!isObject(source)) continue
    const entries = Object.entries(source)
      .map(([label, value]) => [String(label), toNumber(value)])
      .filter(([label, value]) => label && value !== null)
    if (entries.length) {
      return { shares: Object.fromEntries(entries), source: '末轮方案支持率' }
    }
  }

  // 2) 无汇总时由各角色方案分布求平均
  if (isObject(round.distributions)) {
    const sums = {}
    let count = 0
    for (const dist of Object.values(round.distributions)) {
      if (!isObject(dist)) continue
      const entries = Object.entries(dist)
        .map(([label, value]) => [String(label), toNumber(value)])
        .filter(([label, value]) => label && value !== null)
      if (!entries.length) continue
      count += 1
      for (const [label, value] of entries) sums[label] = (sums[label] || 0) + value
    }
    if (count > 0) {
      const averaged = {}
      for (const [label, value] of Object.entries(sums)) averaged[label] = value / count
      return { shares: averaged, source: '角色方案分布均值' }
    }
  }

  // 3) 再兜底：末轮角色站位计数
  const counts = {}
  let total = 0
  const addPosition = (position) => {
    if (position === null || position === undefined) return
    const text = String(position).trim()
    if (!text) return
    counts[text] = (counts[text] || 0) + 1
    total += 1
  }
  if (isObject(round.positions)) {
    for (const position of Object.values(round.positions)) addPosition(position)
  }
  if (!total && Array.isArray(round.agents)) {
    for (const agent of round.agents) {
      if (agent && typeof agent === 'object') addPosition(agent.position)
    }
  }
  if (!total && Array.isArray(props.facts?.agents)) {
    for (const agent of props.facts.agents) {
      if (agent && typeof agent === 'object') addPosition(agent.position)
    }
  }
  if (total > 0) {
    const normalized = {}
    for (const [label, count] of Object.entries(counts)) normalized[label] = count / total
    return { shares: normalized, source: '末轮角色站位汇总' }
  }

  // 4) 旧存档：至少保留推荐方案的支持率
  if (props.facts?.recommended_option) {
    const probability = firstNumber(props.facts.recommended_probability)
    return {
      shares: { [String(props.facts.recommended_option)]: probability ?? 0 },
      source: '推荐方案支持率',
    }
  }
  return { shares: {}, source: '' }
}

const supportData = computed(() => {
  const round = lastRound.value || props.facts
  const { shares, source } = collectShares(round)
  const entries = Object.entries(shares)
    .map(([label, value]) => ({ label, value }))
    .filter((row) => row.label)
  const total = entries.reduce((sum, row) => sum + row.value, 0)
  if (!entries.length || total <= 0) return { rows: [], source, winner: null, gap: null }

  const optionOrder = Array.isArray(props.facts?.options) ? props.facts.options.map(String) : []
  const orderIndex = (label) => {
    const index = optionOrder.indexOf(label)
    return index === -1 ? Number.MAX_SAFE_INTEGER : index
  }
  const rows = entries
    .map((row) => ({ label: row.label, value: row.value, percent: row.value / total }))
    .sort((a, b) => (b.percent - a.percent) || (orderIndex(a.label) - orderIndex(b.label)))
  const winnerTarget = decision.value?.option || props.facts?.recommended_option
  const winner = rows.find((row) => row.label === winnerTarget) || rows[0]
  const winnerPercent = winner.percent
  const others = rows.filter((row) => row !== winner)
  const nextPercent = others.length ? Math.max(...others.map((row) => row.percent)) : null
  const gap = nextPercent === null ? null : winnerPercent - nextPercent
  return {
    rows: rows.map((row) => ({
      ...row,
      isWinner: row === winner,
      percentLabel: formatRate(row.percent, 1),
      width: `${Math.max(2, row.percent * 100).toFixed(1)}%`,
    })),
    source,
    winner,
    winnerPercent,
    gap,
  }
})

const winnerName = computed(() => {
  const winner = supportData.value.winner
  if (winner) return winner.label
  return decision.value?.option || props.facts?.recommended_option || ''
})

const winnerPercent = computed(() => {
  if (supportData.value.winnerPercent === undefined || supportData.value.winnerPercent === null) return null
  return formatRate(supportData.value.winnerPercent, 1)
})

const gapText = computed(() => {
  const gap = supportData.value.gap
  if (gap === null || gap === undefined || !supportData.value.winner) return ''
  if (supportData.value.rows.length < 2) return ''
  return gap >= 0
    ? `领先次位 ${(gap * 100).toFixed(1)} 个百分点`
    : `落后次位 ${(Math.abs(gap) * 100).toFixed(1)} 个百分点`
})

const consensus = computed(() => firstNumber(props.facts?.consensus, lastRound.value?.consensus))
const distributionConsensus = computed(() => firstNumber(
  props.facts?.distribution_consensus,
  lastRound.value?.distribution_consensus,
))
const judgeConsensus = computed(() => firstNumber(props.facts?.judge_consensus, lastRound.value?.judge_consensus))
const threshold = computed(() => firstNumber(props.facts?.threshold, lastRound.value?.threshold, 0.78))

const finalMovement = computed(() => {
  const direct = firstNumber(lastRound.value?.movement, props.facts?.movement)
  if (direct !== null) return direct
  const trajectory = Array.isArray(props.facts?.trajectory) ? props.facts.trajectory : []
  const last = trajectory[trajectory.length - 1]
  return firstNumber(last?.movement, last?.displacement)
})

const metricItems = computed(() => [
  {
    key: 'consensus',
    label: '综合共识',
    value: formatScore(consensus.value),
    sub: `阈值 ${formatScore(threshold.value)}`,
  },
  {
    key: 'distribution',
    label: '分布共识',
    value: formatScore(distributionConsensus.value),
    sub: '立场分布一致性',
  },
  {
    key: 'judge',
    label: '裁判共识',
    value: formatScore(judgeConsensus.value),
    sub: '第三方评审判定',
  },
  {
    key: 'movement',
    label: '最终位移',
    value: finalMovement.value === null ? '—' : finalMovement.value.toFixed(3),
    sub: '较上轮观点变化',
  },
])

const roleDetails = computed(() => {
  const last = lastRound.value || {}
  const positions = isObject(last.positions) ? last.positions : {}
  const lastAgents = Array.isArray(last.agents) ? last.agents : []
  const factsAgents = Array.isArray(props.facts?.agents) ? props.facts.agents : []
  const source = factsAgents.length ? factsAgents : lastAgents
  return source
    .map((agent, index) => {
      if (!agent || typeof agent !== 'object') return null
      const id = String(agent.id ?? agent.agent_id ?? `agent-${index}`)
      const position = String(positions[id] ?? agent.position ?? '').trim()
      return {
        id,
        name: String(agent.name || agent.role || id),
        position,
        color: getRoleColor(id),
      }
    })
    .filter(Boolean)
})

const supporters = computed(() => roleDetails.value.filter((row) => row.position && row.position === winnerName.value))
const dissenters = computed(() => roleDetails.value.filter((row) => row.position && row.position !== winnerName.value))
const undecided = computed(() => roleDetails.value.filter((row) => !row.position))
</script>

<style scoped>
.outcome-card {
  margin-bottom: 18px;
  padding: 16px 18px 15px;
  border: 1px solid var(--df-border, rgba(148, 163, 184, 0.2));
  border-top: 3px solid var(--df-primary, #38BDF8);
  border-radius: 12px;
  background:
    linear-gradient(180deg, rgba(22, 32, 51, 0.55) 0%, rgba(11, 17, 32, 0.35) 44%, rgba(11, 17, 32, 0) 100%),
    var(--df-surface, #111928);
  box-shadow: var(--df-shadow), inset 0 1px 0 rgba(255, 255, 255, 0.035);
}

.outcome-card.tone-go {
  border-top-color: #10B981;
}

.outcome-card.tone-hold {
  border-top-color: #F59E0B;
}

.outcome-card.tone-stop {
  border-top-color: #F43F5E;
}

.outcome-card.tone-flat {
  border-top-color: #64748B;
}

.outcome-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.outcome-headline-block {
  flex: 1 1 auto;
  min-width: 0;
}

.outcome-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.outcome-kicker {
  color: var(--df-text-secondary, #A7B4C8);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
}

.verdict-badge {
  display: inline-flex;
  align-items: center;
  padding: 3px 9px;
  border: 1px solid var(--df-border, rgba(148, 163, 184, 0.2));
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  line-height: 1.4;
  white-space: nowrap;
}

.verdict-badge.tone-go {
  color: var(--df-success-ink, #34D399);
  background: var(--df-success-soft, rgba(16, 185, 129, 0.12));
  border-color: var(--df-success-border, rgba(16, 185, 129, 0.38));
}

.verdict-badge.tone-hold {
  color: var(--df-warning-ink, #FBBF24);
  background: var(--df-warning-soft, rgba(245, 158, 11, 0.12));
  border-color: var(--df-warning-border, rgba(245, 158, 11, 0.38));
}

.verdict-badge.tone-stop {
  color: var(--df-danger-ink, #FB7185);
  background: var(--df-danger-soft, rgba(244, 63, 94, 0.12));
  border-color: var(--df-danger-border, rgba(244, 63, 94, 0.38));
}

.verdict-badge.tone-flat {
  color: var(--df-text-secondary, #A7B4C8);
  background: var(--df-surface-subtle, #0B1120);
  border-color: var(--df-border, rgba(148, 163, 184, 0.2));
}

.confidence-chip {
  color: var(--df-muted, #7C8CA3);
  font-size: 10.5px;
  line-height: 1.5;
}

.outcome-headline {
  margin: 7px 0 0;
  color: var(--df-text, #E5EDF7);
  font-size: 16px;
  font-weight: 700;
  line-height: 1.55;
  letter-spacing: 0.005em;
}

.winner-card {
  display: flex;
  flex: 0 1 246px;
  flex-direction: column;
  gap: 4px;
  min-width: 190px;
  padding: 10px 12px;
  border: 1px solid var(--df-primary-border, rgba(56, 189, 248, 0.38));
  border-radius: 10px;
  background:
    linear-gradient(135deg, rgba(56, 189, 248, 0.14) 0%, rgba(11, 17, 32, 0.72) 78%),
    var(--df-surface-subtle, #0B1120);
  box-shadow: 0 0 22px rgba(56, 189, 248, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.04);
}

.winner-kicker {
  color: var(--df-text-secondary, #A7B4C8);
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.06em;
}

.winner-name {
  color: var(--df-primary-ink, #7DD3FC);
  font-size: 14.5px;
  font-weight: 700;
  line-height: 1.45;
  overflow-wrap: anywhere;
  text-shadow: 0 0 18px rgba(56, 189, 248, 0.28);
}

.winner-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  color: var(--df-text-secondary, #A7B4C8);
  font-size: 11px;
  line-height: 1.5;
}

.winner-meta b {
  color: var(--df-text, #E5EDF7);
}

.outcome-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(210px, 1fr);
  gap: 18px;
  margin-top: 15px;
}

.outcome-section {
  min-width: 0;
}

.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}

.section-title {
  color: var(--df-text, #E5EDF7);
  font-size: 12px;
  font-weight: 650;
}

.section-hint {
  color: var(--df-muted, #7C8CA3);
  font-size: 10px;
  white-space: nowrap;
}

.support-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.support-row {
  display: grid;
  grid-template-columns: minmax(84px, 38%) minmax(50px, 1fr) 46px;
  align-items: center;
  gap: 8px;
}

.support-name {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  color: var(--df-text-secondary, #A7B4C8);
  font-size: 11.5px;
  line-height: 1.45;
}

.support-star {
  flex: 0 0 auto;
  color: var(--df-amber, #F59E0B);
  font-size: 10px;
  text-shadow: 0 0 10px rgba(245, 158, 11, 0.45);
}

.support-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.support-track {
  height: 9px;
  overflow: hidden;
  border-radius: 999px;
  background: #1B2740;
  box-shadow: inset 0 0 0 1px rgba(148, 163, 184, 0.12);
}

.support-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #334155 0%, #64748B 100%);
  transition: width 0.3s ease;
}

.support-row.winner .support-name {
  color: var(--df-text, #E5EDF7);
  font-weight: 650;
}

.support-row.winner .support-fill {
  background: linear-gradient(90deg, var(--df-primary-strong, #3B82F6) 0%, var(--df-primary, #38BDF8) 100%);
  box-shadow: 0 0 10px rgba(56, 189, 248, 0.5);
}

.support-value {
  color: var(--df-text-secondary, #A7B4C8);
  font-family: var(--df-mono, ui-monospace, SFMono-Regular, Menlo, monospace);
  font-size: 10.5px;
  font-variant-numeric: tabular-nums;
  text-align: right;
  white-space: nowrap;
}

.support-row.winner .support-value {
  color: var(--df-primary-ink, #7DD3FC);
  font-weight: 700;
}

.metric-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px;
}

.metric-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  padding: 7px 9px;
  border: 1px solid var(--df-border, rgba(148, 163, 184, 0.2));
  border-radius: 8px;
  background: var(--df-surface-subtle, #0B1120);
}

.metric-label {
  color: var(--df-text-secondary, #A7B4C8);
  font-size: 10.5px;
  line-height: 1.4;
}

.metric-value {
  color: var(--df-text, #E5EDF7);
  font-family: var(--df-mono, ui-monospace, SFMono-Regular, Menlo, monospace);
  font-size: 14px;
  font-weight: 700;
  line-height: 1.25;
  font-variant-numeric: tabular-nums;
}

.metric-sub {
  overflow: hidden;
  color: var(--df-muted, #7C8CA3);
  font-size: 9.5px;
  line-height: 1.45;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.outcome-empty {
  margin: 0;
  padding: 14px 10px;
  border: 1px dashed var(--df-border, rgba(148, 163, 184, 0.2));
  border-radius: 8px;
  color: var(--df-muted, #7C8CA3);
  font-size: 11.5px;
  line-height: 1.6;
  text-align: center;
}

.outcome-roles {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px dashed var(--df-border, rgba(148, 163, 184, 0.2));
}

.role-line {
  display: grid;
  grid-template-columns: 62px minmax(0, 1fr);
  align-items: start;
  gap: 8px;
}

.role-key {
  display: inline-flex;
  align-items: baseline;
  gap: 3px;
  padding-top: 2px;
  font-size: 10.5px;
  line-height: 1.5;
  white-space: nowrap;
}

.role-key b {
  font-size: 11px;
}

.role-key.support {
  color: var(--df-success-ink, #34D399);
}

.role-key.dissent {
  color: var(--df-danger-ink, #FB7185);
}

.role-key.neutral {
  color: var(--df-text-secondary, #A7B4C8);
}

.role-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  min-width: 0;
}

.role-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  max-width: 100%;
  padding: 2px 8px;
  border: 1px solid var(--df-border, rgba(148, 163, 184, 0.2));
  border-radius: 999px;
  font-size: 10.5px;
  line-height: 1.55;
  white-space: nowrap;
}

.role-chip.support {
  border-color: var(--df-success-border, rgba(16, 185, 129, 0.38));
  background: var(--df-success-soft, rgba(16, 185, 129, 0.12));
  color: var(--df-success-ink, #34D399);
}

.role-chip.dissent {
  border-color: var(--df-danger-border, rgba(244, 63, 94, 0.38));
  background: var(--df-danger-soft, rgba(244, 63, 94, 0.12));
  color: var(--df-danger-ink, #FB7185);
}

.role-chip.neutral {
  background: var(--df-surface-subtle, #0B1120);
  color: var(--df-text-secondary, #A7B4C8);
}

.role-dot {
  flex: 0 0 auto;
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.role-position {
  overflow: hidden;
  max-width: 150px;
  color: var(--df-danger-ink, #FB7185);
  font-size: 9.5px;
  font-style: normal;
  text-overflow: ellipsis;
}

.role-none {
  padding-top: 2px;
  color: var(--df-muted, #7C8CA3);
  font-size: 10.5px;
}

.outcome-notes {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
  gap: 10px;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px dashed var(--df-border, rgba(148, 163, 184, 0.2));
}

.note-box {
  padding: 8px 11px;
  border: 1px solid var(--df-border, rgba(148, 163, 184, 0.2));
  border-left: 2px solid var(--df-amber, #F59E0B);
  border-radius: 8px;
  background: rgba(245, 158, 11, 0.06);
}

.note-box.overturn {
  border-left-color: var(--df-crimson, #F43F5E);
  background: rgba(244, 63, 94, 0.06);
}

.note-title {
  margin-bottom: 4px;
  color: var(--df-text, #E5EDF7);
  font-size: 11px;
  font-weight: 650;
}

.note-list {
  margin: 0;
  padding-left: 16px;
  color: var(--df-text-secondary, #A7B4C8);
  font-size: 11px;
  line-height: 1.65;
}

.note-list li + li {
  margin-top: 2px;
}

@media (max-width: 860px) {
  .outcome-card {
    padding: 13px 13px 12px;
  }

  .outcome-header {
    flex-direction: column;
    gap: 10px;
  }

  .winner-card {
    flex-basis: auto;
    width: 100%;
    min-width: 0;
  }

  .outcome-grid {
    grid-template-columns: 1fr;
    gap: 14px;
  }

  .outcome-headline {
    font-size: 15px;
  }
}
</style>
