"""议题延申：把用户的一句话种子，扩成一场能直接开起来的会议。

为什么单独一个模块而不是塞进 graph.py：
1. 它不参与会议状态机，是一次性的"会前"调用，失败不影响任何已有流程；
2. 它要能被 CLI、HTTP 接口、测试三处复用，且要能在没有 LLM 时给出
   确定性的兜底结果（测试与离线演示都依赖这一点）；
3. 输出要经过一层**程序化校验**——LLM 生成的选项和角色常常不合规
   （选项重复、只有一个选项、角色全员同立场），校验不通过就降级，
   而不是把垃圾配置塞进会议。

设计取舍：
- 不信任 LLM 的字段完整性，缺字段用兜底值补，而不是整个请求失败；
- 选项去重但保序（用户/模型给的顺序有意义，先给的通常是主推方案）；
- 角色名重复直接丢弃后者，因为角色名是提示词里的身份标识，重名会让
  观察员把两个人搞混；
- 只有在完全拿不到任何可用内容时才抛错。
"""

from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from .config import default_stance_options, normalize_stance_options
from .llm import LLMClient, LLMError
from .moderation import check_text_safety, collect_strings
from .prompts import (
    TOPIC_EXPAND_SYSTEM,
    TOPIC_STRUCTURED_SYSTEM,
    topic_expand_user,
    topic_structured_user,
)

# 一个方案名的长度上限。超过这个长度的"方案"其实是句子，
# 放进投票选项里会把前端撑破，也说明模型没按"具体动作"来写。
MAX_OPTION_LEN = 40

# 角色数量的合理区间。少于 3 人没有分歧，多于 5 人观察员摘要会变糊。
MIN_AGENTS = 3
MAX_AGENTS = 5


