// 角色固定语义色（任务书 2.1）：内置三类角色写死语义色，其余角色按 id 稳定哈希到调色板。
// 后端 /api/meta 也会带 agent.color，但前端颜色以这里为唯一口径，保证气泡、配置页、
// 图表图例里同一个角色始终是同一个颜色。
const FIXED_ROLE_COLORS = {
  market: '#D97706',
  finance: '#059669',
  risk: '#7C3AED',
}
const CUSTOM_PALETTE = ['#0284C7', '#DB2777', '#4F46E5', '#0D9488', '#EA580C']
const FALLBACK_COLOR = '#94A3B8'

export function getRoleColor(roleId) {
  const id = String(roleId || '')
  if (FIXED_ROLE_COLORS[id]) return FIXED_ROLE_COLORS[id]
  if (!id) return FALLBACK_COLOR
  let hash = 0
  for (let i = 0; i < id.length; i += 1) {
    hash = (hash * 31 + id.charCodeAt(i)) >>> 0
  }
  return CUSTOM_PALETTE[hash % CUSTOM_PALETTE.length]
}
