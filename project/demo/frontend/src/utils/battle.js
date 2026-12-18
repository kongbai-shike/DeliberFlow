/* 对战舞台的数据引擎：把「回合 → 逐条发言 → 逐击出招」还原成每一步的共识快照。
 *
 * 设计说明（为什么不简单拿 round.consensus）：
 * - 后端每轮只保存 group_distribution（各角色分布的均值）与轮末 consensus；
 *   前端要在「个人出招」粒度上看到饼图与共识度跳动，必须按发言顺序逐条替换
 *   出招角色的 distribution 再重新汇总。
 * - 基准：以首轮 group_distribution 作为每个角色的初始占位分布（开局基准），
 *   随后每一次出招都用该角色本次真实 distribution 覆盖其席位。这样首轮内的
 *   每次发言也会真实改变占比，且一轮结束时重新汇总恰好回到后端的
 *   group_distribution / distribution_consensus / combined consensus。
 * - 外环综合共识度沿用后端公式：
 *   combined = distribution_consensus^(1-w) * judge_consensus^w（w=config.judge_weight）。
 *   裁判共识是回合级评估，某击取「所在回合的 judge_consensus」；若该回合尚未评估，
 *   沿用最近一轮已评估的裁判共识。
 * - 旧存档降级：逐条缺 distribution 时依次回退 round.distributions[agent] →
 *   round.group_distribution / option_dist（整轮汇总回放）；完全没有任何回合级分布时
 *   保持上一帧并给出提示，绝不产生 NaN。
 */

import { getRoleColor } from './roleColor.js'

export const OPTION_COLORS = ['#38BDF8', '#10B981', '#F59E0B', '#A855F7', '#F472B6', '#60A5FA']

export const BATTLE_STATUS = {
  breakthrough: { key: 'breakthrough', label: '达标破局', tone: 'breakthrough' },
  standoff: { key: 'standoff', label: '激战未决', tone: 'standoff' },
  clash: { key: 'clash', label: '分歧震荡', tone: 'clash' },
}

const SKILL_META = {
  assault: { id: 'assault', label: '抢攻', glyph: '⚔', tone: 'amber' },
  counter: { id: 'counter', label: '破甲反击', glyph: '✹', tone: 'crimson' },
  merge: { id: 'merge', label: '合流', glyph: '⇉', tone: 'emerald' },
  pin: { id: 'pin', label: '牵制', glyph: '◇', tone: 'cyan' },
  contract: { id: 'contract', label: '终局契约', glyph: '◆', tone: 'violet' },
}

const GROUP_META = { id: '', name: '群体', role: '回合汇总', color: '#94A3B8', initial: '群' }

export function clamp01(value) {
  const n = Number(value)
  if (!Number.isFinite(n)) return 0
  return Math.min(1, Math.max(0, n))
}

