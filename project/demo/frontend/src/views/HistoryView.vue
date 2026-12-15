<template>
  <div class="history">
    <header class="page-head">
      <div class="page-eyebrow">历史存档</div>
      <h1 class="page-title">每一场会，都留有完整过程</h1>
      <p class="page-lede">
        每场会议都在 <code>runs/</code> 下留一份完整存档：配置、逐轮发言、立场分布、指标与报告。点任意一场回看当时是怎么谈的，而不只是最后结论。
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

    <div class="summary-strip" v-if="runs.length">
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
            <span class="meta-item">{{ row.rounds_held }} 轮</span>
            <span class="meta-item">{{ row.unresolved_count }} 条未解决异议</span>
            <span v-if="row.stance_ready" class="stance-badge">细粒度立场</span>
            <span v-else-if="row.stance_options && row.stance_options.length" class="stance-badge muted">立场已配置 · 旧数据</span>
          </div>
        </div>

        <div class="run-side">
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

    <p v-else-if="runs.length" class="empty-note">没有符合筛选的场次。换个关键词或清掉筛选试试。</p>
    <p v-else class="empty-note">还没有历史运行。跑一场会议后，这里会留下完整存档。</p>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { fetchRuns } from '../api'

const router = useRouter()
const runs = ref([])
const loading = ref(false)
const modeFilter = ref('all')
const keyword = ref('')

const MODE_LABELS = {
  delphi: '同步德尔菲',
  free_chat: '自由群聊',
  vote: '投票聚合',
  single_round: '投票聚合',
}

const modeChips = computed(() => {
  const count = (id) =>
    id === 'all'
      ? runs.value.length
      : runs.value.filter((r) => normalizeMode(r.mode) === id).length
  return [
    { id: 'all', label: '全部', count: count('all') },
    { id: 'delphi', label: '同步德尔菲', count: count('delphi') },
    { id: 'free_chat', label: '自由群聊', count: count('free_chat') },
    { id: 'vote', label: '投票聚合', count: count('vote') },
  ]
})

const filteredRuns = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return runs.value.filter((row) => {
    if (modeFilter.value !== 'all' && normalizeMode(row.mode) !== modeFilter.value) return false
    if (kw && !String(row.topic || '').toLowerCase().includes(kw)) return false
    return true
  })
})

const convergedCount = computed(() => runs.value.filter((r) => r.status === 'converged').length)
const avgConsensus = computed(() => {
  if (!runs.value.length) return '—'
  const sum = runs.value.reduce((acc, r) => acc + Number(r.consensus || 0), 0)
  return (sum / runs.value.length).toFixed(2)
})
const topicCount = computed(() => new Set(runs.value.map((r) => r.topic)).size)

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

onMounted(async () => {
  loading.value = true
  try {
    runs.value = await fetchRuns()
  } catch (err) {
    ElMessage.error(`加载失败：${err.message}`)
  } finally {
    loading.value = false
  }
})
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

.run-side {
  display: flex;
  align-items: center;
  gap: 18px;
  flex: none;
}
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
  .run-card { flex-direction: column; align-items: stretch; gap: 10px; }
  .run-topic { white-space: normal; }
  .run-side { justify-content: space-between; }
  .consensus-box { text-align: left; }
  .verdict { align-items: flex-end; }
}
</style>
