<template>
  <div class="setup">
    <header class="page-head">
      <div class="page-head-row">
        <div class="page-head-main">
          <div class="page-eyebrow">新建会议</div>
          <h1 class="page-title">让一场会，说清一件事</h1>
          <p class="page-lede">
            写清论题与可选方案，设好参会角色；系统会跑完整场讨论，输出共识走势、立场分布和可溯源的决策裁定。
          </p>
        </div>
        <div class="page-head-actions">
          <span v-if="draftRestored" class="draft-hint">已恢复当前标签页草稿</span>
          <button type="button" class="reset-btn" @click="startFromScratch">
            ↺ 从头开始（清空表单）
          </button>
        </div>
      </div>
    </header>

    <div class="grid">
      <section class="col-main">
        <div class="panel main-panel">
          <!-- L0：额外快捷填充 -->
          <div class="quick-bar">
            <span class="quick-label">快速示例</span>
            <span class="quick-sub">场景</span>
            <el-select
              v-model="scenarioId"
              size="small"
              class="quick-select"
              clearable
              placeholder="套用典型场景"
              @change="applyScenario"
            >
              <el-option v-for="s in scenarios" :key="s.id" :label="s.name" :value="s.id" />
            </el-select>
            <span class="quick-sub">议题</span>
            <el-select
              v-model="presetIdx"
              size="small"
              class="quick-select"
              clearable
              :loading="loading"
              :placeholder="loading ? '加载中…' : '选择预设议题'"
              :disabled="loading || !!loadError"
              @change="applyPreset"
            >
              <el-option v-for="(p, i) in presets" :key="i" :label="p.name" :value="i" />
            </el-select>
            <span class="quick-tip">可选，一键填入示例，不影响手动编辑</span>
          </div>
          <p v-if="currentScenario" class="quick-note" :title="currentScenario.summary">
            已套用场景「{{ currentScenario.name }}」：{{ currentScenario.summary }}
          </p>
          <div v-if="loadError" class="load-error">
            配置加载失败：{{ loadError }}
            <el-button size="small" link @click="loadMeta">重新加载</el-button>
          </div>

          <!-- L1：核心论题与 AI 补全 -->
          <section class="hero">
            <div class="hero-head">
              <label class="hero-label" for="topic-input">核心论题</label>
              <span class="hero-req">必填</span>
              <span class="hero-note">AI 会补全背景、方案、角色、论点与边界，全部可继续改</span>
            </div>
            <el-input
              id="topic-input"
              v-model="form.topic"
              type="textarea"
              :rows="3"
              class="hero-input"
              placeholder="先写一句话想法，例如「要不要跟进降价」，再点 AI 智能补全"
            />
            <div class="hero-actions">
              <div class="hero-extra">
                <label class="extra-label">
                  额外偏好 / 约束
                  <span class="optional-tag">可选</span>
                </label>
                <el-input
                  v-model="extraRequirements"
                  size="small"
                  clearable
                  :disabled="expanding"
                  placeholder="例如：更关注现金流安全，必须包含风控或合规视角"
                />
              </div>
              <button
                type="button"
                class="expand-primary"
                :disabled="expanding || loading"
                @click="expandStructuredTopic"
              >
                <span v-if="expanding" class="btn-spinner" aria-hidden="true"></span>
                {{ expanding ? '智能补全中…' : '✦ AI 智能补全' }}
              </button>
            </div>
            <div
              v-if="expandNote"
              class="result-bar"
              :class="`tone-${expandTone}`"
              role="status"
              aria-live="polite"
            >
              <div class="result-main">
                <span class="result-status">{{ expandStatusLabel }}</span>
                <span v-if="expandStats" class="result-stats">
                  <span>角色 <b>{{ expandStats.participants }}</b></span>
                  <span>方案 <b>{{ expandStats.options }}</b></span>
                  <span>核心论点 <b>{{ expandStats.key_arguments }}</b></span>
                  <span>边界 <b>{{ expandStats.boundaries }}</b></span>
                </span>
              </div>
              <p class="result-note">{{ expandNote }}</p>
            </div>
          </section>

          <!-- L2：参与智能体 -->
          <section class="setup-section">
            <div class="section-head">
              <div class="section-heading">
                <span class="section-title">参与智能体</span>
                <span class="section-sub">内置角色 + 自定义 / AI 角色</span>
              </div>
              <div class="section-actions">
                <button
                  type="button"
                  class="local-role-btn"
                  :aria-expanded="favoritesOpen"
                  @click="favoritesOpen = !favoritesOpen"
                >
                  从我的本地角色导入
                  <span class="mini-count">{{ favoriteAgents.length }}</span>
                </button>
                <span class="field-count">{{ form.agent_ids.length }} / {{ maxAgents }}</span>
              </div>
            </div>
            <div v-if="favoritesOpen" class="favorites-panel">
              <div v-if="!favoriteAgents.length" class="favorites-empty">
                还没有收藏的角色。在角色卡片上点「☆ 收藏到本地」即可跨场次复用。
              </div>
              <div v-else class="favorite-list">
                <div v-for="fav in favoriteAgents" :key="fav.name" class="favorite-row">
                  <div class="favorite-main">
                    <span class="favorite-name">{{ fav.name }}</span>
                    <span v-if="fav.role" class="favorite-role">{{ fav.role }}</span>
                  </div>
                  <button type="button" class="fav-import" @click="importFavorite(fav)">导入</button>
                  <button type="button" class="fav-del" @click="removeFavorite(fav.name)">删除</button>
                </div>
              </div>
              <p class="favorites-tip">收藏只保存在当前浏览器本地，不会上传服务器，也不会影响其他访客。</p>
            </div>
            <el-select
              v-model="builtinAgentIds"
              multiple
              filterable
              collapse-tags
              collapse-tags-tooltip
              :max-collapse-tags="3"
              placeholder="从内置角色库选择（可多选）"
              style="width: 100%"
            >
              <el-option
                v-for="a in builtinAgents"
                :key="a.id"
                :label="a.stance ? a.label + ' · ' + a.stance : a.label"
                :value="a.id"
              />
            </el-select>
            <p class="field-hint">名称留空的卡片不会提交；改名会同步更新参会引用。</p>
            <div v-if="customAgents.length" class="participant-list">
              <div
                v-for="(agent, idx) in customAgents"
                :key="agent._key"
                class="participant-card"
                :style="{ '--c': getRoleColor(agent.name || agent._key) }"
              >
                <div class="participant-head">
                  <span class="role-card-dot"></span>
                  <el-input
                    class="participant-name-input"
                    :model-value="agent.name"
                    size="small"
                    placeholder="角色名称"
                    aria-label="角色名称"
                    @update:model-value="(val) => renameCustomAgent(agent, val)"
                  />
                  <span v-if="agent._source === 'ai'" class="ai-badge">✦ AI 生成</span>
                  <button
                    type="button"
                    class="fav-btn"
                    :class="{ on: isFavorite(agent) }"
                    :title="isFavorite(agent) ? '从本地角色收藏移除' : '收藏到本地角色库，跨场次复用'"
                    @click="toggleFavorite(agent)"
                  >
                    {{ isFavorite(agent) ? '★ 已收藏' : '☆ 收藏到本地' }}
                  </button>
                  <button
                    type="button"
                    class="custom-del"
                    title="删除该角色"
                    @click="removeCustomAgent(idx)"
                  >
                    删除
                  </button>
                </div>
                <label class="mini-field participant-role-field">
                  <span>身份 / 职责</span>
                  <el-input
                    v-model="agent.role"
                    :ref="(el) => setAgentTextareaRef(el, agent._key + ':role')"
                    type="textarea"
                    :autosize="{ minRows: 1, maxRows: 3 }"
                    resize="none"
                    size="small"
                    placeholder="一句话职责与利益位置，如 下沉渠道与账期"
                    aria-label="身份 / 职责"
                  />
                </label>
                <div class="stance-line">
                  <span class="stance-label">初始立场</span>
                  <el-input
                    v-model="agent.stance"
                    size="small"
                    placeholder="开场倾向，如「先试点三个月，再决定是否放量」"
                  />
                </div>
                <div class="participant-grid">
                  <label class="mini-field">
                    <span>人设与关注重点</span>
                    <el-input
                      v-model="agent.persona"
                      :ref="(el) => setAgentTextareaRef(el, agent._key + ':persona')"
                      type="textarea"
                      :autosize="{ minRows: 2, maxRows: 8 }"
                      resize="none"
                      size="small"
                      placeholder="性格、利益位置与关注点：他会怎么反驳别人"
                    />
                  </label>
                  <label class="mini-field">
                    <span>职责边界</span>
                    <el-input
                      v-model="agent.mandate"
                      :ref="(el) => setAgentTextareaRef(el, agent._key + ':mandate')"
                      type="textarea"
                      :autosize="{ minRows: 2, maxRows: 8 }"
                      resize="none"
                      size="small"
                      placeholder="能拍板什么、对什么负责、不替谁做决定"
                    />
                  </label>
                </div>
              </div>
            </div>
            <p v-else class="empty-inline">还没有自定义参会角色。可用 AI 智能补全生成一组，或手动添加。</p>
            <div class="add-row">
              <button type="button" class="add-btn" @click="addCustomAgent()">＋ 添加角色</button>
              <span class="add-hint">角色卡片可自由增删改</span>
            </div>
          </section>

          <!-- L2：背景与可选方案 -->
          <section class="setup-section">
            <div class="section-head">
              <div class="section-heading">
                <span class="section-title">背景与可选方案</span>
                <span class="section-sub">背景 2 行精简；方案是讨论取值域</span>
              </div>
            </div>
            <div class="field">
              <label class="field-label">背景</label>
              <el-input
                v-model="form.context"
                type="textarea"
                :autosize="{ minRows: 2, maxRows: 4 }"
                resize="none"
                placeholder="已知约束、数据、先前结论（可空）"
              />
            </div>
            <div class="field">
              <label class="field-label">
                可选方案
                <span class="field-count">{{ parsedOptions.length }} 项</span>
              </label>
              <el-input
                v-model="optionsText"
                type="textarea"
                :autosize="{ minRows: 3, maxRows: 6 }"
                resize="none"
                placeholder="每行一个方案，至少两个"
              />
              <p class="field-hint">模型只能在这些方案里选，不会自己发明新方案。</p>
            </div>
          </section>

          <!-- L3：校准条件 -->
          <section class="setup-section calibration-section">
            <div class="section-head">
              <div class="section-heading">
                <span class="section-title">校准条件</span>
                <span class="section-sub">核心焦点与讨论边界 · 可留空</span>
              </div>
            </div>
            <div class="cal-field">
              <div class="cal-head">
                <label class="field-label">
                  核心论点
                  <span class="field-count">{{ keyArguments.length }} 条</span>
                </label>
                <span class="cal-hint">视角 / 阵营 + 最值得被回应的论点</span>
              </div>
              <div v-if="keyArguments.length" class="compact-list">
                <div v-for="(item, idx) in keyArguments" :key="item._key" class="arg-row">
                  <span class="row-index">{{ idx + 1 }}</span>
                  <el-input
                    v-model="item.side"
                    size="small"
                    class="side-input"
                    placeholder="阵营标签"
                  />
                  <el-input
                    v-model="item.point"
                    type="textarea"
                    :autosize="{ minRows: 1, maxRows: 3 }"
                    resize="none"
                    size="small"
                    class="arg-point-input"
                    placeholder="核心论点 / 争议焦点"
                  />
                  <button
                    type="button"
                    class="row-del"
                    title="删除这条核心论点"
                    @click="removeKeyArgument(idx)"
                  >
                    删除
                  </button>
                </div>
              </div>
              <p v-else class="empty-inline">暂未填写核心论点（可留空）。</p>
              <div class="add-row">
                <button type="button" class="add-btn add-btn-quiet" @click="addKeyArgument">
                  ＋ 添加核心论点
                </button>
              </div>
            </div>

            <div class="cal-field">
              <div class="cal-head">
                <label class="field-label">
                  讨论边界
                  <span class="field-count">{{ boundaries.length }} 条</span>
                </label>
                <span class="cal-hint">前提、预算、合规红线等可执行约束</span>
              </div>
              <div v-if="boundaries.length" class="compact-list">
                <div v-for="(item, idx) in boundaries" :key="item._key" class="boundary-row">
                  <span class="row-index">{{ idx + 1 }}</span>
                  <el-input
                    v-model="item.text"
                    type="textarea"
                    :autosize="{ minRows: 1, maxRows: 2 }"
                    resize="none"
                    size="small"
                    placeholder="如：预算不超过 500 万 / 不裁员"
                  />
                  <button
                    type="button"
                    class="row-del"
                    title="删除这条边界"
                    @click="removeBoundary(idx)"
                  >
                    删除
                  </button>
                </div>
              </div>
              <p v-else class="empty-inline">暂未填写讨论边界（可留空）。</p>
              <div class="add-row">
                <button type="button" class="add-btn add-btn-quiet" @click="addBoundary">
                  ＋ 添加边界
                </button>
              </div>
            </div>
          </section>

          <!-- L3：高级评估与立场设置（默认折叠） -->
          <div class="advanced-wrap">
            <button
              type="button"
              class="advanced-toggle"
              :aria-expanded="advancedOpen"
              @click="advancedOpen = !advancedOpen"
            >
              <span class="adv-title-wrap">
                <span class="adv-title">高级评估与立场设置</span>
                <span class="optional-tag">可选</span>
              </span>
              <span class="adv-summary">{{ stanceSummary }} · {{ criteriaSummary }}</span>
              <span class="adv-chevron" :class="{ open: advancedOpen }" aria-hidden="true">⌄</span>
            </button>
            <div v-show="advancedOpen" class="advanced-body">
              <div class="field">
                <label class="field-label">
                  细化立场选项
                  <span class="field-count">{{ stanceLabelList.length }} 项</span>
                </label>
                <el-input
                  v-model="stanceLabelsText"
                  type="textarea"
                  :autosize="{ minRows: 3, maxRows: 6 }"
                  resize="none"
                  placeholder="每行一个立场（3–5 个），例如：全面跟进 / 小幅跟进 / 不跟进 / 转非价格竞争"
                />
                <p class="field-hint">留空则用通用四档（强烈支持 / 有条件支持 / 观望 / 反对）。</p>
              </div>
              <div class="field advanced-field-last">
                <label class="field-label">评价准则</label>
                <el-select
                  v-model="form.criteria"
                  style="width: 100%"
                  clearable
                  placeholder="不做多准则评估"
                >
                  <el-option v-for="c in criteriaSets" :key="c.id" :label="c.name" :value="c.id" />
                </el-select>
                <p v-if="currentCriteria" class="field-hint">
                  {{ currentCriteria.description }}
                  <span class="hint-em">{{ criteriaWeights }}</span>
                </p>
                <p v-else class="field-hint">
                  开启后，会议结束每个角色会按同一套准则给所有方案打分（S4）；不开启则跳过评分。
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section class="col-side">
        <div class="launch-card panel">
          <div class="launch-head">
            <span class="launch-eyebrow">S5 发起会议</span>
            <span class="launch-tag">会前校准已完成</span>
          </div>
          <button type="button" class="launch-btn" :disabled="!valid" @click="startMeeting">
            <span>确认并启动决策</span>
            <span class="launch-arrow" aria-hidden="true">→</span>
          </button>
          <p class="launch-note" :class="{ warning: !valid }">
            {{ valid ? launchSummary : validationHint }}
          </p>
          <div v-if="valid && (keyArgumentCount || boundaryCount)" class="launch-calib">
            <span v-if="keyArgumentCount" class="launch-calib-item">
              核心焦点 {{ keyArgumentCount }} 条
            </span>
            <span v-if="boundaryCount" class="launch-calib-item">
              讨论边界 {{ boundaryCount }} 条
            </span>
          </div>
        </div>

        <div class="panel params-panel">
          <div class="panel-head">
            <span class="panel-title">会议参数</span>
            <span class="panel-note">S3 讨论收敛</span>
          </div>
          <div class="field">
            <label class="field-label">收敛模式</label>
            <div class="mode-list">
              <label
                v-for="mode in modes"
                :key="mode.id"
                class="mode-card"
                :class="{ active: form.mode === mode.id }"
              >
                <input
                  type="radio"
                  name="meeting-mode"
                  :value="mode.id"
                  :checked="form.mode === mode.id"
                  @change="form.mode = mode.id; onModeChange()"
                />
                <span class="mode-main">
                  <span class="mode-label">{{ mode.label }}</span>
                  <span class="mode-desc">{{ mode.description }}</span>
                </span>
              </label>
            </div>
          </div>
          <div class="field">
            <label class="field-label">议程模板</label>
            <el-select
              v-model="form.agenda"
              style="width: 100%"
              clearable
              placeholder="按轮自由推进（无阶段）"
              @change="onAgendaChange"
            >
              <el-option v-for="a in agendas" :key="a.id" :label="a.name" :value="a.id" />
            </el-select>
            <p v-if="currentAgenda" class="field-hint">
              {{ agendaStages }}。{{ currentAgenda.description }}
            </p>
            <p v-else class="field-hint">
              不选则按默认节奏逐轮推进，直到收敛、停滞或达到轮数上限。
            </p>
          </div>

          <div class="param-grid">
            <div class="param-cell">
              <label class="field-label">
                最大轮数
                <span class="field-count">{{ form.max_rounds }}</span>
              </label>
              <el-slider v-model="form.max_rounds" :min="1" :max="20" :show-input="false" />
            </div>
            <div class="param-cell">
              <label class="field-label">
                发言温度
                <span class="field-count">{{ Number(form.temperature).toFixed(2) }}</span>
              </label>
              <el-slider v-model="form.temperature" :min="0" :max="1" :step="0.05" :show-input="false" />
            </div>
            <div class="param-cell">
              <label class="field-label">
                共识阈值
                <span class="field-count">{{ Number(form.consensus_threshold).toFixed(2) }}</span>
              </label>
              <el-slider
                v-model="form.consensus_threshold"
                :min="0.5"
                :max="0.99"
                :step="0.01"
                :show-input="false"
              />
            </div>
            <div class="param-cell">
              <label class="field-label">
                裁判采样
                <span class="field-count">{{ form.judge_samples }} 次</span>
              </label>
              <el-slider v-model="form.judge_samples" :min="1" :max="9" :step="1" :show-input="false" />
            </div>
          </div>
          <p class="param-tip">共识阈值与裁判采样为低频高阶调参；每轮多采几次取均值，读数更稳。</p>
          <div class="field feedback-field">
            <label class="field-label">群体分布反馈</label>
            <el-radio-group v-model="form.feedback">
              <el-radio value="distribution">显示匿名分布</el-radio>
              <el-radio value="none">不显示</el-radio>
            </el-radio-group>
            <p class="field-hint">显示分布会加速收敛但也放大从众；关闭后更接近独立判断。</p>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { expandStructuredTopicApi, fetchMeta } from '../api'
