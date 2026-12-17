"""LangGraph 会议图：开场轮 → 观察员评估 → 条件路由 → 辩论轮 …… → 报告。

节点：
- turn    ：本轮所有角色独立发言（同轮互不可见），每人输出 speech + 方案分布；
- assess  ：观察员读本轮原文，更新累计摘要、议程、漂移、异议，并算共识/位移；
- report  ：程序化事实 + LLM 叙述（失败时有确定性兜底）。
"""

from __future__ import annotations

import time
from typing import Any, Iterator, Mapping, Sequence, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from . import prompts
from .agenda import get_agenda, stage_block
from .criteria import get_criteria_set
from .scoring import aggregate_scores, compare_with_consensus, normalize_scores
from .config import AgentSpec, MeetingConfig, agent_specs
from .strategies import Strategy, get_strategy
from .llm import LLMClient, LLMError, merge_usage
from .metrics import (
    STATUS_LABELS,
    combined_consensus,
    decide_status,
    distributional_consensus,
    mean_distribution,
    modal_option,
    normalize_distribution,
    normalize_stance_distribution,
    stance_movement,
    top_stance,
)
from .report import build_report_facts, fallback_report, trace_appendix

MAX_REPORT_TOKENS = 1400


class MeetingState(TypedDict, total=False):
    config: dict[str, Any]
    agents: list[dict[str, Any]]
    round_index: int
    agenda: str
    main_disagreement: str
    briefs: dict[str, str]
    positions: dict[str, str]
    convictions: dict[str, float]
    nudges: dict[str, str]
    turns: list[dict[str, Any]]
    rounds: list[dict[str, Any]]
    group_distribution: dict[str, float]
    status: str
    scoring: dict[str, Any]
    report: str
    facts: dict[str, Any]
    usage: dict[str, int]


_CLIENTS: dict[str, LLMClient] = {}


def _client(config: MeetingConfig) -> LLMClient:
    key = config.model
    if key not in _CLIENTS:
        _CLIENTS[key] = LLMClient(model=config.model)
    return _CLIENTS[key]


def _emit(payload: Mapping[str, Any]) -> None:
    try:
        writer = get_stream_writer()
    except Exception:  # noqa: BLE001 - 非流式上下文
        return
    try:
        writer(dict(payload))
    except Exception:  # noqa: BLE001
        pass


