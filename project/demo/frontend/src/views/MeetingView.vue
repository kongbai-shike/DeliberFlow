<template>
  <div class="meeting">
    <header class="head">
      <div class="head-left">
        <div class="eyebrow">Meeting / {{ running ? '进行中' : '结果' }}</div>
        <h1 class="page-title">{{ viewTitle }}</h1>
      </div>
      <div class="head-meta">
        <span v-if="modeLabel" class="meta-item">{{ modeLabel }}</span>
        <span v-if="agendaLabel" class="meta-item">{{ agendaLabel }}</span>
        <span v-if="statusLabel" class="meta-item status" :data-status="result?.facts?.status">{{ statusLabel }}</span>
      </div>
    </header>

    <!-- 加载历史 -->
    <el-skeleton v-if="loadingHistory" :rows="8" animated />

    <!-- 运行中 -->
    <template v-else-if="running">
      <section class="live-stream">
        <div class="section-head">
          <span class="section-title">实时进程</span>
          <span class="live-dot">记录中</span>
        </div>
        <div class="stream">
          <div v-for="(line, i) in liveLog" :key="i" class="stream-line" :class="line.kind">
            <template v-if="line.kind === 'round'">{{ line.text }}</template>
            <template v-else-if="line.kind === 'speech'">
              <span class="stream-name">{{ line.name }}</span>
              <span class="stream-meta">{{ line.text }}</span>
            </template>
            <template v-else>{{ line.text }}</template>
          </div>
          <div v-if="!liveLog.length" class="empty-note">等待第一位发言者…</div>
        </div>
      </section>

      <!-- 常驻数据条：固定在视口底部，滚动时始终可见。
           图表要横着放——共识是时间序列，横向空间越多越容易看出趋势。 -->
      <div class="live-dock">
        <div class="dock-meta">
          <div class="dock-round">{{ dockRoundText }}</div>
          <div class="dock-stage">{{ dockStageText }}</div>
          <div class="dock-speakers">
            <span
              v-for="s in dockSpeakers"
              :key="s.id"
              class="spk"
              :style="{ borderColor: s.color }"
              :title="`${s.name}：${s.position}`"
            >
              {{ s.name }}
            </span>
          </div>
        </div>

        <div class="dock-chart-wrap">
          <div ref="dockTrendEl" class="dock-chart"></div>
          <div v-if="!liveRounds.length" class="dock-empty">第 1 轮评估后开始画图</div>
        </div>

        <div class="dock-stats">
          <div class="dstat">
            <span class="dstat-label">综合</span>
            <b class="dstat-value num">{{ dockLatest.consensus }}</b>
          </div>
          <div class="dstat">
            <span class="dstat-label">分布</span>
            <b class="dstat-value num dim">{{ dockLatest.distribution }}</b>
          </div>
          <div class="dstat">
            <span class="dstat-label">裁判</span>
            <b class="dstat-value num dim">{{ dockLatest.judge }}</b>
          </div>
          <div class="dstat">
            <span class="dstat-label">异议</span>
            <b class="dstat-value num dim">{{ dockLatest.unresolved }}</b>
          </div>
        </div>
      </div>
    </template>

    <!-- 结果 / 回看 -->
    <template v-else-if="result">
      <!-- S5 决策卡：整场会议唯一"可执行"的输出。放在结论条之上，
           因为读者先要的是"到底裁了什么"，然后才是"凭什么"。 -->
      <section v-if="decision" class="decision" :data-tone="decision.tone">
        <div class="dec-head">
          <span class="dec-badge">{{ decision.label }}</span>
          <span class="dec-eyebrow">S5 决策裁定 · 程序判定</span>
        </div>
        <p class="dec-headline">{{ decision.headline }}</p>

        <div class="dec-grid">
          <div class="dec-col">
            <h4>依据</h4>
            <ul>
              <li v-for="(item, i) in decision.rationale" :key="i">{{ item }}</li>
            </ul>
          </div>
          <div class="dec-col">
            <h4>执行前置条件</h4>
            <ul v-if="decision.conditions.length">
              <li v-for="(item, i) in decision.conditions" :key="i">{{ item }}</li>
            </ul>
            <p v-else class="dec-none">无前置条件</p>
          </div>
          <div class="dec-col">
            <h4>翻案条件</h4>
            <ul>
              <li v-for="(item, i) in decision.overturn" :key="i">{{ item }}</li>
            </ul>
          </div>
        </div>

        <!-- S6 溯源：异议不是转述，每条都能点回当轮原话。
             卡片上只留姓名+一句原话摘录，正文仍归逐轮记录，避免这里变成第二份记录。 -->
        <div v-if="decision.dissent && decision.dissent.length" class="dec-dissent">
          <h4>未闭合的异议</h4>
          <ul>
            <li v-for="(row, i) in decision.dissent" :key="i" class="dec-dissent-item">
              <div class="dec-dissent-main">
                <span class="dec-dissent-name">{{ row.name }}</span>
                <span class="dec-dissent-text">{{ row.objection }}</span>
              </div>
              <p v-if="row.excerpt" class="dec-quote">「{{ row.excerpt }}」</p>
              <button type="button" class="dec-jump" @click="jumpToSpeech(row)">
                跳到原话<template v-if="row.speech_id"> · {{ row.speech_id }}</template>
              </button>
            </li>
          </ul>
        </div>

        <p v-if="decision.split_signal" class="dec-warn">
          <span class="dec-warn-tag">表面共识</span>{{ decision.split_signal.note }}
        </p>
      </section>

      <!-- 结论条：数字证据，横排而不是卡片堆 -->
      <section class="verdict">
        <div class="verdict-main">
          <div class="eyebrow">群体最支持</div>
          <div class="verdict-option">{{ result.facts.recommended_option || '—' }}</div>
          <div class="verdict-sub">
            <span class="num">{{ fmt(result.facts.recommended_probability * 100, 0) }}%</span> 平均支持率
            <span class="sep">/</span>
            未解决异议 <span class="num">{{ result.facts.unresolved.length }}</span> 条
          </div>
        </div>
        <dl class="verdict-stats">
          <div class="vstat">
            <dt>综合共识</dt>
            <dd class="num">{{ fmt(result.facts.consensus, 2) }}</dd>
          </div>
          <div class="vstat">
            <dt>分布 / 裁判</dt>
            <dd class="num">{{ fmt(result.facts.distribution_consensus, 2) }} / {{ fmt(result.facts.judge_consensus, 2) }}</dd>
          </div>
          <div class="vstat">
            <dt>轮次</dt>
            <dd class="num">{{ result.facts.rounds_held }}</dd>
          </div>
          <div class="vstat">
            <dt>置信度</dt>
            <dd>{{ result.facts.confidence }}</dd>
          </div>
          <div class="vstat">
            <dt>收敛模式</dt>
            <dd class="small">{{ result.facts.mode_label || '—' }}</dd>
          </div>
          <div class="vstat">
            <dt>议程</dt>
            <dd class="small">{{ agendaName || '不分阶段' }}</dd>
          </div>
        </dl>
      </section>

      <el-tabs v-model="activeTab" class="tabs">
        <el-tab-pane label="共识与一致性" name="consensus">
          <div class="chart-block">
            <div class="section-head">
              <span class="section-title">共识度变化</span>
              <span class="section-note">虚线 = 收敛阈值 {{ fmt(result.facts.threshold, 2) }}</span>
            </div>
            <div ref="consensusChartEl" class="chart-lg"></div>
          </div>

          <div class="chart-pair">
            <div class="chart-block">
              <div class="section-head"><span class="section-title">每轮位移</span></div>
              <div ref="movementChartEl" class="chart-md"></div>
            </div>
            <div class="chart-block">
              <div class="section-head"><span class="section-title">角色一致性</span></div>
              <div ref="personaChartEl" class="chart-md"></div>
            </div>
          </div>

          <div class="table-block" v-if="driftRows.length">
            <div class="section-head">
              <span class="section-title">偏题判定</span>
              <span class="section-note">{{ driftRows.length }} 条</span>
            </div>
            <el-table :data="driftRows" size="small">
              <el-table-column prop="round" label="轮次" width="70" />
              <el-table-column prop="name" label="角色" width="120" />
              <el-table-column prop="label" label="判定" width="120" />
              <el-table-column prop="evidence" label="依据" />
            </el-table>
          </div>

          <div class="table-block">
            <div class="section-head">
              <span class="section-title">未解决异议</span>
              <span class="section-note">这些是结论的边界条件，不是瑕疵</span>
            </div>
            <el-table v-if="result.facts.unresolved.length" :data="result.facts.unresolved" size="small">
              <el-table-column prop="name" label="角色" width="120" />
              <el-table-column prop="objection" label="异议" />
              <el-table-column prop="would_change_if" label="什么条件下会改变" />
            </el-table>
            <p v-else class="empty-note">没有记录到未解决异议。</p>
          </div>
        </el-tab-pane>

        <el-tab-pane label="多准则评估" name="scoring">
          <div v-if="scoring && scoringRows.length">
            <div class="scoring-head">
              <div>
                <div class="eyebrow">S4 多准则评估</div>
                <h3 class="scoring-title">{{ scoring.criteria_name }}</h3>
              </div>
              <div class="scoring-kpi">
                <div class="kpi">
                  <span class="kpi-label">评估一致性</span>
                  <span class="kpi-value num">{{ fmt(scoring.agreement, 2) }}</span>
                </div>
                <div class="kpi">
                  <span class="kpi-label">评估者</span>
                  <span class="kpi-value num">{{ scoring.scored_agents }}</span>
                </div>
                <div class="kpi">
                  <span class="kpi-label">分歧最大准则</span>
                  <span class="kpi-value small">{{ scoring.most_divisive_criterion || '—' }}</span>
                </div>
              </div>
            </div>

            <div class="compare" :class="{ mismatch: scoringAligned === false }">
              <div class="compare-col">
                <div class="eyebrow">讨论结论</div>
                <div class="compare-option">{{ result.facts.recommended_option }}</div>
              </div>
              <div class="compare-sign">{{ scoringAligned ? '=' : '≠' }}</div>
              <div class="compare-col">
                <div class="eyebrow">准则加权第一</div>
                <div class="compare-option">{{ scoring.top_option }}</div>
              </div>
              <p class="compare-note">{{ scoring.comparison?.note }}</p>
            </div>

            <div class="table-block">
              <div class="section-head">
                <span class="section-title">按准则加权</span>
                <span class="section-note">分数 1–5，括号内为跨角色标准差</span>
              </div>
              <table class="score-table">
                <thead>
                  <tr>
                    <th class="col-opt">方案</th>
                    <th v-for="c in scoringCriteria" :key="c.criterion" class="col-crit">
                      {{ c.criterion }}
                      <span class="col-weight num">{{ Math.round(c.weight * 100) }}%</span>
                    </th>
                    <th class="col-total">加权</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(row, i) in scoringRows" :key="row.option" :class="{ top: i === 0 }">
                    <td class="col-opt">{{ row.option }}</td>
                    <td v-for="c in row.criteria" :key="c.criterion" class="col-crit num">
                      {{ fmt(c.mean, 1) }}<span class="std">±{{ fmt(c.std, 1) }}</span>
                    </td>
                    <td class="col-total num">{{ fmt(row.weighted_score, 2) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="table-block">
              <div class="section-head"><span class="section-title">各角色打分说明</span></div>
              <div v-for="agent in scoring.agents || []" :key="agent.agent" class="scorer-row">
                <div class="scorer-name">{{ agent.name }}</div>
                <p class="scorer-comment" v-if="!agent.failed">{{ agent.comment || '（未给出说明）' }}</p>
                <p class="scorer-comment failed" v-else>该角色打分失败，已从聚合中排除。</p>
              </div>
            </div>
          </div>
          <p v-else class="empty-note">
            这场会议没有开启多准则评估。在会议设置里选择「评价准则」，会议结束后就会多出这一步。
          </p>
        </el-tab-pane>

        <el-tab-pane label="观点占比" name="distribution">
          <div class="section-head">
            <span class="section-title">查看轮次</span>
            <el-select v-model="pickedRound" size="small" style="width: 160px">
              <el-option v-for="r in result.rounds" :key="r.round" :label="roundLabel(r.round)" :value="r.round" />
            </el-select>
          </div>

          <div class="chart-pair">
            <div class="chart-block">
              <div class="section-head"><span class="section-title">群体平均占比</span></div>
              <div ref="groupPieEl" class="chart-md"></div>
            </div>
            <div class="chart-block">
              <div class="section-head"><span class="section-title">方案支持率迁移</span></div>
              <div ref="supportChartEl" class="chart-md"></div>
            </div>
          </div>

          <div class="agent-grid">
            <div v-for="spec in agentSpecs" :key="spec.id" class="agent-cell">
              <div class="section-head">
                <span class="section-title">{{ spec.name }}</span>
                <span class="section-note">{{ spec.role }}</span>
              </div>
              <div :ref="(el) => setAgentChartEl(spec.id, el)" class="chart-sm"></div>
              <p class="agent-caption">
                立场：{{ turnOf(spec.id)?.position }}<span class="sep">/</span>置信
                <span class="num">{{ fmt(turnOf(spec.id)?.confidence * 100, 0) }}%</span>
              </p>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane label="逐轮记录" name="rounds">
          <el-collapse v-model="openRounds">
            <el-collapse-item v-for="record in result.rounds" :key="record.round" :name="record.round" :title="roundTitle(record)">
              <div class="record">
                <p class="record-summary">{{ record.round_summary }}</p>
                <dl class="record-stats">
                  <div><dt>分布共识</dt><dd class="num">{{ fmt(record.distribution_consensus, 2) }}</dd></div>
                  <div><dt>裁判共识</dt><dd class="num">{{ fmt(record.judge_consensus, 2) }}</dd></div>
                  <div><dt>位移</dt><dd class="num">{{ fmt(record.movement, 2) }}</dd></div>
                </dl>
                <p v-if="record.main_disagreement" class="record-disagreement">
                  核心分歧：{{ record.main_disagreement }}
                </p>
                <p v-for="d in recordDrifts(record)" :key="d.agent" class="record-drift">
                  偏题提醒：{{ d.name }}（{{ (d.evidence || '').slice(0, 40) }}）
                </p>

                <article
                  v-for="turn in record.turns"
                  :key="turn.agent"
                  :id="speechIdOf(turn, record)"
                  class="speech-item"
                  :class="{ 'is-target': flashSpeechId === speechIdOf(turn, record) }"
                >
                  <header class="speech-head">
                    <span class="speech-name">{{ turn.name }}</span>
                    <span class="speech-pos">{{ turn.position }}</span>
                    <span class="speech-conf num">置信 {{ fmt(turn.confidence * 100, 0) }}%</span>
                    <span class="speech-id">{{ speechIdOf(turn, record) }}</span>
                  </header>
                  <p class="speech-body">{{ turn.speech }}</p>
                  <footer class="speech-foot">
                    <span>{{ distText(turn.distribution) }}</span>
                    <span v-if="turn.responds_to">回应 {{ turn.responds_to }}</span>
                    <span v-if="turn.concession">让步 {{ turn.concession }}</span>
                  </footer>
                </article>

                <p v-if="record.agenda_next" class="record-next">下一轮议程：{{ record.agenda_next }}</p>
              </div>
            </el-collapse-item>
          </el-collapse>
        </el-tab-pane>

        <el-tab-pane label="最终报告" name="report">
          <div class="report-wrap">
            <div class="prose" v-html="renderedReport"></div>
          </div>
        </el-tab-pane>
      </el-tabs>
    </template>

    <p v-else class="empty-note">没有会议数据。先到「会议设置」发起一场会议。</p>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import * as echarts from 'echarts'
import { marked } from 'marked'
import { ElMessage } from 'element-plus'
import { fetchRun, streamMeeting } from '../api'

const route = useRoute()

const running = ref(false)
const loadingHistory = ref(false)
const result = ref(null)
const liveLog = ref([])
const liveRounds = ref([])
const activeTab = ref('consensus')
const pickedRound = ref(0)
// S6 溯源：决策卡点「跳到原话」时，先展开对应轮次、切到逐轮记录页，再高亮那一条。
const openRounds = ref([])
const flashSpeechId = ref('')
let flashTimer = null
const agentChartEls = ref({})
const consensusChartEl = ref(null)
const movementChartEl = ref(null)
const personaChartEl = ref(null)
const groupPieEl = ref(null)
const supportChartEl = ref(null)
const dockTrendEl = ref(null)
let dockTrendChart = null

let controller = null
const charts = []
const liveMode = ref(null)

const viewTitle = computed(() => {
  if (running.value) return '会议进行中'
  if (result.value) return '会议结果'
  return '会议回看'
})
const modeLabel = computed(() => {
  const facts = result.value?.facts
  if (facts?.mode_label) return facts.mode_label
  if (liveMode.value) return liveMode.value.mode_label
  return ''
})
// 议程：优先用结果里的 facts（回看也准），运行中用 round_start 事件带下来的信息。
const liveStage = ref(null)
const agendaLabel = computed(() => {
  const facts = result.value?.facts
  if (facts?.agenda_name) return facts.agenda_name
  if (liveStage.value?.agenda_name) return liveStage.value.agenda_name
  return ''
})
const agendaName = computed(() => result.value?.facts?.agenda_name || liveStage.value?.agenda_name || '')
const stageText = computed(() => {
  const facts = result.value?.facts
  if (facts?.agenda_name) {
    return `${(facts.stage_names || []).join(' → ')}｜共 ${facts.rounds_held} 轮`
  }
  if (liveStage.value?.stage_name) {
    return `阶段 ${liveStage.value.stage_index + 1}/${liveStage.value.stage_total}：${liveStage.value.stage_name}`
  }
  return '每轮都谈同一件事'
})
const visibilityText = computed(() => {
  const v = result.value?.facts?.peer_visibility || liveMode.value?.peer_visibility
  if (v === 'verbatim') return '能看到他人原话'
  if (v === 'summary') return '只看到摘要'
  if (v === 'none') return '无交流'
  return ''
})
const statusLabel = computed(() => result.value?.facts?.status_label || '')
// S5 决策卡：后端算完放进 facts.decision，回看旧档案时可能没有，模板里用 v-if 兜住。
const decision = computed(() => result.value?.facts?.decision || null)

// —— 常驻数据条的派生量 ——
const dockRoundText = computed(() => {
  const n = liveRounds.value.length
  if (!n) return '尚未评估'
  const last = liveRounds.value[n - 1]
  return `第 ${last.round} 轮已评估`
})
// 本轮发言进度：每个 agent 一条，说话后立刻变成它的立场颜色。
const liveTurnMap = ref({})
const dockSpeakers = computed(() => {
  const turns = liveTurnMap.value
  return Object.values(turns).map((x) => ({
    id: x.agent,
    name: x.name,
    color: x.color,
    position: x.position,
    spoken: true,
  }))
})
const dockStageText = computed(() => {
  if (liveStage.value?.stage_name) {
    const s = liveStage.value
    return `${s.stage_index + 1}/${s.stage_total} ${s.stage_name}`
  }
  return liveMode.value?.mode_label || ''
})
const thresholdValue = computed(() => {
  const p = JSON.parse(sessionStorage.getItem('meeting_threshold') || 'null')
  return typeof p === 'number' ? p : 0.78
})
const dockLatest = computed(() => {
  const last = liveRounds.value[liveRounds.value.length - 1]
  if (!last) return { consensus: '—', distribution: '—', judge: '—', unresolved: '—' }
  return {
    consensus: fmt(last.consensus),
    distribution: fmt(last.distribution_consensus),
    judge: fmt(last.judge_consensus),
    unresolved: (last.unresolved || []).length,
  }
})
// S4 多准则评估：运行中先攒着，结束后从 facts 里取（回看也一致）。
const liveScoring = ref(null)
const scoring = computed(() => result.value?.facts?.scoring || liveScoring.value || null)
const scoringRows = computed(() => scoring.value?.options || [])
const scoringCriteria = computed(() => scoringRows.value[0]?.criteria || [])
const criteriaName = computed(() => result.value?.facts?.criteria_id || '')

// 讨论结论 vs 准则排序：两者不一致时是这场会最值得看的地方。
const scoringAligned = computed(() => scoring.value?.comparison?.aligned ?? null)
const statusTagType = computed(() => {
  const s = result.value?.facts?.status
  if (s === 'converged') return 'success'
  if (s === 'max_rounds' || s === 'stable_partial') return 'warning'
  if (s === 'deadlock') return 'danger'
  return 'info'
})

const agentSpecs = computed(() => result.value?.agents || [])
const driftRows = computed(() => {
  const rows = []
  for (const item of result.value?.rounds || []) {
    for (const d of item.drift || []) {
      rows.push({ round: item.round, name: d.name, label: d.label, evidence: d.evidence })
    }
  }
  return rows
})
const renderedReport = computed(() => marked.parse(result.value?.report || '（报告尚未生成）'))

function fmt(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return Number(value).toFixed(digits)
}

function roundLabel(r) {
  return r === 0 ? '开场轮' : `第 ${r} 轮`
}
function roundTitle(record) {
  return `${roundLabel(record.round)}｜共识 ${fmt(record.consensus)}｜${record.status_label || record.status || ''}`
}
function recordDrifts(record) {
  return (record.drift || []).filter((d) => d.label === 'drift')
}
function distText(dist) {
  return Object.entries(dist || {})
    .map(([k, v]) => `${k} ${Math.round(v * 100)}%`)
    .join('、')
}
function turnOf(agentId) {
  const record = result.value?.rounds?.find((r) => r.round === pickedRound.value)
  return record?.turns?.find((t) => t.agent === agentId)
}
function setAgentChartEl(id, el) {
  if (el) agentChartEls.value[id] = el
}

// ---- S6 溯源：决策卡 → 逐轮记录里的原话 ----
// 旧存档（2026-12-09 之前）的 turn 没有 speech_id，后端读取时会按
// rNN-agent 就地推导；前端也用同一规则兜底，两边编号必须一致，
// 否则点击会跳到"差不多的位置"而不是那一条。
function speechIdOf(turn, record) {
  if (turn?.speech_id) return turn.speech_id
  const roundNo = turn?.round ?? record?.round ?? 0
  return `r${String(roundNo).padStart(2, '0')}-${turn?.agent || ''}`
}

function jumpToSpeech(row) {
  if (!row || !result.value) return
  const index = result.value.facts?.speech_index || {}
  const located = index[row.speech_id]
  const roundNo = located?.round ?? row.round
  if (roundNo === undefined || roundNo === null) {
    ElMessage.info('这条异议没有记录到原话出处')
    return
  }
  const record = (result.value.rounds || []).find((r) => r.round === roundNo)
  const target = record?.turns?.find((t) => speechIdOf(t, record) === row.speech_id)
  if (!target) {
    ElMessage.info('原话不在本场记录里（可能是旧存档）')
    return
  }
  activeTab.value = 'rounds'
  if (!openRounds.value.includes(roundNo)) {
    openRounds.value = [...openRounds.value, roundNo]
  }
  flashSpeechId.value = row.speech_id
  if (flashTimer) clearTimeout(flashTimer)
  flashTimer = setTimeout(() => { flashSpeechId.value = '' }, 2400)
  // el-collapse-item 的内容是懒渲染的：刚展开那一瞬间 DOM 里还没有这条发言，
  // 所以滚动要等一帧、找不到就再等一帧（最多试 6 次），不能只试一次。
  let tries = 0
  const scroll = () => {
    const el = document.getElementById(row.speech_id)
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' })
      return
    }
    if (tries++ < 6) setTimeout(scroll, 60)
  }
  nextTick(scroll)
}

function renderDockTrend() {
  // 常驻数据条：只画运行中的实时轮次（结果页有专门的图表页，不需要它）。
  const data = liveRounds.value || []
  if (!dockTrendEl.value) return
  if (!dockTrendChart) dockTrendChart = echarts.init(dockTrendEl.value)
  if (!data.length) {
    dockTrendChart.clear()
    return
  }
  // 只有一个轮次时折线图就是一个孤零零的点，看起来像没加载出来。
  // 这时候改画横向条形：本轮共识 vs 阈值，一眼能看出「离收敛还有多远」。
  if (data.length < 2) {
    const last = data[0]
    const bars = [
      { name: '综合', value: Number(last.consensus) || 0, color: SERIES.综合 },
      { name: '裁判', value: Number(last.judge_consensus) || 0, color: SERIES.裁判 },
    ]
    dockTrendChart.setOption(
      {
        animationDuration: 320,
        textStyle: { fontFamily: 'Noto Sans SC, PingFang SC, sans-serif', fontSize: 11.5, color: LABEL },
        grid: { left: 44, right: 54, top: 8, bottom: 8 },
        tooltip: {
          trigger: 'item',
          confine: true,
          formatter: (p) => `${p.name} ${Number(p.value).toFixed(3)}`,
        },
        xAxis: {
          type: 'value',
          min: 0,
          max: 1,
          axisLine: { show: false },
          axisTick: { show: false },
          axisLabel: { show: false },
          splitLine: { show: false },
        },
        yAxis: {
          type: 'category',
          data: bars.map((b) => b.name),
          axisLine: { show: false },
          axisTick: { show: false },
        },
        series: [
          {
            type: 'bar',
            barWidth: 11,
            data: bars.map((b) => ({
              value: b.value,
              itemStyle: { color: b.color, borderRadius: [0, 1, 1, 0] },
              label: {
                show: true,
                position: 'right',
                formatter: () => b.value.toFixed(2),
                fontSize: 11.5,
                color: b.color,
                fontWeight: 600,
              },
            })),
            markLine: {
              silent: true,
              symbol: 'none',
              label: { formatter: '阈值', fontSize: 10, color: LABEL, position: 'end' },
              lineStyle: { color: AXIS_LINE, type: 'dotted', width: 1 },
              data: [{ xAxis: thresholdValue.value }],
            },
          },
        ],
      },
      { notMerge: true },
    )
    return
  }
  dockTrendChart.setOption(
    {
      animationDuration: 320,
      textStyle: { fontFamily: 'Noto Sans SC, PingFang SC, sans-serif', fontSize: 11.5, color: LABEL },
      grid: { left: 38, right: 16, top: 14, bottom: 22 },
      tooltip: {
        trigger: 'axis',
        confine: true,
        textStyle: { fontSize: 11.5 },
        formatter: (items) => {
          const head = items[0]?.axisValueLabel || ''
          return [head, ...items.map((it) => `${it.marker}${it.seriesName} ${Number(it.value).toFixed(3)}`)].join('<br/>')
        },
      },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: data.map((r) => (r.round === 0 ? '开' : `R${r.round}`)),
        axisLine: { lineStyle: { color: AXIS_LINE } },
        axisTick: { show: false },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 1,
        splitNumber: 2,
        axisLine: { show: false },
        splitLine: { lineStyle: { color: GRID_LINE, type: 'dashed' } },
      },
      series: [
        {
          name: '综合',
          type: 'line',
          smooth: 0.3,
          symbol: 'circle',
          symbolSize: 5,
          data: data.map((r) => r.consensus),
          lineStyle: { width: 2, color: SERIES.综合 },
          itemStyle: { color: SERIES.综合 },
          areaStyle: { color: 'rgba(140, 58, 43, 0.07)' },
          markLine: {
            silent: true,
            symbol: 'none',
            label: { formatter: '阈值', fontSize: 10, color: LABEL, position: 'insideEndTop' },
            lineStyle: { color: AXIS_LINE, type: 'dotted', width: 1 },
            data: [{ yAxis: thresholdValue.value }],
          },
          endLabel: {
            show: true,
            formatter: (p) => Number(p.value).toFixed(2),
            fontSize: 11.5,
            color: SERIES.综合,
            fontWeight: 600,
            offset: [4, 0],
          },
        },
        {
          name: '分布',
          type: 'line',
          symbol: 'none',
          data: data.map((r) => r.distribution_consensus),
          lineStyle: { width: 1, color: SERIES.分布, type: 'dashed' },
          itemStyle: { color: SERIES.分布 },
        },
        {
          name: '裁判',
          type: 'line',
          symbol: 'none',
          data: data.map((r) => r.judge_consensus),
          lineStyle: { width: 1, color: SERIES.裁判, type: 'dashed' },
          itemStyle: { color: SERIES.裁判 },
        },
      ],
    },
    { notMerge: true },
  )
}

