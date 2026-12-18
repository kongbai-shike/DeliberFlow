<template>
  <aside
    class="detail-card df-card game-dialog-card"
    :style="{
      '--agent-color': frame?.meta?.color || 'var(--df-cyan)',
      '--hero-color': displayHero.color,
      '--hero-glow': displayHero.glow,
      '--hero-accent': displayHero.accent,
    }"
    aria-label="本击战况"
  >
    <header class="df-card-head detail-head">
      <span class="df-card-title">
        <span class="detail-mark"></span>
        本击战况
      </span>
      <span
        v-if="frame"
        class="detail-strike df-mono"
        :style="{ borderColor: frame.meta.color, color: frame.meta.color }"
      >{{ frame.label }}</span>
    </header>

    <div v-if="!frame" class="detail-empty df-muted">等待出招数据……</div>

    <template v-else>
      <div class="detail-body">
        <div class="speaker-row dialog-speaker-row">
          <div class="dialog-portrait" :title="`${displayHero.name} · ${displayHero.skillName}`">
            <span class="portrait-halo" aria-hidden="true"></span>
            <ChibiSprite :hero="displayHero" :size="88" />
            <span class="portrait-pedestal" aria-hidden="true"></span>
          </div>
          <div class="speaker-main dialog-main">
            <span class="speaker-name">{{ frame.meta.name }}</span>
            <span class="speaker-line">
              <span class="hero-badge">
                <i aria-hidden="true">{{ displayHero.glyph }}</i>{{ displayHero.title }}
              </span>
              <span v-if="frame.isFinal" class="speaker-final df-tag">终局</span>
            </span>
            <span class="speaker-role">
              {{ frame.meta.role || '参战角色' }} · {{ frame.roundLabel }} · 第 {{ frame.indexInRound + 1 }} 位
            </span>
            <span class="hero-skill-title">
              <i aria-hidden="true">{{ displayHero.glyph }}</i>{{ displayHero.skillName }}
            </span>
          </div>
        </div>

        <blockquote
          class="speech-quote game-dialog-bubble"
          :class="{ 'is-empty': !hasSpeech, 'is-typing': isTyping }"
        >
          <span class="quote-mark" aria-hidden="true">“</span>
          <div ref="speechScroll" class="speech-scroll">
            <p
              class="speech-text"
              :data-full-len="speechText.length"
              :data-typed-len="typedCount"
              :data-typing="isTyping ? '1' : '0'"
            ><span class="typed-body">{{ typedText }}</span><span v-if="isTyping" class="typing-caret" aria-hidden="true"></span></p>
          </div>
          <div class="dialog-footer">
            <span class="dialog-hint">{{ isTyping ? '字幕生成中…' : '本击字幕 · 已显示全文' }}</span>
            <button
              v-if="isTyping"
              type="button"
              class="df-btn df-btn-sm skip-typing-btn"
              @click="skipTyping"
            >跳过打字 / 显示全文</button>
          </div>
        </blockquote>

        <div class="speech-foot">
          <span v-if="stanceLabel" class="stance-line" :title="stanceLabel">
            当前立场：<b>{{ stanceLabel }}</b>
          </span>
          <button
            v-if="frame.speechId"
            type="button"
            class="df-btn df-btn-sm jump-btn"
            @click="$emit('jump-speech', frame.speechId)"
          >跳到原话 #{{ frame.speechId }} →</button>
        </div>

        <div class="strike-stats">
          <div class="stat-box">
            <span class="stat-label">本击 Token</span>
            <b class="stat-value df-num">{{ tokensText }}</b>
            <span class="stat-sub">{{ tokenSub }}</span>
          </div>
          <div class="stat-box">
            <span class="stat-label">裁判共识度</span>
            <b class="stat-value df-num">{{ judgeText }}</b>
            <span class="stat-sub">{{ judgeSub }}</span>
          </div>
          <div class="stat-box">
            <span class="stat-label">最大切片位移</span>
            <b class="stat-value df-num">{{ maxShift.text }}</b>
            <span class="stat-sub" :title="maxShift.option">{{ maxShift.option || '—' }}</span>
          </div>
        </div>
      </div>

      <div class="battle-log">
        <div class="log-head">
          <span class="log-title">
            <i class="log-icon" aria-hidden="true"></i>战报时间线
          </span>
          <span class="log-sub">最近 5 击 · 点击回跳</span>
        </div>
        <div v-if="logEntries.length" class="log-list">
          <button
            v-for="f in logEntries"
            :key="f.key"
            type="button"
            class="log-row"
            :class="{ active: f.index === activeIndex }"
            :aria-current="f.index === activeIndex ? 'true' : undefined"
            :title="`跳到 ${f.label} · ${f.meta.name}`"
            @click="$emit('select-strike', f.index)"
          >
            <span class="log-label df-mono">{{ f.label }}</span>
            <span class="log-dot" :style="{ background: f.meta.color }"></span>
            <span class="log-name">{{ f.meta.name }}</span>
            <span class="log-skill" :class="'tone-' + f.skill.tone">{{ f.skill.label }}</span>
            <span class="log-delta" :class="f.impact.direction">
              <b class="df-num">{{ f.impact.text }}</b>
              <i>{{ f.impact.arrow }}</i>
            </span>
          </button>
        </div>
        <p v-else class="log-empty df-muted">暂无战报日志。</p>
      </div>
    </template>
  </aside>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import ChibiSprite from './ChibiSprite.vue'