import { getRoleColor } from '../utils/roleColor'
import {
  clearSetupDraft,
  deleteFavoriteAgent,
  listFavoriteAgents,
  loadSetupDraft,
  saveFavoriteAgent,
  saveSetupDraft,
} from '../utils/clientStorage'

const router = useRouter()
const presets = ref([])
const agents = ref({})
const scenarios = ref([])
const modes = ref([])
const agendas = ref([])
const criteriaSets = ref([])
const scenarioId = ref('')
// 默认不套用任何预设：新访客 / 新标签页打开时是一片空白，从自己的内容开始。
const presetIdx = ref(null)
const loading = ref(true)
const loadError = ref('')
const maxAgents = ref(10)

// 自定义 / AI 角色草稿：_key 做 v-for 的稳定 key，提交时去掉下划线字段。
// 角色名是前端引用自定义角色的唯一句柄（custom-name:<name>），
// 改名时必须同步维护 form.agent_ids，否则提交会报「未知角色」或角色失配。
const customAgents = ref([])
const expanding = ref(false)
const expandNote = ref('')
const expandTone = ref('ok')
const expandRejected = ref(false)
const expandStats = ref(null)
const extraRequirements = ref('')
const keyArguments = ref([])
const boundaries = ref([])
const advancedOpen = ref(false)
const favoriteAgents = ref([])
const favoritesOpen = ref(false)
const draftRestored = ref(false)
let metaDefaults = null
let draftReady = false
let draftTimer = null
let customSeq = 0
let dynamicSeq = 0