function renderResultCharts() {
  if (!result.value) return
  const rounds = result.value.rounds || []
  const options = result.value.facts.options || []
  const colors = optionColors(options)

  const mk = (el, option) => {
    if (!el) return
    const chart = echarts.init(el)
    chart.setOption(option)
    charts.push(chart)
  }

  const cats = rounds.map((r) => roundLabel(r.round))
  // 共识三线：综合用实线强调，两条分项用虚线做参照，避免三条线抢注意力。
  mk(consensusChartEl.value, {
    ...baseAxis({ top: 34 }),
    ...lineAxis(cats),
    tooltip: { trigger: 'axis' },
    legend: { top: 0, right: 0, itemWidth: 14, itemHeight: 1, textStyle: { fontSize: 11.5, color: LABEL } },
    series: [
      { name: '综合共识', type: 'line', symbol: 'circle', symbolSize: 5, data: rounds.map((r) => r.consensus), lineStyle: { width: 2, color: SERIES.综合 }, itemStyle: { color: SERIES.综合 }, markLine: {
          silent: true,
          symbol: 'none',
          label: { formatter: '阈值', fontSize: 10.5, color: LABEL },
          lineStyle: { color: AXIS_LINE, type: 'dotted' },
          data: [{ yAxis: result.value.facts.threshold }],
        } },
      { name: '分布共识', type: 'line', symbol: 'none', data: rounds.map((r) => r.distribution_consensus), lineStyle: { width: 1, color: SERIES.分布, type: 'dashed' } },
      { name: '裁判共识', type: 'line', symbol: 'none', data: rounds.map((r) => r.judge_consensus), lineStyle: { width: 1, color: SERIES.裁判, type: 'dashed' } },
    ],
  })

  // 位移柱：细柱、无边框、灰阶。轴上限按数据定，否则位移小的时候柱子全是贴地的一条线。
  const movements = rounds.map((r) => Number(r.movement) || 0)
  const mMax = Math.max(0.1, Math.ceil(Math.max(...movements, 0.1) * 10) / 10)
  mk(movementChartEl.value, {
    ...baseAxis(),
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: cats, axisLine: { lineStyle: { color: AXIS_LINE } }, axisTick: { show: false } },
    yAxis: { type: 'value', min: 0, max: mMax, splitLine: { lineStyle: { color: GRID_LINE, type: 'dashed' } } },
    series: [{ type: 'bar', barWidth: '38%', data: movements, itemStyle: { color: '#d9d4c9' } }],
  })

  // 人设一致性
  const personaNames = new Set()
  rounds.forEach((r) => (r.agents || []).forEach((a) => personaNames.add(a.name)))
  const personaList = [...personaNames]
  // 人设一致性通常落在 0.6~1.0，用 0~1 的轴会让三条线挤成一条；这里按数据自适应留白。
  const personaValues = rounds.flatMap((r) =>
    personaList.map((name) => r.agents?.find((a) => a.name === name)?.persona_consistency),
  ).filter((v) => typeof v === 'number')
  const pMin = personaValues.length ? Math.max(0, Math.min(...personaValues) - 0.1) : 0
  mk(personaChartEl.value, {
    ...baseAxis({ top: 34 }),
    ...lineAxis(cats),
    yAxis: {
      type: 'value',
      min: Math.round(pMin * 10) / 10,
      max: 1,
      splitLine: { lineStyle: { color: GRID_LINE, type: 'dashed' } },
      axisLine: { show: false },
    },
    tooltip: { trigger: 'axis' },
    legend: { top: 0, right: 0, itemWidth: 14, itemHeight: 1, textStyle: { fontSize: 11.5, color: LABEL } },
    series: personaList.map((name, i) => ({
      name,
      type: 'line',
      symbol: 'circle',
      symbolSize: 4,
      data: rounds.map((r) => r.agents?.find((a) => a.name === name)?.persona_consistency ?? null),
      lineStyle: { width: 1.4, color: PALETTE[i % PALETTE.length] },
      itemStyle: { color: PALETTE[i % PALETTE.length] },
    })),
  })

  renderDistributionCharts()
}

