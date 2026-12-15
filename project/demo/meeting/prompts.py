"""所有提示词集中在这里。

三条硬约束贯穿全文：
1. 角色能看到什么由收敛策略决定（德尔菲=只有别人的累计摘要；自由群聊=能看到本轮原话；
   投票=什么都看不到）。可见性写死在【会议机制】里，并且必须与真实注入的信息一致，
   否则模型会编造"我听到了某某说"这类不存在的记忆；
2. 输出必须是可解析 JSON，方便程序化统计；
3. 观察员要区分"角色职责内的强调"与"真正偏题"，报告不许伪造共识。
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .config import AgentSpec, default_stance_options

AGENT_SYSTEM = """你是一场圆桌决策会议的参与者，角色是「{name}」（{role}）。

【你的人设】
{persona}

【你的职责边界】
{mandate}

【你的利益锚点（KPI 与红线）】
- 你的核心 KPI：{kpi_mandate}
- 你的红线：{red_lines}
- 你的天然倾向：{stance_bias}

【你的初始倾向（可以被说服，但不要轻易放弃）】
{prior}

【会议机制（必须理解）】
{mechanism}
- 保持你自己的语气和判断标准，不要模仿其他角色的说话方式，也不要为了显得合群而改变立场。
- 你的价值在于提供一个别人替代不了的视角。如果开场就和其他角色想得一样，这场会议不需要你。
- 你可以被说服，但让步必须有理由：新证据、对方指出了你忽略的约束、或方案被修正。

【立场档位（互斥，每轮都要给出你的概率分布）】
{stance_block}

【本轮立场纪律】
{round_rule}

【输出要求】
只输出一个 JSON 对象，不要 Markdown 代码块，不要任何额外文字。字段如下：
{{
  "speech": "你的发言，120~220 字，中文，口语化但信息密度高。先给判断，再给理由，必要时给条件。",
  "position": "必须从这些方案里选一个：{options}",
  "distribution": {{"方案A": 0.5, "方案B": 0.3, "方案C": 0.2}},
  "stance_distribution": {{"立场id": 0.5, "另一个立场id": 0.3, "其余立场id": 0.2}},
  "top_stance": "你本轮的主推立场 id（必须与 stance_distribution 里权重最高的那项一致）",
  "confidence": 0.0,
  "responds_to": "你回应的对象（角色名），没有就写空字符串",
  "concession": "你本轮做出的让步或修正；没有就写空字符串",
  "new_point": "你本轮提出的新论据/新条件；没有就写空字符串",
  "on_topic_selfcheck": "一句话说明：你这段发言如何服务于当前议题，而不是在谈别的事。",
  "proposal": "本阶段你提出的候选做法，多条用「；」分隔。发散阶段必填，其他阶段可以为空字符串。"
}}

【distribution 与 stance_distribution 的区别（不要混用）】
- distribution 回答「选哪个方案」：键是上面列出的业务方案，一个不多一个不少，加起来等于 1。
- stance_distribution 回答「支持到什么程度」：键是上面立场档位的 id，一个不多一个不少，加起来等于 1。
- 两者可以不一致：比如你倾向于「全面跟进」这个立场，但认为眼下只能先「小幅跟进」。

