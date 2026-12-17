<template>
  <div class="history">
    <header class="page-head">
      <div class="page-eyebrow">历史存档</div>
      <h1 class="page-title">每一场会，都留有完整过程</h1>
      <p class="page-lede">
        每场会议都在 <code>runs/</code> 下留一份完整存档：配置、逐轮发言、立场分布、指标与报告。点任意一场回看当时是怎么谈的，而不只是最后结论。当前浏览器还会额外保存一份本地副本，方便离线查看。
      </p>
    </header>

    <div class="toolbar">
      <div class="filter-chips" role="tablist" aria-label="按收敛模式筛选">
        <button
          v-for="chip in modeChips"
          :key="chip.id"
          type="button"
          class="filter-chip"
          :class="{ on: modeFilter === chip.id }"
          @click="modeFilter = chip.id"
        >
          {{ chip.label }}
          <span class="filter-count">{{ chip.count }}</span>
        </button>
      </div>
      <el-input
        v-model="keyword"
        class="search"
        placeholder="搜索论题…"
        clearable
        size="default"
      />
    </div>

    <div class="scope-bar">
      <div class="scope-chips" role="tablist" aria-label="按存档来源筛选">
        <button
          type="button"
          class="scope-chip"
          :class="{ on: scope === 'all' }"
          @click="scope = 'all'"
        >
          全部存档 <span class="filter-count">{{ runs.length }}</span>
        </button>
        <button
          type="button"
          class="scope-chip"
          :class="{ on: scope === 'mine' }"
          @click="scope = 'mine'"
        >
          仅看本机 <span class="filter-count">{{ mineCount }}</span>
        </button>
      </div>
      <span class="scope-note">本地副本仅保存在当前浏览器，公开历史存档仍可正常访问</span>
      <button v-if="localCount" type="button" class="local-clear-btn" @click="clearLocal">
        清空本地存档（{{ localCount }}）
      </button>
    </div>

    <div v-if="loadError" class="load-error" role="alert">
      <span>{{ loadError }}</span>
      <button type="button" class="df-btn df-btn-sm" @click="loadRuns">重试</button>
    </div>

    <div class="summary-strip" v-if="visibleRuns.length">
      <div class="strip-item">
        <span class="strip-label">总场次</span>
        <span class="strip-value num">{{ runs.length }}</span>
      </div>
      <div class="strip-item">
        <span class="strip-label">已收敛</span>
        <span class="strip-value num">{{ convergedCount }}</span>
      </div>
      <div class="strip-item">
        <span class="strip-label">平均共识</span>
        <span class="strip-value num">{{ avgConsensus }}</span>
      </div>
      <div class="strip-item">
        <span class="strip-label">涉及议题</span>
        <span class="strip-value num">{{ topicCount }}</span>
      </div>
    </div>

    <div v-if="loading" class="empty-note">正在读取存档…</div>

    <div v-else-if="filteredRuns.length" class="run-list">
      <article
        v-for="row in filteredRuns"
        :key="row.run_id"
        class="run-card"
        role="button"
        tabindex="0"
        @click="openRun(row)"
        @keydown.enter="openRun(row)"
      >
        <div class="run-main">
          <div class="run-topic">{{ row.topic }}</div>
          <div class="run-meta">
            <span class="mode-badge" :data-mode="row.mode">{{ modeLabel(row.mode) }}</span>
            <span class="meta-item">{{ formatTime(row.created_at) }}</span>
            <span class="meta-item">{{ row.rounds_held ?? 0 }} 轮</span>
            <span class="meta-item">{{ row.unresolved_count ?? 0 }} 条未解决异议</span>
            <span v-if="row.stance_ready" class="stance-badge">细粒度立场</span>
            <span v-else-if="row.stance_options && row.stance_options.length" class="stance-badge muted">立场已配置 · 旧数据</span>
            <span v-if="row.source === 'local'" class="local-badge">仅本机副本</span>
            <span v-else-if="row.hasLocalCopy" class="local-badge soft">已存本地副本</span>
          </div>
        </div>

        <div class="run-side">
          <button
            v-if="row.hasLocalCopy"
            type="button"
            class="local-del-btn"
            title="只删除当前浏览器里的本地副本，不影响服务器存档"
            @click.stop="removeLocalCopy(row)"
            @keydown.stop
          >
            删除本地副本
          </button>
          <div class="consensus-box">
            <div class="consensus-num num">{{ Number(row.consensus).toFixed(2) }}</div>
            <div class="consensus-bar">
              <span class="consensus-fill" :style="{ width: Math.min(100, Math.max(0, Number(row.consensus) * 100)) + '%' }"></span>
            </div>
            <div class="consensus-label">{{ row.status_label || '—' }}</div>
          </div>
          <div class="verdict">
            <span v-if="row.decision_label" class="verdict-chip" :data-verdict="row.decision_verdict">
              {{ row.decision_label }}
            </span>
            <span v-else class="verdict-none">未裁定</span>
            <span class="verdict-option" v-if="row.recommended_option">
              {{ row.recommended_option }} · {{ Math.round(Number(row.recommended_probability) * 100) }}%
            </span>
          </div>
        </div>
      </article>
    </div>

    <p v-else-if="visibleRuns.length" class="empty-note">没有符合筛选的场次。换个关键词或清掉筛选试试。</p>
    <p v-else-if="scope === 'mine' && !loadError" class="empty-note">本机还没有可显示的存档。开一场会议，或切回「全部存档」查看公开记录。</p>
    <p v-else-if="loadError" class="empty-note">暂时读不到存档，请稍后点击上方「重试」。</p>
    <p v-else class="empty-note">还没有历史运行。跑一场会议后，这里会留下完整存档。</p>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { fetchRuns } from '../api'