export function toNumber(value) {
  if (value === null || value === undefined || value === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

function textOf(value) {
  if (value === null || value === undefined) return ''
  if (typeof value === 'string') return value.trim()
  if (Array.isArray(value)) return value.filter(Boolean).map((x) => String(x)).join('；')
  if (typeof value === 'object') {
    if (Array.isArray(value.names)) return value.names.join('、')
    if (value.name) return String(value.name)
    return Object.values(value).filter((x) => typeof x === 'string').join('、')
  }
  return String(value).trim()
}

export function entropy2(vector) {
  let h = 0
  for (const p of vector || []) {
    if (p > 0) h -= p * Math.log2(p)
  }
  return h
}

export function normalizeVector(raw, labels) {
  if (!raw || !Array.isArray(labels) || !labels.length) return null
  let values = null
  if (Array.isArray(raw)) {
    values = labels.map((_, idx) => Math.max(0, Number(raw[idx]) || 0))
  } else if (typeof raw === 'object') {
    values = labels.map((label) => Math.max(0, Number(raw[label]) || 0))
  }
  if (!values) return null
  const total = values.reduce((a, b) => a + b, 0)
  if (!(total > 0)) return null
  return values.map((v) => v / total)
}

function uniformVector(length) {
  const n = Math.max(1, Number(length) || 1)
  return new Array(n).fill(1 / n)
}

function meanVectors(vectors) {
  const list = (vectors || []).filter((v) => Array.isArray(v) && v.length)
  if (!list.length) return null
  const n = list[0].length
  const out = new Array(n).fill(0)
  for (const v of list) {
    for (let i = 0; i < n; i++) out[i] += Number(v[i]) || 0
  }
  return out.map((x) => x / list.length)
}

export function distributionalConsensus(vectors, optionCount) {
  const list = (vectors || []).filter((v) => Array.isArray(v) && v.length)
  if (list.length < 2) return 1
  const n = list[0].length
  const mid = new Array(n).fill(0)
  let meanH = 0
  for (const v of list) {
    for (let i = 0; i < n; i++) mid[i] += Number(v[i]) || 0
    meanH += entropy2(v)
  }
  meanH /= list.length
  for (let i = 0; i < n; i++) mid[i] /= list.length
  const jsd = Math.max(0, entropy2(mid) - meanH)
  const span = Math.min(list.length, Number(optionCount) || n)
  const scale = span > 1 ? Math.log2(span) : 1
  return clamp01(1 - jsd / scale)
}

export function combinedConsensus(distConsensus, judgeConsensus, judgeWeight = 0.5) {
  const dist = Math.max(Number(distConsensus) || 0, 1e-6)
  const judge = Math.max(Number(judgeConsensus) || 0, 1e-6)
  const w = Math.min(1, Math.max(0, Number.isFinite(Number(judgeWeight)) ? Number(judgeWeight) : 0.5))
  return clamp01((dist ** (1 - w)) * (judge ** w))
}

function resolveThreshold(config, facts) {
  const fromConfig = toNumber(config?.consensus_threshold)
  const fromFacts = toNumber(facts?.threshold)
  const value = fromConfig ?? fromFacts ?? 0.78
  return clamp01(value)
}

function resolveOptions(options, blocks) {
  const labels = []
  const push = (key) => {
    const label = String(key ?? '').trim()
    if (label && !labels.includes(label)) labels.push(label)
  }
  if (Array.isArray(options)) options.forEach(push)
  if (!labels.length) {
    for (const block of blocks) {
      const record = block?.record
      if (!record) continue
      const source = record.group_distribution || record.option_dist
      if (source && typeof source === 'object' && !Array.isArray(source)) Object.keys(source).forEach(push)
      if (labels.length) break
      if (record.distributions && typeof record.distributions === 'object') {
        const first = Object.values(record.distributions).find((v) => v && typeof v === 'object')
        if (first && !Array.isArray(first)) Object.keys(first).forEach(push)
      }
      if (labels.length) break
      for (const turn of block.turns || []) {
        const dist = turn?.distribution
        if (dist && typeof dist === 'object' && !Array.isArray(dist)) {
          Object.keys(dist).forEach(push)
          if (labels.length) break
        }
      }
      if (labels.length) break
    }
  }
  if (!labels.length) {
    labels.push('方案 A', '方案 B')
  }
  return labels
}

function buildAgentMeta(agents, facts) {
  const factsById = new Map()
  for (const item of facts?.agents || []) {
    if (item && item.id) factsById.set(String(item.id), item)
  }
  const meta = new Map()
  const ensure = (id, source = {}) => {
    const key = String(id || '').trim()
    if (!key) return null
    const fact = factsById.get(key) || {}
    const existing = meta.get(key)
    if (existing) {
      if (!existing.position && fact.position) existing.position = String(fact.position)
      if (existing.confidence == null && toNumber(fact.confidence) != null) existing.confidence = toNumber(fact.confidence)
      if (!existing.role && (source.role || fact.role)) existing.role = String(source.role || fact.role)
      return existing
    }
    const name = String(source.name || fact.name || key)
    const entry = {
      id: key,
      name,
      role: String(source.role || fact.role || ''),
      position: String(fact.position || ''),
      confidence: toNumber(fact.confidence),
      color: getRoleColor(key),
      initial: name.slice(0, 1) || '?',
    }
    meta.set(key, entry)
    return entry
  }
  for (const agent of agents || []) {
    if (agent && agent.id) ensure(agent.id, agent)
  }
  for (const item of facts?.agents || []) {
    if (item && item.id) ensure(item.id, item)
  }
  return { meta, ensure, factsById }
}

function classifySkill(turn, shares, isFinal) {
  if (isFinal) return SKILL_META.contract
  const responds = Boolean(textOf(turn?.responds_to))
  const concession = Boolean(textOf(turn?.concession))
  const newPoint = Boolean(textOf(turn?.new_point))
  const maxDelta = (shares || []).reduce((max, item) => Math.max(max, Math.abs(item.delta)), 0)
  if (concession && responds && newPoint) {
    return maxDelta >= 0.04 ? SKILL_META.counter : SKILL_META.merge
  }
  if (concession) return SKILL_META.merge
  if (responds && newPoint) return SKILL_META.counter
  if (responds) return maxDelta >= 0.04 ? SKILL_META.counter : SKILL_META.pin
  if (newPoint || maxDelta >= 0.04) return SKILL_META.assault
  if (maxDelta < 0.02) return SKILL_META.pin
  return SKILL_META.assault
}

function roundFallbackDc(record, labels) {
  if (!record) return null
  const direct = toNumber(record.distribution_consensus)
  if (direct != null) return clamp01(direct)
  if (record.distributions && typeof record.distributions === 'object') {
    const vectors = Object.values(record.distributions)
      .map((raw) => normalizeVector(raw, labels))
      .filter(Boolean)
    if (vectors.length) return distributionalConsensus(vectors, labels.length)
  }
  return null
}

/**
 * @param {Object} input
 * @param {Array} input.blocks  [{ round, turns, record }]，按 round 升序
 * @param {Array} input.agents  agents.json / 实时 meeting_start 的角色列表
 * @param {Array} input.options 方案标签（config.options / livePayload.options）
 * @param {Object} input.config  含 judge_weight / consensus_threshold
 * @param {Object} input.facts   终局 facts（仅用于兜底阈值与角色信息）
 * @param {Boolean} input.running 会议是否实时进行中
 */
export function buildBattleModel({ blocks = [], agents = [], options = [], config = {}, facts = {}, running = false } = {}) {
  const safeBlocks = (Array.isArray(blocks) ? blocks : [])
    .filter(Boolean)
    .slice()
    .sort((a, b) => (Number(a.round) || 0) - (Number(b.round) || 0))

  const labels = resolveOptions(options, safeBlocks)
  const optionColors = labels.map((_, idx) => OPTION_COLORS[idx % OPTION_COLORS.length])
  const { meta, ensure } = buildAgentMeta(agents, facts)

  const raw = []
  for (const block of safeBlocks) {
    const round = Number(block.round) || 0
    const turns = Array.isArray(block.turns) ? block.turns.filter(Boolean) : []
    if (!turns.length) {
      if (block.record) {
        raw.push({ synthetic: true, round, indexInRound: 0, turn: null, agent: '', record: block.record })
      }
      continue
    }
    turns.forEach((turn, idx) => {
      const agent = turn?.agent ? String(turn.agent) : ''
      if (agent && !meta.has(agent)) ensure(agent, { name: turn?.name || agent, role: turn?.role || '' })
      raw.push({ synthetic: false, round, indexInRound: idx, turn, agent, record: block.record || null })
    })
  }
  for (const item of raw) {
    const record = item.record
    if (record?.distributions && typeof record.distributions === 'object') {
      for (const id of Object.keys(record.distributions)) {
        if (id && !meta.has(String(id))) ensure(id, {})
      }
    }
  }

  // 首轮基准：优先首轮 group_distribution，其次首轮各角色分布均值，最后均匀基准。
  let baseline = null
  for (const block of safeBlocks) {
    const record = block.record
    baseline = normalizeVector(record?.group_distribution, labels) || normalizeVector(record?.option_dist, labels)
    if (baseline) break
    const vectors = (block.turns || [])
      .map((turn) => normalizeVector(turn?.distribution, labels))
      .filter(Boolean)
    if (vectors.length) {
      baseline = meanVectors(vectors)
      break
    }
  }
  if (!baseline) baseline = uniformVector(labels.length)

  const stateIds = Array.from(meta.keys())
  const state = new Map()
  for (const id of stateIds) state.set(id, baseline.slice())
  if (!stateIds.length) state.set('_group', baseline.slice())

  const threshold = resolveThreshold(config, facts)
  const rawWeight = toNumber(config?.judge_weight)
  const judgeWeight = rawWeight == null ? 0.5 : clamp01(rawWeight)

  const frames = []
  let prevDist = baseline.slice()
  let prevCombined = null
  let lastJudge = null
  let validTurnCount = 0
  let roundFallbackCount = 0
  let missingCount = 0
  let syntheticCount = 0

  for (let index = 0; index < raw.length; index++) {
    const strike = raw[index]
    const record = strike.record || null
    const recJudge = toNumber(record?.judge_consensus)
    let judge = null
    let judgeSource = 'none'
    if (recJudge != null) {
      lastJudge = clamp01(recJudge)
      judge = lastJudge
      judgeSource = 'round'
    } else if (lastJudge != null) {
      judge = lastJudge
      judgeSource = 'previous'
    }

    let dist = null
    let dc = null
    let source = 'turn'

    if (strike.synthetic) {
      syntheticCount += 1
      roundFallbackCount += 1
      const fallback = normalizeVector(record?.group_distribution, labels)
        || normalizeVector(record?.option_dist, labels)
        || meanVectors((record?.distributions ? Object.values(record.distributions) : []).map((v) => normalizeVector(v, labels)))
        || prevDist.slice()
      dist = fallback
      for (const id of state.keys()) state.set(id, fallback.slice())
      dc = roundFallbackDc(record, labels)
      if (dc == null) dc = 1
      source = 'round'
    } else {
      const turnVector = normalizeVector(strike.turn?.distribution, labels)
      if (turnVector) {
        validTurnCount += 1
        if (strike.agent) {
          if (!state.has(strike.agent)) {
            if (!meta.has(strike.agent)) ensure(strike.agent, { name: strike.turn?.name || strike.agent, role: strike.turn?.role || '' })
            state.set(strike.agent, baseline.slice())
          }
          state.set(strike.agent, turnVector)
        }
        dist = meanVectors(Array.from(state.values()))
        dc = distributionalConsensus(Array.from(state.values()), labels.length)
        source = 'turn'
      } else {
        const recordVector = normalizeVector(record?.distributions?.[strike.agent], labels)
        if (recordVector) {
          validTurnCount += 1
          if (strike.agent) {
            if (!state.has(strike.agent)) state.set(strike.agent, baseline.slice())
            state.set(strike.agent, recordVector)
          }
          dist = meanVectors(Array.from(state.values()))
          dc = distributionalConsensus(Array.from(state.values()), labels.length)
          source = 'record'
        } else {
          missingCount += 1
          roundFallbackCount += 1
          const groupVector = normalizeVector(record?.group_distribution, labels) || normalizeVector(record?.option_dist, labels)
          if (groupVector) {
            dist = groupVector
            for (const id of state.keys()) state.set(id, groupVector.slice())
            dc = roundFallbackDc(record, labels)
            if (dc == null) dc = 1
            source = 'round'
          } else if (frames.length) {
            dist = prevDist.slice()
            dc = frames[frames.length - 1].distConsensus
            source = 'carry'
          } else {
            dist = prevDist.slice()
            dc = 1
            source = 'carry'
          }
        }
      }
    }

    if (!dist) dist = uniformVector(labels.length)
    if (dc == null || !Number.isFinite(dc)) dc = 1
    dc = clamp01(dc)

    const judgeForCombine = judge != null ? judge : dc
    const combined = combinedConsensus(dc, judgeForCombine, judgeWeight)
    if (prevCombined == null) {
      // 基准帧：各角色持有同一基准分布 → 分布共识为 1；裁判权重与首击一致。
      prevCombined = combinedConsensus(1, judgeForCombine, judgeWeight)
    }

    const shares = labels.map((option, idx) => {
      const share = Number(dist[idx]) || 0
      const prevShare = Number(prevDist[idx]) || 0
      const delta = share - prevShare
      const deltaPct = delta * 100
      let direction = 'flat'
      if (deltaPct > 0.05) direction = 'up'
      else if (deltaPct < -0.05) direction = 'down'
      const arrow = direction === 'up' ? '▲' : direction === 'down' ? '▼' : '·'
      const sign = direction === 'up' ? '+' : direction === 'down' ? '-' : ''
      return {
        option,
        index: idx,
        color: optionColors[idx],
        share,
        sharePct: share * 100,
        prevShare,
        delta,
        deltaPct,
        direction,
        arrow,
        deltaText: `${sign}${Math.abs(deltaPct).toFixed(1)}%`,
      }
    })

    const combinedDelta = combined - prevCombined
    const combinedDeltaPp = combinedDelta * 100
    const impactDirection = combinedDeltaPp > 0.05 ? 'up' : combinedDeltaPp < -0.05 ? 'down' : 'flat'
    const impactArrow = impactDirection === 'up' ? '▲' : impactDirection === 'down' ? '▼' : '·'
    const impactSign = impactDirection === 'up' ? '+' : impactDirection === 'down' ? '-' : ''
    const impactText = `${impactSign}${Math.abs(combinedDeltaPp).toFixed(1)}pp`

    let statusKey = 'clash'
    if (combined >= threshold) statusKey = 'breakthrough'
    else if (dc >= threshold) statusKey = 'standoff'

    const isFinal = index === raw.length - 1 && !running
    const skill = classifySkill(strike.turn, shares, isFinal)
    const metaRow = strike.agent ? (meta.get(strike.agent) || ensure(strike.agent, { name: strike.turn?.name || strike.agent })) : GROUP_META
    const speechId = String(strike.turn?.speech_id || '')

    frames.push({
      index,
      key: `${strike.round}-${strike.indexInRound}-${strike.agent || 'group'}-${speechId || index}`,
      label: `T${strike.round + 1}-${strike.indexInRound + 1}`,
      round: strike.round,
      roundLabel: strike.round === 0 ? '开场轮' : `第 ${strike.round} 轮`,
      indexInRound: strike.indexInRound,
      agent: strike.agent,
      meta: metaRow,
      turn: strike.turn,
      record,
      speechId,
      skill,
      shares,
      distribution: dist,
      prevDistribution: prevDist,
      distConsensus: dc,
      judge,
      judgeSource,
      judgeWeight,
      combined,
      prevCombined,
      combinedDelta,
      impact: {
        deltaPp: combinedDeltaPp,
        direction: impactDirection,
        arrow: impactArrow,
        text: impactText,
      },
      threshold,
      status: BATTLE_STATUS[statusKey],
      source,
      synthetic: strike.synthetic,
      missing: strike.synthetic || source === 'round' || source === 'carry',
      isFinal,
      recordStatus: record?.status_label || record?.status || '',
    })

    prevDist = dist.slice()
    prevCombined = combined
  }

  const roundCount = safeBlocks.filter((block) => block.record || (block.turns && block.turns.length)).length
  let mode = 'per-strike'
  if (!raw.length) mode = 'empty'
  else if (validTurnCount === 0) mode = 'round'
  else if (roundFallbackCount > 0) mode = 'mixed'

  const noticeParts = []
  if (!raw.length) {
    noticeParts.push(running ? '等待第一击发言，共识核心即将启动。' : '本场没有可回放的发言记录，请查看下方存档区的结构化输出。')
  } else {
    if (mode === 'round') {
      noticeParts.push(syntheticCount
        ? '旧存档仅保留回合级汇总分布，已按回合分布降级回放（每回合刷新一次）。'
        : '旧存档缺少逐条发言分布，已按回合分布降级回放（每回合刷新一次）。')
    }
    if (mode === 'mixed') {
      noticeParts.push('部分发言缺少个体分布，缺失处已回退到回合汇总分布。')
    }
    if (roundCount === 1) {
      noticeParts.push('本场仅有 1 轮记录，逐击回放只覆盖该回合内的发言。')
    }
  }

  return {
    labels,
    optionColors,
    frames,
    total: frames.length,
    notice: noticeParts.join(' '),
    mode,
    missingCount,
    threshold,
    judgeWeight,
    baseline,
    agentList: Array.from(meta.values()),
    roundCount,
    running: Boolean(running),
  }
}