def _clamp(value: Any, low: float = 0.0, high: float = 1.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return low
    if number != number:  # NaN
        return low
    return max(low, min(high, number))


def _match_option(name: Any, options: Sequence[str]) -> str | None:
    if name is None:
        return None
    text = str(name).strip()
    if text in options:
        return text
    hits = [o for o in options if o in text or text in o]
    if len(hits) == 1:
        return hits[0]
    return None


def _normalize_distribution(raw: Any, options: Sequence[str]) -> dict[str, float]:
    if not isinstance(raw, Mapping):
        return normalize_distribution(None, options)
    mapped: dict[str, float] = {}
    for key, value in raw.items():
        option = _match_option(key, options)
        if option is None:
            continue
        try:
            mapped[option] = mapped.get(option, 0.0) + max(0.0, float(value))
        except (TypeError, ValueError):
            continue
    if not mapped:
        return normalize_distribution(None, options)
    return normalize_distribution(mapped, options)


def _state_config(state: Mapping[str, Any]) -> MeetingConfig:
    return MeetingConfig.from_dict(state["config"])


def _state_specs(state: Mapping[str, Any]):
    """从 state 里重建角色。

    为什么不再走 agent_specs(ids)：自定义角色不在 AGENT_LIBRARY 里，
    按 id 反查必然 ValueError。state["agents"] 存的是完整 spec 字典
    （build_initial_state 写入），直接用它重建，自定义与内置一视同仁。
    只有旧存档（agents 里没有 persona 字段）才回落到按 id 查库。
    """
    agents = list(state.get("agents") or [])
    if agents and all(isinstance(a, Mapping) and "persona" in a for a in agents):
        return [AgentSpec.from_dict(a) for a in agents]
    custom: list[dict[str, Any]] = []
    try:
        custom = list(_state_config(state).custom_agents or [])
    except (KeyError, TypeError, ValueError):
        custom = []
    return agent_specs([a["id"] for a in agents], custom)


def _round_turns(state: Mapping[str, Any]) -> list[dict[str, Any]]:
    round_index = int(state.get("round_index", 0))
    return [t for t in state.get("turns", []) if int(t.get("round", -1)) == round_index]


def _last_stance(state: Mapping[str, Any], agent_id: str) -> dict[str, float] | None:
    """该角色最近一轮的立场分布：模型本轮没给可用数值时的回退基准。"""
    for turn in reversed(list(state.get("turns", []))):
        if turn.get("agent") != agent_id:
            continue
        stance = turn.get("stance_distribution")
        if isinstance(stance, Mapping) and stance:
            return {str(k): float(v or 0.0) for k, v in stance.items()}
    return None


def _stance_label(stance_options: Sequence[Mapping[str, Any]], option_id: str) -> str:
    for item in stance_options:
        if str(item.get("id") or "") == option_id:
            return str(item.get("label") or option_id)
    return option_id


def turn_node(state: MeetingState) -> dict[str, Any]:
    config = _state_config(state)
    specs = _state_specs(state)
    options = list(config.options)
    round_index = int(state.get("round_index", 0))
    client = _client(config)

    briefs = state.get("briefs", {})
    positions = state.get("positions", {})
    convictions = state.get("convictions", {})
    nudges = state.get("nudges", {})
    main_disagreement = state.get("main_disagreement", "")
    agenda = state.get("agenda", "")
    strategy = get_strategy(config.mode)
    # 立场档位：每轮发言都要求给一个 stance_distribution，
    # 它和 distribution（选哪个方案）是两个维度，别混用。
    stance_options = config.resolve_stance_options()
    stance_ids = [str(item.get("id") or "") for item in stance_options]
    # 议程模板：把"现在该干什么"和"谁能看到谁"分开管。
    # 收敛模式决定可见性，议程决定本阶段对发言的硬要求。
    plan = get_agenda(config.agenda) if config.agenda else None
    stage = plan.stage_at(round_index) if plan else None
    stage_text = stage_block(plan, round_index) if plan else ""

    _emit(
        {
            "type": "round_start",
            "round": round_index,
            "total_planned": config.max_rounds,
            "agenda": agenda,
            "mode": strategy.id,
            "mode_label": strategy.label,
            "agenda_id": plan.id if plan else "",
            "agenda_name": plan.name if plan else "",
            "stage_id": stage.id if stage else "",
            "stage_name": stage.name if stage else "",
            "stage_index": plan.index_at(round_index) if plan else 0,
            "stage_total": len(plan.stages) if plan else 0,
            "stage_goal": stage.goal if stage else "",
        }
    )

    new_turns: list[dict[str, Any]] = []
    usage_total: dict[str, int] = {}
    for spec in specs:
        own_history = [t for t in state.get("turns", []) if t.get("agent") == spec.id]
        # 关键差异点：自由群聊模式下，本轮前面发言者的原话已经进 new_turns
        peers_block = strategy.peers_section(
            spec=spec,
            specs=specs,
            briefs=briefs,
            positions=positions,
            convictions=convictions,
            round_turns=new_turns,
        )
        user_prompt = prompts.agent_user(
            spec=spec,
            specs=specs,
            topic=config.topic,
            context=config.context,
            options=options,
            round_index=round_index,
            agenda=agenda,
            briefs=briefs,
            positions=positions,
            convictions=convictions,
            own_history=own_history,
            main_disagreement=main_disagreement,
            group_distribution=state.get("group_distribution", {}),
            feedback=config.feedback,
            nudge=nudges.get(spec.id, ""),
            peers_block=peers_block,
            round_note=strategy.round_note(round_index, spec),
            self_limit=strategy.self_history_limit(),
            stage_block=stage_text,
            key_arguments=config.key_arguments,
            boundaries=config.boundaries,
        )
        started = time.time()
        data, usage = client.chat_json(
            prompts.agent_system(
                spec,
                options,
                mechanism=strategy.mechanism(),
                stance_options=stance_options,
                round_index=round_index,
                mode=strategy.id,
                key_arguments=config.key_arguments,
                boundaries=config.boundaries,
            ),
            user_prompt,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
        )
        dist = _normalize_distribution(data.get("distribution"), options)
        position = _match_option(data.get("position"), options) or modal_option(dist)[0]
        # 立场分布：解析失败优先退到该角色上一轮，其次均匀分布，
        # 并打上 stance_parse_fallback 标记，方便统计口径审计。
        previous_stance = _last_stance(state, spec.id)
        stance, stance_fallback = normalize_stance_distribution(
            data.get("stance_distribution"), stance_ids, fallback=previous_stance
        )
        top_id, top_weight = top_stance(stance)
        declared_top = str(data.get("top_stance") or "").strip()
        if declared_top in stance_ids and stance.get(declared_top, 0.0) > 0:
            top_id = declared_top
            top_weight = float(stance[declared_top])
        turn = {
            "round": round_index,
            "agent": spec.id,
            # S6 溯源用的稳定发言编号：同一场里 轮次+角色 唯一，
            # 决策卡的异议与报告里的论点都靠它跳回这里的原话。
            "speech_id": f"r{round_index:02d}-{spec.id}",
            "name": spec.name,
            "role": spec.role,
            "color": spec.color,
            "speech": str(data.get("speech") or "").strip(),
            "position": position,
            "distribution": dist,
            "stance_distribution": stance,
            "top_stance_id": top_id,
            "top_stance_label": _stance_label(stance_options, top_id),
            "top_stance_weight": round(top_weight, 4),
            "stance_parse_fallback": stance_fallback,
            "confidence": _clamp(data.get("confidence")),
            "responds_to": str(data.get("responds_to") or "").strip(),
            "concession": str(data.get("concession") or "").strip(),
            "new_point": str(data.get("new_point") or "").strip(),
            "on_topic_selfcheck": str(data.get("on_topic_selfcheck") or "").strip(),
            # 发散阶段的候选做法（S2 方案生成的雏形）：只做收集与展示，
            # 归类仍交给观察员/人，不做自动聚类，避免过早替人做判断。
            "proposal": str(data.get("proposal") or "").strip(),
            "mode": strategy.id,
            "saw_peers_verbatim": bool(strategy.peer_visibility == "verbatim" and new_turns),
            "usage": usage,
            "latency_ms": int((time.time() - started) * 1000),
        }
        if nudges.get(spec.id):
            turn["nudge_received"] = nudges[spec.id]
        new_turns.append(turn)
        usage_total = merge_usage(usage_total, usage)
        _emit({"type": "agent_speech", "round": round_index, "turn": turn})

    return {
        "turns": list(state.get("turns", [])) + new_turns,
        "usage": merge_usage(state.get("usage"), usage_total),
    }


def _observation_fallback(
    turns: Sequence[Mapping[str, Any]],
    specs: Sequence[Any],
    options: Sequence[str],
    dist_consensus: float,
) -> dict[str, Any]:
    """观察员解析失败时的最小可用记录，避免整场会议中断。"""
    agents = []
    for spec in specs:
        turn = next((t for t in turns if t["agent"] == spec.id), None)
        dist = (turn or {}).get("distribution") or {}
        agents.append(
            {
                # 必须带 id：下游 assess_node 用 record["id"] 写 briefs/positions/convictions，
                # 漏了它会让"观察员调用失败"从可降级变成整场会议崩溃（KeyError: 'id'）。
                "id": spec.id,
                "name": spec.name,
                "brief": (turn or {}).get("speech", "")[:60],
                "position": (turn or {}).get("position") or modal_option(dist)[0],
                "conviction": (turn or {}).get("confidence", 0.5),
                "moved": "none",
                "persona_consistency": 0.7,
            }
        )
    return {
        "round_summary": "观察员输出解析失败，使用程序化兜底记录。",
        "agents": agents,
        "consensus_judge": dist_consensus,
        "consensus_reason": "兜底：以分布共识代替裁判共识。",
        "main_disagreement": "未识别",
        "agenda_next": "围绕尚未解决的分歧继续讨论。",
        "drift": [],
        "unresolved": [],
        "proposals": [],
        "_fallback": True,
    }


def _normalize_observation(
    raw: Mapping[str, Any],
    *,
    specs: Sequence[Any],
    options: Sequence[str],
    previous_briefs: Mapping[str, str],
    turns: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    by_name = {spec.name: spec for spec in specs}
    by_id = {spec.id: spec for spec in specs}
    turns_by_id = {t["agent"]: t for t in turns}

    agent_records = []
    raw_agents = raw.get("agents")
    if not isinstance(raw_agents, list):
        raw_agents = []
    seen: set[str] = set()
    for item in raw_agents:
        if not isinstance(item, Mapping):
            continue
        spec = by_name.get(str(item.get("name") or "").strip()) or by_id.get(
            str(item.get("name") or "").strip()
        )
        if spec is None or spec.id in seen:
            continue
        seen.add(spec.id)
        turn = turns_by_id.get(spec.id, {})
        dist = turn.get("distribution") or {}
        position = _match_option(item.get("position"), options) or turn.get("position")
        agent_records.append(
            {
                "id": spec.id,
                "name": spec.name,
                "brief": str(item.get("brief") or previous_briefs.get(spec.id) or "").strip()[:120],
                "position": position or (modal_option(dist)[0] if dist else "未表明"),
                "conviction": _clamp(item.get("conviction", turn.get("confidence", 0.5))),
                "moved": str(item.get("moved") or "none").lower()
                if str(item.get("moved") or "none").lower() in ("up", "down", "same", "none")
                else "none",
                "persona_consistency": _clamp(item.get("persona_consistency", 0.7)),
            }
        )
    for spec in specs:
        if spec.id in seen:
            continue
        turn = turns_by_id.get(spec.id, {})
        dist = turn.get("distribution") or {}
        agent_records.append(
            {
                "id": spec.id,
                "name": spec.name,
                "brief": previous_briefs.get(spec.id, "") or turn.get("speech", "")[:60],
                "position": turn.get("position") or modal_option(dist)[0],
                "conviction": _clamp(turn.get("confidence", 0.5)),
                "moved": "none",
                "persona_consistency": 0.7,
            }
        )

    drift = []
    raw_drift = raw.get("drift")
    if isinstance(raw_drift, list):
        for item in raw_drift:
            if not isinstance(item, Mapping):
                continue
            spec = by_name.get(str(item.get("agent") or "").strip())
            if spec is None:
                continue
            label = str(item.get("label") or "on_topic").strip()
            if label not in ("on_topic", "role_emphasis", "drift"):
                label = "on_topic"
            drift.append(
                {
                    "agent": spec.id,
                    "name": spec.name,
                    "label": label,
                    "evidence": str(item.get("evidence") or "").strip()[:80],
                    "nudge": str(item.get("nudge") or "").strip(),
                }
            )

    unresolved = []
    raw_unresolved = raw.get("unresolved")
    if isinstance(raw_unresolved, list):
        for item in raw_unresolved:
            if not isinstance(item, Mapping):
                continue
            spec = by_name.get(str(item.get("agent") or "").strip())
            if spec is None:
                continue
            objection = str(item.get("objection") or "").strip()
            if not objection:
                continue
            unresolved.append(
                {
                    "agent": spec.id,
                    "name": spec.name,
                    "objection": objection,
                    "would_change_if": str(item.get("would_change_if") or "").strip(),
                }
            )

    proposals = []
    raw_proposals = raw.get("proposals")
    if isinstance(raw_proposals, list):
        for item in raw_proposals:
            if not isinstance(item, Mapping):
                continue
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            spec = by_name.get(str(item.get("agent") or "").strip()) or by_id.get(
                str(item.get("agent") or "").strip()
            )
            proposals.append(
                {
                    "agent": spec.id if spec else "",
                    "name": spec.name if spec else str(item.get("agent") or ""),
                    "text": text[:160],
                    "cluster": str(item.get("cluster") or "").strip()[:40],
                }
            )

    return {
        "round_summary": str(raw.get("round_summary") or "").strip(),
        "agents": agent_records,
        "proposals": proposals,
        "consensus_judge": _clamp(raw.get("consensus_judge")),
        "consensus_reason": str(raw.get("consensus_reason") or "").strip(),
        "main_disagreement": str(raw.get("main_disagreement") or "").strip(),
        "agenda_next": str(raw.get("agenda_next") or "").strip(),
        "drift": drift,
        "unresolved": unresolved,
    }


def assess_node(state: MeetingState) -> dict[str, Any]:
    config = _state_config(state)
    specs = _state_specs(state)
    options = list(config.options)
    round_index = int(state.get("round_index", 0))
    turns = _round_turns(state)
    rounds = list(state.get("rounds", []))
    client = _client(config)
    plan = get_agenda(config.agenda) if config.agenda else None
    stage = plan.stage_at(round_index) if plan else None

    stance_options = config.resolve_stance_options()
    stance_ids = [str(item.get("id") or "") for item in stance_options]

    dists = {t["agent"]: t["distribution"] for t in turns}
    # 方案分布（选哪个方案）只作辅助展示；真正的"共识"看立场向量：
    # 旧口径按方案双两两半散度，4 档下永远贴 0.98 以上，看不出分歧。
    option_consensus = distributional_consensus(dists.values(), options)
    stance_dists = {t["agent"]: (t.get("stance_distribution") or {}) for t in turns}
    dist_consensus = distributional_consensus(stance_dists.values(), stance_ids)
    previous = rounds[-1] if rounds else None
    previous_stance = previous.get("agent_stances") if previous else None
    movement = stance_movement(previous_stance, stance_dists)

    prior_summary = "\n".join(
        f"第{item.get('round')}轮：{item.get('round_summary', '')}" for item in rounds
    )
    prior_unresolved = previous.get("unresolved", []) if previous else []

    _emit({"type": "assess_start", "round": round_index})

    # 观察员裁判是整场会议里最大的噪声源：同一个接口、同一段发言，
    # 单次 consensus_judge 的标准差实测约 0.054（12 次重复采样），
    # 折进 combined_consensus 后贡献约 0.032 —— 而模式间差异只有 0.047，
    # 噪声已经和信号同量级，n=3 的重复实验根本分不开模式。
    # 固定 seed / 降温度都试过，无效（接口是非确定性采样），
    # 唯一有效的手段是「多采几次取均值」：标准差按 1/sqrt(k) 收缩。
    # k=3 → 0.031，k=5 → 0.024；每轮多 k-1 次裁判调用（约 +2~4K tokens）。
    judge_user = prompts.analyst_user(
        topic=config.topic,
        options=options,
        context=config.context,
        prior_summary=prior_summary,
        round_index=round_index,
        speeches=[{"name": t["name"], "speech": t["speech"]} for t in turns],
        prior_unresolved=prior_unresolved,
        stage_block=stage_block(plan, round_index) if plan else "",
        key_arguments=config.key_arguments,
        boundaries=config.boundaries,
    )
    samples = max(1, int(config.judge_samples or 1))
    judge_values: list[float] = []
    usage: dict[str, int] = {}
    observation: dict[str, Any] | None = None
    first_error = ""
    for index in range(samples):
        try:
            raw, sample_usage = client.chat_json(
                prompts.ANALYST_SYSTEM,
                judge_user,
                temperature=0.2,
                max_tokens=1100,
            )
        except (LLMError, ValueError) as exc:
            # 第 1 次就失败，且后面也没救回来，才算真的降级；
            # 后续采样失败只是少了一个样本，不该毁掉这一轮的记录。
            if observation is None:
                first_error = first_error or str(exc)
            _emit(
                {
                    "type": "warning",
                    "round": round_index,
                    "message": f"裁判第 {index + 1}/{samples} 次采样失败：{exc}",
                }
            )
            continue
        usage = merge_usage(usage, sample_usage)
        judge_values.append(_clamp(raw.get("consensus_judge")))
        if observation is None:
            observation = _normalize_observation(
                raw,
                specs=specs,
                options=options,
                previous_briefs=state.get("briefs", {}),
                turns=turns,
            )

    if observation is None:
        observation = _observation_fallback(turns, specs, options, dist_consensus)
        observation["error"] = first_error or "裁判采样全部失败"
        _emit(
            {
                "type": "warning",
                "round": round_index,
                "message": f"观察员调用失败：{observation['error']}",
            }
        )
    observation["usage"] = usage
    # 用 k 次采样的均值覆盖单次读数：这是本轮唯一被"降方差"改写的量，
    # 其余字段（摘要/异议/漂移）仍取自第 1 次成功采样，保证可读性一致。
    if judge_values:
        judge_consensus = sum(judge_values) / len(judge_values)
        observation["consensus_judge"] = judge_consensus
    else:
        judge_consensus = _clamp(observation.get("consensus_judge", dist_consensus))
    consensus = combined_consensus(dist_consensus, judge_consensus, config.judge_weight)
    group_dist = mean_distribution(dists.values(), options)
    mean_stance = mean_distribution(stance_dists.values(), stance_ids)
    stance_fallback_agents = [
        t["agent"] for t in turns if t.get("stance_parse_fallback")
    ]

    metrics_history = [
        {"round": item.get("round"), "consensus": item.get("consensus", 0.0), "movement": item.get("movement", 1.0)}
        for item in rounds
    ]
    metrics_history.append(
        {"round": round_index, "consensus": consensus, "movement": movement}
    )
    strategy = get_strategy(config.mode)
    status = decide_status(
        metrics_history,
        config.max_rounds,
        config.consensus_threshold,
        config.stability_epsilon,
    )
    # 策略可以改判：投票模式只跑一轮，没有"僵局/稳定未收敛"这些概念
    status = strategy.finalize_status(status, consensus=consensus, config=config)

    briefs = dict(state.get("briefs", {}))
    positions = dict(state.get("positions", {}))
    convictions = dict(state.get("convictions", {}))
    for record in observation.get("agents", []):
        # 兜底路径曾经漏写 id，导致这里 KeyError 把"可降级"变成"整场崩溃"。
        # 这里再用 .get 兜一层：宁可少记一个角色的摘要，也不要让会议中断。
        agent_id = record.get("id")
        if not agent_id:
            continue
        briefs[agent_id] = record.get("brief", "")
        positions[agent_id] = record.get("position") or positions.get(agent_id, "")
        convictions[agent_id] = record.get("conviction", 0.5)

    nudges: dict[str, str] = {}
    for item in observation.get("drift", []):
        if item.get("label") == "drift":
            nudge = item.get("nudge") or (
                f"你上一轮的发言被判定偏离议题（依据：{item.get('evidence', '')}）。"
                "本轮请先说明它和议题的关系，或直接回到议题。"
            )
            nudges[item["agent"]] = nudge

    round_record = {
        "round": round_index,
        "mode": strategy.id,
        "mode_label": strategy.label,
        "agenda_id": plan.id if plan else "",
        "stage_id": stage.id if stage else "",
        "stage_name": stage.name if stage else "",
        "turns": turns,
        "round_summary": observation.get("round_summary", ""),
        "agents": observation.get("agents", []),
        "distribution_consensus": dist_consensus,
        "judge_consensus": judge_consensus,
        "consensus": consensus,
        "consensus_reason": observation.get("consensus_reason", ""),
        "movement": movement,
        "displacement": movement,
        "option_consensus": option_consensus,
        "stance_options": stance_options,
        "agent_stances": stance_dists,
        "mean_stance": mean_stance,
        "stance_fallback_agents": stance_fallback_agents,
        "threshold": config.consensus_threshold,
        "status": status,
        "main_disagreement": observation.get("main_disagreement", ""),
        "agenda_next": observation.get("agenda_next", ""),
        "drift": observation.get("drift", []),
        "unresolved": observation.get("unresolved", []),
        "proposals": observation.get("proposals", []),
        "distributions": dists,
        "positions": positions,
        "convictions": convictions,
        "briefs": briefs,
        "group_distribution": group_dist,
        "usage": usage,
        # 裁判降级是可观测事实：报告与实验分析要能区分"这一轮真的没共识"
        # 和"这一轮裁判根本没跑起来"，否则降级会被当成数据点算进统计。
        "error": observation.get("error", ""),
    }
    rounds.append(round_record)

    _emit(
        {
            "type": "round_assessed",
            "round": round_index,
            # 下面的扁平字段是给前端实时双图直接吃的：
            # 曲线画 consensus/dist/judge，柱子画 agent_stances，
            # 阈值虚线用 threshold，都不需要前端再翻 round_record。
            "dist_consensus": dist_consensus,
            "judge_consensus": judge_consensus,
            "combined_consensus": consensus,
            "displacement": movement,
            "threshold": config.consensus_threshold,
            "stance_options": stance_options,
            "agent_stances": stance_dists,
            "mean_stance": mean_stance,
            "round_record": round_record,
            "status": status,
            "status_label": STATUS_LABELS.get(status, status),
            "next_agenda": observation.get("agenda_next", ""),
            "mode": strategy.id,
            "mode_label": strategy.label,
        }
    )

    update: dict[str, Any] = {
        "rounds": rounds,
        "briefs": briefs,
        "positions": positions,
        "convictions": convictions,
        "nudges": nudges,
        "group_distribution": group_dist,
        "status": status,
        "agenda": observation.get("agenda_next", ""),
        "main_disagreement": observation.get("main_disagreement", ""),
        "round_index": round_index + 1,
        "usage": merge_usage(state.get("usage"), usage),
    }
    return update


def route_after_assess(state: MeetingState) -> str:
    return "report" if state.get("status") != "continue" else "turn"


def scoring_node(state: MeetingState) -> dict[str, Any]:
    """S4 多准则评估：会议结束后，每个角色按同一套准则给所有方案打分。

    为什么放在讨论之后而不是之前：
    讨论之前打分等于让模型在信息最少的时候做判断，会得到一堆趋同的直觉分；
    讨论之后打分，角色已经带着完整信息和自己的立场，能评出真实的分歧
    （"我同意选 B，但 B 在资金压力上确实只有 2 分"）。
    这也是评估一致性有意义的前提：如果大家打分全一样，这个指标就没有信息量。
    """
    config = _state_config(state)
    criteria = get_criteria_set(config.criteria)
    if criteria is None:
        return {}

    specs = _state_specs(state)
    options = list(config.options)
    client = _client(config)
    rounds = state.get("rounds") or []
    final = rounds[-1] if rounds else {}
    group_dist = final.get("group_distribution") or {}
    consensus_option, consensus_prob = modal_option(group_dist)
    final_turns = {t.get("agent"): t for t in (final.get("turns") or [])}
    positions = final.get("positions") or {}

    _emit(
        {
            "type": "scoring_start",
            "criteria_id": criteria.id,
            "criteria_name": criteria.name,
            "criteria": [c.to_dict() for c in criteria.criteria],
            "options": options,
        }
    )

    per_agent: list[dict[str, dict[str, float]]] = []
    rows: list[dict[str, Any]] = []
    usage_total: dict[str, int] = {}
    for spec in specs:
        turn = final_turns.get(spec.id) or {}
        position = positions.get(spec.id) or turn.get("position") or ""
        try:
            data, usage = client.chat_json(
                prompts.scorer_system(spec, criteria),
                prompts.scorer_user(
                    topic=config.topic,
                    context=config.context,
                    options=options,
                    position=position,
                    consensus_option=consensus_option,
                    consensus_prob=consensus_prob,
                ),
                temperature=0.2,
                max_tokens=config.max_tokens,
            )
        except (LLMError, ValueError) as exc:
            # 单个角色打分失败不该毁掉整场会议：跳过它，用其他人的均值，
            # 并在报告里如实记录少了一个评估者（不静默补齐，否则会虚高一致性）。
            _emit({"type": "warning", "message": f"{spec.name} 打分失败：{exc}"})
            rows.append({"agent": spec.id, "name": spec.name, "failed": True})
            continue
        scores = normalize_scores(data.get("scores"), criteria, options)
        per_agent.append(scores)
        rows.append(
            {
                "agent": spec.id,
                "name": spec.name,
                "role": spec.role,
                "scores": scores,
                "ranking": [str(x) for x in (data.get("ranking") or [])][: len(options)],
                "comment": str(data.get("comment") or "").strip(),
                "failed": False,
            }
        )
        usage_total = merge_usage(usage_total, usage)
        _emit(
            {
                "type": "scorer_done",
                "agent": spec.id,
                "name": spec.name,
                "scores": scores,
                "comment": str(data.get("comment") or "").strip(),
            }
        )

    if not per_agent:
        _emit({"type": "warning", "message": "所有角色打分都失败，跳过 S4 评估。"})
        return {"scoring": {}, "usage": merge_usage(state.get("usage"), usage_total)}

    aggregated = aggregate_scores(per_agent, criteria, options)
    comparison = compare_with_consensus(aggregated, consensus_option)
    scoring = {
        **aggregated,
        "agents": rows,
        "scored_agents": len(per_agent),
        "comparison": comparison,
    }
    _emit({"type": "scoring_done", "scoring": scoring})
    return {"scoring": scoring, "usage": merge_usage(state.get("usage"), usage_total)}


def report_node(state: MeetingState) -> dict[str, Any]:
    config = _state_config(state)
    client = _client(config)
    facts = build_report_facts(state, config)
    facts["scoring"] = state.get("scoring") or {}
    summaries = [
        f"第{item.get('round')}轮：{item.get('round_summary', '')}"
        for item in state.get("rounds", [])
    ]

    _emit({"type": "report_start", "facts": facts})
    markdown = ""
    usage: dict[str, int] = {}
    try:
        markdown, usage = client.chat(
            prompts.REPORT_SYSTEM,
            prompts.report_user(facts, summaries),
            temperature=0.3,
            max_tokens=MAX_REPORT_TOKENS,
        )
    except (LLMError, ValueError) as exc:
        _emit({"type": "warning", "message": f"报告生成失败，使用程序化报告：{exc}"})
        markdown = fallback_report(facts)
    if not markdown.strip():
        markdown = fallback_report(facts)

    # S6：出处由程序追加，不让 LLM 抄编号（见 report.trace_appendix 的说明）。
    appendix = trace_appendix(facts)
    if appendix:
        markdown = markdown.rstrip() + "\n" + appendix + "\n"

    _emit({"type": "report", "markdown": markdown, "facts": facts})
    return {
        "report": markdown,
        "facts": facts,
        "usage": merge_usage(state.get("usage"), usage),
    }


def build_graph():
    graph = StateGraph(MeetingState)
    graph.add_node("turn", turn_node)
    graph.add_node("assess", assess_node)
    graph.add_node("scoring", scoring_node)
    graph.add_node("report", report_node)
    graph.add_edge(START, "turn")
    graph.add_edge("turn", "assess")
    graph.add_conditional_edges(
        "assess", route_after_assess, {"turn": "turn", "report": "scoring"}
    )
    # S4 在报告之前：报告要能引用「按准则加权排序第一是谁」，就必须先有评分。
    # scoring_node 在没配准则集时返回 {}，等于直通，不影响原有流程。
    graph.add_edge("scoring", "report")
    graph.add_edge("report", END)
    return graph.compile()


def build_initial_state(config: MeetingConfig, agent_ids: Sequence[str]) -> MeetingState:
    config.validate()
    # custom_agents 必须传进来：自定义角色不在 AGENT_LIBRARY 里，
    # 只按 id 查库会直接 ValueError，会议根本起不来。
    specs = agent_specs(list(agent_ids), config.custom_agents)
    return MeetingState(
        config=config.to_dict(),
        agents=[spec.to_dict() for spec in specs],
        round_index=0,
        agenda="",
        main_disagreement="",
        briefs={},
        positions={},
        convictions={},
        nudges={},
        turns=[],
        rounds=[],
        group_distribution={},
        status="continue",
        report="",
        usage={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
    )


def iter_meeting(
    config: MeetingConfig, agent_ids: Sequence[str]
) -> Iterator[dict[str, Any]]:
    """流式跑一场会议，逐个 yield 事件；最后一个事件 type=final 带完整 state。"""
    initial = build_initial_state(config, agent_ids)
    graph = build_graph()
    merged: dict[str, Any] = dict(initial)
    graph_input = dict(initial)
    strategy = get_strategy(config.mode)
    yield {
        "type": "meeting_start",
        "mode": strategy.id,
        "mode_label": strategy.label,
        "mode_description": strategy.description,
        "peer_visibility": strategy.peer_visibility,
        "topic": config.topic,
        "options": list(config.options),
        # 细化立场选项：前端要在会议开始时就画出立场条，不能等最后一轮才拿到。
        "stance_options": [dict(item) for item in initial["config"].get("stance_options", [])],
        "agents": [spec["name"] for spec in initial["agents"]],
    }
    for mode, chunk in graph.stream(graph_input, stream_mode=["custom", "updates"]):
        if mode == "custom":
            yield dict(chunk)
        elif mode == "updates":
            for node, update in chunk.items():
                if isinstance(update, Mapping):
                    merged.update(update)
                yield {"type": "node_update", "node": node, "update": dict(update) if isinstance(update, Mapping) else update}
    merged["graph"] = graph
    yield {"type": "final", "state": merged}


def run_meeting(
    config: MeetingConfig, agent_ids: Sequence[str]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """非流式跑完一场会议，返回 (最终 state, 事件列表)。"""
    events: list[dict[str, Any]] = []
    final_state: dict[str, Any] = {}
    for event in iter_meeting(config, agent_ids):
        if event.get("type") == "final":
            final_state = event.get("state", {})
        else:
            events.append(event)
    return final_state, events
