<template>
  <div class="meeting-page">
    <!-- 顶部信息条：这是一场什么会、讨论到哪里了 -->
    <header class="meeting-head df-card">
      <div class="head-main">
        <div class="head-tags">
          <span class="df-tag df-tag-primary">{{ modeLabel }}</span>
          <span v-if="localMode" class="df-tag local-tag">本地副本</span>
          <span v-if="agendaLabel" class="df-tag">{{ agendaLabel }}</span>
          <span v-if="stageText" class="df-tag">{{ stageText }}</span>
        </div>
        <h1 class="topic">{{ viewTitle }}</h1>
        <div class="head-meta">
          <span v-if="running" class="df-live-dot"></span>
          <span v-if="running">{{ liveStageText }}</span>
          <span v-if="!running" class="df-dot" :style="{ background: statusColor }"></span>
          <span v-if="!running">{{ statusLabel }}</span>
          <span v-if="!running" class="meta-dot">·</span>
          <span v-if="!running">{{ roundsHeld }}</span>
        </div>
      </div>

      <div class="head-kpi">
        <div class="kpi">
          <div class="kpi-label">轮次</div>
          <div class="kpi-value df-num">{{ roundText }}</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">共识 / 阈值</div>
          <div class="kpi-value df-num">{{ consensusText }}</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">活跃逐击</div>
          <div class="kpi-value df-num kpi-strike-value">{{ activeFrame ? activeFrame.label : '—' }}</div>
        </div>
        <div class="kpi" :title="tokensTitle">
          <div class="kpi-label">Tokens</div>
          <div class="kpi-value df-num">{{ tokensText }}</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">耗时</div>
          <div class="kpi-value df-num">{{ elapsedText }}</div>
        </div>
        <button v-if="running" class="df-btn df-btn-sm" type="button" @click="stopStream">停止</button>
      </div>
    </header>

    <div v-if="streamError" class="error-banner" role="alert">
      <div class="error-copy">
        <div class="error-title">{{ errorTitle }}</div>
        <p class="error-text">{{ streamError }}</p>
      </div>
      <div class="error-actions">
        <button type="button" class="df-btn df-btn-primary" @click="goFixSetup">返回修改</button>
        <button type="button" class="df-btn" @click="streamError = ''">留在本页</button>
      </div>
    </div>
    <div v-if="localMode" class="local-mode-hint">
      当前离线查看本地副本（服务器存档加载失败）
    </div>

    <!-- 校准条件微条：把会前微调带入的讨论边界 / 核心焦点在会议中持续可见 -->
    <div v-if="hasCalibration" class="calibration-strip">
      <button
        type="button"
        class="calibration-toggle"
        :aria-expanded="calibrationOpen"
        @click="calibrationOpen = !calibrationOpen"
      >
        <span class="cal-mini-label">本次校准</span>
        <span class="cal-count">核心焦点 {{ focusArguments.length }} · 边界 {{ calibrationBoundaries.length }}</span>
        <span class="cal-preview">{{ calibrationPreview }}</span>
        <span class="cal-action">{{ calibrationOpen ? '收起' : '查看' }} {{ calibrationOpen ? '⌃' : '⌄' }}</span>
      </button>
      <div v-show="calibrationOpen" class="calibration-body">
        <div v-if="focusArguments.length" class="cal-block">
          <span class="cal-block-label">核心焦点</span>
          <div class="cal-chips">
            <span v-for="(arg, idx) in focusArguments" :key="`cal-arg-${idx}`" class="cal-chip">
              <span v-if="arg.side" class="cal-side">{{ arg.side }}</span>
              <span v-if="arg.point" class="cal-text">{{ arg.point }}</span>
            </span>
          </div>
        </div>
        <div v-if="calibrationBoundaries.length" class="cal-block">
          <span class="cal-block-label">讨论边界</span>
          <div class="cal-chips">
            <span v-for="(item, idx) in calibrationBoundaries" :key="`cal-boundary-${idx}`" class="cal-chip">
              <span class="cal-index">{{ idx + 1 }}</span>
              <span class="cal-text">{{ item }}</span>
            </span>
          </div>
        </div>
      </div>
    </div>

    <div v-if="loadingHistory" class="loading-hint">正在读取存档…</div>

    <div v-else-if="!blocks.length && !running" class="empty-state df-card">
      <div class="empty-title">还没有会议记录</div>
      <p class="empty-text">在「新建会议」里填写论题与角色，或从「历史存档」打开一场已保存的会议。</p>
      <router-link to="/setup" class="df-btn df-btn-primary">去新建会议</router-link>
    </div>

    <div v-else class="meeting-body">
      <!-- 主舞台：逐击对战回放 -->
      <BattleArena
        ref="battleRef"
        :blocks="blocks"
        :agents="agents"
        :facts="facts"
        :config="config"
        :options="meetingOptions"
        :running="running"
        :flash-speech-id="flashSpeechId"
        @active-change="activeFrame = $event"
        @jump-speech="jumpToSpeech"
      />

      <!-- 底部：人类指挥官 + 终局护栏 -->
      <section class="command-deck">
        <div class="command-card df-card">
          <div class="command-head">
            <div class="command-title-wrap">
              <span class="deck-kicker">HUMAN COMMANDER</span>
              <span class="deck-title">人类指挥官 · 现场指挥台</span>
            </div>
            <span v-if="activeFrame" class="df-tag df-tag-primary df-mono">{{ activeFrame.label }}</span>
          </div>

          <template v-if="activeFrame">
            <div class="command-speaker">
              <span class="speaker-dot" :style="{ background: activeFrame.meta.color }"></span>
              <b>{{ activeFrame.meta.name }}</b>
              <span class="command-role">{{ activeFrame.meta.role || activeFrame.turn?.role || '' }}</span>
              <span class="skill-badge" :class="`skill-${activeFrame.skill.tone}`">{{ activeFrame.skill.label }}</span>
              <span class="command-stance" :title="activeFrame.turn?.position || ''">{{ activeFrame.turn?.position || '未标注立场' }}</span>
            </div>
            <p class="command-quote">{{ activeFrame.turn?.speech || '（这击没有记录到原话文本）' }}</p>
            <div class="command-meta">
              <span>综合共识 {{ (activeFrame.combined * 100).toFixed(1) }}%</span>
              <span class="command-delta" :class="`delta-${activeFrame.impact.direction}`">
                {{ activeFrame.impact.arrow }} {{ activeFrame.impact.text }}
              </span>
              <span>{{ activeFrame.status.label }}</span>
              <span>{{ activeFrame.roundLabel }} · {{ activeFrame.meta.name }}</span>
            </div>
            <div class="command-actions">
              <button
                type="button"
                class="df-btn df-btn-primary df-btn-sm"
                :disabled="!activeFrame.speechId"
                @click="jumpToSpeech({ speech_id: activeFrame.speechId })"
              >跳到本击原话</button>
              <button
                type="button"
                class="df-btn df-btn-sm"
                :disabled="!nextDissent"
                @click="jumpToDissent"
              >跳到最近异议{{ nextDissent ? ` · ${nextDissent.speech_id}` : '' }}</button>
              <button type="button" class="df-btn df-btn-ghost df-btn-sm" @click="activeTab = 'speeches'">展开完整发言流</button>
            </div>
          </template>
          <p v-else class="command-empty df-muted">选择任意一击，查看原话并跳转到对应发言。</p>
        </div>

        <div class="guardrail-card df-card">
          <div class="df-card-head">
            <span class="df-card-title">终局护栏</span>
            <span class="df-tag" :class="guardrailTagClass">{{ decisionVerdictLabel }}</span>
          </div>
          <div class="guardrail-body">
            <template v-if="decision">
              <p class="guardrail-headline">{{ decision.headline || '暂无终局裁决说明。' }}</p>
              <details v-if="guardrailRationale.length" class="guardrail-details">
                <summary>裁决依据（{{ guardrailRationale.length }}）</summary>
                <ul class="guardrail-reasons">
                  <li v-for="(item, idx) in guardrailRationale" :key="`reason-${idx}`">{{ item }}</li>
                </ul>
              </details>
              <div v-if="decisionConditions.length" class="guardrail-block">
                <div class="guardrail-label">执行条件</div>
                <ul class="guardrail-list">
                  <li v-for="(item, idx) in decisionConditions" :key="`cond-${idx}`">{{ item }}</li>
                </ul>
              </div>
              <div v-if="decisionOverturn.length" class="guardrail-block">
                <div class="guardrail-label">翻案触发</div>
                <ul class="guardrail-list">
                  <li v-for="(item, idx) in decisionOverturn" :key="`over-${idx}`">{{ item }}</li>
                </ul>
              </div>
              <div v-if="decisionDissent.length" class="guardrail-dissent">
                <span class="guardrail-dissent-label">异议溯源 · 点击跳回对应发言</span>
                <button
                  v-for="(item, idx) in decisionDissent"
                  :key="item.speech_id || `dissent-${idx}`"
                  type="button"
                  class="dissent-chip"
                  @click="jumpToSpeech(item)"
                >
                  <span class="dissent-name">{{ item.name || '异议' }}</span>
                  <span class="df-mono dissent-id">{{ item.speech_id }}</span>
                </button>
              </div>
            </template>
            <p v-else class="guardrail-empty df-muted">终局护栏尚未生成，会议进行中或本场未产出裁决。</p>
          </div>
        </div>
      </section>

      <!-- 存档与复盘区：完整发言流、S2/S4/报告/S6/图表/Token 全部保留 -->
      <section class="outputs df-card archive-card">
        <div class="df-card-head">
          <span class="df-card-title">战报复盘与存档</span>
          <span class="df-muted outputs-hint">完整发言流 · S2 · S4 · 报告 · S6 · 图表 · Token</span>
        </div>
        <el-tabs v-model="activeTab" class="outputs-tabs">
          <el-tab-pane label="发言流" name="speeches" lazy>
            <p class="tab-hint">
              当前回放：<b class="df-mono">{{ activeFrame ? activeFrame.label : '—' }}</b>。逐条原话保留如下，点击下方任何「跳到原话」入口都会同步切换回放并高亮本击。
            </p>
            <div v-for="block in blocks" :key="`flow-${block.round}`" class="round-block">
              <div class="round-divider">
                <span class="round-chip">{{ block.round === 0 ? '开场轮' : `第 ${block.round} 轮` }}</span>
                <span class="round-line"></span>
                <span class="round-status df-tag" :class="block.record ? statusTagClass(block.record.status) : ''">
                  {{ block.record ? `共识 ${fmt(block.record.consensus)} · ${block.record.status_label || block.record.status}` : '进行中' }}
                </span>
              </div>

              <SpeechCard
                v-for="turn in block.turns"
                :key="turn.speech_id || `${block.round}-${turn.agent}`"
                :turn="turn"
                :spec="specOf(turn.agent)"
                :stance-options="stanceOptions"
                :brief="briefOf(block, turn.agent)"
                :flash="flashSpeechId === turn.speech_id"
                @click="onCardClick(turn)"
              />

              <div v-if="block.record" class="round-assess">
                <span class="assess-item">综合 <b class="df-num">{{ fmt(block.record.consensus) }}</b></span>
                <span class="assess-item">分布 <b class="df-num">{{ fmt(block.record.distribution_consensus) }}</b></span>
                <span class="assess-item">裁判 <b class="df-num">{{ fmt(block.record.judge_consensus) }}</b></span>
                <span class="assess-item">位移 <b class="df-num">{{ fmt(block.record.movement, 3) }}</b></span>
                <span v-if="block.record.stance_converged !== undefined" class="assess-item">
                  立场稳定 <b class="df-num">{{ block.record.stance_converged ? '是' : '否' }}</b>
                </span>
              </div>
            </div>
            <div v-if="!blocks.length" class="tab-empty">暂无发言记录。</div>
          </el-tab-pane>

          <el-tab-pane label="方案 S2" name="s2" lazy>
            <div v-if="!proposals.length" class="tab-empty">本场没有记录到候选做法。</div>
            <div v-else class="proposal-list">
              <article v-for="(item, idx) in proposals" :key="idx" class="proposal-item">
                <div class="proposal-head">
                  <span class="proposal-round df-mono">R{{ item.round }}</span>
                  <span class="proposal-name">{{ item.name || item.agent }}</span>
                  <span v-if="item.cluster" class="df-tag">{{ item.cluster }}</span>
                </div>
                <p class="proposal-text">{{ item.text }}</p>
              </article>
            </div>

            <div class="final-stance">
              <div class="df-section-title">最终立场表</div>
              <table class="data-table">
                <thead>
                  <tr><th>角色</th><th>立场</th><th>置信</th><th>异议权重</th></tr>
                </thead>
                <tbody>
                  <tr v-for="row in agentRows" :key="row.id">
                    <td>{{ row.name }}</td>
                    <td>{{ row.position }}</td>
                    <td class="df-num">{{ fmt(row.confidence) }}</td>
                    <td class="df-num">{{ fmt(row.dissent_weight) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </el-tab-pane>

          <el-tab-pane label="评估 S4" name="s4" lazy>
            <div v-if="!scoring || !scoring.options" class="tab-empty">本场没有配置多准则评估。</div>
            <div v-else class="scoring-wrap">
              <div class="scoring-head">
                <span>{{ scoring.criteria_name }}</span>
                <span class="df-muted">一致性 {{ fmt(scoring.agreement) }}｜最容易分歧：{{ scoring.most_divisive_criterion || '—' }}</span>
              </div>
              <table class="data-table">
                <thead>
                  <tr>
                    <th>方案</th>
                    <th v-for="crit in scoringCriteria" :key="crit">{{ crit }}</th>
                    <th>加权分</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in scoring.options" :key="row.option">
                    <td>{{ row.option }}</td>
                    <td v-for="cell in row.criteria" :key="cell.criterion_id" class="df-num">
                      {{ fmt(cell.mean) }}
                      <span class="cell-std">±{{ fmt(cell.std) }}</span>
                    </td>
                    <td class="df-num">{{ fmt(row.weighted_score) }}</td>
                  </tr>
                </tbody>
              </table>
              <p v-if="scoring.comparison" class="scoring-note" :class="{ warn: !scoring.comparison.aligned }">
                {{ scoring.comparison.note }}
              </p>
            </div>
          </el-tab-pane>

          <el-tab-pane label="报告" name="report" lazy>
            <div class="report-body markdown-body" v-html="renderedReport"></div>
          </el-tab-pane>

          <el-tab-pane label="溯源 S6" name="s6" lazy>
            <p class="appendix-hint">
              报告里的每条论点和决策卡里的每条异议都指向下面的发言编号；点一行即可跳转到「发言流」中对应发言并高亮。
            </p>
            <div v-if="!speechRows.length" class="tab-empty">本场没有可溯源的发言编号。</div>
            <button
              v-for="row in speechRows"
              :key="row.speech_id"
              class="appendix-row"
              type="button"
              @click="jumpToSpeech(row)"
            >
              <span class="df-mono appendix-id">{{ row.speech_id }}</span>
              <span class="appendix-round">{{ row.round === 0 ? '开场轮' : `第 ${row.round} 轮` }}</span>
              <span class="appendix-name">{{ row.name }}</span>
              <span class="appendix-jump">跳到原话 →</span>
            </button>
          </el-tab-pane>

          <el-tab-pane label="战报图表" name="charts" lazy>
            <div class="charts-tab">
              <OutcomeSummaryCard v-if="hasOutcome" :facts="facts" :rounds="allRounds" />
              <div class="charts-grid">
                <section class="df-card chart-panel">
                  <div class="df-card-head">
                    <span class="df-card-title">共识走势</span>
                    <button class="df-btn df-btn-sm df-btn-ghost" type="button" @click="exportConsensus">导出</button>
                  </div>
                  <div class="panel-body">
                    <ConsensusChart ref="consensusRef" :rounds="allRounds" :threshold="threshold" :height="236" />
                  </div>
                </section>

                <section class="df-card chart-panel">
                  <div class="df-card-head">
                    <span class="df-card-title">立场分布</span>
                    <button class="df-btn df-btn-sm df-btn-ghost" type="button" @click="exportStance">导出</button>
                  </div>
                  <div class="panel-body">
                    <StanceBarChart
                      ref="stanceRef"
                      :rounds="allRounds"
                      :stance-options="stanceOptions"
                      :agents="agents"
                      :height="208"
                    />
                  </div>
                </section>
              </div>
              <DecisionCard :facts="facts" @jump="jumpToSpeech" />
            </div>
          </el-tab-pane>

          <el-tab-pane label="Token" name="token" lazy>
            <div class="token-tab">
              <section class="token-card df-card">
                <div class="df-card-head">
                  <span class="df-card-title">本次对话 Token 详细计量</span>
                  <span class="df-tag" :class="running ? 'df-tag-primary' : ''">{{ running ? '进行中实时累计' : '本场统计' }}</span>
                </div>

                <div class="token-total-row">
                  <div class="token-total-main">
                    <span class="token-total-label">此对话共使用</span>
                    <strong class="token-total-value df-num">{{ tokenSummary.hasData ? formatInt(tokenSummary.total) : '—' }}</strong>
                    <span class="token-total-unit">tokens</span>
                  </div>
                  <div class="token-total-sub">
                    <span>总输入 <b class="df-num">{{ tokenSummary.hasData ? formatInt(tokenSummary.input) : '—' }}</b></span>
                    <span>总输出 <b class="df-num">{{ tokenSummary.hasData ? formatInt(tokenSummary.output) : '—' }}</b></span>
                  </div>
                </div>

                <p v-if="!tokenSummary.hasData" class="token-empty df-muted">
                  旧存档未记录 Token 用量，或本场尚未产生模型调用。
                </p>
                <template v-else>
                  <div class="token-section-title">分角色发言消耗</div>
                  <div class="token-table-wrap">
                    <table class="data-table token-table">
                      <thead>
                        <tr>
                          <th>角色</th>
                          <th class="num-cell">发言</th>
                          <th class="num-cell">输入</th>
                          <th class="num-cell">输出</th>
                          <th class="num-cell">合计</th>
                          <th class="num-cell">占比</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr v-for="row in tokenSummary.roles" :key="row.agent">
                          <td>
                            <span class="token-role-dot" :style="{ background: row.color }"></span>{{ row.name }}
                          </td>
                          <td class="num-cell df-num">{{ row.speeches }}</td>
                          <td class="num-cell df-num">{{ formatInt(row.input) }}</td>
                          <td class="num-cell df-num">{{ formatInt(row.output) }}</td>
                          <td class="num-cell df-num">{{ formatInt(row.total) }}</td>
                          <td class="num-cell df-num">{{ row.percent }}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>

                  <div class="token-section-title">分环节消耗</div>
                  <div class="token-breakdown">
                    <div class="token-break-row">
                      <span>角色发言（{{ tokenSummary.roleSpeeches }} 条）</span>
                      <b class="df-num">{{ formatInt(tokenSummary.roleTotal) }} tokens</b>
                    </div>
                    <div class="token-break-row">
                      <span>观察员 / 裁判评估（{{ tokenSummary.assessRounds }} 轮）</span>
                      <b class="df-num">{{ formatInt(tokenSummary.assessTotal) }} tokens</b>
                    </div>
                    <div class="token-break-row">
                      <span>系统其余环节（汇总、报告等）</span>
                      <b class="df-num">{{ formatInt(tokenSummary.systemTotal) }} tokens</b>
                    </div>
                  </div>
                  <p class="token-note df-muted">
                    分项合计与总计精确对齐；占比 = 角色合计 ÷ 本场总计。
                    <template v-if="running">会议仍在进行，数据会随每轮完成即时累计。</template>
                  </p>
                </template>
              </section>
            </div>
          </el-tab-pane>
        </el-tabs>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { marked } from 'marked'
import { fetchRun, streamMeeting } from '../api'
import { getLocalRun, saveLocalRun } from '../utils/clientStorage'
import { buildBattleModel } from '../utils/battle'
import BattleArena from '../components/BattleArena.vue'
import ConsensusChart from '../components/ConsensusChart.vue'
import StanceBarChart from '../components/StanceBarChart.vue'
import SpeechCard from '../components/SpeechCard.vue'
import DecisionCard from '../components/DecisionCard.vue'
import OutcomeSummaryCard from '../components/OutcomeSummaryCard.vue'
import { getRoleColor } from '../utils/roleColor'

const route = useRoute()
const router = useRouter()

const finalState = ref(null)
const running = ref(false)
const loadingHistory = ref(false)
const streamError = ref('')
const localMode = ref(false)
const result = ref(null)
const livePayload = ref(null)
const liveMode = ref(null)
const liveRounds = ref([])
const liveTurns = ref({})
const liveScoring = ref(null)
const activeTab = ref('speeches')
const flashSpeechId = ref('')
const liveStage = ref(null)
const battleRef = ref(null)
const activeFrame = ref(null)
const consensusRef = ref(null)
const stanceRef = ref(null)

let controller = null
let flashTimer = null
let clockTimer = null
const startedAt = ref(0)
const nowTs = ref(Date.now())

// ---------- 数据派生 ----------
const errorTitle = computed(() => {
  const text = streamError.value || ''
  if (text.includes('安全审核') || text.includes('系统已拦截')) return '会议请求被安全审核拦截'
  if (text.includes('请求过于频繁') || text.includes('过于频繁')) return '操作过于频繁，请稍后再试'
  if (text.includes('加载存档失败')) return '加载存档失败'
  if (text.includes('存档失败')) return '会议已结束，但存档失败'
  return '会议未能启动或中途中断'
})
const config = computed(() => result.value?.config || {})
// 存档/终局的 config 是权威来源；实时流阶段 meeting_start 不携带校准字段，用发起时的 payload 兜底。
const calibrationSource = computed(() => {
  if (result.value?.config) return result.value.config
  if (liveMode.value) return livePayload.value || liveMode.value
  return livePayload.value || {}
})
const focusArguments = computed(() => {
  const raw = calibrationSource.value.key_arguments
  if (!Array.isArray(raw)) return []
  return raw
    .map((item) => ({
      side: String(item?.side ?? '').trim(),
      point: String(item?.point ?? item?.argument ?? item?.text ?? '').trim(),
    }))
    .filter((item) => item.side || item.point)
})
const calibrationBoundaries = computed(() => {
  const raw = calibrationSource.value.boundaries
  if (!Array.isArray(raw)) return []
  return raw.map((item) => String(item ?? '').trim()).filter(Boolean)
})
const hasCalibration = computed(() => focusArguments.value.length > 0 || calibrationBoundaries.value.length > 0)
const calibrationOpen = ref(false)
const calibrationPreview = computed(() => {
  const arg = focusArguments.value[0]
  if (arg) {
    const text = arg.side ? `${arg.side} · ${arg.point || ''}` : arg.point
    return `核心焦点：${String(text).replace(/ · $/, '').trim()}`
  }
  const first = calibrationBoundaries.value[0]
  return first ? `讨论边界：${first}` : ''
})
const facts = computed(() => result.value?.facts || {})
const agents = computed(() => result.value?.agents || [])
const stanceOptions = computed(() => {
  const live = liveMode.value?.stance_options || []
  if (live.length) return live
  return config.value.stance_options || []
})
// 选项标签：存档优先取 config.options；实时流阶段 config 尚未到位，用发起 payload / meeting_start 兜底。
const meetingOptions = computed(() => {
  const source = config.value.options || livePayload.value?.options || liveMode.value?.options || []
  if (!Array.isArray(source)) return []
  return source
    .map((item) => {
      if (typeof item === 'string') return item
      return String(item?.label ?? item?.name ?? item ?? '')
    })
    .filter(Boolean)
})

const viewTitle = computed(() => config.value.topic || liveMode.value?.topic || '会议进行中')
const modeLabel = computed(() => {
  const mode = config.value.mode || liveMode.value?.mode
  return liveMode.value?.mode_label || { delphi: '德尔菲模式', free_chat: '自由群聊', vote: '投票基线' }[mode] || '会议'
})
const agendaLabel = computed(() => facts.value.agenda_name || '')
const stageText = computed(() => {
  if (liveStage.value?.stage_name) {
    return `阶段 ${liveStage.value.stage_index + 1}/${liveStage.value.stage_total}：${liveStage.value.stage_name}`
  }
  return ''
})
const liveStageText = computed(() => {
  if (stageText.value) return liveStageTextValue()
  return liveStageValue()
})
function liveStageTextValue() {
  return stageText.value
}
function liveStageValue() {
  const round = currentRound.value
  return round === 0 ? '开场轮评估中…' : `第 ${round + 1} 轮讨论中…`
}
const statusLabel = computed(() => facts.value.status_label || '会议结束')
const statusColor = computed(() => {
  const status = facts.value.status
  if (status === 'converged') return 'var(--df-success)'
  if (status === 'deadlock') return 'var(--df-danger)'
  if (status === 'max_rounds' || status === 'stable_partial') return 'var(--df-warning)'
  return 'var(--df-text-muted)'
})
const roundsHeld = computed(() => {
  if (facts.value.rounds_held) return `共 ${facts.value.rounds_held} 轮评估`
  return `共 ${blocks.value.length} 轮`
})

const allRounds = computed(() => {
  if (result.value?.rounds?.length) return result.value.rounds
  return liveRounds.value
})

// 讨论进行中不展示终局摘要；等 facts.decision 就绪后再出现（历史回看与实时结束共用同一入口）。
const hasOutcome = computed(() => Boolean(facts.value?.decision) && !running.value)

const currentRound = computed(() => {
  const rounds = allRounds.value
  if (rounds.length) return rounds[rounds.length - 1].round
  const keys = Object.keys(liveTurns.value).map(Number)
  return keys.length ? Math.max(...keys) : 0
})

const maxRounds = computed(() => config.value.max_rounds || facts.value.max_rounds || '—')
const roundText = computed(() => `R${currentRound.value + 1} / ${maxRounds.value}`)

const threshold = computed(() => {
  const value = config.value.consensus_threshold ?? facts.value.threshold
  return typeof value === 'number' ? value : 0.78
})

const latestConsensus = computed(() => {
  const rounds = allRounds.value
  return rounds.length ? rounds[rounds.length - 1].consensus : null
})
const consensusText = computed(() => {
  const value = latestConsensus.value
  return `${fmt(value)} / ${fmt(threshold.value)}`
})

// 旧存档的 usage 可能缺失、为空对象，或只带 input/output；统一在这里兜底。
function normalizeUsage(usage) {
  if (!usage || typeof usage !== 'object') return null
  const input = Math.max(0, Number(usage.input_tokens) || 0)
  const output = Math.max(0, Number(usage.output_tokens) || 0)
  const reportedTotal = Math.max(0, Number(usage.total_tokens) || 0)
  const total = reportedTotal > 0 ? reportedTotal : input + output
  if (!total && !input && !output) return null
  return { input, output, total }
}

function formatInt(value) {
  return Math.round(Number(value) || 0).toLocaleString('en-US')
}

const tokenSummary = computed(() => {
  const roleMap = new Map()
  let roleSpeeches = 0
  let roleTotal = 0
  let roleInput = 0
  let roleOutput = 0
  for (const block of blocks.value) {
    for (const turn of block.turns || []) {
      roleSpeeches += 1
      const agent = turn.agent || 'unknown'
      const row = roleMap.get(agent) || {
        agent,
        name: specOf(agent).name || turn.name || agent,
        speeches: 0,
        input: 0,
        output: 0,
        total: 0,
      }
      row.speeches += 1
      const u = normalizeUsage(turn.usage)
      if (u) {
        row.input += u.input
        row.output += u.output
        row.total += u.total
        roleInput += u.input
        roleOutput += u.output
        roleTotal += u.total
      }
      roleMap.set(agent, row)
    }
  }

  let assessTotal = 0
  let assessInput = 0
  let assessOutput = 0
  let assessRounds = 0
  for (const record of allRounds.value) {
    const u = normalizeUsage(record?.usage)
    if (!u) continue
    assessRounds += 1
    assessTotal += u.total
    assessInput += u.input
    assessOutput += u.output
  }

  const reported = normalizeUsage(result.value?.usage)
  const known = roleTotal + assessTotal
  // 终局有权威 usage 时以它为总计；若分项反而更大（理论上不应发生），以分项和为总计。
  const total = reported ? Math.max(reported.total, known) : known
  const systemTotal = Math.max(0, total - known)
  const input = reported?.input || roleInput + assessInput
  const output = reported?.output || roleOutput + assessOutput
  const hasData = total > 0

  const roles = [...roleMap.values()]
    .map((row) => ({
      ...row,
      color: getRoleColor(row.agent),
      percent: hasData ? `${((row.total / total) * 100).toFixed(1)}%` : '0.0%',
    }))
    .sort((a, b) => (b.total - a.total) || a.name.localeCompare(b.name, 'zh'))

  return {
    hasData,
    total,
    input,
    output,
    systemTotal,
    roles,
    roleSpeeches,
    roleTotal,
    assessTotal,
    assessRounds,
  }
})

const tokensText = computed(() => (tokenSummary.value.hasData ? fmtK(tokenSummary.value.total) : '—'))
const tokensTitle = computed(() => {
  const s = tokenSummary.value
  if (!s.hasData) return '暂无 Token 用量数据'
  return `输入 ${formatInt(s.input)} · 输出 ${formatInt(s.output)} · 总计 ${formatInt(s.total)} tokens`
})

const elapsedText = computed(() => {
  if (!running.value) return result.value ? '已结束' : '—'
  const seconds = Math.max(0, Math.floor((nowTs.value - startedAt.value) / 1000))
  const mm = String(Math.floor(seconds / 60)).padStart(2, '0')
  const ss = String(seconds % 60).padStart(2, '0')
  return `${mm}:${ss}`
})

const blocks = computed(() => {
  const records = new Map()
  for (const record of allRounds.value) records.set(record.round, record)
  const merged = new Map()
  for (const [round, turns] of Object.entries(liveTurns.value)) {
    merged.set(Number(round), [...turns])
  }
  for (const [round, record] of records) {
    merged.set(round, record.turns || merged.get(round) || [])
  }
  return [...merged.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([round, turns]) => ({ round, turns, record: records.get(round) || null }))
})

// 指挥台需要知道每一击到 speech_id 的映射（用于「跳到最近异议」）；
// BattleArena 内部也会用同一份引擎，这里只算轻量索引。
const battleFrames = computed(() =>
  buildBattleModel({
    blocks: blocks.value,
    agents: agents.value,
    options: meetingOptions.value,
    config: config.value,
    facts: facts.value,
    running: running.value,
  }).frames,
)
const frameIndexBySpeech = computed(() => {
  const map = new Map()
  for (const frame of battleFrames.value) {
    if (frame.speechId) map.set(frame.speechId, frame.index)
  }
  return map
})

const decision = computed(() => facts.value.decision || null)
const decisionConditions = computed(() => (
  Array.isArray(decision.value?.conditions) ? decision.value.conditions : []
))
const decisionOverturn = computed(() => (
  Array.isArray(decision.value?.overturn) ? decision.value.overturn : []
))
const guardrailRationale = computed(() => (
  Array.isArray(decision.value?.rationale) ? decision.value.rationale : []
))
const decisionDissent = computed(() => {
  const raw = Array.isArray(decision.value?.dissent) ? decision.value.dissent : []
  return raw.filter((item) => item && item.speech_id)
})
const decisionVerdictLabel = computed(() => decision.value?.label || '未生成')
const guardrailTagClass = computed(() => {
  const tone = decision.value?.tone
  if (tone === 'go') return 'df-tag-success'
  if (tone === 'hold') return 'df-tag-warning'
  if (tone === 'stop') return 'df-tag-danger'
  return ''
})
const nextDissent = computed(() => {
  const current = activeFrame.value?.index ?? 0
  const candidates = decisionDissent.value
    .map((item) => ({
      ...item,
      frameIndex: frameIndexBySpeech.value.get(String(item.speech_id || '')),
    }))
    .filter((item) => item.frameIndex !== undefined && item.frameIndex >= current)
    .sort((a, b) => a.frameIndex - b.frameIndex)
  return candidates[0] || null
})

const propsalsSource = computed(() => facts.value.proposals || [])

const proposals = computed(() => propsalsSource.value)
const agentRows = computed(() => facts.value.agents || [])

const scoring = computed(() => {
  const live = liveScoring.value
  const saved = facts.value.scoring
  if (live && (!saved || !saved.options)) {
    return { ...live, comparison: live.comparison || null }
  }
  return saved && Object.keys(saved).length ? saved : live || null
})
const scoringCriteria = computed(() => {
  const first = scoring.value?.options?.[0]
  return (first?.criteria || []).map((c) => c.criterion)
})

const speechRows = computed(() => {
  const index = facts.value.speech_index || {}
  return Object.entries(index)
    .map(([speech_id, meta]) => ({ speech_id, ...meta }))
    .sort((a, b) => (a.round - b.round) || String(a.speech_id).localeCompare(String(b.speech_id)))
})

const renderedReport = computed(() => marked.parse(result.value?.report || '（报告尚未生成）'))

// ---------- 小工具 ----------
function fmt(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value).toFixed(digits)
}
function fmtK(value) {
  const n = Number(value) || 0
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`
  return String(n)
}
function specOf(agentId) {
  return agents.value.find((a) => a.id === agentId) || {}
}
function briefOf(block, agentId) {
  return block.record?.briefs?.[agentId] || ''
}
function statusTagClass(status) {
  if (status === 'converged') return 'df-tag-success'
  if (status === 'deadlock') return 'df-tag-danger'
  if (status === 'max_rounds' || status === 'stable_partial') return 'df-tag-warning'
  return ''
}
function onCardClick(turn) {
  if (!turn?.speech_id) return
  // 卡片本身不跳转，点击只把编号复制出来，方便在报告里对上同一句。
  navigator.clipboard?.writeText(turn.speech_id).catch(() => {})
}

function jumpToSpeech(row) {
  const speechId = typeof row === 'string' ? row : row?.speech_id
  if (!speechId) return
  battleRef.value?.focusSpeech(speechId)
  activeTab.value = 'speeches'
  flashSpeechId.value = speechId
  if (flashTimer) clearTimeout(flashTimer)
  flashTimer = setTimeout(() => { flashSpeechId.value = '' }, 1900)
  let tries = 0
  const scroll = () => {
    const el = document.getElementById(speechId)
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' })
      return
    }
    if (tries++ < 12) setTimeout(scroll, 80)
    else ElMessage.info('这条原话不在当前记录里（可能是旧存档）')
  }
  nextTick(scroll)
}

function jumpToDissent() {
  if (!nextDissent.value) return
  jumpToSpeech(nextDissent.value)
}

function exportConsensus() {
  consensusRef.value?.exportPng()
}
function exportStance() {
  stanceRef.value?.exportPng()
}

// ---------- 流式事件 ----------
function stopStream() {
  controller?.abort()
  controller = null
  running.value = false
  stopClock()
  ElMessage.info('已停止本场会议（已产生的记录保留在页面上）')
}

function stopClock() {
  if (clockTimer) {
    clearInterval(clockTimer)
    clockTimer = null
  }
}

function handleEvent(event) {
  if (event.type === 'meeting_start') {
    liveMode.value = event
  } else if (event.type === 'round_start') {
    liveStage.value = event.stage_name ? event : null
    liveTurns.value = { ...liveTurns.value, [event.round]: [] }
  } else if (event.type === 'agent_speech') {
    const round = event.round ?? event.turn?.round ?? 0
    const list = liveTurns.value[round] || []
    liveTurns.value = { ...liveTurns.value, [round]: [...list, event.turn] }
  } else if (event.type === 'round_assessed') {
    liveRounds.value = [...liveRounds.value, event.round_record]
  } else if (event.type === 'scoring_done') {
    liveScoring.value = event.scoring
  } else if (event.type === 'warning') {
    ElMessage.warning(event.message)
  } else if (event.type === 'final') {
    // 终局不就地 patch：实时态一次性换成完整态会触发 Vue runtime #15（右栏停在空态）。
    // 这里只暂存状态，等后端随之而来的 saved 事件给出存档路径后整页跳转重建。
    finalState.value = { ...(event.state || {}) }
    running.value = false
    stopClock()
  } else if (event.type === 'saved') {
    const id = event.run_id || runIdFromPath(event.path)
    controller = null
    streamError.value = ''
    if (id) {
      cacheLocalRun(id)
      router.replace('/meeting/' + encodeURIComponent(id))
      return
    }
    if (finalState.value) result.value = { ...finalState.value, facts: finalState.value.facts || {} }
  } else if (event.type === 'save_failed') {
    streamError.value = '会议已结束，但存档失败：' + (event.message || '未知原因')
    ElMessage.warning(streamError.value)
    controller = null
    if (finalState.value) result.value = { ...finalState.value, facts: finalState.value.facts || {} }
  } else if (event.type === 'error') {
    streamError.value = event.message || '会议运行中出现未知错误'
    ElMessage.error(`会议出错：${streamError.value}`)
    running.value = false
    controller = null
    stopClock()
  }
}

function runIdFromPath(path) {
  if (!path) return ''
  const seg = String(path).split(/[\\/]/).filter(Boolean)
  return seg.length ? seg[seg.length - 1] : ''
}

// 会议存档成功后顺手留一份浏览器本地副本，服务器存档被清理后仍可离线查看。
function cacheLocalRun(id) {
  const fallback = finalState.value ? {
    config: result.value?.config || calibrationSource.value || {},
    agents: result.value?.agents || agents.value || [],
    metrics: finalState.value.rounds || [],
    transcript: finalState.value.turns || [],
    usage: finalState.value.usage || {},
    facts: finalState.value.facts || {},
    report: finalState.value.report || '',
  } : null
  fetchRun(id)
    .then((data) => {
      if (data) saveLocalRun(id, data)
      else if (fallback) saveLocalRun(id, fallback)
    })
    .catch(() => {
      if (fallback) saveLocalRun(id, fallback)
    })
}

function goFixSetup() {
  controller?.abort()
  controller = null
  running.value = false
  stopClock()
  streamError.value = ''
  router.push('/setup')
}

function applyLoadedRun(data) {
  const rounds = data.metrics || []
  result.value = {
    config: data.config || {},
    agents: data.agents || [],
    rounds,
    report: data.report || '',
    usage: data.usage || {},
    facts: data.facts || {},
  }
  activeTab.value = 'speeches'
  activeFrame.value = null
  flashSpeechId.value = ''
}

function startStream(payload) {
  running.value = true
  startedAt.value = Date.now()
  nowTs.value = Date.now()
  result.value = null
  streamError.value = ''
  localMode.value = false
  livePayload.value = payload && typeof payload === 'object' ? payload : null
  calibrationOpen.value = false
  liveRounds.value = []
  liveTurns.value = {}
  liveScoring.value = null
  liveMode.value = null
  liveStage.value = null
  finalState.value = null
  activeTab.value = 'speeches'
  activeFrame.value = null
  clockTimer = setInterval(() => { nowTs.value = Date.now() }, 1000)
  controller = streamMeeting(payload, {
    onEvent: handleEvent,
    onError: (err) => {
      streamError.value = err?.message || '网络连接失败'
      ElMessage.error(`连接失败：${streamError.value}`)
      running.value = false
      controller = null
      stopClock()
    },
  })
}

async function loadRun(runId) {
  loadingHistory.value = true
  livePayload.value = null
  calibrationOpen.value = false
  localMode.value = false
  streamError.value = ''
  try {
    const data = await fetchRun(runId)
    applyLoadedRun(data)
  } catch (err) {
    // 服务器存档不可用：尝试当前浏览器的本地副本（离线只读）。
    const local = getLocalRun(runId)
    if (local) {
      applyLoadedRun(local)
      localMode.value = true
      ElMessage.info('服务器存档不可用，已加载当前离线副本')
    } else {
      streamError.value = `加载存档失败：${err?.message || '未知错误'}`
      ElMessage.error(streamError.value)
    }
  } finally {
    loadingHistory.value = false
  }
}

// 运行中把页面滚到最新发言已由对战舞台的「实时跟随」承担；这里只负责清理旧状态。
watch(liveTurns, () => {
  if (!running.value) return
})

onMounted(async () => {
  const payload = sessionStorage.getItem('meeting_payload')
  if (payload) {
    sessionStorage.removeItem('meeting_payload')
    try {
      startStream(JSON.parse(payload))
    } catch (_) {
      ElMessage.error('会议参数解析失败，请重新发起')
    }
    return
  }
  if (route.params.runId) loadRun(route.params.runId)
})

onUnmounted(() => {
  controller?.abort()
  if (flashTimer) clearTimeout(flashTimer)
  if (clockTimer) clearInterval(clockTimer)
})
</script>

<style scoped>
.meeting-page {
  max-width: 1440px;
  margin: 0 auto;
  padding: 16px 24px 40px;
}

/* ---------- 头部 ---------- */
.meeting-head {
  display: flex;
  align-items: flex-start;
  gap: 24px;
  padding: 14px 18px;
  margin-bottom: 14px;
}

.head-main { min-width: 0; flex: 1; }
.head-tags { display: flex; gap: 6px; margin-bottom: 6px; flex-wrap: wrap; }
.topic {
  font-size: 18px;
  line-height: 1.4;
  margin-bottom: 6px;
  overflow-wrap: anywhere;
}
.head-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--df-text-secondary);
}
.meta-dot { color: var(--df-text-muted); }

.head-kpi { display: flex; align-items: center; gap: 16px; flex: none; }
.kpi { text-align: right; }
.kpi-label { font-size: 10.5px; color: var(--df-text-muted); margin-bottom: 2px; }
.kpi-value { font-size: 14px; font-weight: 600; color: var(--df-text); white-space: nowrap; }
.kpi-strike-value { color: var(--df-cyan); }

/* ---------- 错误提示 / 本地副本 ---------- */
.error-banner {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  margin: -2px 0 12px;
  padding: 11px 14px;
  border: 1px solid var(--df-danger-border);
  border-left: 3px solid var(--df-danger);
  border-radius: var(--df-radius-sm);
  background: var(--df-danger-soft);
}
.error-copy { min-width: 0; flex: 1 1 auto; }
.error-title { margin-bottom: 3px; font-size: 12.5px; font-weight: 700; color: var(--df-danger-ink); }
.error-text { margin: 0; font-size: 12px; line-height: 1.6; color: #FDA4AF; overflow-wrap: anywhere; }
.error-actions { flex: none; display: flex; gap: 6px; flex-wrap: wrap; }
.local-mode-hint {
  margin: -2px 0 12px;
  padding: 6px 11px;
  border: 1px solid var(--df-warning-border);
  border-radius: var(--df-radius-sm);
  background: var(--df-warning-soft);
  color: var(--df-warning-ink);
  font-size: 11.5px;
  line-height: 1.5;
}
.local-tag { border-color: var(--df-warning-border); background: var(--df-warning-soft); color: var(--df-warning-ink); }

/* ---------- 校准条件微条 ---------- */
.calibration-strip {
  margin: -2px 0 12px;
  border: 1px solid var(--df-border);
  border-radius: var(--df-radius-sm);
  background: var(--df-surface);
  overflow: hidden;
}
.calibration-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 12px;
  border: 0;
  background: var(--df-surface-subtle);
  color: var(--df-text-secondary);
  font-family: var(--df-font);
  font-size: 11.5px;
  text-align: left;
  cursor: pointer;
  transition: background 0.15s ease;
}
.calibration-toggle:hover { background: var(--df-surface-raised); }
.cal-mini-label {
  flex: none;
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--df-primary);
}
.cal-count {
  flex: none;
  font-family: var(--df-mono);
  font-size: 10.5px;
  color: var(--df-text-muted);
}
.cal-preview {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--df-text-secondary);
}
.cal-action { flex: none; font-size: 11px; color: var(--df-primary); }
.calibration-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 9px 12px 10px;
  border-top: 1px solid var(--df-border);
  background: var(--df-surface);
}
.cal-block { display: flex; align-items: flex-start; gap: 8px; }
.cal-block-label {
  flex: none;
  width: 54px;
  padding-top: 2px;
  font-size: 10.5px;
  font-weight: 600;
  color: var(--df-text-muted);
}
.cal-chips { display: flex; flex-wrap: wrap; gap: 5px; min-width: 0; }
.cal-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  max-width: 100%;
  padding: 2px 8px;
  border: 1px solid var(--df-border);
  border-radius: 6px;
  background: var(--df-surface-subtle);
  color: var(--df-text-secondary);
  font-size: 11px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.cal-side { flex: none; color: var(--df-cyan); font-weight: 600; }

.cal-index {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  background: var(--df-primary-soft);
  color: var(--df-cyan);
  font-family: var(--df-mono);
  font-size: 9.5px;
}
.cal-text { overflow-wrap: anywhere; }

/* ---------- 主体布局 ---------- */
.meeting-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}

/* ---------- 人类指挥官 + 终局护栏 ---------- */
.command-deck {
  display: grid;
  grid-template-columns: minmax(0, 1.12fr) minmax(0, 0.88fr);
  gap: 12px;
  align-items: start;
}

.command-card {
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 12px 14px;
  min-width: 0;
}

.command-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.command-title-wrap {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.deck-kicker {
  font-size: 9px;
  line-height: 1.4;
  letter-spacing: 0.2em;
  color: var(--df-text-dim);
}

.deck-title {
  font-size: 13.5px;
  font-weight: 700;
  color: var(--df-text-strong);
}

.command-speaker {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px 7px;
  font-size: 11.5px;
  color: var(--df-text-secondary);
}

.command-speaker b {
  font-size: 12px;
  color: var(--df-text-strong);
}

.speaker-dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.command-role {
  color: var(--df-text-muted);
  font-size: 11px;
}

.skill-badge {
  display: inline-flex;
  align-items: center;
  padding: 1px 7px;
  border: 1px solid var(--df-border);
  border-radius: 999px;
  font-size: 10px;
  line-height: 1.6;
  white-space: nowrap;
}

.skill-amber { border-color: rgba(245, 158, 11, 0.4); background: var(--df-amber-soft); color: #FCD34D; }
.skill-crimson { border-color: rgba(244, 63, 94, 0.4); background: var(--df-crimson-soft); color: #FDA4AF; }
.skill-emerald { border-color: rgba(16, 185, 129, 0.4); background: var(--df-emerald-soft); color: #6EE7B7; }
.skill-cyan { border-color: var(--df-primary-border); background: var(--df-cyan-soft); color: var(--df-cyan); }
.skill-violet { border-color: rgba(168, 85, 247, 0.4); background: var(--df-violet-soft); color: #D8B4FE; }

.command-stance {
  margin-left: auto;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 11px;
  color: var(--df-text-soft);
}

.command-quote {
  margin: 0;
  padding: 9px 11px;
  border: 1px solid var(--df-border);
  border-left: 3px solid var(--df-cyan);
  border-radius: 8px;
  background: rgba(11, 17, 32, 0.72);
  color: var(--df-text-soft);
  font-size: 12.5px;
  line-height: 1.7;
  overflow-wrap: anywhere;
  display: -webkit-box;
  -webkit-line-clamp: 4;
  line-clamp: 4;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.command-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  font-size: 10.5px;
  color: var(--df-text-dim);
}

.command-delta { font-weight: 700; }
.command-delta.delta-up { color: #34D399; }
.command-delta.delta-down { color: #FB7185; }
.command-delta.delta-flat { color: var(--df-text-muted); }

.command-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: auto;
}

.command-actions .df-btn { height: 26px; padding: 0 9px; font-size: 11px; }

.command-empty {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
}

.guardrail-card { min-width: 0; }

.guardrail-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 14px 12px;
}

.guardrail-headline {
  margin: 0;
  font-size: 12px;
  line-height: 1.65;
  color: var(--df-text-secondary);
}

.guardrail-details summary {
  cursor: pointer;
  font-size: 11px;
  color: var(--df-cyan);
}

.guardrail-details summary:focus-visible {
  outline: 2px solid var(--df-cyan);
  outline-offset: 2px;
}

.guardrail-details[open] summary { margin-bottom: 4px; }

.guardrail-reasons {
  margin: 0;
  padding-left: 16px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 11px;
  line-height: 1.6;
  color: var(--df-text-muted);
}

.guardrail-block {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.guardrail-label {
  font-size: 10px;
  letter-spacing: 0.14em;
  color: var(--df-text-dim);
}

.guardrail-list {
  margin: 0;
  padding-left: 15px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--df-text-soft);
}

.guardrail-dissent {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
}

.guardrail-dissent-label {
  width: 100%;
  font-size: 10px;
  letter-spacing: 0.12em;
  color: var(--df-text-dim);
}

.dissent-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 7px;
  border: 1px solid var(--df-border);
  border-radius: 6px;
  background: var(--df-surface-subtle);
  color: var(--df-text-secondary);
  font-family: inherit;
  font-size: 10.5px;
  line-height: 1.5;
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease, color 0.15s ease;
}

.dissent-chip:hover {
  border-color: var(--df-primary-border);
  background: var(--df-primary-soft);
  color: var(--df-text);
}

.dissent-name { color: var(--df-text-strong); }
.dissent-id { color: var(--df-cyan); font-size: 9.5px; }

.guardrail-empty {
  margin: 0;
  font-size: 12px;
  line-height: 1.65;
}

/* ---------- 发言流 / 轮次评估 ---------- */
.round-block { margin-bottom: 18px; }
.round-block:last-child { margin-bottom: 0; }

.round-divider { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }
.round-chip {
  font-size: 11px;
  font-weight: 600;
  color: var(--df-text-secondary);
  background: var(--df-surface);
  border: 1px solid var(--df-border);
  border-radius: 999px;
  padding: 2px 10px;
  font-family: var(--df-mono);
  white-space: nowrap;
}
.round-line { flex: 1; height: 1px; background: var(--df-border); }
.round-status { font-size: 10.5px; height: 20px; }

.round-assess {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  padding: 6px 10px;
  border-radius: 7px;
  background: var(--df-surface-subtle);
  border: 1px solid var(--df-border);
  font-size: 11px;
  color: var(--df-text-secondary);
}
.assess-item b { color: var(--df-text); font-weight: 600; }

.panel-body { padding: 10px 12px 12px; }

/* ---------- 本次对话 Token 计量 ---------- */
.token-tab { padding-top: 2px; }
.token-card {
  margin: 0;
  padding-bottom: 12px;
  box-shadow: none;
}
.token-total-row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 16px;
  padding: 12px 14px 12px;
}
.token-total-main {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 6px;
}
.token-total-label { font-size: 12px; color: var(--df-text-secondary); }
.token-total-value {
  font-size: 24px;
  line-height: 1.15;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: var(--df-text);
}
.token-total-unit { font-size: 11.5px; color: var(--df-text-muted); }
.token-total-sub {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 14px;
  font-size: 11.5px;
  color: var(--df-text-secondary);
}
.token-total-sub b { color: var(--df-text); font-weight: 600; }
.token-empty {
  margin: 0;
  padding: 2px 14px 8px;
  font-size: 12px;
  line-height: 1.65;
}
.token-section-title {
  padding: 2px 14px 6px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--df-text-secondary);
}
.token-table-wrap {
  padding: 0 14px 8px;
  overflow-x: auto;
}
.token-table { min-width: 440px; }
.token-table th, .token-table td { padding: 6px 8px; }
.token-table .num-cell { text-align: right; white-space: nowrap; }
.token-role-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 6px;
  border-radius: 50%;
  vertical-align: 1px;
}
.token-breakdown { padding: 0 14px; }
.token-break-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding: 6px 0;
  border-bottom: 1px dashed var(--df-border);
  font-size: 12px;
  color: var(--df-text-secondary);
}
.token-break-row:last-child { border-bottom: 0; }
.token-break-row b { color: var(--df-text); font-weight: 600; white-space: nowrap; }
.token-note {
  margin: 8px 14px 0;
  font-size: 11px;
  line-height: 1.65;
}

/* ---------- 结构化输出 / 存档 ---------- */
.archive-card { margin-top: 0; }
.outputs { min-width: 0; }
.outputs-hint { font-size: 10.5px; }
.outputs-tabs { padding: 0 14px 12px; }
.outputs-tabs :deep(.el-tabs__header) { margin-bottom: 10px; }
.tab-hint {
  margin: 0 0 12px;
  font-size: 11.5px;
  line-height: 1.65;
  color: var(--df-text-muted);
}
.tab-hint b { color: var(--df-cyan); font-weight: 600; }
.tab-empty { font-size: 12px; color: var(--df-text-muted); padding: 6px 0 10px; }

.proposal-list { margin-bottom: 16px; }
.proposal-item {
  border: 1px solid var(--df-border);
  border-radius: 8px;
  padding: 8px 10px;
  margin-bottom: 8px;
  background: var(--df-surface-subtle);
}
.proposal-head { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.proposal-round { font-size: 10.5px; color: var(--df-text-muted); }
.proposal-name { font-size: 12px; font-weight: 600; }
.proposal-text { margin: 0; font-size: 12.5px; line-height: 1.65; color: var(--df-text-secondary); }

.final-stance { margin-top: 4px; }

.data-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.data-table th {
  text-align: left;
  font-weight: 500;
  color: var(--df-text-muted);
  font-size: 11px;
  padding: 6px 8px;
  border-bottom: 1px solid var(--df-border);
}
.data-table td { padding: 7px 8px; border-bottom: 1px solid var(--df-border); color: var(--df-text-secondary); }
.data-table tr:last-child td { border-bottom: 0; }
.cell-std { color: var(--df-text-muted); font-size: 10.5px; margin-left: 2px; }

.scoring-head {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 12px;
  margin-bottom: 8px;
}
.scoring-note {
  margin: 10px 0 0;
  font-size: 11.5px;
  line-height: 1.65;
  color: var(--df-text-secondary);
  padding: 8px 10px;
  border-radius: 7px;
  background: var(--df-surface-subtle);
  border: 1px solid var(--df-border);
}
.scoring-note.warn { background: var(--df-warning-soft); border-color: var(--df-warning-border); color: var(--df-warning-ink); }

.report-body { max-height: 620px; overflow-y: auto; font-size: 12.5px; line-height: 1.75; }
.report-body :deep(h1) { font-size: 16px; margin: 12px 0 8px; }
.report-body :deep(h2) { font-size: 14px; margin: 14px 0 6px; }
.report-body :deep(h3) { font-size: 13px; margin: 10px 0 4px; }
.report-body :deep(table) { border-collapse: collapse; font-size: 11.5px; margin: 8px 0; }
.report-body :deep(th), .report-body :deep(td) { border: 1px solid var(--df-border); padding: 5px 8px; }
.report-body :deep(code) { font-family: var(--df-mono); font-size: 11px; background: var(--df-surface-subtle); padding: 1px 4px; border-radius: 4px; }

.appendix-hint { margin: 0 0 10px; font-size: 11.5px; color: var(--df-text-muted); line-height: 1.6; }
.appendix-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 7px 10px;
  margin-bottom: 5px;
  border: 1px solid var(--df-border);
  border-radius: 7px;
  background: var(--df-surface);
  font-size: 11.5px;
  color: var(--df-text-secondary);
  cursor: pointer;
  text-align: left;
}
.appendix-row:hover { border-color: var(--df-pulse-border); background: var(--df-pulse); }
.appendix-id { font-size: 10.5px; color: var(--df-primary); }
.appendix-round { color: var(--df-text-muted); font-size: 10.5px; }
.appendix-name { color: var(--df-text); font-weight: 500; }
.appendix-jump { margin-left: auto; font-size: 10.5px; color: var(--df-text-muted); }

/* ---------- 战报图表 ---------- */
.charts-tab {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.charts-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 12px;
  align-items: start;
}
.chart-panel { min-width: 0; box-shadow: none; }

/* ---------- 空态 ---------- */
.loading-hint { padding: 40px; text-align: center; color: var(--df-text-muted); font-size: 13px; }
.empty-state { padding: 48px 24px; text-align: center; }
.empty-title { font-size: 16px; font-weight: 700; margin-bottom: 8px; }
.empty-text { font-size: 12.5px; color: var(--df-text-secondary); margin: 0 0 16px; }

@media (max-width: 1024px) {
  .meeting-head { flex-direction: column; }
  .head-kpi {
    width: 100%;
    justify-content: flex-start;
    flex-wrap: wrap;
    gap: 10px 22px;
  }
  .kpi { text-align: left; }
  .command-deck { grid-template-columns: minmax(0, 1fr); }
  .charts-grid { grid-template-columns: minmax(0, 1fr); }
}

@media (max-width: 640px) {
  .meeting-page { padding: 12px 12px 28px; }
  .error-banner { flex-direction: column; gap: 8px; }
  .calibration-toggle { flex-wrap: wrap; gap: 5px 10px; }
  .cal-preview { flex-basis: 100%; order: 5; white-space: normal; }
  .cal-block { flex-direction: column; gap: 4px; }
  .cal-block-label { width: auto; padding-top: 0; }
  .head-kpi {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 7px 10px;
    align-items: start;
  }
  .head-kpi .df-btn { width: 100%; }
  .kpi-label { font-size: 10px; }
  .kpi-value { font-size: 13px; }
  .meeting-body { gap: 10px; }
  .command-card { padding: 10px; gap: 8px; }
  .command-stance { margin-left: 0; flex-basis: 100%; }
  .guardrail-body { padding: 9px 10px 10px; }
  .outputs-tabs { padding: 0 8px 10px; }
  .outputs-tabs :deep(.el-tabs__item) { font-size: 12px; padding: 0 8px; }
  .tab-hint { font-size: 11px; }
  .token-total-row { align-items: flex-start; padding: 9px 10px 8px; }
  .token-total-value { font-size: 21px; }
  .token-total-sub { flex-direction: column; align-items: flex-start; gap: 2px; }
  .token-break-row { font-size: 11.5px; }
  .token-section-title { padding: 2px 10px 6px; }
  .token-table-wrap { padding: 0 8px 8px; }
  .token-table { min-width: 0; font-size: 11px; }
  .token-table th, .token-table td { padding: 5px 4px; }
  .token-table th { font-size: 10.5px; white-space: nowrap; }
  .token-role-dot { margin-right: 4px; }
  .guardrail-list { font-size: 11px; }
  .guardrail-headline { font-size: 11.5px; }
}
</style>