// AI 补全是一批角色整体替换：此时 el-input 的 autosize watcher 可能来不及
// 按新内容重算 textarea 高度，表现为 persona/mandate 停在 2 行被裁剪。
// 因此在状态更新后的下一帧显式调用暴露的 resizeTextarea()，保证完整展开。
const agentTextareaRefs = new Map()
function setAgentTextareaRef(el, key) {
  if (el) agentTextareaRefs.set(key, el)
  else agentTextareaRefs.delete(key)
}
async function resizeAgentTextareas() {
  await nextTick()
  for (const el of agentTextareaRefs.values()) el?.resizeTextarea?.()
  await nextTick()
  for (const el of agentTextareaRefs.values()) el?.resizeTextarea?.()
}
// 窗口宽度变化会改变卡片内两栏文本域的换行数，autosize 只在输入时重算，
// 不随容器宽度变化；这里监听 resize 后重新量一次，避免窄屏下文字被切半行。
let agentResizeTimer = null
function scheduleAgentResize() {
  if (agentResizeTimer) clearTimeout(agentResizeTimer)
  agentResizeTimer = setTimeout(() => {
    agentResizeTimer = null
    resizeAgentTextareas()
  }, 80)
}

const form = reactive({
  topic: '',
  context: '',
  options: [],
  agent_ids: [],
  mode: 'delphi',
  agenda: '',
  criteria: '',
  max_rounds: 8,
  temperature: 0.7,
  feedback: 'distribution',
  consensus_threshold: 0.78,
  judge_samples: 3,
})

const optionsText = ref('')
// 细化立场选项：界面只让用户写标签，id 由这里保序生成（已存在的标签保留后端给过的 id），
// 这样图表配色和报告措辞在前端/后端/存档之间是同一套顺序。
const stanceLabelsText = ref('')
const knownStanceOptions = ref([])

function nextDynamicKey(prefix) {
  dynamicSeq += 1
  return `${prefix}${dynamicSeq}`
}

function blankCustomAgent(patch = {}) {
  customSeq += 1
  return {
    _key: `c${customSeq}`,
    _source: 'manual',
    name: '',
    role: '',
    stance: '',
    persona: '',
    mandate: '',
    ...patch,
  }
}

function customRefOf(name) {
  return `custom-name:${String(name || '').trim()}`
}

function isCustomRef(id) {
  return String(id).startsWith('custom-name:')
}

function trimText(value) {
  return String(value ?? '').trim()
}

const stanceLabelList = computed(() =>
  stanceLabelsText.value.split('\n').map((s) => s.trim()).filter(Boolean),
)

const stanceOptionsPayload = computed(() => {
  const byLabel = new Map(knownStanceOptions.value.map((item) => [item.label, item.id]))
  return stanceLabelList.value.map((label, idx) => ({
    id: byLabel.get(label) || `stance_${idx + 1}`,
    label,
  }))
})

function setStanceOptions(list) {
  knownStanceOptions.value = Array.isArray(list) ? list : []
  stanceLabelsText.value = knownStanceOptions.value.map((item) => item.label).join('\n')
}

// 内置角色下拉只负责内置角色；自定义 / AI 角色是下方卡片，始终作为参会者管理。
const builtinAgents = computed(() => Object.values(agents.value))

const builtinAgentIds = computed({
  get() {
    return form.agent_ids.filter((id) => !isCustomRef(id))
  },
  set(ids) {
    const unique = [...new Set((ids || []).filter((id) => !isCustomRef(id)))]
    const customRefs = form.agent_ids.filter(isCustomRef)
    // 自定义卡片（含尚未命名的）也占名额，提前截断，避免提交时才被后端拒绝。
    const allowed = Math.max(0, maxAgents.value - customAgents.value.length)
    let next = unique
    if (next.length > allowed) {
      ElMessage.warning(`一场会议最多 ${maxAgents.value} 个角色`)
      next = next.slice(0, allowed)
    }
    form.agent_ids = [...next, ...customRefs]
  },
})

const currentScenario = computed(() => scenarios.value.find((s) => s.id === scenarioId.value) || null)

const currentMode = computed(() => modes.value.find((m) => m.id === form.mode) || null)
const currentAgenda = computed(() => agendas.value.find((a) => a.id === form.agenda) || null)
const currentCriteria = computed(() => criteriaSets.value.find((c) => c.id === form.criteria) || null)

const agendaStages = computed(() => {
  const a = currentAgenda.value
  if (!a) return ''
  const chain = (a.stages || []).map((s) => `${s.name}（${s.rounds} 轮）`).join(' → ')
  return `阶段：${chain}，共 ${a.total_rounds} 轮`
})

// 权重直接摊开写，读者不用点进去才知道哪条准则更重。
const criteriaWeights = computed(() => {
  const c = currentCriteria.value
  if (!c) return ''
  return (c.criteria || [])
    .map((x) => `${x.name} ${Math.round((x.normalized_weight || 0) * 100)}%`)
    .join(' · ')
})

function modeLabel(id) {
  return modes.value.find((m) => m.id === id)?.label || id
}
function agendaLabel(id) {
  const a = agendas.value.find((x) => x.id === id)
  return a ? ` + ${a.name}` : ''
}
function criteriaLabel(id) {
  const c = criteriaSets.value.find((x) => x.id === id)
  return c ? ` + ${c.name}` : ''
}

const parsedOptions = computed(() =>
  optionsText.value.split('\n').map((s) => s.trim()).filter(Boolean),
)

const valid = computed(() => Boolean(
  form.topic.trim()
  && parsedOptions.value.length >= 2
  && form.agent_ids.length >= 2
  && form.agent_ids.length <= maxAgents.value,
))

const validationHint = computed(() => {
  if (!form.topic.trim()) return '需要填写议题'
  if (parsedOptions.value.length < 2) return '至少需要两个方案'
  if (form.agent_ids.length < 2) return '至少需要两个角色'
  if (form.agent_ids.length > maxAgents.value) return `一场会议最多 ${maxAgents.value} 个角色`
  return '需要议题、至少两个方案、至少两个角色'
})

const launchSummary = computed(() => {
  const parts = [
    `${form.agent_ids.length} 位角色`,
    modeLabel(form.mode),
    currentAgenda.value ? `${currentAgenda.value.total_rounds} 轮议程` : `最多 ${form.max_rounds} 轮`,
    currentCriteria.value ? `${currentCriteria.value.name}评估` : '不做准则评估',
  ]
  return parts.join(' · ')
})

// 补全结果摘要条：只展示成功/兜底生成的结果，更换预设或重新补全前清空。
const expandStatusLabel = computed(() => {
  if (expandTone.value === 'ok') return '✓ 补全完成'
  if (expandTone.value === 'warn') return '⚠ 兜底结果'
  if (expandTone.value === 'error') {
    if (expandRejected.value) {
      return expandNote.value.includes('系统已拦截')
        ? '输入已被安全拦截 · 未补全'
        : '数据含义不明 · 未补全'
    }
    return '✕ 补全失败'
  }
  return ''
})

const stanceSummary = computed(() => {
  const count = stanceLabelList.value.length
  return count ? `立场 ${count} 档` : '立场：通用四档'
})