import {
  clearLocalRuns,
  deleteLocalRun,
  getClientId,
  listLocalRuns,
} from '../utils/clientStorage'

const router = useRouter()
const runs = ref([])
const loading = ref(false)
const loadError = ref('')
const modeFilter = ref('all')
const scope = ref('all')
const keyword = ref('')

const MODE_LABELS = {
  delphi: '同步德尔菲',
  free_chat: '自由群聊',
  vote: '投票聚合',
  single_round: '投票聚合',
}

const clientId = getClientId()

function isMine(row) {
  return row.source === 'local' || (Boolean(row.owner_client_id) && row.owner_client_id === clientId)
}

const visibleRuns = computed(() =>
  scope.value === 'mine' ? runs.value.filter(isMine) : runs.value
)
const mineCount = computed(() => runs.value.filter(isMine).length)
const localCount = computed(() => runs.value.filter((row) => row.hasLocalCopy).length)

const modeChips = computed(() => {
  const count = (id) =>
    id === 'all'
      ? visibleRuns.value.length
      : visibleRuns.value.filter((r) => normalizeMode(r.mode) === id).length
  return [
    { id: 'all', label: '全部', count: count('all') },
    { id: 'delphi', label: '同步德尔菲', count: count('delphi') },
    { id: 'free_chat', label: '自由群聊', count: count('free_chat') },
    { id: 'vote', label: '投票聚合', count: count('vote') },
  ]
})

const filteredRuns = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return visibleRuns.value.filter((row) => {
    if (modeFilter.value !== 'all' && normalizeMode(row.mode) !== modeFilter.value) return false
    if (kw && !String(row.topic || '').toLowerCase().includes(kw)) return false
    return true
  })
})

const convergedCount = computed(() => visibleRuns.value.filter((r) => r.status === 'converged').length)
const avgConsensus = computed(() => {
  if (!visibleRuns.value.length) return '—'
  const sum = visibleRuns.value.reduce((acc, r) => acc + Number(r.consensus || 0), 0)
  return (sum / visibleRuns.value.length).toFixed(2)
})
const topicCount = computed(() => new Set(visibleRuns.value.map((r) => r.topic)).size)

function normalizeMode(mode) {
  return mode === 'single_round' ? 'vote' : mode || 'delphi'
}

function modeLabel(mode) {
  return MODE_LABELS[normalizeMode(mode)] || normalizeMode(mode)
}

function formatTime(value) {
  const text = String(value || '')
  if (!text) return '—'
  return text.slice(0, 16).replace('T', ' ')
}

function openRun(row) {
  router.push(`/meeting/${encodeURIComponent(row.run_id)}`)
}

function normalizeSummary(row) {
  return {
    ...row,
    mode: row.mode || 'delphi',
    consensus: row.consensus ?? 0,
    rounds_held: row.rounds_held ?? 0,
    unresolved_count: row.unresolved_count ?? 0,
    stance_options: Array.isArray(row.stance_options) ? row.stance_options : [],
  }
}

// 合并服务器公开存档与当前浏览器本地副本：同 run_id 只显示一条，但两边都标记。
function mergeRuns(serverRuns, localRuns) {
  const localIds = new Set(localRuns.map((row) => row.run_id))
  const serverIds = new Set(serverRuns.map((row) => row.run_id))
  const merged = []
  for (const row of serverRuns) {
    if (!row?.run_id) continue
    merged.push({
      ...normalizeSummary(row),
      source: 'server',
      hasLocalCopy: localIds.has(row.run_id),
    })
  }
  for (const row of localRuns) {
    if (!row?.run_id || serverIds.has(row.run_id)) continue
    merged.push({
      ...normalizeSummary(row),
      source: 'local',
      hasLocalCopy: true,
    })
  }
  return merged.sort((a, b) =>
    String(b.created_at || b.saved_at || '').localeCompare(String(a.created_at || a.saved_at || ''))
  )
}

