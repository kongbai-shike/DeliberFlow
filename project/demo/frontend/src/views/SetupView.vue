<template>
  <div class="setup">
    <header class="page-head">
      <div class="eyebrow">Setup / 01</div>
      <h1 class="page-title">会议设置</h1>
      <p class="page-lede">
        一次会议由三件事决定：<em>谈什么</em>、<em>谁能看到谁</em>、<em>现在该干什么</em>。
        前两栏是议题与参数，右侧一栏是这场的组织方式预览。
      </p>
    </header>

    <div class="grid">
      <!-- 左：议题与方案 -->
      <section class="col-main">
        <div class="panel">
          <div class="panel-head">
            <span class="panel-title">议题与方案</span>
            <span class="panel-note">S1 问题结构化</span>
          </div>

          <div class="field">
            <label class="field-label">场景模板</label>
            <el-select
              v-model="scenarioId"
              style="width: 100%"
              clearable
              placeholder="直接套用一个典型讨论场景"
              @change="applyScenario"
            >
              <el-option v-for="s in scenarios" :key="s.id" :label="s.name" :value="s.id" />
            </el-select>
            <p class="field-hint" v-if="currentScenario">
              {{ currentScenario.summary }}
              <span class="hint-em">推荐：{{ modeLabel(currentScenario.mode) }}{{ agendaLabel(currentScenario.agenda) }}{{ criteriaLabel(currentScenario.criteria) }}</span>
            </p>
            <p class="field-hint" v-else>
              套用模板会同时设定议题、方案、收敛模式、议程与角色，之后仍可逐项修改。
            </p>
          </div>

          <div class="field">
            <label class="field-label">预设议题</label>
            <el-select
              v-model="presetIdx"
              style="width: 100%"
              :loading="loading"
              :placeholder="loading ? '正在加载…' : '选择一个预设议题'"
              :disabled="loading || !!loadError"
              @change="applyPreset"
            >
              <el-option v-for="(p, i) in presets" :key="i" :label="p.name" :value="i" />
            </el-select>
            <div v-if="loadError" class="load-error">
              配置加载失败：{{ loadError }}
              <el-button size="small" link @click="loadMeta">重新加载</el-button>
            </div>
          </div>

          <div class="field">
            <label class="field-label">
              议题
              <button type="button" class="expand-btn" :disabled="expanding" @click="expandTopic">
                {{ expanding ? '延申中…' : '✦ 帮我延申' }}
              </button>
            </label>
            <el-input v-model="form.topic" type="textarea" :rows="2" placeholder="先写一句话想法，例如「要不要跟进降价」，再点右上角延申" />
            <p class="field-hint">
              延申会把你的一句话补成完整的论题、背景、可选方案和一组会真正吵起来的角色。
              延申结果会覆盖下面的字段，但你可以接着改；延申失败时会退回你写的内容。
            </p>
            <p class="field-hint expand-note" v-if="expandNote">
              {{ expandNote }}
            </p>
          </div>

          <div class="field">
            <label class="field-label">背景</label>
            <el-input v-model="form.context" type="textarea" :rows="3" placeholder="已知约束、数据、先前结论（可空）" />
          </div>

          <div class="field">
            <label class="field-label">
              可选方案
              <span class="field-count">{{ parsedOptions.length }} 项</span>
            </label>
            <el-input v-model="optionsText" type="textarea" :rows="5" placeholder="每行一个方案，至少两个" />
            <p class="field-hint">方案是讨论的取值域：模型只能在这些方案里选，不会自己发明第五个。</p>
          </div>

          <div class="field">
            <label class="field-label">评价准则</label>
            <el-select v-model="form.criteria" style="width: 100%" clearable placeholder="不做多准则评估">
              <el-option
                v-for="c in criteriaSets"
                :key="c.id"
                :label="c.name"
                :value="c.id"
              />
            </el-select>
            <p class="field-hint" v-if="currentCriteria">
              {{ currentCriteria.description }}
              <span class="hint-em">{{ criteriaWeights }}</span>
            </p>
            <p class="field-hint" v-else>
              开启后，会议结束每个角色会按同一套准则给所有方案打分（S4），报告里会并列「讨论结论」和「准则排序」。
            </p>
          </div>

          <div class="field">
            <label class="field-label">
              参与角色
              <span class="field-count">{{ form.agent_ids.length }} / {{ maxAgents }}</span>
            </label>
            <el-select v-model="form.agent_ids" multiple style="width: 100%">
              <el-option
                v-for="agent in allAgents"
                :key="agent.id"
                :label="`${agent.name} · ${agent.role}`"
                :value="agent.id"
              />
            </el-select>
            <p class="field-hint">自定义角色会和内置角色一起出现在这里。</p>
          </div>

          <!-- 自定义角色：用户可以自己加人，也可以让模型延申时生成 -->
          <div class="field">
            <label class="field-label">
              自定义角色
              <button
                type="button"
                class="expand-btn"
                :disabled="customAgents.length >= maxAgents - form.agent_ids.length + customAgents.length"
                @click="addCustomAgent"
              >
                ＋ 加一个人
              </button>
            </label>

            <p class="field-hint" v-if="!customAgents.length">
              内置角色覆盖不到你的行业时，在这里加：例如「县域经销商」「三甲医院信息科主任」。
              至少写名称和职责，其余可留空。
            </p>

            <div class="custom-list">
              <div v-for="(agent, idx) in customAgents" :key="agent._key" class="custom-card">
                <div class="custom-head">
                  <span class="custom-title">{{ agent.name || `自定义角色 ${idx + 1}` }}</span>
                  <button type="button" class="custom-del" @click="removeCustomAgent(idx)">移除</button>
                </div>
                <div class="custom-grid">
                  <el-input v-model="agent.name" size="small" placeholder="名称，如 县域经销商" />
                  <el-input v-model="agent.role" size="small" placeholder="职责，如 下沉渠道与账期" />
                </div>
                <el-input
                  v-model="agent.persona"
                  type="textarea"
                  :rows="2"
                  size="small"
                  placeholder="性格与关注点（可空）：他会怎么反驳别人"
                />
                <el-input
                  v-model="agent.prior"
                  size="small"
                  placeholder="默认倾向（可空），如 倾向先试点再放量"
                />
              </div>
            </div>
          </div>


        </div>
      </section>

      <!-- 右：参数 -->
      <section class="col-side">
        <div class="panel">
          <div class="panel-head">
            <span class="panel-title">会议参数</span>
            <span class="panel-note">S3 讨论收敛</span>
          </div>

          <div class="field">
            <label class="field-label">收敛模式</label>
            <div class="radio-stack">
              <label
                v-for="m in modes"
                :key="m.id"
                class="radio-card"
                :class="{ checked: form.mode === m.id }"
              >
                <input type="radio" :value="m.id" v-model="form.mode" @change="onModeChange" />
                <span class="radio-body">
                  <span class="radio-title">{{ m.label }}</span>
                  <span class="radio-desc">{{ m.hint }}</span>
                </span>
              </label>
            </div>
          </div>

          <div class="field">
            <label class="field-label">议程模板</label>
            <el-select v-model="form.agenda" style="width: 100%" @change="onAgendaChange">
              <el-option label="不分阶段（每轮谈同一件事）" value="" />
              <el-option
                v-for="a in agendas"
                :key="a.id"
                :label="`${a.name} · ${a.total_rounds} 轮`"
                :value="a.id"
              />
            </el-select>
            <p class="field-hint" v-if="currentAgenda">{{ agendaStages }}</p>
            <p class="field-hint" v-else>分阶段会把会议拆成「先发散、再质询、最后收敛」，避免模型第一轮就直接选方案。</p>
          </div>

          <div class="field-row">
            <div class="field compact">
              <label class="field-label">最大轮数</label>
              <el-slider v-model="form.max_rounds" :min="1" :max="20" show-input :show-input-controls="false" />
            </div>
          </div>

          <div class="field-row">
            <div class="field compact">
              <label class="field-label">发言温度</label>
              <el-slider v-model="form.temperature" :min="0" :max="1" :step="0.05" show-input :show-input-controls="false" />
            </div>
          </div>

          <div class="field">
            <label class="field-label">群体分布反馈</label>
            <el-radio-group v-model="form.feedback">
              <el-radio value="distribution">显示匿名分布</el-radio>
              <el-radio value="none">不显示</el-radio>
            </el-radio-group>
            <p class="field-hint">显示分布会让角色看见「大家怎么想」，加速收敛但也放大从众；关闭后更接近独立判断。</p>
          </div>

          <div class="field">
            <label class="field-label">共识阈值</label>
            <el-slider v-model="form.consensus_threshold" :min="0.5" :max="0.99" :step="0.01" show-input :show-input-controls="false" />
          </div>

          <div class="field">
            <label class="field-label">
              裁判采样次数
              <span class="field-count">{{ form.judge_samples }} 次 / 轮</span>
            </label>
            <el-slider v-model="form.judge_samples" :min="1" :max="9" :step="1" show-input :show-input-controls="false" />
            <p class="field-hint">
              观察员的共识打分是整场会议里最大的噪声源。每轮多采几次取均值，
              读数会更稳（标准差按 1/√k 收缩），代价是每轮多 k-1 次裁判调用。
              做对比实验时建议 3 次；只看单场结论用 1 次即可。
            </p>
          </div>
        </div>

        <div class="launch">
          <button class="launch-btn" :disabled="!valid" @click="startMeeting">
            开始会议
            <span class="launch-arrow">→</span>
          </button>
          <p class="launch-note">
            {{ valid ? launchSummary : '需要议题、至少两个方案、至少两个角色' }}
          </p>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { expandTopicApi, fetchMeta } from '../api'