const criteriaSummary = computed(() => (
  currentCriteria.value ? `准则：${currentCriteria.value.name}` : '准则：未启用'
))

// 与最终 payload 使用同一套过滤规则，右侧摘要与实际提交一致。
const keyArgumentCount = computed(() => keyArguments.value.filter(
  (item) => trimText(item.side) && trimText(item.point),
).length)

const boundaryCount = computed(() => boundaries.value
  .map((item) => trimText(item.text))
  .filter(Boolean)
  .length)

// ---- 自定义 / AI 角色编辑 ----

function addCustomAgent(patch = {}) {
  const reserved = form.agent_ids.length
    + customAgents.value.filter((a) => !trimText(a.name)).length
  if (reserved >= maxAgents.value) {
    ElMessage.warning(`一场会议最多 ${maxAgents.value} 个角色`)
    return null
  }
  const agent = blankCustomAgent(patch)
  customAgents.value.push(agent)
  const name = trimText(agent.name)
  if (name) {
    const ref = customRefOf(name)
    if (!form.agent_ids.includes(ref)) form.agent_ids.push(ref)
  }
  return agent
}

function removeCustomAgent(idx) {
  const [removed] = customAgents.value.splice(idx, 1)
  if (!removed) return
  const name = trimText(removed.name)
  if (!name) return
  const ref = customRefOf(name)
  // 只有同名角色都不存在时才移除引用，避免同名卡片误伤另一个。
  if (!customAgents.value.some((a) => customRefOf(a.name) === ref)) {
    form.agent_ids = form.agent_ids.filter((id) => id !== ref)
  }
}

// 改名是这里最敏感的一步：先摘掉旧名字引用，再挂上新名字引用。
// 名称清空时暂时取消该角色的参会引用；重新填名后会自动恢复参会。
function renameCustomAgent(agent, rawValue) {
  const nextRaw = String(rawValue ?? '')
  const prevName = trimText(agent.name)
  const nextName = trimText(nextRaw)
  agent.name = nextRaw
  if (prevName === nextName) return

  const prevRef = prevName ? customRefOf(prevName) : ''
  const nextRef = nextName ? customRefOf(nextName) : ''
  const idx = prevRef ? form.agent_ids.indexOf(prevRef) : -1

  if (idx !== -1) {
    if (nextRef && !form.agent_ids.includes(nextRef)) {
      form.agent_ids.splice(idx, 1, nextRef)
    } else {
      form.agent_ids.splice(idx, 1)
    }
    return
  }
  if (!nextRef) return
  if (form.agent_ids.length >= maxAgents.value) {
    ElMessage.warning(`一场会议最多 ${maxAgents.value} 个角色`)
    return
  }
  if (!form.agent_ids.includes(nextRef)) form.agent_ids.push(nextRef)
}

// ---- 核心论点 / 讨论边界 ----

function addKeyArgument() {
  keyArguments.value.push({ _key: nextDynamicKey('k'), side: '', point: '' })
}

function removeKeyArgument(idx) {
  keyArguments.value.splice(idx, 1)
}

function addBoundary() {
  boundaries.value.push({ _key: nextDynamicKey('b'), text: '' })
}

function removeBoundary(idx) {
  boundaries.value.splice(idx, 1)
}

function applyScenario(id) {
  const s = scenarios.value.find((x) => x.id === id)
  if (!s) return
  form.topic = s.topic
  form.context = s.context
  optionsText.value = s.options.join('\n')
  setStanceOptions(s.stance_options || [])
  form.mode = s.mode
  form.agenda = s.agenda || ''
  form.criteria = s.criteria || ''
  form.agent_ids = [...s.agents]
  form.max_rounds = s.max_rounds
  form.feedback = s.feedback
  presetIdx.value = null
  // 模板同时设定了角色：清掉上一组自定义 / AI 角色和结构化字段，避免残留引用。
  customAgents.value = []
  keyArguments.value = []
  boundaries.value = []
  expandNote.value = ''
  expandTone.value = 'ok'
  expandStats.value = null
}

// 选了带阶段的议程，轮数至少要够走完阶段，否则最后两个阶段永远进不去。
function onAgendaChange() {
  const a = currentAgenda.value
  if (a && a.total_rounds && form.max_rounds < a.total_rounds) {
    form.max_rounds = a.total_rounds
  }
}

function onModeChange() {
  const m = currentMode.value
  if (m?.single_round) form.max_rounds = 1
  if (form.mode === 'vote') form.feedback = 'none'
}

function applyPreset() {
  const p = presets.value[presetIdx.value]
  if (!p) return
  form.topic = p.topic
  form.context = p.context
  optionsText.value = p.options.join('\n')
  setStanceOptions(p.stance_options || [])
  keyArguments.value = []
  boundaries.value = []
  expandNote.value = ''
  expandTone.value = 'ok'
  expandStats.value = null
}

function defaultFormSnapshot() {
  const dc = metaDefaults?.default_config || {}
  const num = (value, fallback) => (Number.isFinite(Number(value)) ? Number(value) : fallback)
  return {
    topic: '',
    context: '',
    options: [],
    agent_ids: [...(metaDefaults?.default_agent_ids || [])],
    mode: metaDefaults?.default_mode || 'delphi',
    agenda: '',
    criteria: '',
    max_rounds: num(dc.max_rounds, 8),
    temperature: num(dc.temperature, 0.7),
    feedback: dc.feedback || 'distribution',
    consensus_threshold: num(dc.consensus_threshold, 0.78),
    judge_samples: num(dc.judge_samples, 3),
  }
}

function buildDraft() {
  return {
    version: 1,
    savedAt: new Date().toISOString(),
    form: {
      ...form,
      options: [...form.options],
      agent_ids: [...form.agent_ids],
    },
    optionsText: optionsText.value,
    stanceLabelsText: stanceLabelsText.value,
    knownStanceOptions: knownStanceOptions.value.map((item) => ({ ...item })),
    customAgents: customAgents.value.map((agent) => ({
      _source: agent._source === 'ai' ? 'ai' : 'manual',
      name: agent.name,
      role: agent.role,
      stance: agent.stance,
      persona: agent.persona,
      mandate: agent.mandate,
    })),
    keyArguments: keyArguments.value.map((item) => ({ side: item.side, point: item.point })),
    boundaries: boundaries.value.map((item) => ({ text: item.text })),
    extraRequirements: extraRequirements.value,
    expandNote: expandNote.value,
    expandTone: expandTone.value,
    expandRejected: expandRejected.value,
    expandStats: expandStats.value ? { ...expandStats.value } : null,
    advancedOpen: advancedOpen.value,
    presetIdx: presetIdx.value,
    scenarioId: scenarioId.value,
  }
}

function applyDraft(draft) {
  if (!draft || typeof draft !== 'object') return false
  const src = draft.form && typeof draft.form === 'object' ? draft.form : {}
  if (typeof src.topic === 'string') form.topic = src.topic
  if (typeof src.context === 'string') form.context = src.context
  if (Array.isArray(src.options)) form.options = src.options.filter((x) => typeof x === 'string')
  if (Array.isArray(src.agent_ids)) form.agent_ids = src.agent_ids.filter((x) => typeof x === 'string')
  if (typeof src.mode === 'string' && src.mode) form.mode = src.mode
  if (typeof src.agenda === 'string') form.agenda = src.agenda
  if (typeof src.criteria === 'string') form.criteria = src.criteria
  if (Number.isFinite(Number(src.max_rounds))) form.max_rounds = Number(src.max_rounds)
  if (Number.isFinite(Number(src.temperature))) form.temperature = Number(src.temperature)
  if (typeof src.feedback === 'string') form.feedback = src.feedback
  if (Number.isFinite(Number(src.consensus_threshold))) form.consensus_threshold = Number(src.consensus_threshold)
  if (Number.isFinite(Number(src.judge_samples))) form.judge_samples = Number(src.judge_samples)

  if (typeof draft.optionsText === 'string') optionsText.value = draft.optionsText
  if (Array.isArray(draft.knownStanceOptions)) {
    knownStanceOptions.value = draft.knownStanceOptions
      .filter((item) => item && item.label)
      .map((item, idx) => ({ id: String(item.id || `stance_${idx + 1}`), label: String(item.label) }))
  }
  if (typeof draft.stanceLabelsText === 'string') stanceLabelsText.value = draft.stanceLabelsText
  else if (knownStanceOptions.value.length) {
    stanceLabelsText.value = knownStanceOptions.value.map((item) => item.label).join('\n')
  }

  customAgents.value = (Array.isArray(draft.customAgents) ? draft.customAgents : [])
    .filter((agent) => agent && typeof agent === 'object')
    .map((agent) => blankCustomAgent({
      _source: agent._source === 'ai' ? 'ai' : 'manual',
      name: String(agent.name ?? ''),
      role: String(agent.role ?? ''),
      stance: String(agent.stance ?? ''),
      persona: String(agent.persona ?? ''),
      mandate: String(agent.mandate ?? ''),
    }))
  keyArguments.value = (Array.isArray(draft.keyArguments) ? draft.keyArguments : [])
    .filter((item) => item && typeof item === 'object')
    .map((item) => ({
      _key: nextDynamicKey('k'),
      side: String(item.side ?? ''),
      point: String(item.point ?? ''),
    }))
  boundaries.value = (Array.isArray(draft.boundaries) ? draft.boundaries : [])
    .filter((item) => item && typeof item === 'object')
    .map((item) => ({ _key: nextDynamicKey('b'), text: String(item.text ?? '') }))

  if (typeof draft.extraRequirements === 'string') extraRequirements.value = draft.extraRequirements
  if (typeof draft.expandNote === 'string') expandNote.value = draft.expandNote
  if (['ok', 'warn', 'error'].includes(draft.expandTone)) expandTone.value = draft.expandTone
  expandRejected.value = draft.expandRejected === true
  expandStats.value = draft.expandStats && typeof draft.expandStats === 'object'
    ? { ...draft.expandStats }
    : null
  advancedOpen.value = draft.advancedOpen === true
  presetIdx.value = Number.isInteger(draft.presetIdx) ? draft.presetIdx : null
  scenarioId.value = typeof draft.scenarioId === 'string' ? draft.scenarioId : ''
  draftRestored.value = true
  return true
}

