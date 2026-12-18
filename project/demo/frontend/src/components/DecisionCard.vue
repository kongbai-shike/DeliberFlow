<template>
  <section class="decision-card df-card">
    <div class="decision-head">
      <span class="df-card-title">决策裁定</span>
      <span v-if="decision" class="verdict-pill" :class="`tone-${toneClass}`">
        {{ decision.label }}
      </span>
      <span v-else class="df-tag">待报告</span>
    </div>

    <div v-if="decision" class="decision-body">
      <p class="headline">{{ decision.headline }}</p>

      <div class="basis-grid">
        <div v-for="item in decision.basis || []" :key="item.label" class="basis-item">
          <div class="basis-label">{{ item.label }}</div>
          <div class="basis-value df-num">{{ item.value }}</div>
        </div>
      </div>

      <ul v-if="decision.rationale?.length" class="rationale">
        <li v-for="(line, idx) in decision.rationale" :key="idx">{{ line }}</li>
      </ul>

      <div v-if="decision.split_signal" class="split-signal">
        ⚠ {{ decision.split_signal.note }}
      </div>

      <div v-if="conditions.length" class="decision-note conditions">
        <div class="decision-note-title">执行前置条件</div>
        <ol class="decision-note-list">
          <li v-for="(line, idx) in conditions" :key="`condition-${idx}`">{{ line }}</li>
        </ol>
      </div>

      <div v-if="overturn.length" class="decision-note overturn">
        <div class="decision-note-title">翻案触发条件</div>
        <ul class="decision-note-list">
          <li v-for="(line, idx) in overturn" :key="`overturn-${idx}`">{{ line }}</li>
        </ul>
      </div>

      <div class="dissent-block">
        <div class="dissent-title">
          未解决异议
          <span class="df-muted">（{{ dissentRows.length }} 条）</span>
        </div>
        <p v-if="!dissentRows.length" class="dissent-empty">没有记录到未解决异议。</p>
        <article v-for="(row, idx) in dissentRows" :key="idx" class="dissent-item">
          <div class="dissent-row">
            <span class="dissent-name">{{ row.name }}</span>
            <button class="jump-btn" type="button" @click="$emit('jump', row)">
              跳到原话<span v-if="row.speech_id"> · {{ row.speech_id }}</span>
            </button>
          </div>
          <p class="dissent-objection">{{ row.objection }}</p>
          <p v-if="row.excerpt" class="dissent-excerpt">“{{ row.excerpt }}”</p>
        </article>
      </div>
    </div>

    <div v-else class="decision-empty">
      <p>会议结束后才会由报告事实推出裁定（是否需要补条件、是否升级裁决、翻案条件）。</p>
      <p class="df-muted">运行中可先看左侧各角色立场与右侧共识走势。</p>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  facts: { type: Object, default: () => ({}) },
})
defineEmits(['jump'])

const TONE_MAP = {
  go: 'success',
  hold: 'warning',
  stop: 'danger',
  flat: 'muted',
  success: 'success',
  warning: 'warning',
  danger: 'danger',
  info: 'info',
  muted: 'muted',
}

const decision = computed(() => props.facts?.decision || null)
const dissentRows = computed(() => decision.value?.dissent || [])

const toneClass = computed(() => {
  const raw = String(decision.value?.tone || '').trim().toLowerCase()
  if (TONE_MAP[raw]) return TONE_MAP[raw]
  const label = String(decision.value?.label || '')
  if (label.includes('条件')) return 'warning'
  if (label.includes('暂缓') || label.includes('升级')) return 'danger'
  if (label.includes('基线')) return 'muted'
  return 'success'
})

const conditions = computed(() => (Array.isArray(decision.value?.conditions) ? decision.value.conditions : [])
  .filter((line) => line !== null && line !== undefined && String(line).trim())
  .map((line) => String(line)))

const overturn = computed(() => (Array.isArray(decision.value?.overturn) ? decision.value.overturn : [])
  .filter((line) => line !== null && line !== undefined && String(line).trim())
  .map((line) => String(line)))
</script>