const router = useRouter()
const presets = ref([])
const agents = ref({})
const scenarios = ref([])
const modes = ref([])
const agendas = ref([])
const criteriaSets = ref([])
const scenarioId = ref('')
const presetIdx = ref(0)
const loading = ref(true)
const loadError = ref('')
const maxAgents = ref(8)

// 自定义角色：这里存的是前端草稿（带 _key 做 v-for 的稳定 key），
// 提交时才去掉 _key 传给后端。id 由后端按名字生成，前端不自己造，
// 否则同一场会议前后两次生成 id 不一致，存档就对不上了。
const customAgents = ref([])
const expanding = ref(false)
const expandNote = ref('')
let customSeq = 0

function blankCustomAgent(patch = {}) {
  customSeq += 1
  return {
    _key: `c${customSeq}`,
    name: '',
    role: '',
    persona: '',
    mandate: '',
    prior: '',
    ...patch,
  }
}

function addCustomAgent(patch = {}) {
  if (customAgents.value.length >= maxAgents.value) {
    ElMessage.warning(`一场会议最多 ${maxAgents.value} 个角色`)
    return null
  }
  const agent = blankCustomAgent(patch)
  customAgents.value.push(agent)
  return agent
}

function removeCustomAgent(idx) {
  const [removed] = customAgents.value.splice(idx, 1)
  if (removed) {
    // 角色被删了，勾选列表里也要同步摘掉，否则提交时会报「未知角色」
    form.agent_ids = form.agent_ids.filter((id) => !String(id).startsWith('custom-'))
  }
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

// 内置角色 + 自定义角色一起进下拉框，用户不必记住哪些是自己加的。
// 自定义角色的 value 用 name 而不是 id：id 由后端生成，前端拿不到，
// 提交时后端会按 custom_agents 里的 name 重新对账。
const allAgents = computed(() => [
  ...Object.values(agents.value),
  ...customAgents.value
    .filter((a) => a.name.trim())
    .map((a) => ({
      id: `custom-name:${a.name.trim()}`,
      name: a.name.trim(),
      role: a.role || '自定义职责',
      custom: true,
    })),
])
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

const valid = computed(
  () => form.topic.trim() && parsedOptions.value.length >= 2 && form.agent_ids.length >= 2,
)

// 提交前把「名字引用」和实际勾选对齐：用户可能加了角色却没勾，
// 或者删了角色但勾选里还留着，这两种都会让后端报「未知角色」。
const customSelection = computed(() =>
  form.agent_ids.filter((id) => String(id).startsWith('custom-name:')),
)

const launchSummary = computed(() => {
  const parts = [
    `${form.agent_ids.length} 位角色`,
    modeLabel(form.mode),
    currentAgenda.value ? `${currentAgenda.value.total_rounds} 轮议程` : `最多 ${form.max_rounds} 轮`,
    currentCriteria.value ? `${currentCriteria.value.name}评估` : '不做准则评估',
  ]
  return parts.join(' · ')
})

function applyScenario(id) {
  const s = scenarios.value.find((x) => x.id === id)
  if (!s) return
  form.topic = s.topic
  form.context = s.context
  optionsText.value = s.options.join('\n')
  form.mode = s.mode
  form.agenda = s.agenda || ''
  form.criteria = s.criteria || ''
  form.agent_ids = [...s.agents]
  form.max_rounds = s.max_rounds
  form.feedback = s.feedback
  presetIdx.value = null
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
}

async function loadMeta() {
  loading.value = true
  loadError.value = ''
  try {
    const meta = await fetchMeta()
    presets.value = meta.presets || []
    agents.value = meta.agents || {}
    scenarios.value = meta.scenarios || []
    modes.value = meta.modes || []
    agendas.value = meta.agendas || []
    criteriaSets.value = meta.criteria_sets || []
    form.mode = meta.default_mode || 'delphi'
    form.agent_ids = [...(meta.default_agent_ids || [])]
    if (meta.default_config) {
      form.max_rounds = meta.default_config.max_rounds
      form.temperature = meta.default_config.temperature
      form.feedback = meta.default_config.feedback
      form.consensus_threshold = meta.default_config.consensus_threshold
      presetIdx.value = 0
      applyPreset()
    }
  } catch (err) {
    loadError.value = err?.message || '未知错误'
  } finally {
    loading.value = false
  }
}

onMounted(loadMeta)

async function expandTopic() {
  const seed = form.topic.trim()
  if (!seed) {
    ElMessage.warning('先写一句话想法，再点延申')
    return
  }
  expanding.value = true
  expandNote.value = ''
  try {
    const result = await expandTopicApi(
      seed,
      form.context.trim(),
      customAgents.value.filter((a) => a.name.trim()),
    )

    if (result.degraded) {
      // 降级不是失败：后端仍给了可用的兜底配置，只是角色比较泛用。
      expandNote.value = `模型没接上（${result.degraded_reason || '未知原因'}），已用通用角色兜底，建议手动改一下。`
      ElMessage.warning('模型不可用，已生成通用兜底配置')
    } else {
      expandNote.value = '已延申：请检查论题与角色是否符合你的判断，可直接修改。'
      ElMessage.success('延申完成')
    }

    if (result.topic) form.topic = result.topic
    if (result.context) form.context = result.context
    if (Array.isArray(result.options) && result.options.length) {
      optionsText.value = result.options.join('\n')
    }

    // 角色：保留用户已经手写的自定义角色，模型给的补在后面。
    // 不能直接覆盖——用户手写的往往比模型编的更贴合实际。
    const existingNames = new Set(
      customAgents.value.map((a) => a.name.trim()).filter(Boolean),
    )
    for (const agent of result.agents || []) {
      const name = String(agent.name || '').trim()
      if (!name || existingNames.has(name)) continue
      const added = addCustomAgent({
        name,
        role: agent.role || '',
        persona: agent.persona || '',
        mandate: agent.mandate || '',
        prior: agent.prior || '',
      })
      if (!added) break
      existingNames.add(name)
      // 延申出来的角色默认就选中，否则用户还得手动一个个勾
      form.agent_ids.push(`custom-name:${name}`)
    }
  } catch (err) {
    expandNote.value = `延申失败：${err?.message || '未知错误'}。你写的内容没有被改动。`
    ElMessage.error('延申失败')
  } finally {
    expanding.value = false
  }
}

function startMeeting() {
  form.options = parsedOptions.value
  if (!valid.value) {
    ElMessage.warning('请填写议题、至少两个方案，并选择至少两个角色')
    return
  }
  // 自定义角色去掉前端的 _key 草稿字段再提交
  const custom = customAgents.value
    .filter((a) => a.name.trim())
    .map((a) => ({
      name: a.name.trim(),
      role: a.role.trim(),
      persona: a.persona.trim(),
      mandate: a.mandate.trim(),
      prior: a.prior.trim(),
    }))
  const payload = {
    topic: form.topic.trim(),
    context: form.context.trim(),
    options: form.options,
    agent_ids: form.agent_ids,
    custom_agents: custom,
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
.setup { max-width: 1180px; }

.page-head { margin-bottom: 30px; }
.page-title {
  font-size: 27px;
  margin: 6px 0 10px;
  letter-spacing: 0.02em;
}
.page-lede {
  margin: 0;
  max-width: 62ch;
  font-size: 13.5px;
  line-height: 1.8;
  color: var(--ink-muted);
}
.page-lede em { font-style: normal; color: var(--ink); border-bottom: 1px solid var(--rule-strong); }

.grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 396px;
  gap: 34px;
  align-items: start;
}

.panel {
  border-top: 1px solid var(--rule-strong);
  padding-top: 14px;
  margin-bottom: 26px;
}
.panel-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 18px;
}
.panel-title {
  font-family: var(--font-serif);
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 0.03em;
}
.panel-note {
  font-size: 11px;
  color: var(--ink-faint);
  font-family: var(--font-mono);
  letter-spacing: 0.04em;
}

.field { margin-bottom: 20px; }
.field.compact { margin-bottom: 0; }
.field-row { margin-bottom: 20px; }
.field-label {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--ink-soft);
  margin-bottom: 7px;
  letter-spacing: 0.02em;
}
.field-count {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--ink-faint);
  font-weight: 400;
}
.field-hint {
  margin: 7px 0 0;
  font-size: 11.5px;
  line-height: 1.65;
  color: var(--ink-faint);
}
.hint-em { color: var(--accent); }
.load-error {
  margin-top: 8px;
  font-size: 12px;
  color: var(--accent);
}