function renderDistributionCharts() {
  if (!result.value) return
  const rounds = result.value.rounds || []
  const options = result.value.facts.options || []
  const colors = optionColors(options)
  const record = rounds.find((r) => r.round === pickedRound.value) || rounds[rounds.length - 1]
  if (!record) return

  const groupDist = record.group_distribution || {}
  const mk = (el, option) => {
    if (!el) return
    const chart = echarts.init(el)
    chart.setOption(option)
    charts.push(chart)
  }

  mk(groupPieEl.value, {
    textStyle: { fontFamily: 'Noto Sans SC, sans-serif', fontSize: 11 },
    tooltip: { trigger: 'item', formatter: '{b}: {d}%' },
    legend: { bottom: 0, itemWidth: 8, itemHeight: 8, textStyle: { fontSize: 11.5, color: LABEL } },
    series: [
      {
        type: 'pie',
        radius: ['46%', '68%'],
        center: ['50%', '44%'],
        avoidLabelOverlap: true,
        label: { show: false },
        data: options.map((o) => ({ name: o, value: Math.round((groupDist[o] || 0) * 10000) / 100 })),
        itemStyle: { color: (p) => colors[p.dataIndex], borderColor: '#fff', borderWidth: 1 },
      },
    ],
  })

  // 支持率迁移面积图
  const series = options.map((o, i) => ({
    name: o,
    type: 'line',
    stack: 'total',
    areaStyle: {},
    itemStyle: { color: colors[i] },
    data: rounds.map((r) => Math.round(((r.group_distribution || {})[o] || 0) * 10000) / 100),
  }))
  mk(supportChartEl.value, {
    ...baseAxis({ top: 34 }),
    tooltip: { trigger: 'axis' },
    legend: { top: 0, right: 0, itemWidth: 8, itemHeight: 8, textStyle: { fontSize: 11.5, color: LABEL } },
    xAxis: { type: 'category', data: cats, axisLine: { lineStyle: { color: AXIS_LINE } }, axisTick: { show: false } },
    yAxis: { type: 'value', min: 0, max: 100, splitLine: { lineStyle: { color: GRID_LINE, type: 'dashed' } } },
    series,
  })

  // 单角色占比
  for (const spec of agentSpecs.value) {
    const el = agentChartEls.value[spec.id]
    if (!el) continue
    const turn = record.turns?.find((t) => t.agent === spec.id)
    const dist = turn?.distribution || {}
    mk(el, {
      textStyle: { fontFamily: 'Noto Sans SC, sans-serif', fontSize: 11 },
      tooltip: { trigger: 'item', formatter: '{b}: {d}%' },
      series: [
        {
          type: 'pie',
          radius: ['46%', '66%'],
          label: { show: false },
          data: options.map((o) => ({ name: o, value: Math.round((dist[o] || 0) * 10000) / 100 })),
          itemStyle: { color: (p) => colors[p.dataIndex], borderColor: '#fff', borderWidth: 1 },
        },
      ],
    })
  }
}