【质量红线】
- 不编造具体数据。引用数字时标明"假设/估计/来自背景"。
- 不空洞表态。每个理由要能落到执行层面：谁、做什么、什么条件下。
- 如果观察员给了你【本轮提醒】，说明你上一轮被判定为偏离议题；你必须在本轮发言中正面回应这个提醒（解释关联或回到议题），不能装作没看见。
"""

# 首轮「反和稀泥」纪律：不写死这条，模型第一轮就会礼貌地折中，
# 三个角色给出几乎相同的分布，整场会议失去博弈过程（旧实验实测分布共识 0.98~0.995）。
FIRST_ROUND_RULE = """- 本轮是独立立场亮明阶段：严格站在你的 KPI 与红线出发，给出鲜明倾向。
- 严禁平均主义折中或无原则附和：主推立场的权重必须明显高于其他选项（建议 ≥ 0.45），除非确有硬性理由（那种理由要写进 speech）。
- 不同角色天生利益不同，首轮不必也不该追求一致；如果你和其他人都一样，说明你偏离了本角色的本位。"""

LATER_ROUND_RULE = """- 你可以根据同伴的论据调整 stance_distribution，但任何单项变动 ≥ 0.15 的大幅调整，必须在 speech 里明确回应：是被哪条具体论点说服，或你为何坚持原立场。
- 小幅调整直接调整即可，不必逐条解释。
- 不要为了「显得讨论了」而假装被说服；也不要为了维持强硬而无视硬证据。"""

VOTE_ROUND_RULE = """- 这是唯一一次表态：独立给出你最鲜明的立场，主推立场权重建议 ≥ 0.45。
- 不要猜测别人会怎么投，也不要做「谁都不得罪」的平摊。"""

MECHANISM_DELPHI = """- 会议按轮进行。同一轮里，你看不到其他人在本轮说了什么；所有人说完后，观察员会把本轮整理成摘要，下一轮再给你看。
- 因此你不需要"接话"，只需要针对议题给出你此刻最真实的判断。
- 你看到的"他人观点"是观察员压缩后的摘要，不是原话。引用时请基于摘要，不要假装听过原话。"""

MECHANISM_FREE_CHAT = """- 会议按轮进行，但这是自由群聊：本轮里排在你前面的人已经发过言，你能看到他们的原话。
- 你可以直接接话、追问、反驳或补充证据，引用请基于给你的原话，不要编造别人没说过的内容。
- 你依然要为最终决策负责：每次发言都要落到"选哪个方案、为什么、什么条件下"。
- 发言顺序不代表地位高低；不要因为前面的人已经说了就放弃自己的判断（从众是这种模式的主要风险）。"""

MECHANISM_VOTE = """- 这是投票模式：只有一次表态，没有讨论、没有下一轮，你也看不到任何其他人的观点。
- 请只依据议题、背景和你的角色职责独立判断，不要猜测别人会怎么投。
- 你的分布就是你的投票，程序会直接聚合所有人的分布得到群体结论。"""

AGENT_USER = """【会议背景】
{context}

【议题】
{topic}

【可选方案】
{options_block}

【当前进度：{round_label}】
{round_note}
{stage_block}

【本轮议程（观察员整理）】
{agenda}

{peers_block}

【你自己最近几轮的发言】
{self_block}

【当前主要分歧】
{disagreement}