function scheduleDraftSave() {
  if (!draftReady || loading.value) return
  if (draftTimer) clearTimeout(draftTimer)
  draftTimer = setTimeout(() => {
    draftTimer = null
    saveSetupDraft(buildDraft())
  }, 250)
}

function startFromScratch() {
  if (draftTimer) {
    clearTimeout(draftTimer)
    draftTimer = null
  }
  clearSetupDraft()
  draftRestored.value = false
  if (metaDefaults) {
    Object.assign(form, defaultFormSnapshot())
  } else {
    Object.assign(form, {
      topic: '',
      context: '',
      options: [],
      agent_ids: [],
      mode: 'delphi',
      agenda: '',
      criteria: '',
      max_rounds: 8,
      temperature: 0.7,
      feedback: 'distribution',
      consensus_threshold: 0.78,
      judge_samples: 3,
    })
  }
  optionsText.value = ''
  stanceLabelsText.value = ''
  knownStanceOptions.value = []
  customAgents.value = []
  keyArguments.value = []
  boundaries.value = []
  extraRequirements.value = ''
  expandNote.value = ''
  expandTone.value = 'ok'
  expandRejected.value = false
  expandStats.value = null
  advancedOpen.value = false
  presetIdx.value = null
  scenarioId.value = ''
  favoritesOpen.value = false
  ElMessage.info('已清空表单，从头开始')
}

function isFavorite(agent) {
  const name = trimText(agent?.name)
  return Boolean(name) && favoriteAgents.value.some((fav) => fav.name === name)
}

function toggleFavorite(agent) {
  const name = trimText(agent?.name)
  if (!name) {
    ElMessage.warning('先给角色起名，再收藏')
    return
  }
  if (isFavorite(agent)) {
    deleteFavoriteAgent(name)
    favoriteAgents.value = listFavoriteAgents()
    ElMessage.info(`已取消收藏「${name}」`)
    return
  }
  if (!saveFavoriteAgent(agent)) {
    ElMessage.warning('本地收藏写入失败，请检查浏览器存储空间')
    return
  }
  favoriteAgents.value = listFavoriteAgents()
  ElMessage.success(`已收藏角色「${name}」，可在「从我的本地角色导入」中复用`)
}

function importFavorite(fav) {
  if (customAgents.value.some((agent) => trimText(agent.name) === fav.name)) {
    ElMessage.info(`角色「${fav.name}」已在当前表单中`)
    return
  }
  const agent = addCustomAgent({
    _source: 'favorite',
    name: fav.name,
    role: fav.role,
    stance: fav.stance,
    persona: fav.persona,
    mandate: fav.mandate,
  })
  if (agent) {
    resizeAgentTextareas()
    ElMessage.success(`已导入角色「${fav.name}」`)
  }
}

function removeFavorite(name) {
  deleteFavoriteAgent(name)
  favoriteAgents.value = listFavoriteAgents()
}

async function loadMeta() {
  loading.value = true
  loadError.value = ''
  draftReady = false
  try {
    const meta = await fetchMeta()
    presets.value = meta.presets || []
    agents.value = meta.agents || {}
    scenarios.value = meta.scenarios || []
    modes.value = meta.modes || []
    agendas.value = meta.agendas || []
    criteriaSets.value = meta.criteria_sets || []
    maxAgents.value = Number(meta.limits?.max_agents) || 10
    metaDefaults = {
      default_agent_ids: [...(meta.default_agent_ids || [])],
      default_mode: meta.default_mode || 'delphi',
      default_config: { ...(meta.default_config || {}) },
    }
    // 新会议页空白起步：只加载会议默认参数，不再自动套用第一个预设议题。
    Object.assign(form, defaultFormSnapshot())
    optionsText.value = ''
    stanceLabelsText.value = ''
    knownStanceOptions.value = []
    customAgents.value = []
    keyArguments.value = []
    boundaries.value = []
    extraRequirements.value = ''
    expandNote.value = ''
    expandTone.value = 'ok'
    expandRejected.value = false
    expandStats.value = null
    advancedOpen.value = false
    presetIdx.value = null
    scenarioId.value = ''
    draftRestored.value = false
  } catch (err) {
    loadError.value = err?.message || '未知错误'
  } finally {
    // 草稿只存在当前标签页的 sessionStorage：刷新可恢复，新开标签页/新访客保持空白。
    const draft = loadSetupDraft()
    if (draft) applyDraft(draft)
    loading.value = false
    draftReady = true
  }
}

onMounted(() => {
  favoriteAgents.value = listFavoriteAgents()
  loadMeta()
  window.addEventListener('resize', scheduleAgentResize)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', scheduleAgentResize)
  if (agentResizeTimer) clearTimeout(agentResizeTimer)
  if (draftTimer) clearTimeout(draftTimer)
  if (draftReady && !loading.value) saveSetupDraft(buildDraft())
})

watch(
  [
    form,
    optionsText,
    stanceLabelsText,
    knownStanceOptions,
    customAgents,
    keyArguments,
    boundaries,
    extraRequirements,
    expandNote,
    expandTone,
    expandRejected,
    expandStats,
    advancedOpen,
    presetIdx,
    scenarioId,
  ],
  () => scheduleDraftSave(),
  { deep: true },
)

// 提交前把「名字引用」和卡片重新对齐：内置 id 保留，所有已命名的自定义角色都参会。
// 正常情况下改名处理器已经实时同步，这里再做一次兜底，确保 payload 绝不含旧名字。
function reconcileAgentIds() {
  const builtin = [...new Set(form.agent_ids.filter((id) => !isCustomRef(id)))]
  const custom = customAgents.value
    .map((a) => trimText(a.name))
    .filter(Boolean)
    .map((name) => customRefOf(name))
  form.agent_ids = [...new Set([...builtin, ...custom])]
}

function existingCustomAgents() {
  return customAgents.value
    .filter((a) => trimText(a.name))
    .map((a) => ({
      name: trimText(a.name),
      role: trimText(a.role),
      stance: trimText(a.stance),
      persona: trimText(a.persona),
      mandate: trimText(a.mandate),
    }))
}

async function expandStructuredTopic() {
  if (expanding.value) return
  const seed = trimText(form.topic)
  if (!seed) {
    ElMessage.warning('先写一句话想法，再点 AI 智能补全')
    return
  }
  expanding.value = true
  expandNote.value = ''
  expandRejected.value = false
  expandStats.value = null
  try {
    const result = await expandStructuredTopicApi(
      seed,
      trimText(extraRequirements.value),
      existingCustomAgents(),
    )

    // 安全拦截 / 含义不明：直接红色拦截，绝不覆盖/清空用户当前表单内容。
    // 后端拒绝原因原样展示；只有「含义不明」才补一句输入建议，安全拦截不误导用户改写。
    if (result?.rejected === true) {
      const reason = trimText(result.reject_reason) || '输入内容含义不明，无法自动补全。'
      const blocked = reason.includes('系统已拦截')
      expandStats.value = null
      expandTone.value = 'error'
      expandRejected.value = true
      expandNote.value = blocked
        ? reason
        : `${reason} 建议输入疑问句或对比项，例如「MC好玩还是迷你好玩」。`
      ElMessage.error(
        blocked ? '输入触发安全拦截，未进行 AI 补全，已保留原输入' : '输入含义不明，未进行 AI 补全，已保留原输入',
      )
      return
    }

    // 以下更新全部放在请求成功之后：失败时用户原输入保持原样。
    if (result.refined_topic) form.topic = trimText(result.refined_topic)
    if (typeof result.background === 'string') form.context = result.background
    if (Array.isArray(result.options)) {
      optionsText.value = result.options.map((o) => trimText(o)).filter(Boolean).join('\n')
    }
    if (Array.isArray(result.stance_options)) setStanceOptions(result.stance_options)

    if (Array.isArray(result.participants)) {
      customAgents.value = result.participants
        .map((p) => blankCustomAgent({
          _source: 'ai',
          name: trimText(p?.name),
          role: trimText(p?.role),
          stance: trimText(p?.stance ?? p?.prior),
          persona: trimText(p?.persona),
          mandate: trimText(p?.mandate),
        }))
        .filter((a) => a.name)
      // AI 补全给出的是完整参会名单，直接替换当前参会引用（含内置角色选择）。
      form.agent_ids = customAgents.value.map((a) => customRefOf(a.name))
    }

    if (Array.isArray(result.key_arguments)) {
      keyArguments.value = result.key_arguments
        .map((item) => ({
          _key: nextDynamicKey('k'),
          side: trimText(item?.side),
          point: trimText(item?.point),
        }))
        .filter((item) => item.side || item.point)
    }
    if (Array.isArray(result.boundaries)) {
      boundaries.value = result.boundaries
        .map((text) => ({ _key: nextDynamicKey('b'), text: trimText(text) }))
        .filter((item) => item.text)
    }

    presetIdx.value = null
    scenarioId.value = ''

    await resizeAgentTextareas()

    expandStats.value = {
      participants: customAgents.value.length,
      options: parsedOptions.value.length,
      key_arguments: keyArguments.value.length,
      boundaries: boundaries.value.length,
    }

    if (result.degraded) {
      expandTone.value = 'warn'
      expandNote.value = `AI 模型暂未连接（${result.degraded_reason || '未知原因'}），已生成兜底方案，可继续微调后启动会议。`
      ElMessage.warning('已生成兜底方案，可继续微调')
    } else {
      expandTone.value = 'ok'
      expandNote.value = '结果已填入下方字段，可继续微调；如无需要也可直接启动会议。'
      ElMessage.success('AI 智能补全完成')
    }
  } catch (err) {
    expandStats.value = null
    expandRejected.value = false
    expandTone.value = 'error'
    expandNote.value = `智能补全失败：${err?.message || '未知错误'}。你原来的输入没有被改动，可直接手动填写发起会议。`
    ElMessage.error('智能补全失败，已保留你的输入')
  } finally {
    expanding.value = false
  }
}

