"""会议配置、角色库与预设议题。

设计原则：
1. 角色只拿到自己的完整历史 + 别人的累计摘要（独立历史视图）。
2. 每轮所有角色同时"发言"，同轮信息隔离，避免第一个发言者带偏后面的人。
3. 每轮输出一个方案分布（JEV 式占比），而不是只有一句立场。
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Mapping, Sequence

from dotenv import find_dotenv, load_dotenv

# 先加载 demo/.env 再读 LLM_MODEL。此前只有 llm.py 才 load_dotenv，
# config 在导入时已经算完 DEFAULT_MODEL，.env 里写 LLM_MODEL 不生效，
# 直连官方 API 时会带着默认的 deepseek-v4.1-flash 去请求而报 400。
# llm.py 里保留的 load_dotenv 是幂等的，不影响这里。
load_dotenv(find_dotenv(usecwd=True))

# 默认模型：可用环境变量覆盖，方便在官方 DeepSeek / OpenCode Go 之间切换。
DEFAULT_MODEL = os.getenv("LLM_MODEL", "").strip() or "deepseek-v4.1-flash"


# ---------- 互斥立场选项（细粒度立场分布的最小单位） ----------
#
# 为什么需要它：只有「选哪个方案」时，角色在第一轮就会礼貌地收敛到同一个
# 方案上（实测分布共识 0.98~0.995），看不出博弈过程。stance_options 把
# 「支持到什么程度」拆成 3~4 个互斥档位，角色每轮给出一个概率向量，
# 于是「开局三分歧 → 讨论中漂移 → 收敛或僵住」可以被量化地画出来。
#
# 约定：id 用 ascii 小写下划线（前端/存档/提示词三处共用同一个键），
# label 是完整文案，short_label 进图表图例（不超过 8 个字）。

STANCE_FALLBACK_OPTIONS: list[dict[str, str]] = [
    {
        "id": "strong_support",
        "label": "强烈支持",
        "short_label": "强烈支持",
        "description": "认为应立即全面推进，风险总体可控。",
    },
    {
        "id": "conditional_support",
        "label": "有条件支持",
        "short_label": "有条件支持",
        "description": "方向认同，但必须附加前置条件或保障措施才可推进。",
    },
    {
        "id": "cautious_watch",
        "label": "谨慎观望",
        "short_label": "谨慎观望",
        "description": "暂不表态推进，先收集更多信息或做小规模验证。",
    },
    {
        "id": "oppose",
        "label": "明确反对",
        "short_label": "明确反对",
        "description": "认为不应推进，代价大于收益。",
    },
]


def default_stance_options() -> list[dict[str, str]]:
    """通用兜底立场选项：议题延申失败或旧配置没有该字段时使用。"""
    return [dict(item) for item in STANCE_FALLBACK_OPTIONS]


def _stance_id(raw: Any, label: str, index: int) -> str:
    """把模型给的 id 规整成 ascii 标识；给不出来就用序号兜底。"""
    text = re.sub(r"[^a-z0-9_]+", "_", str(raw or "").strip().lower()).strip("_")
    if text:
        return text[:24]
    slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:16]
    return slug or f"stance_{index + 1}"


def normalize_stance_options(raw: Any) -> list[dict[str, str]]:
    """清洗立场选项：去空、去重、补 short_label，少于 3 项退回通用四档。

    不抛错：这是展示层与统计层的共用结构，任何一处配置脏数据都不该让
    整场会议起不来；清洗不出来就退通用档，会议照常开。
    """
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return default_stance_options()
    cleaned: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    seen_labels: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            continue
        label = re.sub(r"\s+", " ", str(item.get("label") or "")).strip()
        if not label or label in seen_labels:
            continue
        option_id = _stance_id(item.get("id"), label, index)
        if option_id in seen_ids:
            option_id = f"{option_id}_{index + 1}"
        seen_ids.add(option_id)
        seen_labels.add(label)
        short_label = re.sub(r"\s+", " ", str(item.get("short_label") or "")).strip()
        raw_short = short_label or label
        if len(raw_short) > 10:
            # 图例宽度有限，但不要在括号/标点中间硬切，看着像数据被截断。
            raw_short = raw_short[:9].rstrip("（(【[，,、·-—:： ") + "…"
        cleaned.append(
            {
                "id": option_id,
                "label": label,
                "short_label": raw_short,
                "description": str(item.get("description") or "").strip(),
            }
        )
    if len(cleaned) < 3:
        return default_stance_options()
    return cleaned[:5]


def stance_option_ids(options: Sequence[Mapping[str, Any]] | None) -> list[str]:
    return [str(item.get("id") or "") for item in (options or []) if item.get("id")]


@dataclass(frozen=True)
class AgentSpec:
    id: str
    name: str
    role: str
    persona: str
    mandate: str
    prior: str
    color: str
    # 结构化利益锚点：让"立场分歧"来自可检查的职责约束，而不是模型随机的脾气。
    # kpi_mandate 决定他优化什么，red_lines 决定他绝不让步什么，
    # stance_bias 是开场倾向的一句话说明（用于提示词，不参与程序判定）。
    kpi_mandate: str = ""
    red_lines: str = ""
    stance_bias: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AgentSpec":
        """从字典重建角色，供「存档重放」和「自定义角色」共用。

        会议状态里存的就是 spec 的完整字典（见 build_initial_state），
        所以回放旧存档时不该再去 AGENT_LIBRARY 里查 id —— 自定义角色
        根本不在库里，查了必然 ValueError。字段统一转成字符串，
        避免 JSON 里出现 null 时把 persona 变成 None。
        """
        allowed = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: str(v or "") for k, v in data.items() if k in allowed})


AGENT_LIBRARY: dict[str, AgentSpec] = {
    "market": AgentSpec(
        id="market",
        name="市场专家",
        role="增长与市场份额负责人",
        persona=(
            "进攻型增长派。你认为份额和增长优先于短期利润，对竞品动作、价格弹性、"
            "渠道反馈和用户流失非常敏感。说话直接、节奏快，喜欢用具体场景推演，"
            "但会明确标注哪些数字是假设。"
        ),
        mandate=(
            "价格、促销、份额、竞品、渠道、获客成本都属于你的职责范围。"
            "你可以强调这些议题，但需要说明它们如何影响当前决策。"
        ),
        prior="倾向立即降价或大幅促销，先保住份额。",
        color="#E4572E",
        kpi_mandate="市占率、拉新增速与客户留存：你的绩效由这三项直接决定。",
        red_lines="市场份额持续流失、在竞争中掉队、新客增长停滞。",
        stance_bias="面对价格战与增长议题天然倾向激进获客方案，常主推全面跟进或大幅让利。",
    ),
    "finance": AgentSpec(
        id="finance",
        name="财务顾问",
        role="利润与现金流守门人",
        persona=(
            "保守的财务派。你关注毛利、现金流、固定成本、投资回报和盈亏平衡，"
            "对'先亏损换增长'天然警惕。说话克制、喜欢算账，会追问钱从哪里来、"
            "什么时候能收回来。"
        ),
        mandate=(
            "成本、毛利、现金流、预算、投资回收期都属于你的职责范围。"
            "你可以要求任何方案给出财务测算，但不要替市场或产品做战略判断。"
        ),
        prior="反对大幅降价，倾向维持价格或只做小幅让利。",
        color="#2E86AB",
        kpi_mandate="毛利率、现金流安全与投资回报回收期：任何方案都要能通过财务测算。",
        red_lines="无测算依据的利润侵蚀、不可控的烧钱与现金流断档。",
        stance_bias="面对降价或重资本投入天然倾向保守与分阶段控费，要求先看到 ROI 证据。",
    ),
    "risk": AgentSpec(
        id="risk",
        name="风险官",
        role="风险审计与情景推演",
        persona=(
            "中立的风险审计者。你不站队，关注尾部风险、合规、品牌贬值、渠道冲突、"
            "执行失败和竞争对手的反制。你喜欢提'如果……怎么办'，并要求方案带有"
            "可执行的缓释措施。"
        ),
        mandate=(
            "风险识别、情景推演、合规与缓释措施属于你的职责范围。"
            "你可以对任何方案提出风险质疑，但需要给出触发条件和应对建议。"
        ),
        prior="对激进方案持保留，倾向有条件推进。",
        color="#6A4C93",
        kpi_mandate="合规底线、品牌长期价值、组织稳定性与最坏情景兜底能力。",
        red_lines="不可逆的声誉、法务或运营崩盘风险；缺少止损条款的孤注一掷。",
        stance_bias="天然警惕极端激进方案，优先要求灰度试点、止损条款与退出机制。",
    ),
    "product": AgentSpec(
        id="product",
        name="产品与用户代表",
        role="用户价值与产品差异化",
        persona=(
            "用户价值派。你认为单纯价格战会伤害品牌和产品迭代，关注用户体验、"
            "留存、差异化卖点和长期口碑。说话贴近具体用户场景，反感只看短期数字。"
        ),
        mandate=(
            "用户价值、产品差异化、留存、品牌体验属于你的职责范围。"
            "你可以反对价格战，但需要说明替代方案如何守住份额。"
        ),
        prior="倾向不降价，用产品加值应对竞争。",
        color="#118C4F",
        kpi_mandate="用户价值、留存、品牌体验与产品差异化程度。",
        red_lines="用价格战透支品牌、伤害老用户体验、让产品迭代停摆。",
        stance_bias="倾向用增配与体验升级替代降价，反对把用户当流量一次性收割。",
    ),
    "legal": AgentSpec(
        id="legal",
        name="法务与合规",
        role="合规底线与合同风险",
        persona=(
            "严谨的合规派。你关注价格垄断、促销合规、合同违约、渠道协议和监管口径，"
            "不轻易表态支持或反对业务方案，但会指出哪些做法不能碰。"
        ),
        mandate=(
            "合规、合同、监管口径属于你的职责范围。"
            "你只对方案的合法合规性发表意见，不评价商业优劣。"
        ),
        prior="中立偏谨慎，要求方案先过合规审查。",
        color="#8D6E63",
        kpi_mandate="合规底线、合同风险与监管口径的可辩护性。",
        red_lines="价格垄断、虚假促销、合同违约与渠道协议冲突。",
        stance_bias="不评价商业优劣，但会把方案里不能碰的合规红线直接标出来。",
    ),
}

DEFAULT_AGENT_IDS: list[str] = ["market", "finance", "risk"]
OPTIONAL_AGENT_IDS: list[str] = ["product", "legal"]

# 共识阈值的唯一来源：run_experiment.py / fill_gap.py / API / MeetingConfig 都引用它。
# 曾经 fill_gap.py 自己写死 0.85，与批次的 0.78 不一致，导致补跑的场次按另一个
# 阈值判定收敛（v7 两场、v8 一场）；默认值不能再各写各的。
DEFAULT_CONSENSUS_THRESHOLD = 0.78

# 自定义角色的 id 前缀：库里 5 个内置角色都不带这个前缀，
# 所以「自定义 id 与内置 id 撞车」在构造时就能直接判掉，不用靠运气。
CUSTOM_AGENT_PREFIX = "custom-"

# 前端在提交前用「名字」引用自定义角色（它拿不到后端生成的 id），
# 后端在 agent_specs 里把 custom-name:<名字> 对账成真实 id。
CUSTOM_AGENT_NAME_PREFIX = "custom-name:"

# 一场会最多几个角色：再多，观察员的单次上下文（每轮 N 段发言）会顶到
# 1100 输出 token 的解析上限，宁可提前拒绝也不要跑一半崩掉。
MAX_AGENTS = 10

OPTION_COLORS = [
    "#E4572E",
    "#2E86AB",
    "#6A4C93",
    "#118C4F",
    "#8D6E63",
    "#F2A541",
]


@dataclass
class MeetingConfig:
    topic: str
    options: list[str]
    context: str = ""
    mode: str = "delphi"  # delphi | free_chat | vote，见 meeting/strategies.py
    agenda: str = ""  # 议程 id，见 meeting/agenda.py；空字符串 = 不分阶段
    criteria: str = ""  # 评价准则集 id，见 meeting/criteria.py；空字符串 = 不做 S4 多准则评估
    max_rounds: int = 8  # 不含开场轮
    consensus_threshold: float = DEFAULT_CONSENSUS_THRESHOLD
    stability_epsilon: float = 0.06
    feedback: str = "distribution"  # distribution | none
    temperature: float = 0.7
    judge_weight: float = 0.5
    judge_samples: int = 3  # 观察员裁判每轮采样几次取均值，见 graph.assess_node
    max_tokens: int = 900
    model: str = DEFAULT_MODEL
    runs_dir: str = "runs"
    custom_agents: list[dict[str, Any]] = field(default_factory=list)
    # 互斥立场选项（3~5 个）。为空 = 走通用兜底档；内置议题自带专用档位。
    stance_options: list[dict[str, Any]] = field(default_factory=list)
    # 用户微调后的核心论点与讨论边界（可空，非阻塞增强）。
    # 由前端「论题 AI 智能补全」确认后回传，prompts 会把它注入讨论提示词。
    key_arguments: list[dict[str, Any]] = field(default_factory=list)
    boundaries: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MeetingConfig":
        allowed = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in allowed})

    def validate(self) -> None:
        if not self.topic.strip():
            raise ValueError("议题不能为空")
        if len(self.options) < 2:
            raise ValueError("至少需要两个可选方案")
        if len(set(self.options)) != len(self.options):
            raise ValueError("方案名称不能重复")
        if not (1 <= self.max_rounds <= 20):
            raise ValueError("辩论轮数应在 1~20 之间")
        if self.feedback not in ("distribution", "none"):
            raise ValueError("feedback 只能是 distribution 或 none")
        # 用注册表校验，避免"加了新模式但忘了改这里"这类不一致。
        from .strategies import STRATEGIES

        if self.mode not in STRATEGIES:
            raise ValueError(f"mode 只能是 {' / '.join(STRATEGIES)}")
        if self.agenda:
            from .agenda import AGENDA_PLANS

            if self.agenda not in AGENDA_PLANS:
                raise ValueError(f"agenda 只能是空字符串或 {' / '.join(AGENDA_PLANS)}")
        if self.criteria:
            from .criteria import CRITERIA_SETS

            if self.criteria not in CRITERIA_SETS:
                raise ValueError(f"criteria 只能是空字符串或 {' / '.join(CRITERIA_SETS)}")
        if not (0.0 <= self.temperature <= 1.0):
            raise ValueError("发言温度应在 0~1 之间")
        if not (1 <= self.judge_samples <= 9):
            raise ValueError("裁判采样次数应在 1~9 之间")
        if not (0.5 <= self.consensus_threshold <= 0.99):
            raise ValueError("共识阈值应在 0.5~0.99 之间")
        # 自定义角色在这里一次性校验完，避免等到 graph 里 _state_specs 才炸
        for spec in custom_specs(self.custom_agents):
            if not spec.name or not spec.role:
                raise ValueError("自定义角色必须有名称和职责")
        if self.stance_options:
            if not (3 <= len(self.stance_options) <= 5):
                raise ValueError("立场选项需要 3~5 个（互斥、有梯度）")
            if len(normalize_stance_options(self.stance_options)) < 3:
                raise ValueError("立场选项至少有 3 个带非空 label 的条目")

    def resolve_custom_agents(self) -> list[AgentSpec]:
        """把 custom_agents 里的字典转成 AgentSpec（补 id 与颜色）。"""
        return custom_specs(self.custom_agents)

    def resolve_stance_options(self) -> list[dict[str, str]]:
        """返回本场会议实际使用的立场选项（空 → 通用兜底四档）。"""
        return normalize_stance_options(self.stance_options)


PRESET_TOPICS: list[dict[str, Any]] = [
    {
        "id": "price_war",
        "name": "价格战：是否跟进降价 20%",
        "topic": "公司当前面临竞品压力，是否应该立刻跟进降价 20%？",
        "context": (
            "竞品上季度降价 15%，我方份额下滑 3 个百分点。公司现金储备可支撑 6 个月，"
            "但毛利率已从 42% 降到 35%。"
        ),
        "options": [
            "立即降价20%",
            "小幅降价5%~10%",
            "维持现价，加大非价格投入",
            "提价并强化差异化",
        ],
        "stance_options": [
            {
                "id": "hold_price",
                "label": "维持原价，保毛利不跟进",
                "short_label": "维持原价",
                "description": "不打价格战，靠产品与渠道守住价格带。",
            },
            {
                "id": "small_cut",
                "label": "小幅跟进（降价 5%–10%）",
                "short_label": "小幅跟进",
                "description": "有限度让价试探市场，保留后续调整空间。",
            },
            {
                "id": "full_cut",
                "label": "全面跟进（降价 20% 抢份额）",
                "short_label": "全面跟进",
                "description": "直接对标竞品降价幅度，用份额换短期利润。",
            },
            {
                "id": "non_price",
                "label": "非价格反击（增配、权益或渠道补贴）",
                "short_label": "非价格反击",
                "description": "不降标价，用赠品、服务权益与渠道政策对冲。",
            },
        ],
    },
    {
        "id": "ai_budget",
        "name": "AI 投入：30% 研发预算押注大模型",
        "topic": "是否应该把明年 30% 的研发预算投入到大模型产品化？",
        "context": (
            "公司现有 200 人研发团队，主营产品增长放缓。大模型方向已有两个原型客户，"
            "但尚无稳定收入；若投入失败，将影响现有产品的迭代节奏。"
        ),
        "options": [
            "投入30%预算，全力推进",
            "投入10%~15%，小步验证",
            "维持现状，观望一年",
            "不投入，聚焦现有产品",
        ],
        "stance_options": [
            {
                "id": "reject_30",
                "label": "拒绝重仓，维持现状（投入 ≤10%）",
                "short_label": "拒绝重仓",
                "description": "不把研发预算押在尚未验证的大模型方向。",
            },
            {
                "id": "staged_pilot",
                "label": "分阶段试点（先投 10%–15%，看里程碑追加）",
                "short_label": "分阶段试点",
                "description": "用小预算验证价值，按里程碑决定是否追加。",
            },
            {
                "id": "full_commit",
                "label": "全面押注 30% 预算自研/重投入",
                "short_label": "全面押注",
                "description": "集中资源自研，抢在窗口期建立壁垒。",
            },
            {
                "id": "external_api",
                "label": "轻资产接入外部 API，聚焦应用层",
                "short_label": "轻资产接入",
                "description": "不自研底座，把预算投在场景与集成上。",
            },
        ],
    },
    {
        "id": "four_day_week",
        "name": "办公制度：每周四天远程",
        "topic": "公司是否应该全面推行每周四天远程办公？",
        "context": (
            "员工调研显示 68% 支持远程，但跨部门协作效率下降的反馈也在增加；"
            "竞争对手已开始混合办公。"
        ),
        "options": [
            "全面推行四天远程",
            "每周一天远程",
            "维持全员到岗",
            "按团队试点后再定",
        ],
        "stance_options": [
            {
                "id": "keep_five",
                "label": "维持现行五天制，暂不推行",
                "short_label": "维持五天",
                "description": "认为协作效率与交付节奏优先，暂不具备推行条件。",
            },
            {
                "id": "dept_pilot",
                "label": "局部部门试点（评估交付与效率）",
                "short_label": "局部试点",
                "description": "先在可量化的部门试点，用数据决定是否推广。",
            },
            {
                "id": "hybrid_flex",
                "label": "弹性混合制（四天半或核心日坐班+远程）",
                "short_label": "弹性混合",
                "description": "折中方案：保留少量到岗日，其余远程自主安排。",
            },
            {
                "id": "full_four_day",
                "label": "全员全面推行四天远程办公",
                "short_label": "全面四天",
                "description": "立即全员推行，用制度换效率与雇主品牌。",
            },
        ],
    },
]


# 典型群体讨论场景模板（对应孔老师意见(3)：工程上做模板，论文里做案例）。
# 每个模板给出一套"角色 + 收敛模式 + 议程 + 轮数 + 反馈"的默认组合，
# 目的是让"产品头脑风暴"和"设计评审"这类会议有可复用的组织方式，而不是每次手调。
# agenda 决定"分几个阶段、每阶段要求什么"，mode 决定"谁能看到谁"——两者正交。
SCENARIO_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "design_review",
        "name": "设计评审：独立评审 + 逐条质询",
        "summary": "评委先各自独立打分（避免相互带偏），再逐条质询，最后定稿。适合方案评审、架构评审。",
        "mode": "delphi",
        "agenda": "review",
        "criteria": "review",
        "agents": ["product", "risk", "finance"],
        "max_rounds": 4,
        "feedback": "distribution",
        "topic": "这个新版本的信息架构方案是否可以通过评审？",
        "context": (
            "团队提交了一版信息架构改版方案，目标是降低新用户首次上手成本。"
            "评审需要在 3 个改版方向中给出结论，并保留反对意见。"
        ),
        "options": ["按方案A全面改版", "按方案B小步灰度", "维持现状只做局部优化"],
    },
    {
        "id": "product_brainstorm",
        "name": "产品头脑风暴：先发散再收敛",
        "summary": "允许互相接话、追问，先把想法铺开（每人至少两个做法），再归类，最后收敛到一个可执行方向。",
        "mode": "free_chat",
        "agenda": "brainstorm",
        "criteria": "general",
        "agents": ["product", "market", "finance"],
        "max_rounds": 5,
        "feedback": "distribution",
        "topic": "下一季度应该优先做哪个新功能来拉动留存？",
        "context": (
            "产品月活增长停滞，留存曲线在第 7 天明显下滑。团队手上有三个候选方向，"
            "预算只够做一个。"
        ),
        "options": ["做社交分享裂变", "做深度个性化推荐", "做企业协作能力"],
    },
    {
        "id": "budget_decision",
        "name": "预算/投资决策：条件谈判",
        "summary": "先各自陈述立场，再交叉质询，最后谈条件（给什么条件我改主意），落成一个带条件的决策。",
        "mode": "delphi",
        "agenda": "negotiation",
        "criteria": "budget",
        "agents": ["finance", "market", "risk", "legal"],
        "max_rounds": 6,
        "feedback": "distribution",
        "topic": "是否把明年的市场预算整体上浮 30% 押注新渠道？",
        "context": (
            "今年新渠道贡献了 12% 的营收但获客成本是存量渠道的 2.4 倍；"
            "董事会要求给出一个带条件的结论：什么条件下追加、什么条件下止损。"
        ),
        "options": ["整体上浮30%押注新渠道", "只追加15%做A/B验证", "维持现预算", "削减新渠道转投存量"],
    },
    {
        "id": "quick_poll",
        "name": "快速投票：无交流基线",
        "summary": "不给讨论、直接聚合各方判断，用来对照「讨论到底带来了多少改变」。",
        "mode": "vote",
        "agenda": "single",
        "criteria": "general",
        "agents": ["market", "finance", "risk"],
        "max_rounds": 1,
        "feedback": "none",
        "topic": "是否应该立刻跟进竞品降价 20%？",
        "context": "竞品上季度降价 15%，我方份额下滑 3 个百分点，毛利率从 42% 降到 35%。",
        "options": ["立即降价20%", "小幅降价5%~10%", "维持现价，加大非价格投入"],
    },
]

def _next_color(index: int) -> str:
    return OPTION_COLORS[index % len(OPTION_COLORS)]


def custom_agent_id(name: str) -> str:
    """把角色名转成稳定 id：custom-<ascii 片段>-<名字哈希 4 位>。

    为什么要带哈希：只用 ascii 片段时，两个纯中文名都会剩空串，
    「财务顾问」和「法务顾问」就撞成同一个 id；哈希保证不同名字不同 id。

    为什么用 sha1 而不是内置 hash()：hash() 对 str 每个进程都加了随机盐，
    同一份配置重启一次就会换 id，存档重放和报告溯源会全部错位。
    """
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")[:12]
    digest = hashlib.sha1(name.strip().encode("utf-8")).hexdigest()[:4]
    return f"{CUSTOM_AGENT_PREFIX}{slug + '-' if slug else ''}{digest}"


def _spec_from_dict(item: Mapping[str, Any], index: int) -> AgentSpec:
    """自定义角色字典 → AgentSpec，只补 id 和颜色两个缺省字段。

    persona/mandate/prior 原样保留：它们是提示词的一部分，
    程序替用户改写人设，等于把「自定义角色」变成了「改名角色」。
    """
    raw = {k: str(v or "") for k, v in item.items()}
    name = raw.get("name") or f"自定义角色{index + 1}"
    role = raw.get("role") or "自定义职责"
    return AgentSpec(
        id=raw.get("id") or custom_agent_id(name),
        name=name,
        role=role,
        persona=raw.get("persona", ""),
        mandate=raw.get("mandate", ""),
        # 前端微调后的角色用 stance 表达开场立场；兼容旧字段 prior。
        prior=raw.get("stance") or raw.get("prior", ""),
        color=raw.get("color") or _next_color(index),
        # 自定义角色也要有利益锚点，否则首轮提示词里的「KPI 与红线」
        # 对这一角色是空话，立场张力无从谈起。
        kpi_mandate=raw.get("kpi_mandate") or f"你负责{role}视角下的关键指标与交付质量。",
        red_lines=raw.get("red_lines") or "不可接受的方案风险与不可逆的失误。",
        stance_bias=raw.get("stance_bias") or "按你的职责与本位利益给出鲜明倾向，不做平均主义折中。",
    )


def custom_specs(custom: Sequence[Mapping[str, Any]] | None) -> list[AgentSpec]:
    return [
        _spec_from_dict(item, index)
        for index, item in enumerate(custom or [])
        if isinstance(item, Mapping)
    ]


def agent_specs(
    ids: list[str], custom: Sequence[Mapping[str, Any]] | None = None
) -> list[AgentSpec]:
    """按 id 取角色；custom 里的自定义角色优先于内置库。

    顺序：先查自定义（用户显式定义的 persona 必须压过内置角色），
    再查 AGENT_LIBRARY。缺失的 id 一次性报全，别让人改一个跑一次。

    另外接受 `custom-name:<名字>` 形式的 id：前端在用户还没提交时
    并不知道后端会生成什么 id（id 里带 sha1），所以它用名字来引用
    自定义角色。这里把名字对账成真实 id —— 不这么做，前端就只能
    在 JS 里复刻一遍 id 生成算法，一处改动两边都要跟着改。
    """
    registry: dict[str, AgentSpec] = dict(AGENT_LIBRARY)
    by_name: dict[str, AgentSpec] = {}
    for spec in custom_specs(custom):
        registry[spec.id] = spec
        by_name[spec.name] = spec

    resolved: list[str] = []
    for raw in ids:
        key = raw
        if key.startswith(CUSTOM_AGENT_NAME_PREFIX):
            name = key[len(CUSTOM_AGENT_NAME_PREFIX) :]
            spec = by_name.get(name)
            if spec is None:
                raise ValueError(f"未知角色：{name}")
            key = spec.id
        resolved.append(key)

    missing = [i for i in resolved if i not in registry]
    if missing:
        raise ValueError(f"未知角色：{missing}")
    if len(resolved) < 2:
        raise ValueError("至少需要两个角色")
    if len(resolved) > MAX_AGENTS:
        raise ValueError(f"一场会议最多 {MAX_AGENTS} 个角色")
    if len(set(resolved)) != len(resolved):
        raise ValueError("角色不能重复")
    return [registry[i] for i in resolved]
