import { getClientId } from './utils/clientStorage'

const BASE = '/api'

function withClientHeaders(headers = {}) {
  return { 'X-Client-Id': getClientId(), ...headers }
}

function detailText(detail, fallback) {
  if (Array.isArray(detail)) {
    const text = detail
      .map((item) => (typeof item === 'string' ? item : item?.msg || item?.message || ''))
      .filter(Boolean)
      .join('；')
    return text || fallback
  }
  if (detail && typeof detail === 'object') {
    return detail.msg || detail.message || detail.detail || fallback
  }
  return detail ? String(detail) : fallback
}

async function readError(res) {
  let message = res.statusText || `HTTP ${res.status}`
  try {
    const data = await res.json()
    message = detailText(data?.detail, message)
  } catch (_) {}
  const error = new Error(message)
  error.status = res.status
  return error
}

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    headers: withClientHeaders(options.headers || {}),
  })
  if (!res.ok) throw await readError(res)
  return res.json()
}

export function fetchMeta() {
  return request('/meta')
}

export function fetchRuns(options = {}) {
  const scope = options?.scope === 'mine' ? '?scope=mine' : ''
  return request(`/runs${scope}`)
}

export function fetchRun(runId) {
  return request(`/runs/${encodeURIComponent(runId)}`)
}

// 议题延申：把用户的一句话想法补成完整会议配置。
// 后端在模型失败时会降级返回兜底结果（degraded=true），所以这里
// 不该把非 2xx 之外的情况当错误——只有种子为空或内容被拦截才真 422。
export function expandTopicApi(seed, context = '', existingAgents = []) {
  return request('/topics/expand', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      seed,
      context,
      existing_agents: existingAgents,
    }),
  })
}

// 结构化论题补全：返回论题/背景/角色/核心论点/边界/方案/立场档位。
// 字段与 meeting/topic.py 的 normalize_structured_expansion 一致，
// 模型不可用时后端仍返回 degraded=true 的兜底结构；违禁/含义不明返回 rejected=true；
// 只有 raw_topic 空白/超长等输入问题才是 HTTP 422。
export function expandStructuredTopicApi(rawTopic, extraRequirements = '', existingAgents = []) {
  return request('/topic/expand', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      raw_topic: rawTopic,
      extra_requirements: extraRequirements,
      existing_agents: existingAgents,
    }),
  })
}

export function streamMeeting(payload, handlers) {
  const controller = new AbortController()
  fetch('/api/meetings/stream', {
    method: 'POST',
    headers: withClientHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
    signal: controller.signal,
  })
    .then(async (res) => {
      if (!res.ok || !res.body) {
        throw await readError(res)
      }
      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      function pump() {
        return reader.read().then(({ done, value }) => {
          if (done) return
          buffer += decoder.decode(value, { stream: true })
          let idx
          while ((idx = buffer.indexOf('\n\n')) >= 0) {
            const block = buffer.slice(0, idx)
            buffer = buffer.slice(idx + 2)
            handleBlock(block)
          }
          return pump()
        })
      }

      function handleBlock(block) {
        // SSE 块可能是 "data: {...}" 或 "event: message\ndata: {...}"
        const lines = block.split('\n')
        const dataLine = lines.find((l) => l.startsWith('data: '))
        if (!dataLine) return
        try {
          const event = JSON.parse(dataLine.slice(6))
          handlers.onEvent?.(event)
        } catch (_) {}
      }

      return pump()
    })
    .catch((err) => {
      if (err.name !== 'AbortError') handlers.onError?.(err)
    })

  return controller
}