// 方案配色：低饱和的"印刷色"，避免默认 ECharts 那种荧光感。
const PALETTE = ['#8c3a2b', '#2f4858', '#6b7f52', '#9a6a1f', '#5b5b8a', '#8f897f']
// 图表配色：三档明度差足够，灰度打印也分得开。裁判通道用中灰而非浅灰，
  // 因为它是唯一和分布通道真正有信息的对照项，不该淡到看不见。
const SERIES = { 综合: '#8c3a2b', 分布: '#2f4858', 裁判: '#8f897f' }
const AXIS_LINE = '#c9c4b8'
const GRID_LINE = '#eeebe4'
const LABEL = '#645e56'

function optionColors(options) {
  return options.map((_, i) => PALETTE[i % PALETTE.length])
}

// 统一图表底样式：去掉网格线、坐标轴只留一条细线、字号压小。
function baseAxis(extra = {}) {
  return {
    textStyle: { fontFamily: 'Noto Sans SC, PingFang SC, sans-serif', fontSize: 11.5, color: LABEL },
    grid: { left: 44, right: 16, top: 26, bottom: 30 },
    ...extra,
  }
}

function lineAxis(categories) {
  return {
    xAxis: {
      type: 'category',
      data: categories,
      axisLine: { lineStyle: { color: AXIS_LINE } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      min: 0,
      max: 1,
      splitLine: { lineStyle: { color: GRID_LINE, type: 'dashed' } },
      axisLine: { show: false },
    },
  }
}

function handleEvent(event) {
  if (event.type === 'meeting_start') {
    liveMode.value = event
    liveLog.value.push({
      kind: 'plain',
      text: `收敛模式：${event.mode_label}（${event.mode}）｜${event.mode_description || ''}`,
    })
  } else if (event.type === 'round_start') {
    liveTurnMap.value = {}
    const label = event.round === 0 ? '开场轮' : `第 ${event.round} 轮`
    liveLog.value.push({ kind: 'round', text: `### ${label}` })
    if (event.stage_name) {
      liveStage.value = event
      liveLog.value.push({
        kind: 'plain',
        text: `议程阶段 ${event.stage_index + 1}/${event.stage_total}：${event.stage_name}｜${event.stage_goal || ''}`,
      })
    } else if (event.agenda) {
      liveLog.value.push({ kind: 'plain', text: `议程：${event.agenda}` })
    }
  } else if (event.type === 'agent_speech') {
    const t = event.turn
    liveTurnMap.value = { ...liveTurnMap.value, [t.agent]: t }
    liveLog.value.push({ kind: 'speech', name: t.name, text: `立场：${t.position}｜置信 ${Math.round(t.confidence * 100)}%` })
    liveLog.value.push({ kind: 'plain', text: t.speech })
  } else if (event.type === 'round_assessed') {
    const r = event.round_record
    liveRounds.value.push(r)
    nextTick(() => renderDockTrend())
    liveLog.value.push({
      kind: 'assess',
      text: `评估：综合共识 ${fmt(r.consensus)}（分布 ${fmt(r.distribution_consensus)} / 裁判 ${fmt(r.judge_consensus)}）｜${event.status_label}`,
    })
  } else if (event.type === 'scoring_start') {
    liveLog.value.push({ kind: 'assess', text: `多准则评估开始：${event.criteria_name}` })
  } else if (event.type === 'scorer_done') {
    liveLog.value.push({ kind: 'plain', text: `${event.name} 已完成打分` })
  } else if (event.type === 'scoring_done') {
    liveScoring.value = event.scoring
    const top = event.scoring?.top_option || ''
    liveLog.value.push({ kind: 'assess', text: `准则加权排序第一：${top}（一致性 ${fmt(event.scoring?.agreement)}）` })
  } else if (event.type === 'report') {
    liveLog.value.push({ kind: 'plain', text: '---\n报告已生成。' })
  } else if (event.type === 'warning') {
    liveLog.value.push({ kind: 'plain', text: `[警告] ${event.message}` })
  } else if (event.type === 'final') {
    const state = event.state
    state.facts = state.facts || {}
    result.value = state
    running.value = false
    controller = null
    nextTick(() => {
      renderResultCharts()
      renderDockTrend()
    })
  } else if (event.type === 'saved') {
    ElMessage.success(`已存档：${event.path.split('\\').pop().split('/').pop()}`)
  } else if (event.type === 'error') {
    ElMessage.error(`会议出错：${event.message}`)
    running.value = false
    controller = null
  }
}

function startStream(payload) {
  if (typeof payload?.consensus_threshold === 'number') {
    sessionStorage.setItem('meeting_threshold', JSON.stringify(payload.consensus_threshold))
  }
  running.value = true
  liveLog.value = []
  liveRounds.value = []
  liveMode.value = null
  liveScoring.value = null
  result.value = null
  controller = streamMeeting(payload, {
    onEvent: handleEvent,
    onError: (err) => {
      ElMessage.error(`连接失败：${err.message}`)
      running.value = false
      controller = null
    },
  })
}

async function loadRun(runId) {
  loadingHistory.value = true
  try {
    const data = await fetchRun(runId)
    const rounds = data.metrics || []
    const lastRound = rounds[rounds.length - 1] || {}
    const facts = (() => {
      try {
        return JSON.parse(JSON.stringify(data.facts || {}))
      } catch (_) {
        return {}
      }
    })()
    result.value = {
      config: data.config || {},
      agents: data.agents || [],
      turns: data.transcript || [],
      rounds,
      report: data.report || '',
      usage: data.usage || {},
      positions: lastRound.positions || {},
      briefs: lastRound.briefs || {},
      facts,
    }
    liveMode.value = null
    liveScoring.value = null
    if (rounds.length) {
      pickedRound.value = rounds[rounds.length - 1].round
      // 默认只展开最后一轮：逐轮记录页打开时不该是 4 个折叠条全关着。
      openRounds.value = [rounds[rounds.length - 1].round]
    }
    activeTab.value = 'consensus'
    nextTick(() => {
      renderResultCharts()
      renderDockTrend()
    })
  } catch (err) {
    ElMessage.error(`加载失败：${err.message}`)
  } finally {
    loadingHistory.value = false
  }
}

// liveRounds 是 ref 数组，push 属于深层变更；不加 deep 的话 watch 根本不触发
// （旧版右侧趋势图「运行中不更新、只在结束时画一次」就是这个原因）。
watch(liveRounds, () => nextTick(() => renderDockTrend()), { deep: true })

// 常驻条是 fixed 的，会盖住页面最后一段内容；运行中给 body 补底部留白，
// 会议结束就撤掉，避免结果页凭空多出一块空白。
watch(running, (on) => {
  document.body.style.paddingBottom = on ? '190px' : ''
}, { immediate: true })
watch(pickedRound, () => nextTick(() => {
  // 重新画占比相关图：先清掉旧图
  for (const c of charts) c.dispose()
  charts.length = 0
  renderResultCharts()
}))

function handleResize() {
  for (const c of charts) c.resize()
  dockTrendChart?.resize()
}

onMounted(() => {
  window.addEventListener('resize', handleResize)
  const payload = sessionStorage.getItem('meeting_payload')
  if (payload) {
    sessionStorage.removeItem('meeting_payload')
    startStream(JSON.parse(payload))
    return
  }
  const runId = route.params.runId
  if (runId) {
    loadRun(runId)
  } else {
    result.value = null
  }
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  controller?.abort()
  dockTrendChart?.dispose()
  dockTrendChart = null
  for (const c of charts) c.dispose()
  charts.length = 0
})
</script>

<style scoped>
.meeting { max-width: 1180px; }

/* 页头：标题 + 元信息横排，像文档抬头 */
.head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--rule-strong);
  margin-bottom: 22px;
}
.page-title { font-size: 24px; margin: 5px 0 0; letter-spacing: 0.02em; }
.head-meta { display: flex; align-items: center; gap: 0; }
.meta-item {
  font-size: 12px;
  color: var(--ink-muted);
  padding: 0 12px;
  border-left: 1px solid var(--rule);
}
.meta-item:first-child { border-left: 0; padding-left: 0; }
.meta-item.status { color: var(--ink); font-weight: 500; }
.meta-item.status[data-status='converged'] { color: #3d6b44; }
.meta-item.status[data-status='deadlock'] { color: var(--accent); }

/* 通用小节头 */
.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.section-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink);
  letter-spacing: 0.03em;
}
.section-note { font-size: 11.5px; color: var(--ink-faint); }
.empty-note { color: var(--ink-faint); font-size: 13px; padding: 12px 0; }
.sep { color: var(--rule-strong); margin: 0 8px; }