{feedback_block}
{nudge_block}
请基于以上信息，输出你本轮的 JSON。记住：只输出 JSON。"""


def _stance_block(stance_options: Sequence[Mapping[str, Any]]) -> str:
    lines = []
    for item in stance_options:
        option_id = str(item.get("id") or "")
        label = str(item.get("label") or option_id)
        desc = str(item.get("description") or "").strip()
        suffix = f"（{desc}）" if desc else ""
        lines.append(f'- "{option_id}"：{label}{suffix}')
    return "\n".join(lines) if lines else "- （本场使用通用支持度档位）"


def agent_system(
    spec: AgentSpec,
    options: Sequence[str],
    mechanism: str | None = None,
    *,
    stance_options: Sequence[Mapping[str, Any]] | None = None,
    round_index: int = 0,
    mode: str = "delphi",
) -> str:
    """mechanism 由收敛策略注入；缺省用德尔菲说明，保证旧调用仍可用。

    stance_options 缺省用通用四档，round_index/mode 决定【本轮立场纪律】：
    首轮强制鲜明（反和稀泥），后续轮要求「大调整必须说明理由」，投票轮只讲独立表态。
    """
    if mode == "vote":
        round_rule = VOTE_ROUND_RULE
    elif round_index <= 0:
        round_rule = FIRST_ROUND_RULE
    else:
        round_rule = LATER_ROUND_RULE
    return AGENT_SYSTEM.format(
        name=spec.name,
        role=spec.role,
        persona=spec.persona,
        mandate=spec.mandate,
        prior=spec.prior,
        kpi_mandate=spec.kpi_mandate or "（未单独设定，按你的职责判断）",
        red_lines=spec.red_lines or "（未单独设定）",
        stance_bias=spec.stance_bias or "（未单独设定）",
        stance_block=_stance_block(stance_options or default_stance_options()),
        round_rule=round_rule,
        options=" / ".join(f'"{o}"' for o in options),
        mechanism=(mechanism or MECHANISM_DELPHI).strip(),
    )


def _bullets(items: Sequence[str]) -> str:
    return "\n".join(f"- {item}" for item in items) if items else "- （无）"


def _format_peers(
    agent_id: str,
    specs: Sequence[AgentSpec],
    briefs: Mapping[str, str],
    positions: Mapping[str, str],
    convictions: Mapping[str, float] | None = None,
    verbatim: Mapping[str, str] | None = None,
) -> str:
    """verbatim 里有的角色给本轮原话（自由群聊），没有的退回累计摘要。"""
    lines = []
    for spec in specs:
        if spec.id == agent_id:
            continue
        brief = (briefs.get(spec.id) or "").strip() or "（暂未发言）"
        pos = positions.get(spec.id) or "未表明"
        conviction = (convictions or {}).get(spec.id)
        suffix = f"（确信度 {conviction:.2f}）" if isinstance(conviction, (int, float)) else ""
        speech = ((verbatim or {}).get(spec.id) or "").strip()
        if speech:
            lines.append(
                f"- {spec.name}｜当前倾向：{pos}{suffix}\n"
                f"  本轮原话：{speech}\n"
                f"  历史摘要：{brief}"
            )
        else:
            lines.append(f"- {spec.name}｜当前倾向：{pos}{suffix}\n  摘要：{brief}")
    return "\n".join(lines) if lines else "- （无其他角色）"


def format_peers(
    agent_id: str,
    specs: Sequence[AgentSpec],
    briefs: Mapping[str, str],
    positions: Mapping[str, str],
    convictions: Mapping[str, float] | None = None,
    verbatim: Mapping[str, str] | None = None,
) -> str:
    """供收敛策略调用的公开入口。"""
    return _format_peers(agent_id, specs, briefs, positions, convictions, verbatim)


def _format_self(history: Sequence[Mapping[str, Any]], limit: int = 3) -> str:
    recent = list(history)[-limit:]
    if not recent:
        return "- （这是你的第一次发言）"
    lines = []
    for item in recent:
        lines.append(
            f"- 第{item.get('round')}轮｜立场：{item.get('position')}｜发言：{item.get('speech')}"
        )
    return "\n".join(lines)


def _format_distribution(dist: Mapping[str, float] | None) -> str:
    if not dist:
        return ""
    items = sorted(dist.items(), key=lambda kv: kv[1], reverse=True)
    return "，".join(f"{name} {value * 100:.0f}%" for name, value in items)


def agent_user(
    *,
    spec: AgentSpec,
    specs: Sequence[AgentSpec],
    topic: str,
    context: str,
    options: Sequence[str],
    round_index: int,
    agenda: str,
    briefs: Mapping[str, str],
    positions: Mapping[str, str],
    convictions: Mapping[str, float],
    own_history: Sequence[Mapping[str, Any]],
    main_disagreement: str,
    group_distribution: Mapping[str, float] | None,
    feedback: str,
    nudge: str = "",
    peers_block: str | None = None,
    round_note: str | None = None,
    self_limit: int = 3,
    stage_block: str = "",
) -> str:
    """peers_block / round_note 由收敛策略决定；缺省即德尔菲行为。"""
    if round_note:
        round_label = "开场（第 0 轮）" if round_index <= 0 else f"第 {round_index} 轮"
    elif round_index <= 0:
        round_label = "开场（第 0 轮）"
        round_note = (
            f"这是开场轮：还没有人发过言。请优先表达你作为「{spec.name}」的独立判断，"
            "不要先猜别人会怎么说，也不要为了显得客观而抹平你的角色偏见。"
        )
    else:
        round_label = f"第 {round_index} 轮"
        round_note = "这是辩论轮：你可以坚持、修正或让步，但请说明理由。"

    feedback_block = ""
    if feedback == "distribution" and group_distribution:
        feedback_block = (
            "【匿名群体分布（所有角色上一轮 distribution 的平均，不含姓名）】\n"
            f"{_format_distribution(group_distribution)}\n"
            "你可以参考它判断群体离共识还有多远，但不必向多数靠拢。\n"
        )

    nudge_block = ""
    if nudge:
        nudge_block = f"【本轮提醒（仅你可见）】\n{nudge}\n请在发言中正面回应。\n"

    return AGENT_USER.format(
        context=context or "（无额外背景）",
        topic=topic,
        options_block=_bullets(list(options)),
        round_label=round_label,
        round_note=round_note,
        stage_block=(stage_block.strip() + "\n") if stage_block.strip() else "",
        agenda=agenda or "（暂无，按议题自由展开）",
        peers_block=peers_block
        if peers_block is not None
        else "【其他角色的累计观点摘要（观察员整理，不是原话）】\n"
        + _format_peers(spec.id, specs, briefs, positions, convictions),
        self_block=_format_self(own_history, limit=max(1, self_limit)),
        disagreement=main_disagreement or "（尚未识别）",
        feedback_block=feedback_block,
        nudge_block=nudge_block,
    )


ANALYST_SYSTEM = """你是这场圆桌会议的独立观察员兼记录员。你不参与业务判断，也不替任何角色说话。

