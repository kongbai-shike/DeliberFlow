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
from .prompts import TOPIC_EXPAND_SYSTEM, topic_expand_user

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