<style scoped>
.decision-card { display: flex; flex-direction: column; }

.decision-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--df-border);
}

.verdict-pill {
  margin-left: auto;
  height: 22px;
  padding: 0 9px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
}
.tone-success { background: var(--df-success-soft); color: var(--df-success-ink); border: 1px solid var(--df-success-border); }
.tone-warning { background: var(--df-warning-soft); color: var(--df-warning-ink); border: 1px solid var(--df-warning-border); }
.tone-danger { background: var(--df-danger-soft); color: var(--df-danger-ink); border: 1px solid var(--df-danger-border); }
.tone-info { background: var(--df-primary-soft); color: var(--df-primary-ink); border: 1px solid var(--df-primary-border); }
.tone-muted { background: var(--df-surface-subtle); color: var(--df-text-secondary); border: 1px solid var(--df-border); }

.decision-body { padding: 12px 14px 14px; }

.headline {
  margin: 0 0 10px;
  font-size: 13.5px;
  line-height: 1.65;
  font-weight: 600;
  color: var(--df-text);
}

.basis-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1px;
  background: var(--df-border);
  border: 1px solid var(--df-border);
  border-radius: 8px;
  overflow: hidden;
  margin-bottom: 10px;
}
.basis-item { background: var(--df-surface); padding: 7px 10px; }
.basis-label { font-size: 10.5px; color: var(--df-text-muted); }
.basis-value { font-size: 14px; font-weight: 600; color: var(--df-text); line-height: 1.4; }

.rationale {
  margin: 0 0 10px;
  padding-left: 16px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--df-text-secondary);
}
.rationale li { margin-bottom: 4px; }

.split-signal {
  margin-bottom: 10px;
  padding: 7px 10px;
  border-radius: 7px;
  background: var(--df-warning-soft);
  border: 1px solid var(--df-warning-border);
  color: var(--df-warning-ink);
  font-size: 11.5px;
  line-height: 1.6;
}

.decision-note {
  margin-bottom: 10px;
  padding: 8px 10px;
  border: 1px solid var(--df-border);
  border-left: 2px solid var(--df-amber);
  border-radius: 8px;
  background: rgba(245, 158, 11, 0.06);
}
.decision-note.overturn {
  border-left-color: var(--df-crimson);
  background: rgba(244, 63, 94, 0.06);
}
.decision-note-title {
  margin-bottom: 4px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--df-text);
}
.decision-note-list {
  margin: 0;
  padding-left: 16px;
  font-size: 11.5px;
  line-height: 1.65;
  color: var(--df-text-secondary);
}
.decision-note-list li + li { margin-top: 2px; }

.dissent-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--df-text);
  margin-bottom: 6px;
}
.dissent-empty { margin: 0; font-size: 12px; color: var(--df-text-muted); }

.dissent-item {
  border: 1px solid var(--df-border);
  border-radius: 8px;
  background: var(--df-surface-subtle);
  padding: 8px 10px;
  margin-bottom: 8px;
}
.dissent-row { display: flex; align-items: center; gap: 8px; }
.dissent-name { font-size: 12px; font-weight: 600; color: var(--df-text); }

.jump-btn {
  margin-left: auto;
  height: 22px;
  padding: 0 8px;
  border-radius: 999px;
  border: 1px solid var(--df-border-strong);
  background: var(--df-surface-subtle);
  color: var(--df-text-secondary);
  font-size: 10.5px;
  font-family: var(--df-mono);
  cursor: pointer;
  transition: all 0.15s ease;
}
.jump-btn:hover {
  border-color: var(--df-pulse-border);
  background: var(--df-pulse);
  color: var(--df-warning-ink);
}

.dissent-objection {
  margin: 6px 0 0;
  font-size: 12px;
  line-height: 1.65;
  color: var(--df-text-secondary);
}
.dissent-excerpt {
  margin: 4px 0 0;
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--df-text-muted);
  border-left: 2px solid var(--df-border-strong);
  padding-left: 8px;
}

.decision-empty {
  padding: 14px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--df-text-secondary);
}
.decision-empty p { margin: 0 0 6px; }
</style>