async function loadRuns() {
  loading.value = true
  loadError.value = ''
  let serverRuns = []
  try {
    serverRuns = await fetchRuns()
  } catch (err) {
    loadError.value = `服务器存档读取失败：${err?.message || '网络错误'}。你仍可查看当前浏览器的本地副本。`
    serverRuns = []
  }
  let localRuns = []
  try {
    localRuns = listLocalRuns()
  } catch (_) {
    localRuns = []
  }
  runs.value = mergeRuns(serverRuns, localRuns)
  loading.value = false
}

async function removeLocalCopy(row) {
  try {
    await ElMessageBox.confirm(
      '仅删除当前浏览器里的本地副本，服务器上的公开存档不受影响。',
      '删除本地副本',
      { confirmButtonText: '删除本地副本', cancelButtonText: '取消', type: 'warning' }
    )
  } catch (_) {
    return
  }
  deleteLocalRun(row.run_id)
  ElMessage.success('已删除本地副本')
  await loadRuns()
}

async function clearLocal() {
  try {
    await ElMessageBox.confirm(
      '将清空当前浏览器保存的全部本地会议副本，不影响服务器存档。',
      '清空本地存档',
      { confirmButtonText: '清空', cancelButtonText: '取消', type: 'warning' }
    )
  } catch (_) {
    return
  }
  clearLocalRuns()
  ElMessage.success('已清空本地存档')
  await loadRuns()
}

onMounted(loadRuns)
</script>

<style scoped>
.history {
  max-width: 1120px;
  margin: 0 auto;
  padding: 28px 24px 56px;
}

