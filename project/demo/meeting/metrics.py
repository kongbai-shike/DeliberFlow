"""纯函数指标：分布归一化、Jensen-Shannon 共识、位移、收敛/僵局判定。

这些函数不依赖 LLM，方便单测，也方便论文里复现实验口径。
"""

from __future__ import annotations

import math
from typing import Iterable, Mapping, Sequence


def normalize_distribution(
    dist: Mapping[str, float] | None, options: Sequence[str]
) -> dict[str, float]:
    """把任意分布裁剪/补齐/归一化到 options 上。空输入退化为均匀分布。"""
    if not options:
        raise ValueError("options 不能为空")
    vals: list[float] = []
    for option in options:
        try:
            value = float((dist or {}).get(option, 0.0))
        except (TypeError, ValueError):
            value = 0.0
        if math.isnan(value) or value < 0:
            value = 0.0
        vals.append(value)
    total = sum(vals)
    if total <= 0:
        uniform = 1.0 / len(options)
        return {option: uniform for option in options}
    return {option: value / total for option, value in zip(options, vals)}


def mean_distribution(
    dists: Iterable[Mapping[str, float]], options: Sequence[str]
) -> dict[str, float]:
    dists = list(dists)
    if not dists:
        return normalize_distribution(None, options)
    acc = {option: 0.0 for option in options}
    for dist in dists:
        for option in options:
            acc[option] += float(dist.get(option, 0.0))
    return normalize_distribution(acc, options)


def _kl_divergence(p: Mapping[str, float], q: Mapping[str, float]) -> float:
    total = 0.0
    for option, pi in p.items():
        if pi <= 0:
            continue
        qi = max(float(q.get(option, 0.0)), 1e-12)
        total += pi * math.log2(pi / qi)
    return max(0.0, total)


def js_divergence(p: Mapping[str, float], q: Mapping[str, float]) -> float:
    """Jensen-Shannon divergence，以 2 为底，取值 [0, 1]。"""
    options = set(p) | set(q)
    mid = {option: 0.5 * (float(p.get(option, 0.0)) + float(q.get(option, 0.0))) for option in options}
    return max(0.0, 0.5 * _kl_divergence(p, mid) + 0.5 * _kl_divergence(q, mid))


def distributional_consensus(
    dists: Iterable[Mapping[str, float]], options: Sequence[str]
) -> float:
    """1 - 各智能体分布到群体均值的平均 JS 散度。全一致=1，完全对立→0。"""
    dists = [normalize_distribution(d, options) for d in dists]
    if len(dists) < 2:
        return 1.0
    mid = mean_distribution(dists, options)
    return max(0.0, min(1.0, 1.0 - sum(js_divergence(d, mid) for d in dists) / len(dists)))


def total_variation(p: Mapping[str, float], q: Mapping[str, float]) -> float:
    options = set(p) | set(q)
    return 0.5 * sum(abs(float(p.get(o, 0.0)) - float(q.get(o, 0.0))) for o in options)


def movement_between(
    previous: Mapping[str, Mapping[str, float]] | None,
    current: Mapping[str, Mapping[str, float]],
) -> float:
    """本轮相对上一轮的最大位移（按角色取 max）。开场轮没有上一轮，返回 1。"""
    if not previous:
        return 1.0
    movements = []
    for agent, dist in current.items():
        if agent in previous:
            movements.append(total_variation(previous[agent], dist))
    return max(movements) if movements else 1.0


def modal_option(dist: Mapping[str, float]) -> tuple[str, float]:
    if not dist:
        return "", 0.0
    option = max(dist, key=lambda key: dist[key])
    return option, float(dist[option])


def combined_consensus(dist_consensus: float, judge_consensus: float, judge_weight: float = 0.5) -> float:
    """两通道共识的加权几何平均。

    用几何平均而不是算术平均，是因为"共识"要求两件事同时成立：
    选同一个方案（分布对齐）且对执行条件有共同理解（裁判判断）。
    任一路径塌陷都会把综合分拉低，避免"选项一致但条件对立"被算成高共识。
    """
    weight = min(max(judge_weight, 0.0), 1.0)
    dist = max(float(dist_consensus), 1e-6)
    judge = max(float(judge_consensus), 1e-6)
    return max(0.0, min(1.0, (dist ** (1.0 - weight)) * (judge**weight)))


def decide_status(
    history: Sequence[Mapping[str, float]],
    max_rounds: int,
    threshold: float,
    epsilon: float,
    stable_rounds: int = 2,
) -> str:
    """返回 converged / stable_partial / deadlock / max_rounds / continue。

    history 每项至少包含 round, consensus, movement。
    """
    if not history:
        return "continue"
    last = history[-1]
    recent = list(history)[-stable_rounds:]

    if len(recent) >= stable_rounds and all(
        float(item.get("consensus", 0.0)) >= threshold
        and float(item.get("movement", 1.0)) <= max(epsilon, 0.12)
        for item in recent
    ):
        return "converged"

    # round 是 0 基的轮次下标，因此「已持有轮数」= round + 1
    if int(last.get("round", 0)) + 1 >= max_rounds:
        return "max_rounds"

    if len(recent) >= stable_rounds and all(
        float(item.get("movement", 1.0)) <= epsilon for item in recent
    ):
        return "stable_partial" if float(last.get("consensus", 0.0)) >= 0.62 else "deadlock"

    return "continue"


STATUS_LABELS = {
    "continue": "继续讨论",
    "converged": "已收敛",
    "stable_partial": "稳定但未完全收敛",
    "deadlock": "僵局",
    "max_rounds": "达到轮数上限",
    "voted": "已投票（未达阈值）",
}
