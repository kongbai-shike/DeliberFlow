"""报告层：程序化事实 + LLM 叙述 + 纯程序化兜底。"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .agenda import get_agenda
from .config import MeetingConfig
from .decision import build_decision
from .metrics import STATUS_LABELS, modal_option
from .strategies import get_strategy


def _final_round(state: Mapping[str, Any]) -> Mapping[str, Any]:
    rounds = state.get("rounds") or []
    return rounds[-1] if rounds else {}


def _collect_proposals(rounds: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """汇总整场会议提出的候选做法（发散阶段的产物），按出现顺序去重。

    这是决策链 S2（方案生成）的第一个可量化产物：能数出「这场会一共想出了几个做法、
    几个被归类到一起」，比只看共识分更能说明头脑风暴有没有真的发散过。
    """
    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    for item in rounds:
        for proposal in item.get("proposals") or []:
            text = str(proposal.get("text", "")).strip()
            if not text or text in seen:
                continue
            seen.add(text)
            items.append(
                {
                    "round": item.get("round"),
                    "agent": proposal.get("agent", ""),
                    "name": proposal.get("name", ""),
                    "text": text,
                    "cluster": proposal.get("cluster", ""),
                }
            )
    return items


def _speech_index(turns: Sequence[Mapping[str, Any]]) -> dict[tuple[Any, Any], dict[str, Any]]:
    """S6 溯源索引：用 (轮次, 角色 id) 定位到一条原话。

    turn 在 graph.py 里带 speech_id（rNN-agent），但旧存档可能没有；
    这里保留 round/name/speech 全文，让报告里的每条论点都能跳回原文，
    而不是只留一句被 LLM 改写过的摘要。
    """
    index: dict[tuple[Any, Any], dict[str, Any]] = {}
    for item in turns:
        key = (item.get("round"), item.get("agent"))
        index[key] = {
            "speech_id": item.get("speech_id") or f"r{int(item.get('round', 0)):02d}-{item.get('agent', '')}",
            "round": item.get("round"),
            "agent": item.get("agent", ""),
            "name": item.get("name", ""),
            "speech": item.get("speech", ""),
        }
    return index


def _speech_ref(index, agent_id, round_no):
    """Locate an agent's original speech for traceability; fall back to latest."""
    ref = index.get((round_no, agent_id))
    if ref is None:
        rounds = [k[0] for k in index if k[1] == agent_id]
        if rounds:
            ref = index.get((max(rounds), agent_id))
    if not ref:
        return None
    return {
        "speech_id": ref["speech_id"],
        "round": ref["round"],
        "name": ref["name"],
        "excerpt": str(ref["speech"])[:120],
    }