/* 模式选择：三张可点的说明卡，而不是一排小圆点 */
.radio-stack { display: flex; flex-direction: column; gap: 0; border: 1px solid var(--rule); }
.radio-card {
  display: flex;
  gap: 10px;
  padding: 10px 12px;
  cursor: pointer;
  border-bottom: 1px solid var(--rule);
  transition: background 0.12s ease;
}
.radio-card:last-child { border-bottom: 0; }
.radio-card:hover { background: var(--surface-sunken); }
.radio-card.checked { background: var(--accent-soft); }
.radio-card input { margin-top: 3px; accent-color: var(--accent); }
.radio-body { display: flex; flex-direction: column; gap: 2px; }
.radio-title { font-size: 13px; color: var(--ink); font-weight: 500; }
.radio-desc { font-size: 11.5px; line-height: 1.6; color: var(--ink-muted); }

/* 主行动：一个明确的按钮 + 一句参数回读 */
.launch { position: sticky; bottom: 0; padding-top: 16px; background: linear-gradient(var(--paper), var(--paper)); }
.launch-btn {
  width: 100%;
  padding: 13px 18px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-family: var(--font-sans);
  font-size: 14px;
  font-weight: 500;
  letter-spacing: 0.06em;
  color: #fbf9f5;
  background: var(--ink);
  border: 0;
  border-radius: 2px;
  cursor: pointer;
  transition: background 0.15s ease;
}
.launch-btn:hover:not(:disabled) { background: var(--accent); }
.launch-btn:disabled { background: var(--rule-strong); color: #fff; cursor: not-allowed; }
.launch-arrow { font-family: var(--font-mono); }
.launch-note {
  margin: 8px 0 0;
  font-size: 11.5px;
  color: var(--ink-faint);
  text-align: center;
}

/* 议题延申：一个轻量文字按钮，不抢主行动的视觉权重 */
.expand-btn {
  font-family: var(--font-sans);
  font-size: 11.5px;
  font-weight: 400;
  letter-spacing: 0.02em;
  color: var(--accent);
  background: transparent;
  border: 1px solid var(--rule);
  border-radius: 2px;
  padding: 3px 9px;
  cursor: pointer;
  transition: border-color 0.12s ease, background 0.12s ease;
}
.expand-btn:hover:not(:disabled) { border-color: var(--accent); background: var(--accent-soft); }
.expand-btn:disabled { color: var(--ink-faint); cursor: not-allowed; }
.expand-note { color: var(--ink-muted); }

/* 自定义角色：一张卡一个人，删改都在卡内完成 */
.custom-list { display: flex; flex-direction: column; gap: 10px; }
.custom-card {
  border: 1px solid var(--rule);
  border-radius: 2px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  background: var(--surface-sunken);
}
.custom-head { display: flex; align-items: baseline; justify-content: space-between; }
.custom-title { font-size: 12.5px; font-weight: 500; color: var(--ink); }
.custom-del {
  font-size: 11.5px;
  color: var(--ink-faint);
  background: transparent;
  border: 0;
  cursor: pointer;
  padding: 0;
}
.custom-del:hover { color: var(--accent); }
.custom-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }

@media (max-width: 1080px) {
  .grid { grid-template-columns: 1fr; gap: 24px; }
  .launch { position: static; }
}
</style>