function startMeeting() {
  reconcileAgentIds()
  form.options = parsedOptions.value
  if (!valid.value) {
    ElMessage.warning(validationHint.value)
    return
  }
  const customNames = customAgents.value.map((a) => trimText(a.name)).filter(Boolean)
  if (new Set(customNames).size !== customNames.length) {
    ElMessage.warning('自定义角色名称不能重复')
    return
  }
  const stanceCount = stanceLabelList.value.length
  if (stanceCount && (stanceCount < 3 || stanceCount > 5)) {
    ElMessage.warning('细化立场选项要写 3–5 个（留空则用通用四档）')
    return
  }
  const custom = customAgents.value
    .filter((a) => trimText(a.name))
    .map((a) => ({
      name: trimText(a.name),
      role: trimText(a.role),
      stance: trimText(a.stance),
      // 兼容旧字段：后端 _spec_from_dict 优先读 stance，读不到再读 prior。
      prior: trimText(a.stance),
      persona: trimText(a.persona),
      mandate: trimText(a.mandate),
    }))
  const keyArgumentsPayload = keyArguments.value
    .map((item) => ({
      side: trimText(item.side),
      point: trimText(item.point),
    }))
    .filter((item) => item.side && item.point)
  const boundariesPayload = boundaries.value
    .map((item) => trimText(item.text))
    .filter(Boolean)

  const payload = {
    topic: trimText(form.topic),
    context: trimText(form.context),
    options: form.options,
    stance_options: stanceOptionsPayload.value,
    agent_ids: form.agent_ids,
    custom_agents: custom,
    key_arguments: keyArgumentsPayload,
    boundaries: boundariesPayload,
    mode: form.mode,
    agenda: form.agenda || '',
    criteria: form.criteria || '',
    max_rounds: form.max_rounds,
    temperature: form.temperature,
    feedback: form.feedback,
    consensus_threshold: form.consensus_threshold,
    judge_samples: form.judge_samples,
  }
  sessionStorage.setItem('meeting_payload', JSON.stringify(payload))
  router.push('/meeting')
}
</script>

<style scoped>
.setup {
  max-width: 1120px;
  margin: 0 auto;
  padding: 26px 24px 56px;
}

.page-head { margin-bottom: 18px; }
.page-head-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px 20px;
  flex-wrap: wrap;
}
.page-head-main { min-width: 0; flex: 1 1 420px; }
.page-head-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding-top: 2px;
}
.draft-hint {
  font-size: 10.5px;
  line-height: 1.4;
  color: var(--df-success-ink);
  background: var(--df-success-soft);
  border: 1px solid var(--df-success-border);
  border-radius: 999px;
  padding: 2px 8px;
  white-space: nowrap;
}
.reset-btn {
  flex: none;
  height: 28px;
  padding: 0 10px;
  border: 1px solid var(--df-border-strong);
  border-radius: 7px;
  background: var(--df-surface-subtle);
  color: var(--df-text-secondary);
  font-family: var(--df-font);
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition: border-color 0.15s, color 0.15s, background 0.15s;
}
.reset-btn:hover {
  border-color: var(--df-danger-border);
  color: var(--df-danger-ink);
  background: var(--df-danger-soft);
}
.page-eyebrow {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
  color: var(--df-primary);
  text-transform: uppercase;
  margin-bottom: 6px;
}
.page-title { font-size: 25px; line-height: 1.3; letter-spacing: -0.02em; margin-bottom: 7px; }
.page-lede { margin: 0; max-width: 660px; font-size: 13px; line-height: 1.7; color: var(--df-text-secondary); }

.grid {
  display: grid;
  grid-template-columns: minmax(0, 1.68fr) minmax(300px, 0.92fr);
  gap: 16px;
  align-items: start;
}

.panel {
  background: var(--df-surface);
  border: 1px solid var(--df-border);
  border-radius: var(--df-radius);
  box-shadow: var(--df-shadow);
  padding: 16px 18px;
}
.main-panel { padding: 13px 18px 16px; }

/* ---------- L0 额外快捷填充 ---------- */
.quick-bar {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
  padding: 6px 10px;
  margin: -1px -2px 10px;
  background: var(--df-surface-subtle);
  border: 1px solid var(--df-border);
  border-radius: var(--df-radius-sm);
}
.quick-label {
  flex: none;
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--df-text-muted);
}
.quick-sub { flex: none; margin-left: 2px; font-size: 10px; color: var(--df-text-muted); }
.quick-select { width: 180px; }
.quick-select :deep(.el-select__wrapper) { min-height: 24px; padding: 1px 8px; font-size: 11.5px; }
.quick-tip { margin-left: auto; font-size: 10.5px; color: var(--df-text-muted); white-space: nowrap; }

.quick-note {
  margin: -5px 2px 10px;
  font-size: 11px;
  line-height: 1.5;
  color: var(--df-text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.load-error { margin-top: 6px; font-size: 11.5px; color: var(--df-danger); }

/* ---------- L1 核心论题 Hero 区 ---------- */
.hero {
  border: 1px solid var(--df-primary-border);
  border-radius: 12px;
  background:
    linear-gradient(180deg, rgba(56, 189, 248, 0.08) 0%, rgba(11, 17, 32, 0.4) 42%, rgba(11, 17, 32, 0.85) 100%),
    var(--df-glass-strong);
  padding: 13px 14px 12px;
  margin-bottom: 16px;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.35), 0 0 24px rgba(56, 189, 248, 0.06);
}
.hero-head { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; margin-bottom: 8px; }
.hero-label { font-size: 14px; font-weight: 700; color: var(--df-text); line-height: 1.3; }
.hero-req {
  flex: none;
  padding: 0 7px;
  border: 1px solid var(--df-primary-border);
  border-radius: 999px;
  background: var(--df-primary-soft);
  color: var(--df-primary-ink);
  font-size: 10px;
  font-weight: 500;
  line-height: 17px;
}
.hero-note { margin-left: auto; font-size: 10.5px; line-height: 1.4; color: var(--df-text-muted); }
.hero-input :deep(.el-textarea__inner) {
  padding: 9px 11px;
  border-color: rgba(56, 189, 248, 0.3);
  background: var(--df-surface-subtle);
  font-size: 14.5px;
  line-height: 1.65;
  resize: vertical;
}
.hero-input :deep(.el-textarea__inner:focus) {
  border-color: var(--df-primary);
  background: var(--df-surface);
  box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.14);
}

.hero-actions { display: flex; align-items: flex-end; gap: 12px; margin-top: 9px; flex-wrap: wrap; }
.hero-extra { flex: 1; min-width: 220px; }
.extra-label {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
  font-size: 11px;
  font-weight: 500;
  color: var(--df-text-secondary);
}
.optional-tag {
  font-size: 10px;
  font-weight: 400;
  color: var(--df-text-muted);
  border: 1px solid var(--df-border);
  border-radius: 999px;
  padding: 0 6px;
  line-height: 16px;
}