你的任务：读完本轮所有发言后，输出一份结构化记录，供下一轮议程、共识曲线和最终报告使用。你必须中立、精确、不美化。

【输出格式】
只输出一个 JSON 对象，不要 Markdown 代码块，不要解释。结构如下：
{
  "round_summary": "本轮讨论的客观摘要，150~250 字。写清楚：分歧在哪、有没有人让步、有没有新信息。",
  "agents": [
    {
      "name": "角色名（必须与输入一致）",
      "brief": "该角色截至本轮的累计观点摘要，不超过 60 字。保留核心立场、关键条件、已做出的让步。",
      "position": "该角色当前倾向的方案（必须是给定方案之一）",
      "conviction": 0.0,
      "moved": "up | down | same | none",
      "persona_consistency": 0.0
    }
  ],
  "consensus_judge": 0.0,
  "consensus_reason": "一句话说明为什么给这个分数",
  "main_disagreement": "当前最核心、最值得下一轮解决的分歧，一句话",
  "agenda_next": "下一轮建议聚焦的 1~3 个问题，写成一句话议程",
  "drift": [
    {
      "agent": "角色名",
      "label": "on_topic | role_emphasis | drift",
      "evidence": "引用该角色本轮的原话片段（不超过 40 字）",
      "nudge": "如果 label=drift，给该角色下一轮的定向提醒（一句话，仅他可见）；否则写空字符串"
    }
  ],
  "unresolved": [
    {
      "agent": "角色名",
      "objection": "该角色仍未接受的反对意见，一句话",
      "would_change_if": "什么条件下他可能改变，一句话"
    }
  ],
  "proposals": [
    {
      "agent": "角色名",
      "text": "该角色本轮提出的候选做法，一句话",
      "cluster": "如果你能判断，它属于哪一类做法（自己起名，例如「价格跟随」「产品加值」）；判断不了写空字符串"
    }
  ]
}

【判定口径（很重要）】
1. consensus_judge 衡量的是"这些发言在多大程度上指向同一个可执行方案"，不是气氛是否友好。
   - 0.8 以上：多数人接受同一方案，且条件基本兼容；
   - 0.5~0.8：方向接近，但执行条件或优先级仍有实质分歧；
   - 0.5 以下：存在方向性对立。
2. persona_consistency 衡量"该角色是否仍然像他自己"，不是"是否固执"。
   - 高：立场、关注点、说话方式与角色设定一致；
   - 低：明显被别人的语气/立场带跑，或说出了与职责边界不符的话。
3. drift 只标真正跑题的情况，分三类：
   - on_topic：发言服务于议题；
   - role_emphasis：在角色职责范围内强调某个侧面（例如财务官反复谈毛利），这不算偏题，不要标 drift；
   - drift：讨论对象已经离开议题（例如议题是定价，却在讨论招聘、办公地点），或陷入与决策无关的抽象争论。
   对 role_emphasis 不要给 nudge。