import { heroForAgentMeta } from '../utils/chibiHeroes.js'

const props = defineProps({
  frame: { type: Object, default: null },
  frames: { type: Array, default: () => [] },
  hero: { type: Object, default: null },
})
defineEmits(['select-strike', 'jump-speech'])

const activeIndex = computed(() => (props.frame ? props.frame.index : -1))
const displayHero = computed(() => props.hero || heroForAgentMeta(props.frame?.meta || {}))

const hasSpeech = computed(
  () => Boolean(props.frame && !props.frame.synthetic && props.frame.turn?.speech),
)

const speechText = computed(() => {
  const frame = props.frame
  if (!frame) return ''
  if (frame.synthetic) return '旧存档仅保留回合级汇总分布，本击没有逐条发言原文。'
  return frame.turn?.speech || '本击未记录发言原文。'
})

const typedCount = ref(0)
const isTyping = ref(false)
const speechScroll = ref(null)
let rafId = 0
let typingStart = 0
let typingDuration = 0
let typingTotal = 0

const typedText = computed(() => speechText.value.slice(0, typedCount.value))

function clearTypingFrame() {
  if (rafId) {
    cancelAnimationFrame(rafId)
    rafId = 0
  }
}

function stopTyping() {
  clearTypingFrame()
  isTyping.value = false
}

