"""S4 多准则评估：把「倾向」变成「按准则打分」，并量化评估一致性。

为什么需要这一步：
S3 结束时我们只知道「群体更倾向方案 B」，但不知道「为什么」。
真实决策会上，结论通常长这样：「方案 B 在回报确定性上明显更好（4.2 vs 2.8），
但资金压力更大（2.4 vs 4.1），综合加权 0.71 vs 0.63，所以选 B，但要求分阶段投。」
——这段话里每一句都需要「方案 × 准则」的分数，单靠一个概率分布是推不出来的。

同时它给出一个别的指标给不了的量：评估一致性。
同一方案同一准则，各角色打分方差大，说明这个准则本身有歧义（或者角色理解不同），
这种情况下即使共识度很高，结论也不可靠——这是「假共识」的另一种形态。

聚合方式：
1. 先按准则对角色取均值 → 每个方案每条准则一个群体分（1~5）；
2. 再按准则权重加权 → 每个方案一个综合分（1~5），归一化到 0~1；
3. 评估一致性 = 1 - 归一化后的平均标准差（同一准则跨角色），越高说明大家尺度越一致。

刻意不做的事：不把 S4 的综合分和 S3 的共识分相乘。两者量纲和含义都不同
（一个是「大家有多一致」，一个是「按准则看值多少」），相乘会造出一个没有解释力的数。
报告里并列展示，让读者自己判断「一致但都不看好」这种情况。
"""

from __future__ import annotations

import statistics
from typing import Any, Mapping, Sequence

from .criteria import CriteriaSet


def _clamp_score(value: Any, low: float = 1.0, high: float = 5.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return (low + high) / 2
    if number != number:  # NaN
        return (low + high) / 2
    return max(low, min(high, number))


def normalize_scores(
    raw: Any, criteria: CriteriaSet, options: Sequence[str]
) -> dict[str, dict[str, float]]:
    """把模型输出整理成 {方案: {准则名: 分}}，缺的补中位数 3 分。

    缺分补 3 而不是补 0：缺分是「没说」，不是「很差」。
    补 0 会让一个漏答的方案看起来明显更差，等于用解析失败惩罚方案。
    """
    result: dict[str, dict[str, float]] = {option: {} for option in options}
    names = criteria.names()
    if not isinstance(raw, Mapping):
        return {option: {name: 3.0 for name in names} for option in options}
    for option, payload in raw.items():
        matched = next((o for o in options if o == str(option).strip()), None)
        if matched is None:
            continue
        for name in names:
            value = None
            if isinstance(payload, Mapping):
                cell = payload.get(name)
                if isinstance(cell, Mapping):
                    value = cell.get("score")
                elif cell is not None:
                    value = cell
            result[matched][name] = _clamp_score(value)
    for option in options:
        for name in names:
            result[option].setdefault(name, 3.0)
    return result


def aggregate_scores(
    per_agent: Sequence[Mapping[str, Mapping[str, float]]],
    criteria: CriteriaSet,
    options: Sequence[str],
) -> dict[str, Any]:
    """按准则对角色取均值，再按权重加权，并算评估一致性。"""
    names = criteria.names()
    weights = criteria.normalized_weights()
    by_id = {c.name: c for c in criteria.criteria}

    option_rows: list[dict[str, Any]] = []
    all_stds: list[float] = []
    for option in options:
        cell_means: dict[str, float] = {}
        cell_stds: dict[str, float] = {}
        for name in names:
            values = [
                float(agent.get(option, {}).get(name, 3.0))
                for agent in per_agent
            ]
            cell_means[name] = round(statistics.mean(values), 3) if values else 3.0
            cell_stds[name] = (
                round(statistics.pstdev(values), 3) if len(values) > 1 else 0.0
            )
            all_stds.append(cell_stds[name])
        weighted = sum(cell_means[name] * weights[by_id[name].id] for name in names)
        option_rows.append(
            {
                "option": option,
                "criteria": [
                    {
                        "criterion": name,
                        "criterion_id": by_id[name].id,
                        "weight": round(weights[by_id[name].id], 3),
                        "mean": cell_means[name],
                        "std": cell_stds[name],
                    }
                    for name in names
                ],
                "weighted_score": round(weighted, 3),
                # 归一化到 0~1，方便和其他指标并排看；原始分保留在上面。
                "normalized": round((weighted - 1.0) / 4.0, 4),
            }
        )

    option_rows.sort(key=lambda row: row["weighted_score"], reverse=True)
    # 评估一致性：分数尺度是 1~5，标准差最大约 2（两端各一半），除以 2 归一化。
    mean_std = statistics.mean(all_stds) if all_stds else 0.0
    agreement = round(max(0.0, 1.0 - mean_std / 2.0), 4)
    # 分歧最大的准则：告诉读者「这套准则里哪条最容易吵起来」。
    worst = max(
        (
            (name, statistics.mean(
                [row["criteria"][i]["std"] for row in option_rows]
            ))
            for i, name in enumerate(names)
        ),
        key=lambda item: item[1],
    ) if names and option_rows else ("", 0.0)
    return {
        "criteria_set": criteria.id,
        "criteria_name": criteria.name,
        "options": option_rows,
        "ranking": [row["option"] for row in option_rows],
        "top_option": option_rows[0]["option"] if option_rows else "",
        "top_score": option_rows[0]["weighted_score"] if option_rows else 0.0,
        "agreement": agreement,
        "mean_cell_std": round(mean_std, 3),
        "most_divisive_criterion": worst[0],
        "most_divisive_std": round(float(worst[1]), 3),
    }


def compare_with_consensus(
    scoring: Mapping[str, Any], consensus_option: str
) -> dict[str, Any]:
    """把「讨论出来的方案」和「按准则算出来的方案」对一下。

    这两个不一致时最有信息量：
    - 讨论选了 A，准则排序第一是 B → 说明讨论被非准则因素带偏（立场、锚定、从众），
      报告必须把这个矛盾写出来，而不是只报共识度。
    - 两者一致 → 结论有两条独立证据支撑，可信度更高。
    """
    top = str(scoring.get("top_option", ""))
    return {
        "consensus_option": consensus_option,
        "criteria_top_option": top,
        "aligned": bool(top) and top == consensus_option,
        "note": (
            "讨论结论与多准则评估结论一致，结论有两条独立证据支撑。"
            if top and top == consensus_option
            else (
                f"讨论最支持「{consensus_option}」，但按准则加权排序第一是「{top}」，"
                "两者不一致：需要说明讨论是否被立场或锚定带偏，或准则权重设置不合理。"
                if top
                else "未做多准则评估。"
            )
        ),
    }