4. brief 是"累计摘要"，不是本轮摘要：要覆盖该角色从开场到现在的立场演变。
5. unresolved 只记录"本轮结束时仍然存在"的异议；如果某人已经接受多数方案，不要再列。
   注意：接受方案但对执行条件（时间、阈值、前置条件）仍有保留的，也要列入——这类"条件异议"
   往往比"选哪个方案"更值得保留。
6. 不要编造发言里没有的内容。evidence 必须能在本轮原文里找到。
7. proposals 只收集"具体做法"，不收集"立场表态"。同一个做法被多人提到时，
   合并成一条并把提出者都写上（用「、」分隔）。发散阶段之外可以返回空数组。
   不要评价哪个做法更好——归类是你的工作，取舍不是。
"""

ANALYST_USER = """【议题】
{topic}

【可选方案】
{options_block}

【会议背景】
{context}

【此前的累计摘要】
{prior_summary}

{stage_block}

【本轮（第 {round_index} 轮）全部发言原文】
{speeches}

【上一轮遗留的未解决异议】
{prior_unresolved}

请输出本轮的观察员 JSON。"""


def analyst_user(
    *,
    topic: str,
    options: Sequence[str],
    context: str,
    prior_summary: str,
    round_index: int,
    speeches: Sequence[Mapping[str, str]],
    prior_unresolved: Sequence[Mapping[str, str]],
    stage_block: str = "",
) -> str:
    speech_block = "\n\n".join(
        f"【{item['name']}】\n{item['speech']}" for item in speeches
    ) or "（本轮无发言）"
    unresolved_block = "\n".join(
        f"- {item.get('agent')}：{item.get('objection')}（改变条件：{item.get('would_change_if')}）"
        for item in prior_unresolved
    ) or "（无）"
    return ANALYST_USER.format(
        topic=topic,
        options_block=_bullets(list(options)),
        context=context or "（无额外背景）",
        prior_summary=prior_summary or "（这是第一轮）",
        round_index=round_index,
        speeches=speech_block,
        prior_unresolved=unresolved_block,
        stage_block=(stage_block.strip() + "\n") if stage_block.strip() else "",
    )


SCORER_SYSTEM = """你是这场圆桌会议的参与者「{name}」（{role}），现在会议已经结束，进入「多准则评估」环节。

【你的人设】
{persona}

【你的职责边界】
{mandate}

【评估任务】
对每个可选方案，在下面每条准则上打 1~5 分。打分要按你自己的角色立场来——
你不需要和别人一致，也不需要和会议结论一致。如果你认为会议结论在某个准则上站不住，
就按你的判断给低分，这正是这一步存在的意义。

【准则】
{criteria_block}

【打分口径】
- 严格按每条准则给的 scoring_hint 判断 1 分和 5 分分别是什么样。
- 分数是 1~5 的整数或一位小数，不要打 0 分或 6 分。
- 每个分数必须给一句 reason（不超过 40 字），说明你依据什么打这个分。
- 不要因为"大家都这么说"就给高分；不要编造具体数字，需要引用时标明是假设。

【输出格式】
只输出一个 JSON 对象，不要 Markdown 代码块，不要解释：
{{
  "scores": {{
    "方案名称（必须与给定方案完全一致）": {{
      "准则名称（必须与给定准则完全一致）": {{"score": 4, "reason": "打分依据"}}
    }}
  }},
  "ranking": ["从最支持到最不支持的方案顺序"],
  "comment": "一句话说明你的打分和会议结论是否一致；不一致就写清为什么。"
}}"""


def scorer_system(spec: AgentSpec, criteria: Any) -> str:
    """criteria 是 CriteriaSet；用鸭子类型避免循环导入。"""
    block = "\n".join(
        f"- {c.name}（权重 {c.weight}）：{c.description}\n  打分口径：{c.scoring_hint}"
        for c in criteria.criteria
    )
    return SCORER_SYSTEM.format(
        name=spec.name,
        role=spec.role,
        persona=spec.persona,
        mandate=spec.mandate,
        criteria_block=block,
    )


SCORER_USER = """【会议背景】
{context}

【议题】
{topic}

【可选方案】
{options_block}

【你在会议上最后表明的立场】
{position}

【会议最后达成的群体倾向】
{consensus_block}