/* 运行中：左记录流 + 右趋势 */
.live-stream { border-top: 1px solid var(--rule-strong); padding-top: 14px; padding-bottom: 172px; }
.live-dot {
  font-size: 11px;
  color: var(--accent);
  letter-spacing: 0.1em;
}
.live-dot::before {
  content: '';
  display: inline-block;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--accent);
  margin-right: 6px;
  vertical-align: middle;
  animation: pulse 1.6s ease-in-out infinite;
}
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.25; } }

.stream { display: flex; flex-direction: column; }
.stream-line {
  padding: 7px 0;
  font-size: 13.5px;
  line-height: 1.75;
  border-bottom: 1px solid var(--rule);
  color: var(--ink-soft);
}
.stream-line.round {
  font-family: var(--font-serif);
  font-size: 14px;
  font-weight: 600;
  color: var(--ink);
  padding-top: 16px;
  border-bottom: 0;
  letter-spacing: 0.04em;
}
.stream-line.assess { color: var(--slate); font-size: 12.5px; }
.stream-name { font-weight: 600; color: var(--ink); margin-right: 8px; }
.stream-meta { color: var(--ink-muted); font-size: 12px; }

/* 常驻数据条：固定在视口底部，滚动时始终可见。
   为什么放底部而不是顶部：顶部已经有页头和 tab，再压一条会挤掉内容；
   底部这一条正好承接「会议在往前走」的时间感，而且不遮挡阅读起点。 */