.expand-primary {
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 36px;
  padding: 0 18px;
  border: 1px solid rgba(56, 189, 248, 0.75);
  border-radius: 8px;
  background: linear-gradient(135deg, var(--df-primary) 0%, var(--df-primary-strong) 100%);
  color: var(--df-text-inverse);
  font-family: var(--df-font);
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.01em;
  white-space: nowrap;
  cursor: pointer;
  box-shadow: 0 3px 8px rgba(0, 0, 0, 0.35), 0 0 14px rgba(56, 189, 248, 0.22);
  transition: background 0.15s ease, box-shadow 0.15s ease;
}
.expand-primary:hover:not(:disabled) { background: linear-gradient(135deg, #7DD3FC 0%, #60A5FA 100%); box-shadow: 0 4px 14px rgba(56, 189, 248, 0.34); }
.expand-primary:disabled {
  background: rgba(56, 189, 248, 0.18);
  border-color: rgba(56, 189, 248, 0.2);
  color: rgba(224, 242, 254, 0.55);
  box-shadow: none;
  cursor: not-allowed;
}

.btn-spinner {
  width: 11px;
  height: 11px;
  border: 1.5px solid currentColor;
  border-right-color: transparent;
  border-radius: 50%;
  animation: setup-spin 0.7s linear infinite;
  flex: none;
}
@keyframes setup-spin { to { transform: rotate(360deg); } }

.result-bar {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-top: 10px;
  padding: 8px 10px;
  border: 1px solid var(--df-border);
  border-radius: 8px;
  background: var(--df-surface-subtle);
}
.result-bar.tone-ok { border-color: var(--df-success-border); background: var(--df-success-soft); }
.result-bar.tone-warn { border-color: var(--df-warning-border); background: var(--df-warning-soft); }
.result-bar.tone-error {
  border-color: var(--df-danger-border);
  border-left: 3px solid var(--df-crimson);
  background: var(--df-danger-soft);
  box-shadow: 0 2px 8px rgba(244, 63, 94, 0.12);
}
.result-main { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.result-status { font-size: 11.5px; font-weight: 600; color: var(--df-text); display: inline-flex; align-items: center; gap: 5px; }
.tone-ok .result-status { color: var(--df-success-ink); }
.tone-warn .result-status { color: var(--df-warning-ink); }
.tone-error .result-status { color: var(--df-danger-ink); }
.tone-error .result-status::before {
  content: '!';
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  background: var(--df-crimson);
  color: #FFF1F2;
  font-size: 10.5px;
  font-weight: 800;
  line-height: 1;
  flex: none;
}
.tone-error .result-note { color: #FECDD3; }
.result-stats { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 11px; color: var(--df-text-secondary); }
.result-stats b { margin-left: 1px; font-family: var(--df-mono); font-weight: 600; color: var(--df-text); }
.result-note { margin: 0; font-size: 11px; line-height: 1.55; color: var(--df-text-secondary); }

/* ---------- L2 / L3 分区 ---------- */
.setup-section { padding-top: 14px; margin-top: 14px; border-top: 1px solid var(--df-border); }
.section-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}
.section-heading { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; min-width: 0; }
.section-title { font-size: 12.5px; font-weight: 700; color: var(--df-text); letter-spacing: 0.01em; }
.section-sub { font-size: 10.5px; line-height: 1.4; color: var(--df-text-muted); }
.section-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.local-role-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 26px;
  padding: 0 9px;
  border: 1px solid var(--df-border-strong);
  border-radius: 7px;
  background: var(--df-surface-subtle);
  color: var(--df-text-secondary);
  font-family: var(--df-font);
  font-size: 10.5px;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
}
.local-role-btn:hover { border-color: var(--df-primary); color: var(--df-primary-ink); background: var(--df-primary-soft); }
.mini-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 15px;
  height: 15px;
  padding: 0 4px;
  border-radius: 999px;
  background: var(--df-primary-soft);
  color: var(--df-primary-ink);
  font-family: var(--df-mono);
  font-size: 9.5px;
  line-height: 1;
}
.favorites-panel {
  margin: 0 0 9px;
  padding: 8px 10px;
  border: 1px dashed var(--df-primary-border);
  border-radius: 8px;
  background: rgba(56, 189, 248, 0.05);
}
.favorites-empty { font-size: 10.5px; line-height: 1.55; color: var(--df-text-muted); }
.favorite-list { display: flex; flex-direction: column; gap: 5px; }
.favorite-row {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 4px 7px;
  border: 1px solid var(--df-border);
  border-radius: 6px;
  background: var(--df-surface);
}
.favorite-main { display: flex; flex-direction: column; gap: 1px; min-width: 0; flex: 1 1 auto; }
.favorite-name { font-size: 11.5px; font-weight: 600; color: var(--df-text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.favorite-role { font-size: 10px; line-height: 1.4; color: var(--df-text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fav-import,
.fav-del {
  flex: none;
  border: 0;
  background: transparent;
  font-family: var(--df-font);
  font-size: 10.5px;
  cursor: pointer;
  padding: 2px 0;
}
.fav-import { color: var(--df-primary); font-weight: 600; }
.fav-import:hover { text-decoration: underline; }
.fav-del { color: var(--df-text-muted); }
.fav-del:hover { color: var(--df-danger); text-decoration: underline; }
.favorites-tip { margin: 6px 0 0; font-size: 10px; line-height: 1.5; color: var(--df-text-muted); }

.field { margin-bottom: 13px; }
.field:last-child { margin-bottom: 2px; }
.setup-section .field:last-child { margin-bottom: 0; }
.field-label {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 5px;
  font-size: 12px;
  font-weight: 600;
  color: var(--df-text);
}
.field-count {
  margin-left: auto;
  font-size: 10.5px;
  font-weight: 500;
  color: var(--df-text-muted);
  font-family: var(--df-mono);
  white-space: nowrap;
}
.field-hint { margin: 5px 0 0; font-size: 11px; line-height: 1.6; color: var(--df-text-muted); }
.hint-em { display: block; margin-top: 2px; color: var(--df-text-secondary); }

/* 参与角色卡片：可逐项编辑的角色工作台 */
.participant-list { display: flex; flex-direction: column; gap: 7px; margin-top: 9px; }
.participant-card {
  border: 1px solid var(--df-border);
  border-left: 3px solid var(--c, var(--df-border-strong));
  border-radius: 8px;
  background: var(--df-surface-subtle);
  padding: 7px 10px 8px;
  min-width: 0;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.03);
}
.participant-head { display: flex; align-items: center; gap: 6px; margin-bottom: 6px; min-width: 0; }
.role-card-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--c, var(--df-text-muted)); flex: none; }
.participant-name-input { flex: 1 1 auto; min-width: 0; }
.participant-role-field { margin-bottom: 6px; }
.participant-role-field :deep(.el-textarea__inner) {
  padding: 3px 8px;
  color: var(--df-text-secondary);
  background: var(--df-surface);
  line-height: 1.45;
}
.participant-name-input :deep(.el-input__wrapper) {
  padding: 0 6px;
  background: transparent;
  box-shadow: 0 0 0 1px transparent inset;
}
.participant-name-input :deep(.el-input__wrapper:hover) { background: var(--df-surface); box-shadow: 0 0 0 1px var(--df-border-strong) inset; }
.participant-name-input :deep(.el-input__wrapper.is-focus) { background: var(--df-surface); box-shadow: 0 0 0 1px var(--df-primary) inset; }
.participant-name-input :deep(.el-input__inner) { font-size: 12.5px; font-weight: 700; color: var(--df-text); }
.ai-badge {
  flex: none;
  padding: 0 6px;
  border: 1px solid var(--df-primary-border);
  border-radius: 999px;
  background: var(--df-primary-soft);
  color: var(--df-primary-ink);
  font-size: 10px;
  font-weight: 500;
  line-height: 17px;
}
.custom-del {
  margin-left: 0;
  flex: none;
  border: 0;
  background: transparent;
  color: var(--df-text-muted);
  font-size: 10.5px;
  cursor: pointer;
  padding: 2px 0;
  font-family: var(--df-font);
}
.custom-del:hover { color: var(--df-danger); text-decoration: underline; }
.fav-btn {
  flex: none;
  border: 0;
  background: transparent;
  color: var(--df-text-muted);
  font-family: var(--df-font);
  font-size: 10.5px;
  cursor: pointer;
  padding: 2px 0;
  white-space: nowrap;
}
.fav-btn:hover { color: var(--df-warning-ink); text-decoration: underline; }
.fav-btn.on { color: var(--df-warning-ink); }

.stance-line {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
  padding: 4px 8px;
  border: 1px solid var(--df-primary-border);
  border-radius: 7px;
  background: rgba(56, 189, 248, 0.06);
}
.stance-label { flex: none; font-size: 10.5px; font-weight: 600; color: var(--df-primary-ink); white-space: nowrap; }
.stance-line :deep(.el-input__wrapper) {
  padding: 1px 8px;
  background: var(--df-surface-subtle);
  box-shadow: 0 0 0 1px var(--df-primary-border) inset;
}
.stance-line :deep(.el-input__wrapper.is-focus) { box-shadow: 0 0 0 1px var(--df-primary) inset; }
.stance-line :deep(.el-input__inner) { font-size: 11.5px; color: var(--df-text); }

.participant-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 10px; }
.mini-field { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.mini-field > span { font-size: 10.5px; color: var(--df-text-muted); line-height: 1.3; }
.mini-field.full { grid-column: 1 / -1; }
.mini-field :deep(.el-textarea__inner) { padding: 4px 8px; font-size: 11.5px; line-height: 1.5; }

.add-row { display: flex; align-items: center; gap: 8px; margin-top: 8px; flex-wrap: wrap; }
.add-btn {
  flex: none;
  height: 28px;
  padding: 0 11px;
  border: 1px dashed var(--df-border-strong);
  border-radius: 7px;
  background: var(--df-surface);
  color: var(--df-text-secondary);
  font-family: var(--df-font);
  font-size: 11.5px;
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease, background 0.15s ease;
}
.add-btn:hover { border-color: var(--df-primary); color: var(--df-primary); background: var(--df-primary-soft); }
.add-btn-quiet { background: transparent; }
.add-hint { font-size: 10.5px; line-height: 1.5; color: var(--df-text-muted); }

/* ---------- L3 核心论点 / 讨论边界 ---------- */
.cal-field + .cal-field { margin-top: 12px; }
.cal-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 6px;
  flex-wrap: wrap;
}
.cal-head .field-label { margin-bottom: 0; }
.cal-hint { font-size: 10.5px; line-height: 1.4; color: var(--df-text-muted); }
.compact-list { display: flex; flex-direction: column; gap: 5px; }
.arg-row {
  display: grid;
  grid-template-columns: 18px minmax(96px, 0.36fr) minmax(0, 1fr) auto;
  gap: 6px;
  align-items: start;
  padding: 4px 6px;
  border: 1px solid var(--df-border);
  border-radius: 7px;
  background: var(--df-surface-subtle);
}
.boundary-row {
  display: grid;
  grid-template-columns: 18px minmax(0, 1fr) auto;
  gap: 6px;
  align-items: start;
  padding: 4px 6px;
  border: 1px solid var(--df-border);
  border-radius: 7px;
  background: var(--df-surface-subtle);
}
.row-index {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--df-primary-soft);
  color: var(--df-primary-ink);
  font-family: var(--df-mono);
  font-size: 9.5px;
  font-weight: 600;
  flex: none;
  margin-top: 3px;
}
.arg-row :deep(.el-input__wrapper),
.boundary-row :deep(.el-input__wrapper) {
  padding: 1px 7px;
  background: var(--df-surface-subtle);
  box-shadow: 0 0 0 1px var(--df-border) inset;
}
.arg-row :deep(.el-input__inner),
.boundary-row :deep(.el-input__inner) { font-size: 11.5px; }
.arg-row :deep(.el-textarea),
.boundary-row :deep(.el-textarea) { min-width: 0; }
.arg-row :deep(.el-textarea__inner),
.boundary-row :deep(.el-textarea__inner) {
  padding: 4px 7px;
  border-radius: 6px;
  background: var(--df-surface-subtle);
  box-shadow: 0 0 0 1px var(--df-border) inset;
  font-family: var(--df-font);
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--df-text);
}
.arg-row :deep(.el-textarea__inner:focus),
.boundary-row :deep(.el-textarea__inner:focus) { box-shadow: 0 0 0 1px var(--df-primary) inset; }
.side-input { min-width: 0; }
.row-del {
  border: 0;
  background: transparent;
  color: var(--df-text-muted);
  font-family: var(--df-font);
  font-size: 10.5px;
  white-space: nowrap;
  cursor: pointer;
  padding: 2px 2px;
  margin-top: 3px;
}
.row-del:hover { color: var(--df-danger); text-decoration: underline; }
.empty-inline { margin: 6px 0 0; font-size: 11px; color: var(--df-text-muted); }