function scrollToLatest() {
  nextTick(() => {
    const el = speechScroll.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

function startTyping() {
  stopTyping()
  typedCount.value = 0
  const text = speechText.value || ''
  const len = text.length
  if (!len) return
  const reduced =
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduced) {
    typedCount.value = len
    return
  }
  typingTotal = len
  typingDuration = len >= 20
    ? Math.min(2800, Math.max(1600, len * 16))
    : Math.max(260, len * 32)
  typingStart = performance.now()
  isTyping.value = true
  const tick = (now) => {
    if (!isTyping.value) return
    const ratio = Math.min(1, (now - typingStart) / typingDuration)
    typedCount.value = Math.min(typingTotal, Math.max(1, Math.floor(ratio * typingTotal)))
    scrollToLatest()
    if (ratio >= 1) {
      typedCount.value = typingTotal
      isTyping.value = false
      rafId = 0
      scrollToLatest()
      return
    }
    rafId = requestAnimationFrame(tick)
  }
  rafId = requestAnimationFrame(tick)
}

function skipTyping() {
  stopTyping()
  typedCount.value = speechText.value.length
  scrollToLatest()
}

watch(
  () => [props.frame?.key, props.frame?.speechId],
  () => startTyping(),
  { immediate: true },
)

onBeforeUnmount(() => {
  stopTyping()
})

const stanceLabel = computed(() => {
  const label = props.frame?.turn?.top_stance_label
  return label ? String(label) : ''
})

function fmtInt(value) {
  const n = Number(value)
  if (!Number.isFinite(n)) return '0'
  return Math.round(n).toLocaleString('en-US')
}

const usage = computed(() => props.frame?.turn?.usage || null)

const tokensText = computed(() => {
  const u = usage.value
  if (!u) return '—'
  const total = Number(u.total_tokens)
  if (Number.isFinite(total)) return fmtInt(total)
  const input = Number(u.input_tokens) || 0
  const output = Number(u.output_tokens) || 0
  if (input || output) return fmtInt(input + output)
  return '—'
})

const tokenSub = computed(() => {
  const u = usage.value
  if (!u) return props.frame?.synthetic ? '回合级降级，无逐条计量' : '未记录 Token'
  return `${fmtInt(u.input_tokens)} 入 / ${fmtInt(u.output_tokens)} 出`
})

const judgeText = computed(() => {
  const judge = props.frame?.judge
  return judge == null ? '—' : `${(judge * 100).toFixed(1)}%`
})

const judgeSub = computed(() => {
  const source = props.frame?.judgeSource
  if (source === 'round') return `本回合裁判 · ${props.frame?.record?.judge_samples ? props.frame.record.judge_samples + ' 样本' : '评估'}`
  if (source === 'previous') return '沿用上一回合评估'
  return '本回合尚未评估'
})

const maxShift = computed(() => {
  const shares = props.frame?.shares || []
  if (!shares.length) return { text: '—', option: '' }
  const winner = shares.reduce(
    (best, item) => (Math.abs(item.delta) > Math.abs(best.delta) ? item : best),
    shares[0],
  )
  return { text: `${winner.deltaText} ${winner.arrow}`, option: winner.option }
})

const logEntries = computed(() => {
  const list = props.frames || []
  const total = list.length
  if (!total) return []
  const idx = activeIndex.value < 0 ? total - 1 : activeIndex.value
  const windowSize = Math.min(5, total)
  const start = Math.max(0, Math.min(idx - 2, total - windowSize))
  return list.slice(start, start + windowSize)
})

defineExpose({ skipTyping })
</script>
<style scoped>
.detail-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.detail-head {
  gap: 8px;
}

.detail-mark {
  display: inline-block;
  width: 3px;
  height: 11px;
  margin-right: 7px;
  border-radius: 2px;
  background: var(--df-cyan);
  box-shadow: 0 0 9px var(--df-cyan);
  vertical-align: -1px;
}

.detail-strike {
  flex: 0 0 auto;
  padding: 1px 7px;
  border: 1px solid var(--df-primary-border);
  border-radius: 6px;
  background: rgba(7, 11, 20, 0.6);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
}

.detail-empty {
  padding: 26px 16px;
  text-align: center;
  font-size: 12.5px;
}

.detail-body {
  padding: 11px 12px 10px;
  min-width: 0;
}

.speaker-row {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}

.speaker-avatar {
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  color: #08101c;
  font-size: 15px;
  font-weight: 800;
  box-shadow: 0 0 18px -5px var(--agent-color);
}

.speaker-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.speaker-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 7px;
  min-width: 0;
}

.speaker-name {
  font-size: 13.5px;
  color: var(--df-text-strong);
  white-space: nowrap;
}

.speaker-skill {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 1px 7px;
  border: 1px solid transparent;
  border-radius: 999px;
  font-size: 10px;
  line-height: 1.5;
  letter-spacing: 0.03em;
  white-space: nowrap;
}

.speaker-skill.tone-amber {
  color: var(--df-amber);
  background: var(--df-amber-soft);
  border-color: rgba(245, 158, 11, 0.32);
}

.speaker-skill.tone-crimson {
  color: #FCA5B5;
  background: var(--df-crimson-soft);
  border-color: rgba(244, 63, 94, 0.35);
}

.speaker-skill.tone-emerald {
  color: #6EE7B7;
  background: var(--df-emerald-soft);
  border-color: rgba(16, 185, 129, 0.35);
}

.speaker-skill.tone-cyan {
  color: var(--df-cyan);
  background: var(--df-cyan-soft);
  border-color: var(--df-primary-border);
}

.speaker-skill.tone-violet {
  color: #C4B5FD;
  background: var(--df-violet-soft);
  border-color: var(--df-violet-border);
}

.speaker-final {
  font-size: 10px;
  padding: 1px 6px;
}

.speaker-role {
  font-size: 10.5px;
  line-height: 1.4;
  color: var(--df-text-dim);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.speech-quote {
  position: relative;
  margin: 10px 0 6px;
  padding: 9px 10px 9px 12px;
  border: 1px solid var(--df-border);
  border-left: 2px solid var(--agent-color);
  border-radius: 0 9px 9px 0;
  background: linear-gradient(135deg, rgba(11, 17, 32, 0.9), rgba(17, 25, 40, 0.5));
  min-width: 0;
}

.speech-quote.is-empty {
  border-left-color: var(--df-border-strong);
}

.quote-mark {
  position: absolute;
  left: 6px;
  top: 0;
  font-size: 24px;
  line-height: 1;
  color: var(--agent-color);
  opacity: 0.32;
  font-family: Georgia, 'Times New Roman', serif;
  pointer-events: none;
}

.speech-text {
  margin: 0;
  max-height: 148px;
  overflow-y: auto;
  padding-right: 2px;
  font-size: 12px;
  line-height: 1.72;
  color: var(--df-text);
  white-space: pre-wrap;
  word-break: break-word;
  scrollbar-width: thin;
}

.speech-quote.is-empty .speech-text {
  color: var(--df-text-dim);
  font-style: italic;
}

.speech-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 5px 8px;
  margin-bottom: 8px;
  min-width: 0;
}

.stance-line {
  flex: 1;
  min-width: 0;
  font-size: 10.5px;
  line-height: 1.4;
  color: var(--df-text-dim);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.stance-line b {
  color: var(--df-text-soft);
  font-weight: 600;
}

.jump-btn {
  flex: 0 0 auto;
  padding: 3px 9px;
  font-size: 10.5px;
  line-height: 1.5;
}

.strike-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}

.stat-box {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
  padding: 6px 7px;
  border: 1px solid var(--df-border);
  border-radius: 8px;
  background: rgba(7, 11, 20, 0.45);
}

.stat-label {
  font-size: 9.5px;
  letter-spacing: 0.04em;
  color: var(--df-text-dim);
  white-space: nowrap;
}

.stat-value {
  font-size: 14px;
  line-height: 1.3;
  font-weight: 800;
  color: var(--df-text-strong);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.stat-sub {
  font-size: 9.5px;
  line-height: 1.35;
  color: var(--df-text-soft);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.battle-log {
  margin-top: auto;
  border-top: 1px solid var(--df-border);
  padding: 9px 12px 11px;
  min-width: 0;
}

.log-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}

.log-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 700;
  color: var(--df-text-strong);
}

.log-icon {
  display: inline-block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--df-amber);
  box-shadow: 0 0 8px var(--df-amber);
}