def build_report_facts(
    state: Mapping[str, Any], config: MeetingConfig
) -> dict[str, Any]:
    rounds = state.get("rounds") or []
    final = _final_round(state)
    agents = state.get("agents") or []
    group_dist = final.get("group_distribution") or state.get("group_distribution") or {}
    option, prob = modal_option(group_dist)
    dissent_mass = max(0.0, 1.0 - float(prob))

    consensus = float(final.get("consensus", 0.0))
    if consensus >= 0.8 and dissent_mass < 0.18:
        confidence = "高"
    elif consensus >= 0.65:
        confidence = "中"
    else:
        confidence = "低"

    final_turns = {
        item["agent"]: item for item in (final.get("turns") or [])
    }
    # S6 traceability: speech index maps every claim back to its source.
    speech_index = _speech_index(state.get("turns") or [])
    positions = final.get("positions") or {}
    convictions = final.get("convictions") or {}
    briefs = final.get("briefs") or {}

    agent_rows = []
    for spec in agents:
        agent_id = spec["id"]
        turn = final_turns.get(agent_id, {})
        dist = turn.get("distribution") or {}
        dissent = sum(
            float(value) for key, value in dist.items() if key != option
        )
        agent_rows.append(
            {
                "id": agent_id,
                "name": spec["name"],
                "role": spec.get("role", ""),
                "position": positions.get(agent_id) or turn.get("position") or "未表明",
                "conviction": round(float(convictions.get(agent_id, turn.get("confidence", 0.0))), 3),
                "confidence": round(float(turn.get("confidence", 0.0)), 3),
                "dissent_weight": round(dissent, 3),
                "brief": briefs.get(agent_id, ""),
            }
        )

    highlights = []
    for item in final.get("turns") or []:
        point = (item.get("new_point") or "").strip()
        concession = (item.get("concession") or "").strip()
        if point:
            highlights.append({"agent": item["name"], "kind": "新论据", "text": point})
        if concession:
            highlights.append({"agent": item["name"], "kind": "让步", "text": concession})

    # 观察员可能漏记，这里用程序化规则补齐：立场不在众数、或对众数方案保留 >=0.2 支持度。
    unresolved = list(final.get("unresolved") or [])
    listed = {item.get("agent") for item in unresolved}
    for row in agent_rows:
        if row["id"] in listed:
            continue
        if row["position"] != option or row["dissent_weight"] >= 0.2:
            unresolved.append(
                {
                    "agent": row["id"],
                    "name": row["name"],
                    "objection": (
                        f"当前仍倾向「{row['position']}」，对推荐方案保留 "
                        f"{row['dissent_weight']:.0%} 的支持度。"
                    ),
                    "would_change_if": "",
                    "evidence": _speech_ref(speech_index, row["id"], final.get("round")),
                }
            )

    # S6：给所有异议（无论是观察员记的还是程序补的）挂上原文出处。
    for row in unresolved:
        if "evidence" not in row:
            row["evidence"] = _speech_ref(
                speech_index, row.get("agent") or row.get("name", ""), final.get("round")
            )

    drift_history = []
    for item in rounds:
        for drift in item.get("drift") or []:
            drift_history.append({"round": item.get("round"), **drift})

    strategy = get_strategy(config.mode)
    mode_note = (
        "本场是投票模式：只做一次表态，没有辩论轮次。"
        "报告里不要写「达到轮数上限」「未进入辩论」这类暗示讨论被截断的说法，"
        "要写清楚这是「无交流的群体判断基线」。"
        if strategy.id == "vote"
        else ""
    )

    facts = {
        "topic": config.topic,
        "context": config.context,
        "options": list(config.options),
        "mode": strategy.id,
        "mode_label": strategy.label,
        "mode_note": mode_note,
        # 议程：让报告能说清"这场会是怎么组织的"，而不只是"谁看到了谁"。
        "agenda_id": config.agenda or "",
        "agenda_name": get_agenda(config.agenda).name if config.agenda else "",
        "stage_names": (
            [stage.name for stage in get_agenda(config.agenda).stages] if config.agenda else []
        ),
        "proposals": _collect_proposals(rounds),
        # S4 多准则评估结果（会议结束后各角色按统一准则打分并加权）。
        # 没配准则集时是空字典，报告层要能区分"没做"和"做了但没结论"。
        "scoring": dict(state.get("scoring") or {}),
        "criteria_id": config.criteria or "",
        "max_rounds": config.max_rounds,
        "status": final.get("status") or state.get("status", "max_rounds"),
        "status_label": STATUS_LABELS.get(
            final.get("status") or state.get("status", "max_rounds"), "未知"
        ),
        "confidence": confidence,
        "consensus": round(consensus, 4),
        "distribution_consensus": round(float(final.get("distribution_consensus", 0.0)), 4),
        "judge_consensus": round(float(final.get("judge_consensus", 0.0)), 4),
        "threshold": config.consensus_threshold,
        "recommended_option": option,
        "recommended_probability": round(float(prob), 4),
        "dissent_mass": round(dissent_mass, 4),
        "rounds_held": len(rounds),
        "round_numbering": (
            f"开场轮记为第0轮，辩论轮从第1轮开始；本场共评估 {len(rounds)} 轮"
            f"（开场 + {max(0, len(rounds) - 1)} 轮辩论）。"
        ),
        "trajectory": [
            {
                "round": item.get("round"),
                "consensus": round(float(item.get("consensus", 0.0)), 4),
                "movement": round(float(item.get("movement", 0.0)), 4),
                "status": item.get("status"),
            }
            for item in rounds
        ],
        "agents": agent_rows,
        "unresolved": unresolved,
        # S6: speech_id -> {round, agent, name} for decision-card jump-to-source.
        "speech_index": {
            item["speech_id"]: {
                "round": item["round"],
                "agent": item["agent"],
                "name": item["name"],
            }
            for item in speech_index.values()
        },
        "drift": list(final.get("drift") or []),
        "drift_history": drift_history,
        "highlights": highlights,
        "main_disagreement": final.get("main_disagreement", ""),
        "usage": state.get("usage", {}),
    }
    # S5 决策裁定：由上面这份事实算出，不调模型。报告层与前端都读 facts["decision"]，
    # 保证「同一场会议无论是在网页看、在归档里看、写进论文里」裁定都是同一个。
    facts["decision"] = build_decision(facts)
    return facts