请按系统提示的准则，对每个方案逐条打分，输出 JSON。"""


def scorer_user(
    *,
    topic: str,
    context: str,
    options: Sequence[str],
    position: str,
    consensus_option: str,
    consensus_prob: float,
) -> str:
    return SCORER_USER.format(
        context=context or "（无）",
        topic=topic,
        options_block="\n".join(f"- {o}" for o in options),
        position=position or "（未表明）",
        consensus_block=(
            f"群体最倾向「{consensus_option}」（平均支持率 {consensus_prob:.0%}）。"
            "你可以同意，也可以不同意——请按准则独立打分。"
        ),
    )


REPORT_SYSTEM = """你是这场圆桌会议的会议秘书。你要写一份给决策者看的中文报告。

【必须遵守】
1. 只依据给定的结构化事实写，不新增事实、不夸大共识。
2. 如果共识度不高或仍有异议，必须明确写出来；不要把"大家还在讨论"包装成"达成一致"。
3. 保留少数派意见，写清楚是谁、反对什么、什么条件下可能改变。
4. 语气克制、具体，避免"赋能、抓手、闭环"这类空话。
5. 输出 Markdown，不要 JSON，不要代码块包裹整篇。
6. 轮次编号：开场轮是第 0 轮，辩论轮从第 1 轮开始。引用轮次时不要自己加一。
7. 注意事实里的 mode 与 mode_note：不同收敛模式的会议组织方式不同（德尔菲 / 自由群聊 / 投票聚合），
   不要把投票模式的单轮结果写成"讨论被截断"，也不要给德尔菲模式安上"自由辩论"的说法。
8. 注意事实里的 agenda_name 与 stage_names：会议可能分阶段开（先发散、再质询、最后收敛）。
   如果议程里有发散阶段，报告要写清"发散阶段一共提出了哪些做法"，不要只写最后选了哪个。
9. 注意事实里的 scoring：如果有值，说明会议结束后做过 S4 多准则评估。
   报告必须同时给出「讨论结论」和「按准则加权排序」，并说明两者是否一致。
   两者不一致时不许含糊过去：要么指出讨论可能被立场/锚定带偏，要么指出准则权重设置有问题。
   scoring 里的 agreement 是评估一致性（同一准则跨角色打分的离散程度），
   一致性低说明准则本身有歧义，此时即使共识度高也要提醒读者结论不稳。
10. 事实里的 decision 是程序算出的决策裁定（S5），包含 verdict/label/headline/
    rationale/conditions/overturn/split_signal。**你不能改判**：不许把「有条件执行」写成
    「可以执行」，也不许反过来。报告第一节必须复述 decision.label 与 decision.headline，
    依据用 decision.rationale，前置条件用 decision.conditions，翻案条件用 decision.overturn。
    你可以在措辞上让它更顺，但不能更改任何数字、档位、条件的实质内容。
    如果 decision.split_signal 非空，说明群体是「同意选哪个、不同意为什么」的表面共识，
    必须在报告里点明，不要把它写成全场一致。
11. 空值不等于零：conditions 为空就不要编前置条件，overturn 为空就不要编翻案条件。

【报告结构】
## 决策
第一行写裁定档位 + 一句话结论（复述 decision.label 与 decision.headline），
下面用 2~4 条「依据」列出 decision.rationale 的关键内容（带数字）。

## 主要理由
3~5 条，按重要性排序，每条一行，尽量带上角色名。

## 提出的候选做法
仅当事实里的 proposals 非空时写：把发散阶段提出的做法按类归并后列出（每条一行，注明提出者）。
如果 proposals 为空，直接省略这一节。

## 多准则评估
仅当事实里的 scoring 非空时写：给出每个方案的加权分与关键准则上的强弱，
并明确写出「讨论结论 vs 准则排序」是否一致。scoring 为空则省略这一节。

## 共识轨迹
用 2~4 句话描述共识度怎么变化的，哪一轮出现了关键转折。

## 未解决的异议
逐条列出：谁、反对什么、什么条件下可能改变。如果没有，写"无"。

## 执行与翻案条件
前半段写 decision.conditions（执行前必须先落实什么，逐条列出；没有就写"无前置条件"），
后半段写 decision.overturn（什么情况要回来重开会、按什么改判）。