.log-sub {
  font-size: 10px;
  color: var(--df-text-dim);
}

.log-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.log-row {
  display: grid;
  grid-template-columns: 40px 8px minmax(48px, 1fr) auto auto;
  align-items: center;
  gap: 5px;
  width: 100%;
  min-width: 0;
  padding: 5px 7px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: rgba(11, 17, 32, 0.4);
  color: var(--df-text-soft);
  font-family: inherit;
  font-size: 11px;
  line-height: 1.4;
  text-align: left;
  cursor: pointer;
  transition: background 0.16s ease, border-color 0.16s ease;
}

.log-row:hover {
  background: rgba(22, 32, 51, 0.75);
  border-color: var(--df-border);
}

.log-row:focus-visible {
  outline: 2px solid var(--df-cyan);
  outline-offset: 1px;
}

.log-row.active {
  border-color: var(--df-primary-border);
  background: var(--df-cyan-soft);
}

.log-label {
  font-size: 10.5px;
  font-weight: 700;
  color: var(--df-text-soft);
  white-space: nowrap;
}

.log-row.active .log-label {
  color: var(--df-cyan);
}

.log-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  box-shadow: 0 0 7px -1px currentColor;
}

.log-name {
  min-width: 0;
  color: var(--df-text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.log-skill {
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 9.5px;
  line-height: 1.5;
  white-space: nowrap;
  background: rgba(148, 163, 184, 0.12);
  color: var(--df-text-soft);
}

.log-skill.tone-amber {
  color: var(--df-amber);
  background: var(--df-amber-soft);
}

.log-skill.tone-crimson {
  color: #FCA5B5;
  background: var(--df-crimson-soft);
}

.log-skill.tone-emerald {
  color: #6EE7B7;
  background: var(--df-emerald-soft);
}

.log-skill.tone-cyan {
  color: var(--df-cyan);
  background: var(--df-cyan-soft);
}

.log-skill.tone-violet {
  color: #C4B5FD;
  background: var(--df-violet-soft);
}

.log-delta {
  display: inline-flex;
  align-items: baseline;
  gap: 2px;
  font-size: 10.5px;
  white-space: nowrap;
}

.log-delta i {
  font-style: normal;
  font-size: 8.5px;
}

.log-delta.up {
  color: #34D399;
}

.log-delta.down {
  color: #FB7185;
}

.log-delta.flat {
  color: var(--df-text-dim);
}

.log-empty {
  margin: 4px 0 0;
  font-size: 11px;
}

.detail-card {
  --hero-color: var(--df-cyan);
  --hero-glow: var(--df-cyan);
}

.dialog-speaker-row {
  align-items: flex-end;
  gap: 10px;
  padding-bottom: 2px;
  min-width: 0;
}

.dialog-portrait {
  position: relative;
  flex: 0 0 auto;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  width: 92px;
  height: 122px;
  overflow: hidden;
  border: 1px solid color-mix(in srgb, var(--hero-color) 52%, var(--df-border));
  border-radius: 14px 14px 10px 10px;
  background:
    radial-gradient(ellipse at 50% 12%, color-mix(in srgb, var(--hero-color) 40%, transparent), transparent 62%),
    linear-gradient(180deg, rgba(15, 23, 42, 0.75), rgba(7, 11, 20, 0.4));
  box-shadow:
    inset 0 0 24px -12px var(--hero-color),
    0 0 22px -12px var(--hero-glow);
}

.portrait-halo {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 110px;
  height: 110px;
  margin: -54px 0 0 -55px;
  border-radius: 50%;
  background: repeating-conic-gradient(
    from 0deg,
    color-mix(in srgb, var(--hero-color) 30%, transparent) 0deg 12deg,
    transparent 12deg 30deg
  );
  opacity: 0.32;
  animation: portrait-halo-spin 16s linear infinite;
}

@keyframes portrait-halo-spin {
  to {
    transform: rotate(360deg);
  }
}

.portrait-pedestal {
  position: absolute;
  left: 50%;
  bottom: 5px;
  width: 74px;
  height: 14px;
  margin-left: -37px;
  border-radius: 50%;
  border: 1px solid color-mix(in srgb, var(--hero-color) 65%, transparent);
  background: radial-gradient(ellipse at 50% 50%, color-mix(in srgb, var(--hero-color) 55%, transparent), transparent 74%);
  box-shadow: 0 0 14px -2px var(--hero-glow);
  pointer-events: none;
}

.dialog-portrait :deep(.chibi-sprite) {
  position: relative;
  z-index: 1;
  margin-bottom: 6px;
}

.dialog-main {
  gap: 2px;
}

.dialog-main .speaker-name {
  display: block;
  font-size: 14px;
  line-height: 1.4;
  white-space: normal;
  overflow-wrap: anywhere;
  white-space: normal;
}

.hero-badge {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  max-width: 100%;
  padding: 1px 6px;
  border: 1px solid color-mix(in srgb, var(--hero-color) 50%, transparent);
  border-radius: 999px;
  background: color-mix(in srgb, var(--hero-color) 18%, rgba(7, 11, 20, 0.76));
  color: #F8FAFC;
  font-size: 9.5px;
  font-weight: 700;
  line-height: 1.45;
  white-space: nowrap;
}

.hero-badge i {
  flex: 0 0 auto;
  font-style: normal;
  font-size: 9.5px;
  line-height: 1;
  color: var(--hero-color);
}

.hero-skill-title {
  display: inline-flex;
  align-items: center;
  align-self: flex-start;
  gap: 3px;
  max-width: 100%;
  margin-top: 1px;
  padding: 1px 7px;
  border: 1px solid color-mix(in srgb, #FBBF24 46%, transparent);
  border-radius: 6px;
  background: linear-gradient(90deg, rgba(120, 53, 15, 0.5), rgba(7, 11, 20, 0.32));
  color: #FDE68A;
  font-size: 10.5px;
  font-weight: 800;
  line-height: 1.45;
  letter-spacing: 0.04em;
  white-space: normal;
  overflow-wrap: anywhere;
  text-shadow: 0 0 12px rgba(251, 191, 36, 0.55);
}

.hero-skill-title i {
  font-style: normal;
  font-size: 10px;
  color: var(--hero-color);
  text-shadow: 0 0 8px var(--hero-glow);
}

.game-dialog-bubble {
  margin: 10px 0 6px;
  padding: 10px 10px 7px 12px;
  border: 1px solid color-mix(in srgb, var(--hero-color) 34%, var(--df-border));
  border-left: 2px solid var(--hero-color);
  border-radius: 10px;
  background:
    linear-gradient(160deg, rgba(9, 14, 26, 0.93), rgba(17, 25, 40, 0.58));
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.04),
    0 0 20px -14px var(--hero-glow);
}

.game-dialog-bubble.is-typing {
  border-color: color-mix(in srgb, var(--hero-color) 55%, var(--df-border));
}

.speech-scroll {
  max-height: 148px;
  overflow-y: auto;
  padding-right: 2px;
  scrollbar-width: thin;
}

.speech-scroll .speech-text {
  max-height: none;
  overflow: visible;
  padding-right: 0;
}

.typing-caret {
  display: inline-block;
  width: 2px;
  height: 1.05em;
  margin-left: 2px;
  vertical-align: -2px;
  border-radius: 1px;
  background: var(--hero-color);
  box-shadow: 0 0 8px var(--hero-glow);
  animation: caret-blink 0.74s steps(1, end) infinite;
}

@keyframes caret-blink {
  50% {
    opacity: 0;
  }
}

.dialog-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 4px 8px;
  margin-top: 5px;
  min-width: 0;
}

.dialog-hint {
  font-size: 9px;
  line-height: 1.4;
  letter-spacing: 0.04em;
  color: var(--df-text-dim);
}

.skip-typing-btn {
  flex: 0 0 auto;
  padding: 2px 8px;
  font-size: 10px;
  line-height: 1.5;
  white-space: nowrap;
}

@media (max-width: 640px) {
  .detail-body {
    padding: 9px 10px 9px;
  }

  .speech-text {
    max-height: 132px;
    font-size: 11.5px;
    line-height: 1.66;
  }

  .battle-log {
    padding: 8px 10px 10px;
  }

  .log-row {
    grid-template-columns: 36px 7px minmax(40px, 1fr) auto auto;
    gap: 4px;
    padding: 5px 6px;
  }

  .stat-value {
    font-size: 12.5px;
  }

  .stat-box {
    padding: 5px 6px;
  }
}


@media (max-width: 640px) {
  .dialog-speaker-row {
    gap: 8px;
  }

  .dialog-portrait {
    width: 82px;
    height: 104px;
    border-radius: 12px 12px 9px 9px;
  }

  .dialog-portrait :deep(.chibi-sprite) {
    width: 76px !important;
    height: 91px !important;
    margin-bottom: 5px;
  }

  .dialog-main .speaker-name {
    font-size: 13px;
  }

  .hero-badge {
    font-size: 9px;
    padding: 0 5px;
  }

  .hero-skill-title {
    font-size: 10px;
    padding: 1px 5px;
  }

  .speech-scroll {
    max-height: 132px;
  }

  .dialog-hint {
    font-size: 8.5px;
  }

  .dialog-footer {
    gap: 3px 6px;
  }

  .skip-typing-btn {
    padding: 2px 6px;
    font-size: 9.5px;
  }
}</style>