.page-head { margin-bottom: 18px; }
.page-eyebrow {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
  color: var(--df-primary);
  text-transform: uppercase;
  margin-bottom: 6px;
}
.page-title { font-size: 26px; line-height: 1.3; letter-spacing: -0.02em; margin-bottom: 8px; }
.page-lede { margin: 0; max-width: 660px; font-size: 13px; line-height: 1.7; color: var(--df-text-secondary); }
.page-lede code {
  font-family: var(--df-mono);
  font-size: 11.5px;
  background: #F1F5F9;
  padding: 1px 5px;
  border-radius: 4px;
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}
.filter-chips { display: flex; gap: 6px; flex-wrap: wrap; }
.filter-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 10px;
  border: 1px solid var(--df-border);
  border-radius: 999px;
  background: var(--df-surface);
  color: var(--df-text-secondary);
  font-family: var(--df-font);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s ease;
}
.filter-chip:hover { border-color: var(--df-border-strong); }
.filter-chip.on {
  border-color: #BFDBFE;
  background: var(--df-primary-soft);
  color: #1D4ED8;
  font-weight: 600;
}
.filter-count {
  font-family: var(--df-mono);
  font-size: 10.5px;
  color: var(--df-text-muted);
}
.filter-chip.on .filter-count { color: #1D4ED8; }
.search { max-width: 260px; margin-left: auto; }

.scope-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin: -4px 0 12px;
}
.scope-chips { display: flex; gap: 6px; flex-wrap: wrap; }
.scope-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 26px;
  padding: 0 10px;
  border: 1px solid var(--df-border);
  border-radius: 6px;
  background: var(--df-surface);
  color: var(--df-text-secondary);
  font-family: var(--df-font);
  font-size: 11.5px;
  cursor: pointer;
  transition: all 0.15s ease;
}
.scope-chip:hover { border-color: var(--df-border-strong); }
.scope-chip.on {
  border-color: #BFDBFE;
  background: var(--df-primary-soft);
  color: #1D4ED8;
  font-weight: 600;
}
.scope-chip.on .filter-count { color: #1D4ED8; }
.scope-note { font-size: 11px; color: var(--df-text-muted); }
.local-clear-btn {
  margin-left: auto;
  height: 26px;
  padding: 0 10px;
  border: 1px solid var(--df-border);
  border-radius: 6px;
  background: var(--df-surface);
  color: var(--df-text-secondary);
  font-family: var(--df-font);
  font-size: 11.5px;
  cursor: pointer;
}
.local-clear-btn:hover { color: #B45309; border-color: #FDE68A; background: #FFFBEB; }
.load-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 0 0 14px;
  padding: 10px 12px;
  border: 1px solid #FCA5A5;
  border-left: 3px solid #DC2626;
  border-radius: var(--df-radius-sm);
  background: #FEF2F2;
  color: #991B1B;
  font-size: 12px;
  line-height: 1.6;
}

.summary-strip { display: flex; gap: 22px; margin: 4px 0 16px; flex-wrap: wrap; }
.strip-item { display: flex; align-items: baseline; gap: 6px; }
.strip-label { font-size: 11.5px; color: var(--df-text-muted); }
.strip-value { font-size: 15px; font-weight: 700; color: var(--df-text); }

.run-list { display: flex; flex-direction: column; gap: 8px; }
.run-card {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 14px 16px;
  background: var(--df-surface);
  border: 1px solid var(--df-border);
  border-radius: var(--df-radius);
  box-shadow: var(--df-shadow);
  cursor: pointer;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.run-card:hover { border-color: #BFDBFE; box-shadow: 0 2px 10px rgba(15, 23, 42, 0.06); }
.run-card:focus-visible { outline: 2px solid var(--df-primary); outline-offset: 2px; }

.run-main { min-width: 0; flex: 1; }
.run-topic {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--df-text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.run-meta {
  margin-top: 6px;
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.mode-badge {
  font-size: 10.5px;
  font-weight: 600;
  padding: 2px 7px;
  border-radius: 4px;
  border: 1px solid var(--df-border);
  color: var(--df-text-secondary);
  background: #F8FAFC;
}
.mode-badge[data-mode='delphi'] { color: #1D4ED8; border-color: #BFDBFE; background: #EFF6FF; }
.mode-badge[data-mode='free_chat'] { color: #047857; border-color: #A7F3D0; background: #ECFDF5; }
.mode-badge[data-mode='vote'] { color: #6D28D9; border-color: #DDD6FE; background: #F5F3FF; }
.meta-item { font-size: 11.5px; color: var(--df-text-muted); }
.stance-badge {
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.02em;
  padding: 1px 6px;
  border-radius: 999px;
  color: #1D4ED8;
  background: #EFF6FF;
  border: 1px solid #BFDBFE;
}
.stance-badge.muted { color: var(--df-text-muted); border-color: var(--df-border); background: #F8FAFC; }
.local-badge {
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.02em;
  padding: 1px 6px;
  border-radius: 999px;
  color: #92400E;
  background: #FFFBEB;
  border: 1px solid #FDE68A;
}
.local-badge.soft {
  color: var(--df-text-secondary);
  background: var(--df-surface-subtle);
  border-color: var(--df-border);
}

.run-side {
  display: flex;
  align-items: center;
  gap: 18px;
  flex: none;
}
.local-del-btn {
  height: 24px;
  padding: 0 8px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: var(--df-text-muted);
  font-family: var(--df-font);
  font-size: 10.5px;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.15s ease;
}
.local-del-btn:hover { color: #B45309; border-color: #FDE68A; background: #FFFBEB; }
.consensus-box { width: 96px; text-align: right; }
.consensus-num { font-size: 15px; font-weight: 700; color: var(--df-text); }
.consensus-bar {
  margin-top: 4px;
  height: 4px;
  border-radius: 999px;
  background: #F1F5F9;
  overflow: hidden;
}
.consensus-fill {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #93C5FD, #2563EB);
}
.consensus-label { margin-top: 4px; font-size: 10px; color: var(--df-text-muted); }

.verdict { width: 150px; display: flex; flex-direction: column; align-items: flex-start; gap: 4px; }
.verdict-chip {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid currentColor;
  color: var(--df-text-secondary);
}
.verdict-chip[data-verdict='decide'] { color: var(--df-success); }
.verdict-chip[data-verdict='conditional'] { color: var(--df-warning); }
.verdict-chip[data-verdict='defer'],
.verdict-chip[data-verdict='escalate'] { color: var(--df-primary); }
.verdict-none { font-size: 11px; color: var(--df-text-muted); }
.verdict-option {
  font-size: 10.5px;
  color: var(--df-text-muted);
  max-width: 150px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.empty-note { color: var(--df-text-muted); font-size: 13px; padding: 20px 0; }

@media (max-width: 900px) {
  .search { margin-left: 0; max-width: none; width: 100%; }
  .local-clear-btn { margin-left: 0; }
  .run-card { flex-direction: column; align-items: stretch; gap: 10px; }
  .run-topic { white-space: normal; }
  .run-side { justify-content: space-between; flex-wrap: wrap; }
  .local-del-btn { order: 3; }
  .consensus-box { text-align: left; }
  .verdict { align-items: flex-end; }
}
</style>
