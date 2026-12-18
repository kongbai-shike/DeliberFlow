// T-018：10 套独立职业的 Q 版 RPG 角色池。
// 按「角色名 + 角色定位」关键词为每场会议里的参战角色匹配最贴合的职业；
// 同一场出现同倾向角色时，按职业池顺位分配未占用职业，确保最多 10 人同场不撞职业。
// 本文件只放纯数据与分配算法，SVG 绘制在 components/ChibiSprite.vue。

export const CHIBI_HEROES = [
  {
    id: 'paladin',
    name: '圣剑勇者',
    title: '圣剑勇者',
    skillName: '弧光剑气斩',
    fxType: 'sword',
    glyph: '⚔',
    color: '#FBBF24',
    glow: '#F59E0B',
    accent: '#FEF3C7',
    keywords: {
      市场: 4, 销售: 4, 增长: 4, 商务: 4, 渠道: 3, 开拓: 3, 营销: 4, 执行: 3,
      总经理: 4, 创始人: 4, 老板: 3, ceo: 4, 产品: 2, 决策: 3,
    },
  },
  {
    id: 'mage',
    name: '星界法师',
    title: '星界法师',
    skillName: '奥术星弹',
    fxType: 'star',
    glyph: '✦',
    color: '#38BDF8',
    glow: '#0284C7',
    accent: '#BAE6FD',
    keywords: {
      战略: 5, 咨询: 4, 研究: 4, 分析: 3, 策划: 3, 智囊: 4, 学者: 4, 教授: 4,
      洞察: 4, 策略: 4, 产品经理: 3, 行业: 3, 专家: 2, 商业分析: 4,
    },
  },
  {
    id: 'shield',
    name: '铁壁盾卫',
    title: '铁壁盾卫',
    skillName: '圣盾震荡波',
    fxType: 'shield',
    glyph: '⛨',
    color: '#34D399',
    glow: '#059669',
    accent: '#A7F3D0',
    keywords: {
      风控: 5, 风险: 4, 合规: 5, 法务: 5, 法律: 5, 审计: 4, 内控: 5, 数据合规: 4,
      隐私: 3, 安全: 2, 守门: 3,
    },
  },
  {
    id: 'assassin',
    name: '影刃刺客',
    title: '影刃刺客',
    skillName: '绯红十字影袭',
    fxType: 'dagger',
    glyph: '🗡',
    color: '#FB7185',
    glow: '#E11D48',
    accent: '#FECDD3',
    keywords: {
      竞品: 5, 对手: 4, 情报: 5, 谈判: 4, 反方: 4, 质疑: 4, 批评: 4, 挑剔: 4,
      媒体: 4, 竞争: 4, 影子: 3, 挑战: 3,
    },
  },
  {
    id: 'alchemist',
    name: '炼金术士',
    title: '炼金术士',
    skillName: '琥珀魔药爆弹',
    fxType: 'potion',
    glyph: '⚗',
    color: '#F59E0B',
    glow: '#D97706',
    accent: '#FDE68A',
    keywords: {
      财务: 5, 成本: 5, 会计: 5, 预算: 5, 投资: 4, 收益: 4, 定价: 4, 资金: 4,
      税务: 5, 精算: 5, 利润: 4, 回本: 3, 现金流: 4,
    },
  },
  {
    id: 'ranger',
    name: '逐风游侠',
    title: '逐风游侠',
    skillName: '翠绿破风箭',
    fxType: 'arrow',
    glyph: '➶',
    color: '#4ADE80',
    glow: '#16A34A',
    accent: '#DCFCE7',
    keywords: {
      供应链: 5, 物流: 5, 运营: 4, 交付: 4, 生产: 4, 采购: 4, 制造: 4, 库存: 4,
      履约: 3, 订单: 3, 现场: 3, 渠道运营: 3,
    },
  },
  {
    id: 'engineer',
    name: '发条技师',
    title: '发条技师',
    skillName: '电光脉冲激光',
    fxType: 'laser',
    glyph: '⚙',
    color: '#22D3EE',
    glow: '#0891B2',
    accent: '#CFFAFE',
    keywords: {
      技术: 5, 工程: 4, 研发: 5, 架构: 4, 算法: 5, 数字化: 4, 数据: 4, 系统: 4,
      it: 4, cto: 4, 首席技术: 4, 运维: 4, 程序员: 5, ai: 3, 自动化: 4,
    },
  },
  {
    id: 'priest',
    name: '圣光祭司',
    title: '圣光祭司',
    skillName: '共鸣圣愈光柱',
    fxType: 'holy',
    glyph: '✚',
    color: '#FDE68A',
    glow: '#F59E0B',
    accent: '#FFFBEB',
    keywords: {
      客服: 5, 用户: 4, 体验: 4, 人力: 5, 人事: 5, hr: 4, 品牌: 4, 公关: 4,
      文化: 3, 教育: 4, 关怀: 4, 公益: 5, 员工: 4, 培训: 4, 社工: 5, 医疗: 3,
    },
  },
  {
    id: 'lancer',
    name: '雷霆枪骑',
    title: '雷霆枪骑',
    skillName: '紫电雷枪突刺',
    fxType: 'thunder',
    glyph: '⚡',
    color: '#A78BFA',
    glow: '#7C3AED',
    accent: '#DDD6FE',
    keywords: {
      政策: 5, 监管: 4, 政府: 4, 国际: 4, 宏观: 4, 地缘: 5, 海外: 4, 军事: 5,
      能源: 3, 区域: 3, 扩张: 3, 安全: 2,
    },
  },
  {
    id: 'astrologer',
    name: '时空占星',
    title: '时空占星',
    skillName: '星银裁决法阵',
    fxType: 'astral',
    glyph: '✧',
    color: '#C4B5FD',
    glow: '#8B5CF6',
    accent: '#EDE9FE',
    keywords: {
      数据科学: 5, 趋势: 4, 未来: 4, 长期: 4, 可持续: 5, 环境: 4, 生态: 4, 社会: 3,
      预测: 4, 占星: 5, 愿景: 4, 人类: 3, esg: 5, 科技趋势: 4,
    },
  },
]

