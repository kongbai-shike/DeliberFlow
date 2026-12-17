/**
 * 浏览器本地存储：
 * - getClientId：匿名客户端标识（localStorage，随每个 /api 请求的 X-Client-Id 发送）
 * - Setup 草稿：sessionStorage（按标签页隔离，只防刷新丢失；新标签页永远空白）
 * - 自定义角色收藏 / 本地会议存档：localStorage（用户个人本地留存）
 * 所有读写都做了异常兜底：隐私模式 / 存储满时不抛错，只降级成空数据。
 */

const CLIENT_ID_KEY = 'df_client_id'
const SETUP_DRAFT_KEY = 'df_setup_draft_v1'
const FAVORITE_AGENTS_KEY = 'df_favorite_agents_v1'
const LOCAL_RUNS_KEY = 'df_local_runs_v1'
const MAX_LOCAL_RUNS = 12
const MAX_FAVORITE_AGENTS = 50
const MEMORY_PREFIX = '__df_memory__'

let memoryClientId = ''

function memoryGet(key) {
  try {
    return window.sessionStorage.getItem(MEMORY_PREFIX + key)
  } catch (_) {
    return null
  }
}

function memorySet(key, value) {
  try {
    window.sessionStorage.setItem(MEMORY_PREFIX + key, value)
  } catch (_) {}
}

function readJson(storage, key, fallback) {
  try {
    const raw = storage.getItem(key)
    if (!raw) return fallback
    const parsed = JSON.parse(raw)
    return parsed ?? fallback
  } catch (_) {
    return fallback
  }
}

function writeJson(storage, key, value) {
  try {
    storage.setItem(key, JSON.stringify(value))
    return true
  } catch (_) {
    return false
  }
}

function newClientId() {
  try {
    if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
      return `c_${crypto.randomUUID()}`
    }
  } catch (_) {}
  return `c_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 12)}`
}

/** 每次请求都调用；首次生成后写入 localStorage，同一浏览器保持稳定。 */
export function getClientId() {
  if (memoryClientId) return memoryClientId
  try {
    let id = window.localStorage.getItem(CLIENT_ID_KEY)
    if (!id) {
      id = newClientId()
      window.localStorage.setItem(CLIENT_ID_KEY, id)
    }
    memoryClientId = id
    return id
  } catch (_) {
    memoryClientId = memoryGet(CLIENT_ID_KEY) || newClientId()
    memorySet(CLIENT_ID_KEY, memoryClientId)
    return memoryClientId
  }
}

function cleanText(value, limit) {
  const text = String(value ?? '').trim()
  return limit && text.length > limit ? text.slice(0, limit) : text
}

// ---------- Setup 当前标签页草稿（sessionStorage） ----------

export function loadSetupDraft() {
  try {
    const parsed = JSON.parse(window.sessionStorage.getItem(SETUP_DRAFT_KEY) || 'null')
    return parsed && typeof parsed === 'object' ? parsed : null
  } catch (_) {
    return null
  }
}

export function saveSetupDraft(draft) {
  if (!draft || typeof draft !== 'object') return false
  try {
    window.sessionStorage.setItem(SETUP_DRAFT_KEY, JSON.stringify(draft))
    return true
  } catch (_) {
    return false
  }
}

export function clearSetupDraft() {
  try {
    window.sessionStorage.removeItem(SETUP_DRAFT_KEY)
  } catch (_) {}
}

// ---------- 常用自定义角色收藏（localStorage） ----------

function sanitizeFavorite(item) {
  if (!item || typeof item !== 'object') return null
  const name = cleanText(item.name, 80)
  if (!name) return null
  return {
    name,
    role: cleanText(item.role, 300),
    stance: cleanText(item.stance, 500),
    persona: cleanText(item.persona, 4000),
    mandate: cleanText(item.mandate, 4000),
  }
}

export function listFavoriteAgents() {
  let items = readJson(window.localStorage, FAVORITE_AGENTS_KEY, [])
  if (!Array.isArray(items)) items = []
  return items.map(sanitizeFavorite).filter(Boolean).slice(0, MAX_FAVORITE_AGENTS)
}

export function saveFavoriteAgent(agent) {
  const clean = sanitizeFavorite(agent)
  if (!clean) return false
  const next = [clean, ...listFavoriteAgents().filter((item) => item.name !== clean.name)]
    .slice(0, MAX_FAVORITE_AGENTS)
  return writeJson(window.localStorage, FAVORITE_AGENTS_KEY, next)
}

