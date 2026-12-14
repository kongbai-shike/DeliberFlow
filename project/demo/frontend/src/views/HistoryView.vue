<template>
  <div class="history">
    <header class="page-head">
      <div class="eyebrow">Archive / 02</div>
      <h1 class="page-title">历史运行</h1>
      <p class="page-lede">
        每场会议都在 <code>runs/</code> 下留一份完整存档：配置、逐轮发言、指标、报告。
        点任意一行回看当时的过程，而不只是结论。
      </p>
    </header>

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

    <table v-else-if="runs.length" class="run-table">
      <thead>
        <tr>
          <th class="col-time">时间</th>
          <th class="col-topic">议题</th>
          <th class="col-mode">模式</th>
          <th class="col-status">状态</th>
          <th class="col-decision">裁定</th>
          <th class="col-num">共识</th>
          <th class="col-opt">最支持方案</th>
          <th class="col-num">支持率</th>
          <th class="col-num">轮数</th>
          <th class="col-num">异议</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in runs" :key="row.run_id" @click="openRun(row)" class="run-row">
          <td class="col-time num">{{ (row.created_at || '').slice(5, 16).replace('T', ' ') }}</td>
          <td class="col-topic">{{ row.topic }}</td>
          <td class="col-mode">{{ modeLabel(row.mode) }}</td>
          <td class="col-status">
            <span class="status-dot" :data-status="row.status"></span>{{ row.status_label }}
          </td>
          <!-- S5 裁定：老档案里没有这个字段（决策层是后来加的），显示破折号而不是空白 -->
          <td class="col-decision">
            <span v-if="row.decision_label" class="dec-chip" :data-verdict="row.decision_verdict">
              {{ row.decision_label }}
            </span>
            <span v-else class="dec-none">—</span>
          </td>
          <td class="col-num num">{{ Number(row.consensus).toFixed(2) }}</td>
          <td class="col-opt">{{ row.recommended_option }}</td>
          <td class="col-num num">{{ Math.round(Number(row.recommended_probability) * 100) }}%</td>
          <td class="col-num num">{{ row.rounds_held }}</td>
          <td class="col-num num">{{ row.unresolved_count }}</td>
        </tr>
      </tbody>
    </table>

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

const MODE_LABELS = {
  delphi: '同步德尔菲',
  free_chat: '自由群聊',
  vote: '投票聚合',
  single_round: '投票聚合',
}

const convergedCount = computed(() => runs.value.filter((r) => r.status === 'converged').length)
const avgConsensus = computed(() => {
  if (!runs.value.length) return '—'
  const sum = runs.value.reduce((acc, r) => acc + Number(r.consensus || 0), 0)
  return (sum / runs.value.length).toFixed(2)
})
const topicCount = computed(() => new Set(runs.value.map((r) => r.topic)).size)

function modeLabel(mode) {
  return MODE_LABELS[mode] || mode || '德尔菲'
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
.history { max-width: 1180px; }

.page-head {
  padding-bottom: 16px;
  border-bottom: 1px solid var(--rule-strong);
  margin-bottom: 22px;
}
.page-title { font-size: 24px; margin: 5px 0 10px; letter-spacing: 0.02em; }
.page-lede {
  margin: 0;
  max-width: 66ch;
  font-size: 13px;
  line-height: 1.8;
  color: var(--ink-muted);
}
.page-lede code {
  font-family: var(--font-mono);
  font-size: 12px;
  background: var(--surface-sunken);
  padding: 1px 4px;
}

/* 顶部一排汇总数字：替代四张圆角卡片 */
.summary-strip {
  display: flex;
  gap: 0;
  margin-bottom: 24px;
}
.strip-item {
  padding: 0 22px;
  border-left: 1px solid var(--rule);
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.strip-item:first-child { border-left: 0; padding-left: 0; }
.strip-label { font-size: 11px; color: var(--ink-faint); letter-spacing: 0.03em; }
.strip-value { font-size: 19px; font-weight: 600; color: var(--ink); line-height: 1.2; }

/* 表格式列表：像一份档案索引，而不是卡片流 */
.run-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.run-table th {
  text-align: left;
  font-weight: 500;
  font-size: 11.5px;
  letter-spacing: 0.04em;
  color: var(--ink-muted);
  padding: 8px 10px;
  border-bottom: 1px solid var(--rule-strong);
  white-space: nowrap;
}
.run-table td {
  padding: 10px;
  border-bottom: 1px solid var(--rule);
  color: var(--ink-soft);
  vertical-align: baseline;
}
.run-row { cursor: pointer; transition: background 0.1s ease; }
.run-row:hover { background: var(--surface-sunken); }
.run-row:hover .col-topic { color: var(--ink); }
.col-topic {
  max-width: 340px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink);
}
.col-num { text-align: right; }
.col-mode, .col-status, .col-decision { white-space: nowrap; }
/* 裁定标签：和会议页决策卡同一套语义色，但只染字与边框，不铺底色 */
.dec-chip {
  font-size: 11.5px;
  padding: 1px 7px;
  border: 1px solid currentColor;
  border-radius: 2px;
  color: var(--ink-muted);
}
.dec-chip[data-verdict='decide'] { color: var(--ok); }
.dec-chip[data-verdict='conditional'] { color: var(--warn); }
.dec-chip[data-verdict='defer'], .dec-chip[data-verdict='escalate'] { color: var(--accent); }
.dec-none { color: var(--ink-hairline); }
.status-dot {
  display: inline-block;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--ink-faint);
  margin-right: 6px;
  vertical-align: middle;
}
.status-dot[data-status='converged'] { background: var(--ok); }
.status-dot[data-status='deadlock'] { background: var(--accent); }
.status-dot[data-status='max_rounds'], .status-dot[data-status='stable_partial'] { background: var(--warn); }

.empty-note { color: var(--ink-faint); font-size: 13px; padding: 20px 0; }

@media (max-width: 900px) {
  .run-table { font-size: 12px; }
  .col-opt, .col-mode, .col-time, .col-decision { display: none; }
  .summary-strip { flex-wrap: wrap; gap: 14px; }
  .strip-item { padding-left: 0; border-left: 0; }
  /* 窄屏下议题列不再限制宽度，否则会被 ellipsis 截成看不清的一小段 */
  .col-topic { max-width: none; white-space: normal; line-height: 1.5; }
  .run-table th, .run-table td { padding: 8px 6px; }
}
</style>