.live-dock {
  position: fixed;
  left: 196px;
  right: 0;
  bottom: 0;
  z-index: 30;
  display: grid;
  grid-template-columns: 132px minmax(0, 1fr) auto;
  align-items: center;
  gap: 18px;
  padding: 10px 40px 12px;
  background: rgba(250, 249, 246, 0.96);
  backdrop-filter: blur(6px);
  border-top: 1px solid var(--rule-strong);
}
.dock-meta { min-width: 0; }
.dock-round {
  font-family: var(--font-serif);
  font-size: 13px;
  font-weight: 600;
  color: var(--ink);
  letter-spacing: 0.02em;
  white-space: nowrap;
}
.dock-stage {
  font-size: 11.5px;
  color: var(--ink-muted);
  margin-top: 2px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.dock-speakers { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; }
.spk {
  font-size: 10.5px;
  line-height: 1.4;
  padding: 0 5px;
  border-left: 2px solid var(--rule-strong);
  color: var(--ink-muted);
  background: var(--surface-sunken);
  white-space: nowrap;
}
.dock-chart-wrap { position: relative; min-width: 0; }
.dock-chart { width: 100%; height: 104px; }
.dock-empty {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  color: var(--ink-faint);
  pointer-events: none;
}
.dock-stats { display: flex; gap: 0; }
.dstat { padding: 0 14px; border-left: 1px solid var(--rule); text-align: right; }
.dstat:first-child { border-left: 0; padding-left: 0; }
.dstat:last-child { padding-right: 0; }
.dstat-label {
  display: block;
  font-size: 10.5px;
  color: var(--ink-faint);
  letter-spacing: 0.04em;
  margin-bottom: 1px;
}
.dstat-value { font-size: 16px; font-weight: 600; color: var(--ink); line-height: 1.1; }
.dstat-value.dim { color: var(--ink-muted); font-size: 13px; font-weight: 500; }

@media (max-width: 1080px) {
  .live-dock { left: 0; padding: 8px 16px 10px; grid-template-columns: 1fr auto; gap: 10px; }
  .dock-meta { grid-column: 1 / -1; display: flex; align-items: baseline; gap: 10px; }
  .dock-stage { margin-top: 0; }
  .dock-chart { height: 72px; }
  .dstat { padding: 0 9px; }
  .dstat-value { font-size: 14px; }
  .live-stream { padding-bottom: 190px; }
}

/* S5 决策卡：用一道通栏深色条把它和后面的图表区隔开。
   配色只由 data-tone 决定，四档语义在样式层就分开，不靠文案判断。 */
/* 底色始终是纸色，只有左侧竖线和徽标换色——四档语义靠一个颜色变量区分，
   避免整块变成彩色告示牌（那正是"一眼 AI"的典型做法）。 */
.decision {
  --dec: var(--ink);
  border-left: 2px solid var(--dec);
  background: var(--surface-sunken);
  padding: 18px 22px 16px;
  margin: 18px 0 4px;
}
.decision[data-tone='go'] { --dec: var(--ok); }
.decision[data-tone='hold'] { --dec: var(--warn); }
.decision[data-tone='stop'] { --dec: var(--accent); }
.decision[data-tone='flat'] { --dec: var(--ink-faint); }

.dec-head { display: flex; align-items: baseline; gap: 12px; }
.dec-badge {
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--dec);
  border: 1px solid var(--dec);
  border-radius: 2px;
  padding: 2px 8px;
  line-height: 1.5;
}
.dec-eyebrow { font-size: 11px; color: var(--ink-faint); letter-spacing: 0.08em; }
.dec-headline {
  font-family: var(--font-serif);
  font-size: 18px;
  line-height: 1.6;
  margin: 10px 0 14px;
  color: var(--ink);
}
.dec-grid {
  display: grid;
  grid-template-columns: 1.35fr 1fr 1fr;
  gap: 26px;
  border-top: 1px solid var(--rule);
  padding-top: 12px;
}
.dec-col h4 {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
  color: var(--ink-faint);
  margin: 0 0 7px;
}
.dec-col ul { margin: 0; padding-left: 15px; }
.dec-col li { font-size: 12.5px; line-height: 1.65; color: var(--ink-soft); margin-bottom: 4px; }
.dec-none { font-size: 12.5px; color: var(--ink-faint); margin: 0; }