const HERO_MAP = Object.fromEntries(CHIBI_HEROES.map((hero) => [hero.id, hero]))

export function heroById(id) {
  return HERO_MAP[id] || CHIBI_HEROES[0]
}

function hashString(value) {
  const text = String(value || '')
  let hash = 0
  for (let i = 0; i < text.length; i += 1) {
    hash = (hash * 31 + text.charCodeAt(i)) >>> 0
  }
  return hash
}

function agentKey(agent, index = 0) {
  return String(agent?.id ?? agent?.name ?? index)
}

function agentText(agent) {
  return `${agent?.name || ''} ${agent?.role || ''}`.toLowerCase()
}

function scoreHero(hero, text) {
  let score = 0
  for (const [word, weight] of Object.entries(hero.keywords || {})) {
    if (text.includes(String(word).toLowerCase())) score += Number(weight) || 1
  }
  return score
}

/** 单个角色的兜底匹配（不保证同场唯一，用于未传 hero 的降级场景）。 */
export function heroForAgentMeta(agent) {
  const text = agentText(agent)
  let best = CHIBI_HEROES[0]
  let bestScore = -1
  for (const hero of CHIBI_HEROES) {
    const score = scoreHero(hero, text)
    if (score > bestScore) {
      best = hero
      bestScore = score
    }
  }
  if (bestScore > 0) return best
  return CHIBI_HEROES[hashString(agentKey(agent)) % CHIBI_HEROES.length]
}

/**
 * 给一场会议的全部参战角色分配唯一的 Q 版职业。
 * 返回值：Map<agentKey, hero>。最多 10 人，按需求上限；超过时循环复用兜底。
 */
export function assignHeroes(agents = []) {
  const list = Array.isArray(agents) ? agents : []
  const scored = list.map((agent, index) => {
    const text = agentText(agent)
    const scores = CHIBI_HEROES.map((hero) => scoreHero(hero, text))
    const best = scores.reduce((max, value) => Math.max(max, value), 0)
    return {
      agent,
      index,
      key: agentKey(agent, index),
      scores,
      best,
      hash: hashString(agentKey(agent, index)),
    }
  })
  // 匹配度高者先选职业；同分保持阵容顺序
  const order = scored
    .slice()
    .sort((a, b) => b.best - a.best || a.index - b.index)
  const used = new Set()
  const result = new Map()
  for (const item of order) {
    let hero = null
    if (item.best > 0) {
      const candidates = item.scores
        .map((score, i) => ({ score, hero: CHIBI_HEROES[i], i }))
        .filter((entry) => entry.score > 0 && !used.has(entry.hero.id))
        .sort((a, b) => b.score - a.score || a.i - b.i)
      if (candidates.length) hero = candidates[0].hero
    }
    if (!hero) {
      // 同倾向角色或毫无关键词时，从职业池顺位补一个未占用职业
      for (let k = 0; k < CHIBI_HEROES.length; k += 1) {
        const candidate = CHIBI_HEROES[(item.hash + k) % CHIBI_HEROES.length]
        if (!used.has(candidate.id)) {
          hero = candidate
          break
        }
      }
    }
    if (!hero) hero = CHIBI_HEROES[used.size % CHIBI_HEROES.length]
    used.add(hero.id)
    result.set(item.key, hero)
  }
  return result
}

export function heroForAgents(agents = [], agentId) {
  const map = assignHeroes(agents)
  return map.get(String(agentId)) || heroForAgentMeta({ id: agentId })
}

export function heroPalette(hero) {
  const safe = hero || CHIBI_HEROES[0]
  return { color: safe.color, glow: safe.glow, accent: safe.accent }
}