def _clean(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _clean_options(raw: Any) -> list[str]:
    """清洗方案列表：去空、去重（保序）、截断过长项。"""
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    seen: set[str] = set()
    options: list[str] = []
    for item in raw:
        text = _clean(item)
        if not text or text in seen:
            continue
        if len(text) > MAX_OPTION_LEN:
            text = text[:MAX_OPTION_LEN].rstrip("，。；、 ") + "…"
        seen.add(text)
        options.append(text)
    return options


_COMPARISON_TAIL_PATTERNS = (
    r"(?:那个|哪个|哪一款|哪款|哪家|谁)(?:更|比较|最)?(?:nb|牛逼|牛|强|好|香|棒|好玩|值得(?:买|选|入手)?)?(?:一点|一些)?$",
    r"(?:怎么|如何)(?:选|挑|买|用|玩|入手)?$",
    r"(?:应该|该|要)?(?:选|挑|买|用|玩)(?:哪个|哪一款|哪个好|哪个强|哪个nb)?$",
    r"(?:更|比较)?(?:nb|牛逼|牛|强|好|香|棒|好玩)(?:一点|一些)?$",
)
_COMPARISON_SPLIT = re.compile(
    r"\s*(?:和|与|跟|还是|vs\.?|对比|pk|、)\s*", re.IGNORECASE
)


def _comparison_choices(seed: str) -> list[str]:
    """识别「A 和 B 哪个好 / A 还是 B / A vs B」式对比议题，返回两个对象。

    只在模型没给出足够 options、需要确定性兜底时使用：对比类议题的兜底
    应该贴合 A / B 双方，而不是一律塞「推进 / 维持现状」。识别失败返回 []，
    调用方继续走通用兜底。
    """
    text = _clean(seed).strip("?？!！。.，,~～ ")
    if not text:
        return []
    for _ in range(4):
        before = text
        for pattern in _COMPARISON_TAIL_PATTERNS:
            candidate = re.sub(pattern, "", text, flags=re.IGNORECASE).strip()
            if (
                candidate
                and len(candidate) < len(text)
                and _COMPARISON_SPLIT.search(candidate)
            ):
                text = candidate
                break
        if text == before:
            break
    matches = list(_COMPARISON_SPLIT.finditer(text))
    for match in reversed(matches):
        left = text[: match.start()].strip(" 「」《》<>\"'“”")
        right = text[match.end() :].strip(" 「」《》<>\"'“”")
        if left and right and len(left) <= 30 and len(right) <= 30:
            return [left, right]
    return []


def _fallback_options(seed: str) -> list[str]:
    """模型没给出足够方案时的确定性兜底：对比题给 A/B，其余给推进/现状。"""
    choices = _comparison_choices(seed)
    if choices:
        return [
            f"选择「{choices[0]}」",
            f"选择「{choices[1]}」",
            "按场景分别使用",
        ]
    return ["推进", "维持现状"]


def _clean_agents(raw: Any) -> list[dict[str, str]]:
    """清洗角色列表：必须有名字，名字不能重复，缺失字段留空由上层补。"""
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    seen: set[str] = set()
    agents: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        name = _clean(item.get("name"))
        if not name or name in seen:
            continue
        seen.add(name)
        agents.append(
            {
                "name": name,
                "role": _clean(item.get("role")),
                "persona": _clean(item.get("persona")),
                "mandate": _clean(item.get("mandate")),
                "prior": _clean(item.get("prior")),
            }
        )
    return agents


def _fallback_agents(seed: str) -> list[dict[str, str]]:
    """LLM 没给出足够角色时的兜底：三个必然对立的最小角色组。

    刻意做成"泛用"的，因为此时我们对议题一无所知；有总比没有强，
    至少会议能开起来，用户可以在前端继续改。
    """
    return [
        {
            "name": "业务负责人",
            "role": "对结果负责，倾向推进",
            "persona": f"你负责「{seed}」的落地。你担心错过窗口期，倾向于尽快行动，"
            "但会承认准备不足的风险。你会追问反对者：不做的代价是什么？",
            "mandate": "推进节奏、资源投入、执行可行性。不要替财务算账。",
            "prior": "倾向尽快推进一个方案。",
        },
        {
            "name": "财务守门人",
            "role": "成本与现金流",
            "persona": "你对投入产出比天然警惕，习惯先问钱从哪来、多久能收回。"
            "你说话克制，喜欢用假设数字做推演，并明确标注那是假设。",
            "mandate": "成本、预算、回收期。不要评价战略对错。",
            "prior": "倾向控制投入、小步验证。",
        },
        {
            "name": "风险审计",
            "role": "尾部风险与合规",
            "persona": "你不站队，只关心最坏情况会不会把公司拖垮。你喜欢提"
            "「如果……怎么办」，并要求方案带上可执行的缓释措施。",
            "mandate": "风险识别、合规底线、失败情景。不要替业务做取舍。",
            "prior": "对激进方案持保留，倾向有条件推进。",
        },
    ]


def normalize_expansion(
    raw: Mapping[str, Any], seed: str, context: str = ""
) -> dict[str, Any]:
    """把 LLM 的原始输出清洗成可直接用的会议配置。

    任何字段缺失都不抛错，只在最后检查"是否还剩足够的东西开会"。
    """
    topic = _clean(raw.get("topic")) or _clean(seed)
    options = _clean_options(raw.get("options"))
    agents = _clean_agents(raw.get("agents"))

    # 选项不足两个 → 会议根本无法投票，补一组通用的对照项。
    if len(options) < 2:
        options = (options + ["推进", "维持现状"])[:2]
        # 若第一个本来就是"推进"，去重后可能只剩一个，再补一个对照。
        if len(set(options)) < 2:
            options = ["推进", "维持现状"]

    if len(agents) < MIN_AGENTS:
        # 保留模型已给出的角色，用兜底角色补足，避免覆盖掉有用的部分。
        existing = {a["name"] for a in agents}
        for extra in _fallback_agents(topic):
            if len(agents) >= MIN_AGENTS:
                break
            if extra["name"] not in existing:
                agents.append(extra)
                existing.add(extra["name"])
    agents = agents[:MAX_AGENTS]

    # 立场档位：模型给得不合格就退回通用四档，绝不把空档位透传给会议
    # （空档位会让每轮 stance_distribution 全是 0，共识曲线变成一条直线）。
    stance_options = normalize_stance_options(raw.get("stance_options"))
    if not stance_options:
        stance_options = default_stance_options()

    return {
        "topic": topic,
        "context": _clean(raw.get("context")) or _clean(context),
        "options": options,
        "stance_options": stance_options,
        "agents": agents,
    }


def expand_topic(
    seed: str,
    context: str = "",
    existing: Sequence[Mapping[str, Any]] | None = None,
    *,
    client: LLMClient | None = None,
) -> dict[str, Any]:
    """调用 LLM 延申议题；失败时返回确定性兜底，不抛错。

    调用方（HTTP 接口）需要知道是否降级了，所以返回值里带 degraded 标记，
    但绝不因为 LLM 挂了就让用户没法建会——种子本身已经是一个可用的议题。
    """
    seed_text = _clean(seed)
    if not seed_text:
        raise ValueError("议题不能为空")
    safety = check_text_safety(seed_text, context, *collect_strings(existing))
    if not safety.allowed:
        raise ValueError(safety.reason)

    degraded = False
    reason = ""
    raw: dict[str, Any] = {}
    usage: dict[str, int] = {}
    try:
        llm = client or LLMClient()
        raw, usage = llm.chat_json(
            TOPIC_EXPAND_SYSTEM,
            topic_expand_user(seed_text, context, existing),
            temperature=0.7,
            max_tokens=1600,
        )
    except (LLMError, ValueError) as exc:
        degraded = True
        reason = str(exc)

    result = normalize_expansion(raw, seed_text, context)
    result["degraded"] = degraded
    result["degraded_reason"] = reason
    result["usage"] = usage
    return result


# ---------- 结构化论题 AI 智能补全（POST /api/topic/expand）----------

MIN_PARTICIPANTS = MIN_AGENTS
MAX_PARTICIPANTS = MAX_AGENTS
MAX_BACKGROUND_LEN = 100
MAX_KEY_ARGUMENTS = 6
MAX_BOUNDARIES = 6
MAX_OPTIONS = 5
MAX_STANCE_OPTIONS = 4


def _clean_participants(raw: Any) -> list[dict[str, str]]:
    """清洗 participants：name 必填且不重复，缺失字段补可用默认值。

    与 _clean_agents 分开维护：结构化接口对外字段是 stance（前端微调后
    可直接作为 AgentSpec 的 prior 提交），旧接口仍保留 prior。
    """
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    seen: set[str] = set()
    participants: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        name = _clean(item.get("name"))
        if not name or name in seen:
            continue
        seen.add(name)
        role = _clean(item.get("role")) or "参会角色"
        stance = _clean(item.get("stance") or item.get("prior") or item.get("position"))
        stance = stance or "按职责与本位利益给出鲜明倾向。"
        persona = _clean(item.get("persona"))
        if not persona:
            persona = (
                f"你是{name}，{role}。你从自己的利益位置出发说话，"
                "习惯用具体代价与条件反驳对方，最不信任空泛表态。"
            )
        mandate = _clean(item.get("mandate"))
        if not mandate:
            mandate = f"就{role}相关的取舍与执行条件发言；不要替其他角色做决定。"
        participants.append(
            {
                "name": name,
                "role": role,
                "stance": stance,
                "persona": persona,
                "mandate": mandate,
            }
        )
    return participants


def _fallback_participants(seed: str) -> list[dict[str, str]]:
    return [
        {
            "name": agent["name"],
            "role": agent["role"],
            "stance": agent["prior"],
            "persona": agent["persona"],
            "mandate": agent["mandate"],
        }
        for agent in _fallback_agents(seed)
    ]


def _merge_participants(
    raw_participants: Any,
    seed: str,
    existing: Sequence[Mapping[str, Any]] | None,
) -> list[dict[str, str]]:
    """已指定角色优先保留，模型角色次之，不足 3 人用兜底角色补齐，最多 5 人。"""
    merged: list[dict[str, str]] = []
    seen: set[str] = set()
    for source in (_clean_participants(existing), _clean_participants(raw_participants)):
        for item in source:
            if item["name"] in seen:
                continue
            seen.add(item["name"])
            merged.append(item)
    if len(merged) < MIN_PARTICIPANTS:
        for item in _fallback_participants(seed):
            if len(merged) >= MIN_PARTICIPANTS:
                break
            if item["name"] in seen:
                continue
            seen.add(item["name"])
            merged.append(item)
    return merged[:MAX_PARTICIPANTS]


def _clean_key_arguments(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    arguments: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        side = _clean(item.get("side") or item.get("stance") or "争议焦点")
        point = _clean(item.get("point") or item.get("argument") or item.get("text"))
        if not point:
            continue
        key = (side, point)
        if key in seen:
            continue
        seen.add(key)
        arguments.append({"side": side or "争议焦点", "point": point})
    return arguments[:MAX_KEY_ARGUMENTS]


def _fallback_key_arguments(options: Sequence[str]) -> list[dict[str, str]]:
    first = options[0] if options else "推进"
    second = options[1] if len(options) > 1 else "维持现状"
    return [
        {
            "side": "支持方",
            "point": f"支持「{first}」的最强理由：时间窗口、可见收益与可执行性；"
            "对方必须说明不选的代价。",
        },
        {
            "side": "反对方",
            "point": f"反对「{first}」或主张「{second}」的最强理由："
            "投入、不可逆风险与失败情景的代价。",
        },
    ]


def _truncate_background(text: str, limit: int = MAX_BACKGROUND_LEN) -> str:
    """在 limit 内优雅截断背景：优先句号/分号，其次逗号，仍无标点才硬切。

    结果严格不超过 limit，截断处用「…」收尾。强断点（句号/分号）保留 =>
    「。…」；弱断点（逗号/顿号/冒号）不保留，避免出现「，…」这种停顿。
    太靠前的断点不作为截断点：否则一个长句前半句只有一个逗号时，会把
    本可保留的大部分内容砍掉，反而不如硬切。
    """
    text = _clean(text)
    if len(text) <= limit:
        return text
    budget = max(1, limit - 1)  # 给省略号留 1 个字
    head = text[:budget]
    min_keep = max(1, budget // 2)
    for marks, strip_mark in (("。！？；.!?;", False), ("，、,：:", True)):
        positions = [
            i for i, ch in enumerate(head) if ch in marks and i + 1 >= min_keep
        ]
        if positions:
            cut = positions[-1]
            if strip_mark:
                return head[:cut].rstrip() + "…"
            return head[: cut + 1].rstrip() + "…"
    fallback = head.rstrip("，。；、,.;：: ") or head
    return fallback + "…"


def _clean_boundaries(raw: Any) -> list[str]:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    boundaries: list[str] = []
    seen: set[str] = set()
    for item in raw:
        if isinstance(item, Mapping):
            text = _clean(item.get("text") or item.get("boundary") or item.get("value"))
        else:
            text = _clean(item)
        if not text or text in seen:
            continue
        seen.add(text)
        boundaries.append(text)
    return boundaries[:MAX_BOUNDARIES]


def _fallback_boundaries(seed: str, extra_requirements: str = "") -> list[str]:
    short = _clean(seed)
    if len(short) > 40:
        short = short[:39].rstrip("，。；、,.;：: ") + "…"
    boundaries = [
        f"只讨论与「{short}」直接相关的方案、代价与执行条件，不延伸到无关议题。",
        "不编造具体数据；引用数字须标注为假设、估计或来自给定背景。",
    ]
    requirements = _clean(extra_requirements)
    if requirements:
        boundaries.insert(0, f"必须满足用户补充要求：{requirements}")
    return boundaries


_CRITICAL_STRUCTURE_FIELDS = ("options", "key_arguments", "boundaries")


def _missing_critical_fields(raw: Mapping[str, Any]) -> list[str]:
    """返回模型 JSON 中完全缺失（清洗后为空）的关键结构字段。

    模型被 max_tokens 截断时，已生成的前半段（角色）还在，后半段的
    options / key_arguments / boundaries 会整块消失；这类「半残结果」
    必须能被上层识别并标记为 degraded，而不是静默用兜底冒充成功。
    """
    missing: list[str] = []
    if not _clean_options(raw.get("options")):
        missing.append("options")
    if not _clean_key_arguments(raw.get("key_arguments")):
        missing.append("key_arguments")
    if not _clean_boundaries(raw.get("boundaries")):
        missing.append("boundaries")
    return missing


def normalize_structured_expansion(
    raw: Mapping[str, Any],
    seed: str,
    extra_requirements: str = "",
    existing: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """把模型输出清洗成 /api/topic/expand 的响应结构。

    不信任模型字段完整性：缺 refined_topic/background/key_arguments/boundaries
    时用确定性兜底补；participants 3~5、options 2~5、stance_options 3~4、
    background ≤100 字。字段缺失从不抛错，保证前端总能拿到可编辑的结构。
    """
    if not isinstance(raw, Mapping):
        raw = {}

    seed_text = _clean(seed)
    refined_topic = _clean(raw.get("refined_topic") or raw.get("topic")) or seed_text

    background = _clean(raw.get("background") or raw.get("context"))
    if not background:
        short = refined_topic
        if len(short) > 40:
            short = short[:39].rstrip("，。；、,.;：: ") + "…"
        background = (
            f"围绕「{short}」的取舍存在真实分歧："
            "推进能争取窗口，但投入与失败代价需要摊清。"
        )
    background = _truncate_background(background, MAX_BACKGROUND_LEN)

    options = _clean_options(raw.get("options"))
    if len(options) < 2:
        for fallback in _fallback_options(seed_text):
            if len(options) >= 2:
                break
            if fallback not in options:
                options.append(fallback)
    options = options[:MAX_OPTIONS]

    participants = _merge_participants(raw.get("participants"), refined_topic, existing)
    key_arguments = _clean_key_arguments(raw.get("key_arguments"))
    if not key_arguments:
        key_arguments = _fallback_key_arguments(options)
    boundaries = _clean_boundaries(raw.get("boundaries"))
    if not boundaries:
        boundaries = _fallback_boundaries(refined_topic, extra_requirements)

    stance_options = normalize_stance_options(raw.get("stance_options"))
    if not stance_options:
        stance_options = default_stance_options()
    stance_options = stance_options[:MAX_STANCE_OPTIONS]

    return {
        "refined_topic": refined_topic,
        "background": background,
        "participants": participants,
        "key_arguments": key_arguments,
        "boundaries": boundaries,
        "options": options,
        "stance_options": stance_options,
    }


_UNCLEAR_INPUT_REASON = (
    "输入内容含义不明（仅为个人状态、测试或寒暄短语，缺少具体的对比对象或决策问题），"
    "无法自动补全。请补充你想讨论的问题或对比选项。"
)

# 只要出现这些疑问 / 选择 / 决策线索，就绝不前置拦截：可能只是用户没写问号，
# 或者用了口语化的对比/决策短语，误杀代价远高于让模型再做一次语义判断。
_DISCUSSION_CLUES = (
    "?",
    "？",
    "还是",
    "和",
    "与",
    "跟",
    "对比",
    "比较",
    "vs",
    "pk",
    "哪个",
    "哪款",
    "哪种",
    "谁更",
    "谁",
    "要不要",
    "该不该",
    "应不应该",
    "是否",
    "能否",
    "可不可以",
    "能不能",
    "吗",
    "呢",
    "利弊",
    "优劣",
    "优缺点",
    "好不好",
    "行不行",
    "值不值",
    "值得",
    "怎么",
    "如何",
    "什么",
    "为什么",
)

# 明显没有讨论对象的个人状态 / 测试 / 寒暄短句。只在没有讨论线索时使用，
# 所以不会误伤「我还活着吗」这类带问句线索的输入（交给模型语义判断）。
_OBVIOUS_NON_DISCUSSION = {
    "我还活着",
    "活着",
    "测试",
    "test",
    "testing",
    "你好",
    "您好",
    "哈喽",
    "hello",
    "hi",
    "哈哈",
    "哈哈哈",
    "呵呵",
    "在吗",
    "在不在",
    "早上好",
    "晚上好",
    "晚安",
    "谢谢",
    "好的",
    "嗯",
    "哦",
    "啊",
    "呃",
    "我好困",
    "好困",
    "好累",
    "今天好累",
    "累死了",
    "昨天买了瓶水",
    "买了瓶水",
    "随便",
    "无所谓",
    "没什么",
    "不知道",
}


def _detect_unclear_input(seed: str, extra_requirements: str = "") -> str | None:
    """轻量前置预检：返回拒识原因；输入可能可讨论时返回 None（交给模型判定）。

    - 有补充要求时永不拦截（补充要求可能把碎碎念补成可讨论议题）。
    - 出现任何疑问/选择/决策线索时永不拦截，避免误杀无问号的有效短语。
    - 纯数字/纯符号/乱码、有效字符不足 2 个、典型状态/测试/寒暄短句直接拒识。
    """
    if _clean(extra_requirements):
        return None
    text = _clean(seed)
    if not text:
        return _UNCLEAR_INPUT_REASON

    compact = "".join(text.split()).lower()
    if not compact:
        return _UNCLEAR_INPUT_REASON
    if any(clue in compact for clue in _DISCUSSION_CLUES):
        return None

    has_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in compact)
    has_alpha = any(ch.isalpha() for ch in compact)
    effective = sum(1 for ch in compact if ch.isalnum() or "\u4e00" <= ch <= "\u9fff")
    # 纯数字 / 纯符号 / 乱码：既无中文也无字母，或有效字符不足两个。
    if effective < 2 or (not has_cjk and not has_alpha):
        return _UNCLEAR_INPUT_REASON

    # 去掉句末标点后再匹配典型碎碎念，避免「我还活着……」漏网。
    core = compact.rstrip("。.!！~～…，,、?？")
    if core in _OBVIOUS_NON_DISCUSSION:
        return _UNCLEAR_INPUT_REASON
    return None


def _rejected_expansion(reason: str, usage: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """拒识响应：不生成任何兜底角色/方案/论点/边界，保持干净的空结构。"""
    return {
        "refined_topic": "",
        "background": "",
        "participants": [],
        "key_arguments": [],
        "boundaries": [],
        "options": [],
        "stance_options": [],
        "degraded": False,
        "degraded_reason": "",
        "rejected": True,
        "reject_reason": reason or _UNCLEAR_INPUT_REASON,
        "usage": dict(usage or {}),
    }


def _is_explicit_invalid(raw: Mapping[str, Any]) -> bool:
    """模型第 0 步返回 valid=false 时视为明确拒识；缺失 valid 视为正常有效。"""
    if "valid" not in raw:
        return False
    value = raw.get("valid")
    if isinstance(value, str):
        return value.strip().lower() in {"false", "0", "no"}
    return value is False or value == 0


def expand_topic_structured(
    seed: str,
    extra_requirements: str = "",
    existing: Sequence[Mapping[str, Any]] | None = None,
    *,
    client: LLMClient | None = None,
) -> dict[str, Any]:
    """结构化论题补全：先做含义/讨论价值判定，再做扩写与兜底。

    返回值带 degraded / degraded_reason / usage，以及 rejected / reject_reason；
    输入含义不明时拒绝补全（不调用兜底、不产生任何角色/方案），其余情况模型
    挂了仍降级成确定性兜底，不挡住建会。
    """
    seed_text = _clean(seed)
    if not seed_text:
        raise ValueError("原始议题不能为空")
    requirements = _clean(extra_requirements)

    # 安全审核必须先于任何模型调用与结构校验：命中直接拒识，不兜底、不回显原词。
    safety = check_text_safety(seed_text, requirements, *collect_strings(existing))
    if not safety.allowed:
        return _rejected_expansion(safety.reason)

    precheck_reason = _detect_unclear_input(seed_text, requirements)
    if precheck_reason is not None:
        # 前置快速拒识：明确不调模型，也不进 normalize 的兜底流程。
        return _rejected_expansion(precheck_reason)

    degraded = False
    reason = ""
    raw: dict[str, Any] = {}
    usage: dict[str, int] = {}
    try:
        llm = client or LLMClient()
        raw, usage = llm.chat_json(
            TOPIC_STRUCTURED_SYSTEM,
            topic_structured_user(seed_text, requirements, existing),
            temperature=0.7,
            max_tokens=4500,
        )
    except (LLMError, ValueError) as exc:
        degraded = True
        reason = str(exc)

    # 模型语义级拒识：valid=false 时透传 reject_reason，且不调用任何兜底。
    if not degraded and isinstance(raw, Mapping) and _is_explicit_invalid(raw):
        reject_reason = _clean(raw.get("reject_reason")) or _UNCLEAR_INPUT_REASON
        return _rejected_expansion(reject_reason, usage)

    result = normalize_structured_expansion(raw, seed_text, requirements, existing)
    if not degraded and isinstance(raw, Mapping):
        missing = _missing_critical_fields(raw)
        if len(missing) >= 2:
            # 角色已输出但 options / key_arguments / boundaries 至少两项整块缺失，
            # 是模型输出被截断的典型形态；兜底字段可用，但必须如实上报。
            degraded = True
            reason = (
                "模型返回的关键结构不完整（缺少 "
                + "、".join(missing)
                + "），疑似输出被截断，缺失部分已用兜底补齐"
            )
    result["degraded"] = degraded
    result["degraded_reason"] = reason
    result["rejected"] = False
    result["reject_reason"] = ""
    result["usage"] = usage
    return result