/* S6 异议区：卡片上唯一带"证据"性质的一块，所以单独横跨一行，
   并把原话摘录用引号+衬线体压出来，和上面三条程序推断区分开。 */
.dec-dissent {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--rule);
}
.dec-dissent h4 {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
  color: var(--ink-faint);
  margin: 0 0 8px;
}
.dec-dissent ul { margin: 0; padding: 0; list-style: none; }
.dec-dissent-item {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 4px 14px;
  align-items: baseline;
  padding: 7px 0;
  border-top: 1px dashed var(--rule);
}
.dec-dissent-item:first-child { border-top: 0; padding-top: 0; }
.dec-dissent-main { display: flex; align-items: baseline; gap: 9px; min-width: 0; }
.dec-dissent-name {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink);
  flex: none;
}
.dec-dissent-text { font-size: 12.5px; line-height: 1.6; color: var(--ink-soft); }
.dec-quote {
  grid-column: 1;
  margin: 3px 0 0;
  padding-left: 9px;
  border-left: 2px solid var(--rule-strong);
  font-family: var(--font-serif);
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--ink-muted);
}
.dec-jump {
  grid-column: 2;
  grid-row: 1 / span 2;
  align-self: center;
  flex: none;
  font-size: 11.5px;
  color: var(--ink-muted);
  background: transparent;
  border: 1px solid var(--rule-strong);
  border-radius: 2px;
  padding: 3px 9px;
  cursor: pointer;
  white-space: nowrap;
  transition: color 0.15s, border-color 0.15s;
}
.dec-jump:hover { color: var(--ink); border-color: var(--ink-muted); }

.dec-warn {
  margin: 12px 0 0;
  padding-top: 10px;
  border-top: 1px solid var(--rule);
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--ink-muted);
}
.dec-warn-tag {
  display: inline-block;
  margin-right: 8px;
  padding: 1px 6px;
  font-size: 11px;
  color: #fff;
  background: var(--warn);
  border-radius: 2px;
}

@media (max-width: 980px) {
  .dec-grid { grid-template-columns: 1fr; gap: 14px; }
}

/* 结论条：整场会议最重要的一块，横排 */
.verdict {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 32px;
  align-items: end;
  padding: 18px 0 20px;
  border-top: 1px solid var(--rule-strong);
  border-bottom: 1px solid var(--rule);
  margin-bottom: 6px;
}
.verdict-option {
  font-family: var(--font-serif);
  font-size: 26px;
  font-weight: 600;
  line-height: 1.3;
  margin: 6px 0 8px;
  letter-spacing: 0.01em;
}
.verdict-sub { font-size: 12.5px; color: var(--ink-muted); }
.verdict-stats {
  display: flex;
  gap: 0;
  margin: 0;
  flex-wrap: wrap;
}
.vstat { padding: 0 16px; border-left: 1px solid var(--rule); }
.vstat:first-child { border-left: 0; padding-left: 0; }
.vstat:last-child { padding-right: 0; }
.vstat dt { font-size: 11px; color: var(--ink-faint); margin-bottom: 3px; letter-spacing: 0.03em; }
.vstat dd { margin: 0; font-size: 17px; font-weight: 600; color: var(--ink); line-height: 1.2; }
.vstat dd.small { font-size: 12.5px; font-weight: 500; }

/* 图表区 */
.tabs { margin-top: 18px; }
.chart-block { border-top: 1px solid var(--rule); padding-top: 14px; margin-bottom: 24px; }
.chart-pair { display: grid; grid-template-columns: 1fr 1fr; gap: 28px; }
.chart-lg { width: 100%; height: 300px; }
.chart-md { width: 100%; height: 210px; }
.chart-sm { width: 100%; height: 150px; }

.table-block { border-top: 1px solid var(--rule); padding-top: 14px; margin-bottom: 24px; }