/* ---------- L3 高级评估与立场设置（折叠） ---------- */
.advanced-wrap { margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--df-border); }
.advanced-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border: 1px solid var(--df-border);
  border-radius: 8px;
  background: var(--df-surface-subtle);
  color: var(--df-text);
  font-family: var(--df-font);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s ease;
}
.advanced-toggle:hover { border-color: var(--df-border-strong); }
.adv-title-wrap { flex: none; display: flex; align-items: center; gap: 6px; }
.adv-title { font-size: 11.5px; font-weight: 600; }
.adv-summary {
  margin-left: auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 10.5px;
  color: var(--df-text-muted);
}
.adv-chevron { flex: none; font-size: 14px; line-height: 1; color: var(--df-text-muted); transition: transform 0.15s ease; }
.adv-chevron.open { transform: rotate(180deg); }
.advanced-body { padding: 12px 2px 0; }
.advanced-field-last { margin-bottom: 2px; }

/* ---------- 右侧执行栏 ---------- */
.col-side {
  position: sticky;
  top: 72px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  align-self: start;
}

.launch-card {
  padding: 13px 15px;
  border-color: var(--df-primary-border);
  background:
    linear-gradient(180deg, rgba(56, 189, 248, 0.07) 0%, rgba(11, 17, 32, 0.5) 46%, rgba(11, 17, 32, 0.9) 100%),
    var(--df-glass-strong);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.35), 0 0 26px rgba(56, 189, 248, 0.07);
}
.launch-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; }
.launch-eyebrow { font-family: var(--df-mono); font-size: 10px; font-weight: 600; letter-spacing: 0.05em; color: var(--df-primary); }
.launch-tag { font-size: 10px; color: var(--df-text-muted); }
.launch-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  width: 100%;
  height: 50px;
  border: 1px solid rgba(56, 189, 248, 0.75);
  border-radius: 9px;
  background: linear-gradient(135deg, var(--df-primary) 0%, var(--df-primary-strong) 100%);
  color: var(--df-text-inverse);
  font-family: var(--df-font);
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 0.02em;
  cursor: pointer;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.4), 0 0 22px rgba(56, 189, 248, 0.28);
  transition: transform 0.12s ease, box-shadow 0.15s ease, background 0.15s ease;
}
.launch-btn:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 5px 18px rgba(56, 189, 248, 0.38); }
.launch-btn:active:not(:disabled) { transform: translateY(0); }
.launch-btn:disabled {
  background: rgba(56, 189, 248, 0.18);
  border-color: rgba(56, 189, 248, 0.2);
  color: rgba(224, 242, 254, 0.55);
  box-shadow: none;
  cursor: not-allowed;
}
.launch-arrow { font-family: var(--df-mono); font-weight: 400; font-size: 16px; }
.launch-note { margin: 7px 0 0; text-align: center; font-size: 11px; line-height: 1.5; color: var(--df-text-muted); }
.launch-note.warning { color: var(--df-warning); }
.launch-calib { display: flex; flex-wrap: wrap; justify-content: center; gap: 6px; margin-top: 7px; }
.launch-calib-item {
  padding: 1px 8px;
  border: 1px solid var(--df-primary-border);
  border-radius: 999px;
  background: var(--df-primary-soft);
  color: var(--df-primary-ink);
  font-size: 10px;
  line-height: 17px;
}

.params-panel { padding: 13px 15px 14px; }
.params-panel .panel-head { padding-bottom: 8px; margin-bottom: 11px; border-bottom: 1px solid var(--df-border); display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
.panel-title { font-size: 13px; font-weight: 700; color: var(--df-text); }
.panel-note { font-size: 10px; color: var(--df-text-muted); font-family: var(--df-mono); }
.params-panel .field { margin-bottom: 11px; }
.params-panel .field-label { margin-bottom: 4px; font-size: 11.5px; }

.mode-list { display: flex; flex-direction: column; gap: 5px; }
.mode-card {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 6px 8px;
  border: 1px solid var(--df-border);
  border-radius: 7px;
  background: var(--df-surface);
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease, box-shadow 0.15s ease;
}
.mode-card:hover { border-color: var(--df-border-strong); }
.mode-card.active { border-color: var(--df-primary-border); background: var(--df-primary-soft); box-shadow: inset 0 0 0 1px var(--df-primary-border); }
.mode-card input { margin-top: 2px; accent-color: var(--df-primary); flex: none; }
.mode-main { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.mode-label { font-size: 11.5px; font-weight: 600; color: var(--df-text); line-height: 1.4; }
.mode-desc { font-size: 10.5px; line-height: 1.45; color: var(--df-text-secondary); }

.param-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 7px 14px; margin: 2px 0 6px; }
.param-cell { min-width: 0; }
.param-cell .field-label { margin-bottom: 0; }
.param-cell :deep(.el-slider) { margin: 0 3px; }
.param-tip { margin: 0 0 10px; font-size: 10px; line-height: 1.5; color: var(--df-text-muted); }
.feedback-field { margin-bottom: 0 !important; }
.feedback-field :deep(.el-radio) { margin-right: 12px; height: 24px; }
.feedback-field :deep(.el-radio__label) { padding-left: 6px; font-size: 11.5px; }

/* ---------- 响应式 ---------- */
@media (max-width: 960px) {
  .grid { grid-template-columns: minmax(0, 1fr); }
  .col-side { position: static; }
  .participant-grid { grid-template-columns: 1fr; }
  .quick-tip { display: none; }
}

@media (max-width: 720px) {
  .setup { padding: 18px 12px 36px; }
  .panel { padding: 13px 12px; }
  .main-panel { padding: 12px; }
  .page-title { font-size: 22px; }
  .hero-note { flex-basis: 100%; margin-left: 0; }
  .hero-actions { align-items: stretch; }
  .hero-extra { flex-basis: 100%; min-width: 0; }
  .expand-primary { width: 100%; height: 38px; }
  .quick-select { flex: 1 1 120px; width: auto; min-width: 0; }
  .arg-row { grid-template-columns: 18px minmax(70px, 0.34fr) minmax(0, 1fr) auto; }
  .cal-head { flex-direction: column; gap: 3px; }
  .param-grid { gap: 6px 10px; }
  .result-main { align-items: flex-start; }
  .launch-btn { font-size: 14px; }
}
</style>