export function deleteFavoriteAgent(name) {
  const target = cleanText(name, 80)
  const next = listFavoriteAgents().filter((item) => item.name !== target)
  return writeJson(window.localStorage, FAVORITE_AGENTS_KEY, next)
}

// ---------- 我的本地会议存档（localStorage） ----------

function readLocalRunRecords() {
  const records = readJson(window.localStorage, LOCAL_RUNS_KEY, [])
  if (!Array.isArray(records)) return []
  return records.filter((record) => record && record.run_id && record.summary)
}

function writeLocalRunRecords(records) {
  return writeJson(window.localStorage, LOCAL_RUNS_KEY, records)
}

function buildLocalSummary(runId, data) {
  const facts = data?.facts && typeof data.facts === 'object' ? data.facts : {}
  const summary = data?.summary && typeof data.summary === 'object' ? data.summary : {}
  const config = data?.config && typeof data.config === 'object' ? data.config : {}
  const decision = facts.decision && typeof facts.decision === 'object' ? facts.decision : {}
  const unresolved = Array.isArray(facts.unresolved) ? facts.unresolved : []
  const drift = Array.isArray(facts.drift) ? facts.drift : []
  return {
    run_id: runId,
    topic: summary.topic || config.topic || '未命名会议',
    mode: summary.mode || config.mode || 'delphi',
    status: summary.status || facts.status || '',
    status_label: summary.status_label || facts.status_label || '',
    consensus: summary.consensus ?? facts.consensus ?? 0,
    recommended_option: summary.recommended_option ?? facts.recommended_option ?? '',
    recommended_probability: summary.recommended_probability ?? facts.recommended_probability ?? 0,
    confidence: summary.confidence ?? facts.confidence ?? 0,
    rounds_held: summary.rounds_held ?? facts.rounds_held ?? 0,
    unresolved_count: summary.unresolved_count ?? unresolved.length,
    drift_count: summary.drift_count ?? drift.filter((item) => item?.label === 'drift').length,
    decision_verdict: summary.decision_verdict || decision.verdict || '',
    decision_label: summary.decision_label || decision.label || '',
    decision_headline: summary.decision_headline || decision.headline || '',
    created_at: summary.created_at || new Date().toISOString(),
    stance_options: summary.stance_options || config.stance_options || [],
    stance_ready: Boolean(summary.stance_ready),
    owner_client_id: summary.owner_client_id || getClientId(),
    local: true,
  }
}

/**
 * 保存一场会议的本地副本：整份详情 + 摘要。重复 run_id 覆盖，最多保留 12 场。
 * 注意：只是 localStorage 备份；服务器 runs/ 仍会被「全部存档 / 仅看本机」正常读取。
 */
export function saveLocalRun(runId, data) {
  const id = cleanText(runId, 200)
  if (!id || !data || typeof data !== 'object') return false
  const record = {
    run_id: id,
    saved_at: new Date().toISOString(),
    summary: buildLocalSummary(id, data),
    data,
  }
  const existing = readLocalRunRecords()
  const next = [record, ...existing.filter((item) => item.run_id !== id)].slice(0, MAX_LOCAL_RUNS)
  if (writeLocalRunRecords(next)) return true
  // 存储空间不足：优先保住最近 3 场，再试一次。
  return writeLocalRunRecords(next.slice(0, 3))
}

/** 本地历史列表：返回与 /api/runs 相同形状的摘要，附带 local=true 与 saved_at。 */
export function listLocalRuns() {
  return readLocalRunRecords()
    .map((record) => ({
      ...record.summary,
      run_id: record.run_id,
      local: true,
      saved_at: record.saved_at || record.summary.created_at || '',
    }))
    .sort((a, b) => String(b.created_at || b.saved_at || '').localeCompare(String(a.created_at || a.saved_at || '')))
}

/** 读取本地存档详情；找不到返回 null。 */
export function getLocalRun(runId) {
  const id = cleanText(runId, 200)
  if (!id) return null
  const record = readLocalRunRecords().find((item) => item.run_id === id)
  if (!record || !record.data || typeof record.data !== 'object') return null
  return record.data
}

export function deleteLocalRun(runId) {
  const id = cleanText(runId, 200)
  if (!id) return false
  const next = readLocalRunRecords().filter((item) => item.run_id !== id)
  return writeLocalRunRecords(next)
}

export function clearLocalRuns() {
  try {
    window.localStorage.removeItem(LOCAL_RUNS_KEY)
    return true
  } catch (_) {
    return false
  }
}