/* S4：结论对照 */
.scoring-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  gap: 24px;
  border-top: 1px solid var(--rule-strong);
  padding-top: 14px;
  margin-bottom: 20px;
}
.scoring-title { font-size: 17px; margin: 4px 0 0; }
.scoring-kpi { display: flex; gap: 0; }
.kpi { padding: 0 16px; border-left: 1px solid var(--rule); text-align: right; }
.kpi:first-child { border-left: 0; }
.kpi-label { display: block; font-size: 11px; color: var(--ink-faint); margin-bottom: 3px; }
.kpi-value { font-size: 18px; font-weight: 600; }
.kpi-value.small { font-size: 13px; }

.compare {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  gap: 16px;
  align-items: center;
  padding: 16px 18px;
  background: var(--surface-sunken);
  border-left: 2px solid var(--ok);
  margin-bottom: 22px;
}
.compare.mismatch { border-left-color: var(--accent); background: var(--accent-soft); }
.compare-col { min-width: 0; }
.compare-option {
  font-family: var(--font-serif);
  font-size: 16px;
  font-weight: 600;
  margin-top: 4px;
  line-height: 1.4;
}
.compare-sign { font-family: var(--font-mono); font-size: 20px; color: var(--ink-faint); }
.compare-note {
  grid-column: 1 / -1;
  margin: 10px 0 0;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--ink-soft);
}

.score-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.score-table th {
  text-align: left;
  font-weight: 500;
  font-size: 11.5px;
  color: var(--ink-muted);
  padding: 8px 10px;
  border-bottom: 1px solid var(--rule-strong);
  vertical-align: bottom;
}
.score-table td { padding: 9px 10px; border-bottom: 1px solid var(--rule); }
.score-table tr.top td { background: #fbfaf7; }
.score-table tr.top .col-opt { font-weight: 600; color: var(--ink); }
.col-opt { width: 26%; }
.col-crit { text-align: right; }
.col-total { text-align: right; font-weight: 600; }
.col-weight {
  display: block;
  font-size: 10.5px;
  color: var(--ink-faint);
  font-weight: 400;
}
.std { color: var(--ink-faint); font-size: 11px; margin-left: 3px; }

.scorer-row {
  display: grid;
  grid-template-columns: 110px minmax(0, 1fr);
  gap: 16px;
  padding: 10px 0;
  border-bottom: 1px solid var(--rule);
}
.scorer-name { font-size: 12.5px; font-weight: 600; color: var(--ink); }
.scorer-comment { margin: 0; font-size: 12.5px; line-height: 1.7; color: var(--ink-soft); }
.scorer-comment.failed { color: var(--accent); }

/* 占比 */
.agent-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 24px;
  border-top: 1px solid var(--rule);
  padding-top: 16px;
}
.agent-cell { min-width: 0; }
.agent-caption { font-size: 11.5px; color: var(--ink-muted); margin: 6px 0 0; }

/* 逐轮记录 */
.record { padding: 4px 0 8px; }
.record-summary {
  font-size: 13px;
  line-height: 1.8;
  color: var(--ink-soft);
  margin: 0 0 12px;
  padding-left: 12px;
  border-left: 2px solid var(--rule-strong);
}
.record-stats { display: flex; gap: 0; margin: 0 0 14px; }
.record-stats > div { padding: 0 16px; border-left: 1px solid var(--rule); }
.record-stats > div:first-child { border-left: 0; padding-left: 0; }
.record-stats dt { font-size: 11px; color: var(--ink-faint); }
.record-stats dd { margin: 2px 0 0; font-size: 14px; font-weight: 600; }
.record-disagreement {
  font-size: 12.5px;
  color: var(--slate);
  margin: 0 0 10px;
}
.record-drift { font-size: 12.5px; color: var(--warn); margin: 0 0 10px; }
.record-next { font-size: 12px; color: var(--ink-faint); margin: 12px 0 0; }

.speech-item {
  padding: 14px 0;
  border-top: 1px solid var(--rule);
  /* 从决策卡跳过来时短暂高亮：不用背景色块，只加一道左边线+浅底，
     2.4s 后自动消退，避免整页变成"被选中"的状态。 */
  transition: background 0.35s, box-shadow 0.35s;
}
.speech-item.is-target {
  background: var(--surface-sunken);
  box-shadow: inset 2px 0 0 var(--accent);
  padding-left: 12px;
}
.speech-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 6px; }
.speech-name { font-family: var(--font-serif); font-size: 14px; font-weight: 600; }
.speech-pos { font-size: 12px; color: var(--accent); }
.speech-conf { font-size: 11.5px; color: var(--ink-faint); margin-left: auto; }
.speech-id {
  font-size: 10.5px;
  letter-spacing: 0.04em;
  color: var(--ink-faint);
  border: 1px solid var(--rule);
  border-radius: 2px;
  padding: 0 5px;
  flex: none;
}
.speech-body { margin: 0 0 6px; font-size: 13.5px; line-height: 1.85; color: var(--ink-soft); }
.speech-foot {
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
  font-size: 11.5px;
  color: var(--ink-faint);
}

/* 报告 */
.report-wrap {
  border-top: 1px solid var(--rule-strong);
  padding-top: 18px;
}
/* 正文按中文阅读习惯限宽（约 38 字/行），但表格不跟着窄——表格是数据，跨栏更好读。 */
.report-wrap :deep(.prose > p),
.report-wrap :deep(.prose > ul),
.report-wrap :deep(.prose > ol),
.report-wrap :deep(.prose > blockquote) {
  max-width: 76ch;
}
.report-wrap :deep(.prose table) {
  width: 100%;
  border-collapse: collapse;
  margin: 14px 0 18px;
  font-size: 12.5px;
}
.report-wrap :deep(.prose th) {
  text-align: left;
  font-weight: 500;
  font-size: 11.5px;
  color: var(--ink-muted);
  padding: 7px 10px;
  border-bottom: 1px solid var(--rule-strong);
  background: var(--surface-sunken);
}
.report-wrap :deep(.prose td) {
  padding: 7px 10px;
  border-bottom: 1px solid var(--rule);
  color: var(--ink-soft);
  font-variant-numeric: tabular-nums;
}

/* 窄屏：tabs 允许横向滚动，score-table 与 el-table 允许横向滚动，而不是撑破视口 */
/* Element Plus 的 tab 滚动容器是 .el-tabs__nav-scroll，nav 本身是绝对定位，
   给 nav-wrap 加 overflow 不生效——必须加在 nav-scroll 上。 */
:deep(.el-tabs__nav-scroll) { overflow-x: auto; scrollbar-width: none; }
:deep(.el-tabs__nav-scroll)::-webkit-scrollbar { display: none; }
:deep(.el-tabs__nav) { white-space: nowrap; }
:deep(.el-tabs__item) { padding: 0 14px; }
:deep(.el-table) { width: 100%; }
.table-block :deep(.el-table__body-wrapper),
.table-block :deep(.el-table__header-wrapper) { overflow-x: auto; }

@media (max-width: 760px) {
  .score-table { font-size: 11.5px; }
  .score-table th, .score-table td { padding: 6px 5px; }
  .col-opt { width: 30%; }
  .std { display: block; margin-left: 0; }
  .verdict-option { font-size: 20px; }
  .head { flex-direction: column; align-items: flex-start; gap: 8px; }
  .head-meta { flex-wrap: wrap; }
  .vstat { padding: 0 10px; }
}

@media (max-width: 1080px) {
  .verdict { grid-template-columns: 1fr; gap: 16px; }
  .chart-pair { grid-template-columns: 1fr; }
  .scoring-head { flex-direction: column; align-items: flex-start; }
  .scoring-kpi { flex-wrap: wrap; }
  .kpi:first-child { padding-left: 0; }
  .score-table { font-size: 12px; }
  .col-opt { width: 30%; }
}
</style>
