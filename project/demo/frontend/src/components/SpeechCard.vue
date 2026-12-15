<template>
  <article
    :id="turn.speech_id || undefined"
    class="speech-card df-card"
    :class="{ 'df-pulse': flash }"
    :style="{ '--role-color': roleColor }"
  >
    <header class="speech-head">
      <span class="role-dot" :style="{ background: roleColor }"></span>
      <span class="role-name">{{ turn.name }}</span>
      <span v-if="kpi" class="role-kpi">{{ kpi }}</span>
      <span class="head-spacer"></span>
      <button
        v-if="turn.speech_id"
        class="speech-id"
        type="button"
        title="复制发言编号"
        @click="copyId"
      >
        {{ turn.speech_id }}
      </button>
      <span class="df-tag conf-tag">{{ positionLabel }} · 置信 {{ confPct }}%</span>
    </header>

    <div v-if="brief" class="brief">
      <button class="brief-toggle" type="button" @click="openBrief = !openBrief">
        <span class="brief-caret" :class="{ open: openBrief }">▸</span>
        同伴观点摘要
        <span class="df-muted brief-hint">{{ openBrief ? '收起' : '展开' }}</span>
      </button>
      <p v-if="openBrief" class="brief-body">{{ brief }}</p>
    </div>

    <div class="speech-body markdown-body" v-html="rendered"></div>

    <footer v-if="stanceChips.length" class="stance-capsule">
      <span class="capsule-label">主导立场</span>
      <span
        v-for="chip in stanceChips"
        :key="chip.id"
        class="capsule-chip"
        :style="{ borderColor: chip.color, color: chip.color }"
      >
        {{ chip.label }}
        <b class="df-mono">{{ chip.pct }}%</b>
      </span>
      <span v-if="movementNote" class="capsule-move" :class="movementTone">{{ movementNote }}</span>
      <span v-if="turn.stance_parse_fallback" class="capsule-warn" title="模型未按格式给出立场分布，本角色本轮回退为基础选项分布">
        立场回退
      </span>
    </footer>
  </article>
</template>

<script setup>
import { computed, ref } from 'vue'
import { marked } from 'marked'
import { ElMessage } from 'element-plus'
import { getRoleColor } from '../utils/roleColor'

const props = defineProps({
  turn: { type: Object, required: true },
  spec: { type: Object, default: () => ({}) },
  stanceOptions: { type: Array, default: () => [] },
  brief: { type: String, default: '' },
  flash: { type: Boolean, default: false },
})

const openBrief = ref(false)

const STANCE_COLORS = ['#3B82F6', '#10B981', '#F59E0B', '#8B5CF6', '#EC4899']

const roleColor = computed(() => getRoleColor(props.spec?.id || props.turn?.agent))
const kpi = computed(() => props.spec?.kpi_mandate || props.spec?.mandate || '')
const positionLabel = computed(() => props.turn?.position || '未表态')
const confPct = computed(() => Math.round(Number(props.turn?.confidence || 0) * 100))
const rendered = computed(() => marked.parse(props.turn?.speech || ''))

const labelOf = (id) => props.stanceOptions.find((s) => s.id === id)?.label || id
const colorOf = (id) => {
  const idx = props.stanceOptions.findIndex((s) => s.id === id)
  return idx >= 0 ? STANCE_COLORS[idx % STANCE_COLORS.length] : '#94A3B8'
}

const stanceChips = computed(() => {
  const dist = props.turn?.stance_distribution || {}
  const entries = Object.entries(dist)
    .map(([id, value]) => ({ id, value: Number(value) || 0 }))
    .sort((a, b) => b.value - a.value)
    .filter((entry) => entry.value > 0)
  const top = entries[0]
  if (!top) return []
  // 只有中立的次要立场也值得看：主导一样时，「还剩两成犹豫」是决策边界。
  const chips = entries.filter((e, i) => i === 0 || e.value >= 0.15).slice(0, 3)
  return chips.map((c) => ({
    id: c.id,
    label: labelOf(c.id),
    pct: Math.round(c.value * 100),
    color: colorOf(c.id),
  }))
})

const movement = computed(() => Number(props.turn?.stance_movement || 0))
const movementNote = computed(() => {
  const v = movement.value
  if (!v) return ''
  const pct = Math.round(Math.abs(v * 100))
  return v > 0 ? `立场强化 +${pct}%` : `立场松动 -${pct}%`
})
const movementTone = computed(() => (movement.value > 0 ? 'move-up' : 'move-down'))

async function copyId() {
  try {
    await navigator.clipboard.writeText(props.turn.speech_id)
    ElMessage.success(`已复制 ${props.turn.speech_id}`)
  } catch (_) {
    ElMessage.info(props.turn.speech_id)
  }
}
</script>

<style scoped>
.speech-card {
  position: relative;
  padding: 12px 14px 10px 16px;
  margin-bottom: 10px;
  border-left: 3px solid var(--role-color, #CBD5E1);
}

.speech-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  min-width: 0;
}

.role-dot { width: 8px; height: 8px; border-radius: 50%; flex: none; }
.role-name { font-size: 13px; font-weight: 700; color: var(--df-text); }
.role-kpi {
  font-size: 11px;
  color: var(--df-text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 220px;
}
.head-spacer { flex: 1; }

.speech-id {
  border: 1px solid var(--df-border);
  border-radius: 5px;
  background: var(--df-surface-subtle);
  color: var(--df-text-secondary);
  font-family: var(--df-mono);
  font-size: 10.5px;
  line-height: 18px;
  padding: 0 6px;
  cursor: pointer;
}
.speech-id:hover { border-color: var(--df-primary); color: var(--df-primary); }

.conf-tag { font-size: 10.5px; height: 20px; }

.brief {
  margin-bottom: 8px;
  border: 1px dashed var(--df-border);
  border-radius: 6px;
  background: var(--df-surface-subtle);
  padding: 4px 8px;
}
.brief-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  border: 0;
  background: transparent;
  color: var(--df-text-secondary);
  font-size: 11.5px;
  cursor: pointer;
  padding: 2px 0;
}
.brief-caret { display: inline-block; transition: transform 0.15s ease; color: var(--df-text-muted); }
.brief-caret.open { transform: rotate(90deg); }
.brief-hint { margin-left: auto; font-size: 10.5px; }
.brief-body {
  margin: 4px 0 2px;
  font-size: 12px;
  line-height: 1.65;
  color: var(--df-text-secondary);
  white-space: pre-wrap;
}

.speech-body {
  font-size: 13px;
  line-height: 1.75;
  color: var(--df-text);
  overflow-wrap: anywhere;
}

.stance-capsule {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--df-border);
  font-size: 11px;
}
.capsule-label { color: var(--df-text-muted); }
.capsule-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 20px;
  padding: 0 7px;
  border: 1px solid;
  border-radius: 999px;
  background: #fff;
  font-size: 11px;
}
.capsule-chip b { font-size: 10.5px; }
.capsule-move { font-size: 10.5px; }
.move-up { color: var(--df-success); }
.move-down { color: var(--df-danger); }
.capsule-warn {
  font-size: 10.5px;
  color: var(--df-warning);
  border: 1px solid #FDE68A;
  background: var(--df-warning-soft);
  border-radius: 999px;
  padding: 0 6px;
}

.markdown-body :deep(p) { margin: 0 0 8px; }
.markdown-body :deep(p:last-child) { margin-bottom: 0; }
.markdown-body :deep(ul), .markdown-body :deep(ol) { margin: 0 0 8px; padding-left: 20px; }
.markdown-body :deep(strong) { font-weight: 650; }
</style>