def fallback_report(facts: Mapping[str, Any]) -> str:
    """LLM 不可用时的确定性报告，保证原型永远有产出。"""
    status = facts.get("status_label", "未知")
    option = facts.get("recommended_option", "")
    prob = float(facts.get("recommended_probability", 0.0))
    agents = facts.get("agents", [])
    supporters = [a["name"] for a in agents if a.get("position") == option]
    dissenters = [a for a in agents if a.get("position") != option]

    decision = facts.get("decision") or {}

    lines = [
        "## 决策",
        f"**{decision.get('label', '暂缓再议')}**｜{decision.get('headline', '')}".rstrip("｜"),
        "",
    ]
    for item in decision.get("rationale") or []:
        lines.append(f"- {item}")
    if decision.get("split_signal"):
        lines.append(f"- ⚠ {decision['split_signal'].get('note', '')}")

    lines += [
        "",
        "## 主要理由",
    ]
    for item in facts.get("highlights", [])[:5]:
        lines.append(f"- {item['agent']}（{item['kind']}）：{item['text']}")
    if not facts.get("highlights"):
        lines.append("- 各角色发言未提供可结构化的新论据。")

    proposals = facts.get("proposals") or []
    if proposals:
        lines += ["", "## 提出的候选做法（发散阶段产物）"]
        for item in proposals[:12]:
            cluster = f"【{item['cluster']}】" if item.get("cluster") else ""
            lines.append(f"- 第{item.get('round')}轮 {item.get('name') or '—'}：{cluster}{item['text']}")

    scoring = facts.get("scoring") or {}
    if scoring.get("options"):
        lines += ["", "## 多准则评估（按准则加权）"]
        lines.append(
            f"准则集：{scoring.get('criteria_name', '')}｜评估一致性 "
            f"{float(scoring.get('agreement', 0.0)):.2f}"
            f"（{scoring.get('scored_agents', 0)} 位评估者）"
        )
        for row in scoring["options"]:
            cells = "；".join(
                f"{c['criterion']} {c['mean']:.1f}（±{c['std']:.1f}，权重 {c['weight']:.0%}）"
                for c in row["criteria"]
            )
            lines.append(
                f"- {row['option']}：加权 {row['weighted_score']:.2f}｜{cells}"
            )
        comparison = scoring.get("comparison") or {}
        if comparison.get("note"):
            lines.append(f"- 与讨论结论对照：{comparison['note']}")

    lines += ["", "## 共识轨迹"]
    for point in facts.get("trajectory", []):
        lines.append(
            f"- 第{point['round']}轮：共识 {point['consensus']:.2f}，位移 {point['movement']:.2f}"
        )

    lines += ["", "## 未解决的异议"]
    unresolved = facts.get("unresolved", [])
    if unresolved:
        for item in unresolved:
            lines.append(
                f"- {item.get('agent')}：{item.get('objection')}（改变条件：{item.get('would_change_if')}）"
            )
    else:
        lines.append("- 无。")

    lines += ["", "## 执行与翻案条件"]
    conditions = decision.get("conditions") or []
    if conditions:
        lines.append("执行前必须先落实：")
        for item in conditions:
            lines.append(f"- {item}")
    else:
        lines.append("- 无前置条件。")
    overturn = decision.get("overturn") or []
    if overturn:
        lines.append("")
        lines.append("出现以下情况要回来重开：")
        for item in overturn:
            lines.append(f"- {item}")
    if supporters:
        lines.append("")
        lines.append(f"- 执行牵头：{('、'.join(supporters))}（负责「{option}」的落地方案与时间表）。")

    lines += ["", "## 风险提示"]
    lines.append(
        f"- 当前仍有 {float(facts.get('dissent_mass', 0.0)):.0%} 的概率质量不在推荐方案上，"
        "若执行中触发少数派提到的条件，需要重新开会。"
    )
    return "\n".join(lines)


def trace_appendix(facts: Mapping[str, Any]) -> str:
    """S6：给报告末尾追加一节确定性的「异议出处」，不依赖 LLM 抄写。

    为什么不让 REPORT_SYSTEM 要求模型自己写编号：编号是 rNN-agent 这种精确
    字符串，模型复述时很容易写成 r3-market、r03 市场专家，或者干脆漏掉一条。
    报告是导出物，错一位就跳不到原话，而读者手上没有界面可以核对。
    所以出处由程序追加：模型负责叙述，程序负责编号。
    """
    unresolved = facts.get("unresolved") or []
    rows = []
    for item in unresolved:
        evidence = item.get("evidence")
        if not isinstance(evidence, dict):
            continue
        speech_id = evidence.get("speech_id")
        if not speech_id:
            continue
        rows.append(
            {
                "name": item.get("name") or item.get("agent") or "",
                "speech_id": speech_id,
                "round": evidence.get("round"),
                "excerpt": evidence.get("excerpt") or "",
            }
        )
    if not rows:
        return ""

    lines = ["", "## 异议出处（程序生成）", ""]
    lines.append("上面每条异议对应的原话编号，可在「逐轮记录」里按编号核对：")
    lines.append("")
    for row in rows:
        round_text = f"第 {row['round']} 轮" if row["round"] is not None else "轮次未知"
        lines.append(f"- `{row['speech_id']}`（{row['name']}，{round_text}）：{row['excerpt']}")
    return "\n".join(lines)
