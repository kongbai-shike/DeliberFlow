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


def _entropy(dist: Mapping[str, float]) -> float:
    return -sum(float(p) * math.log2(float(p)) for p in dist.values() if p > 0)


def distributional_consensus(
    dists: Iterable[Mapping[str, float]], options: Sequence[str]
) -> float:
    """1 - 归一化广义 JS 散度（JSD_norm ∈ [0,1]）。全一致=1，完全对立→0。

    口径：JSD_gen = H(群体均值) - 各角色熵的均值（等价于各角色到均值的
    平均 KL），再除以理论最大值 log2(min(角色数, 档位数))。

    为什么用 min(角色数, 档位数) 而不是 log2(档位数)：广义 JSD 的上限是
    log2(角色数)（每个角色一个互斥体）与 log2(档位数) 中更小的那个。
    固定除以 log2(档位数) 会让"两人在四档上完全对立"只到 0.5，
    看起来永远像有一半共识；取 min 之后，完全对立才真的逼近 0。

    为什么不再用「各角色两两 JS 散度取平均」：两两半散度恒小于等于广义
    JS 散度，4 档位下三方完全分立也只能算到 0.95 左右——这就是旧实验里
    分布共识一直贴在 0.98~0.995 的原因，曲线看起来永远「很团结」。
    换成广义 JSD 后，同样的分立向量会落到 0.66 上下，共识曲线才有信息量。
    """
    dists = [normalize_distribution(d, options) for d in dists]
    if len(dists) < 2:
        return 1.0
    mid = mean_distribution(dists, options)
    span = min(len(dists), len(options))
    scale = math.log2(span) if span > 1 else 1.0
    mean_entropy = sum(_entropy(d) for d in dists) / len(dists)
    jsd = max(0.0, _entropy(mid) - mean_entropy)
    return max(0.0, min(1.0, 1.0 - jsd / max(scale, 1e-9)))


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


def normalize_stance_distribution(
    raw: object,
    option_ids: Sequence[str],
    fallback: Mapping[str, float] | None = None,
) -> tuple[dict[str, float], bool]:
    """把模型输出的立场概率向量清洗成 option_ids 上的合法分布。

    raw 可能是 {"hold_price": 0.6, ...}，也可能是百分比 {"hold_price": 60}，
    还可能是 [{id, weight}, ...] 这种列表写法（模型偶尔会这么给）。

    返回 (分布, 是否发生回退)。发生回退说明模型这一轮没给可用数值，
    调用方应把 stance_parse_fallback=True 记进存档，便于统计审计。
    """
    if not option_ids:
        raise ValueError("option_ids 不能为空")

    values: dict[str, float] = {}
    items: list[tuple[object, object]] = []
    if isinstance(raw, Mapping):
        items = list(raw.items())
    elif isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        for item in raw:
            if isinstance(item, Mapping):
                key = item.get("id") or item.get("option") or item.get("label")
                value = item.get("weight", item.get("value", item.get("prob")))
                items.append((key, value))

    for key, value in items:
        option = str(key or "").strip()
        if option not in option_ids:
            continue
        try:
            number = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if math.isnan(number) or math.isinf(number) or number < 0:
            number = 0.0
        values[option] = number

    total = sum(values.values())
    # 占比 > 1 的写法（60/40）按百分比理解；总和在 (0,1.5] 之间才当作概率。
    if total > 1.5:
        values = {option: value / 100.0 for option, value in values.items()}
        total = sum(values.values())

    used_fallback = False
    if total <= 0:
        used_fallback = True
        if fallback:
            base = {option: max(float(fallback.get(option, 0.0)), 0.0) for option in option_ids}
            if sum(base.values()) > 0:
                values = base
                total = sum(base.values())
        if total <= 0:
            uniform = 1.0 / len(option_ids)
            return {option: uniform for option in option_ids}, used_fallback

    dist = {option: values.get(option, 0.0) / total for option in option_ids}
    # 保留 4 位小数后把尾差补给最大项，保证总和显示为 1.0000。
    rounded = {option: round(value, 4) for option, value in dist.items()}
    diff = round(1.0 - sum(rounded.values()), 4)
    if diff:
        top = max(rounded, key=lambda key: rounded[key])
        rounded[top] = round(rounded[top] + diff, 4)
    return rounded, used_fallback


def top_stance(dist: Mapping[str, float]) -> tuple[str, float]:
    """取分布中的主导立场（前端气泡上的「主导立场」标签）。"""
    if not dist:
        return "", 0.0
    option = max(dist, key=lambda key: dist[key])
    return option, float(dist[option])


def stance_movement(
    previous: Mapping[str, Mapping[str, float]] | None,
    current: Mapping[str, Mapping[str, float]],
) -> float:
    """本轮相对上一轮的平均位移（各角色 TVD 的均值）。

    与 movement_between 的「取最大值」不同：立场演化关心群体整体漂移，
    单个角色跳动还是会反映在均值上，但不会被一个离群值主导。
    """
    if not previous:
        return 1.0
    movements = [
        total_variation(previous[agent], dist)
        for agent, dist in current.items()
        if agent in previous
    ]
    return sum(movements) / len(movements) if movements else 1.0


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