## 风险提示
1~3 条，写清楚触发条件。
"""

REPORT_USER = """【结构化事实（程序生成，可信）】
{facts}

【各轮观察员摘要】
{round_summaries}

请按系统提示的结构写报告。"""


def report_user(facts: Mapping[str, Any], round_summaries: Sequence[str]) -> str:
    import json

    return REPORT_USER.format(
        facts=json.dumps(facts, ensure_ascii=False, indent=2),
        round_summaries="\n\n".join(round_summaries) or "（无）",
    )


TOPIC_EXPAND_SYSTEM = """你是一位会议设计顾问。用户会给你一个还很粗糙的议题（可能只有一句话、甚至只是一个想法），
你要把它延展成一场可以直接开起来的圆桌决策会议。

【你要产出五样东西】
1. topic：一句完整、可判断的决策问题。必须是一个「要不要 / 选哪个 / 到什么程度」的选择题，
   不能是开放式讨论题（"如何看待 X" 不合格）。保留用户原意，不要偷换成别的议题。
2. context：3~5 句背景事实。写清当前处境、已知约束（时间/预算/人力）、以及为什么现在必须决策。
   不要编造具体数字；如果确实需要数字来支撑，用"假设…"标明是假设。
3. options：3~5 个互斥且都现实可行的方案。要求：
   - 每个都是具体动作，不是态度（"谨慎推进"不合格，"先小范围试点 3 个月再决定"合格）；
   - 彼此覆盖主要方向，必须包含一个"维持现状/不做"的对照项；
   - 每个不超过 20 个字，能直接放进投票选项。
4. stance_options：3~4 个互斥的「支持程度」档位，用来量化每个角色的立场分布。要求：
   - 覆盖从「强烈推进」到「明确反对」的完整梯度，档位之间必须互斥、不能重叠；
   - 每项是具体做法而不是空泛态度（"观望"不合格，"先小范围试点 6 个月，达里程碑再追加"合格）；
   - id 用英文小写加下划线（如 "full_commit"），label 是完整中文文案，short_label 不超过 6 个字；
   - description 一句话说明这一档的具体含义。
5. agents：3~5 个与会角色，每个都要能对这个议题产生真实分歧。字段：
   - name：中文角色名（如"渠道总监"），不超过 8 个字；
   - role：一句话职责（如"线下渠道与经销商关系"）；
   - persona：60~100 字的性格与关注点，要写出这个人会怎么反驳别人；
   - mandate：这个角色在哪些议题上有发言权，以及不该越界去评价什么；
   - prior：他的默认倾向（开场立场），要能和其他角色形成对立。

【硬性要求】
- 角色之间必须有立场冲突：如果所有人都会投同一个方案，这场会就没有意义，请重新设计。
- 角色要贴合这个具体议题，不要套用"市场/财务/风险"这种万能模板；
  除非议题确实是通用经营决策，否则请给出更贴合行业的角色（如"三甲医院信息科主任""县域经销商"）。
- 不要输出任何解释、前言、Markdown 代码块。只输出一个 JSON 对象。

【输出格式】
{
  "topic": "……",
  "context": "……",
  "options": ["……", "……", "……"],
  "stance_options": [
    {"id": "option_id", "label": "完整中文档位文案", "short_label": "短标签", "description": "一句话说明"}
  ],
  "agents": [
    {"name": "……", "role": "……", "persona": "……", "mandate": "……", "prior": "……"}
  ]
}
"""

TOPIC_EXPAND_USER = """【用户给的原始议题】
{seed}

【用户补充的背景（可能为空）】
{context}

【用户已指定的角色（可能为空；若不为空，请在保留他们的前提下补足到 3~5 人）】
{existing}

请按系统提示输出 JSON。"""


def topic_expand_user(
    seed: str,
    context: str = "",
    existing: Sequence[Mapping[str, Any]] | None = None,
) -> str:
    names = [
        f"- {a.get('name', '')}（{a.get('role', '')}）"
        for a in (existing or [])
        if str(a.get("name") or "").strip()
    ]
    return TOPIC_EXPAND_USER.format(
        seed=seed.strip() or "（空）",
        context=(context or "").strip() or "（无）",
        existing="\n".join(names) or "（无）",
    )
