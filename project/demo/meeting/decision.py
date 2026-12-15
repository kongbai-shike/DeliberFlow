"""S5 决策裁定：把「讨论结论 + 准则排序 + 异议」折算成一张可执行的决策卡。

为什么单独一层：共识分只说明「大家有多接近」，不说明「该不该执行」。
决策层要回答四个问题——裁什么、凭什么、什么条件下执行、什么情况翻案。
这四个问题的答案全部由程序算，不交给 LLM：如果裁定方向每场重写都漂移，
决策卡就退化成又一段叙述，和历史报告里的散文没有区别。

裁定只有五档，语义互斥：
  decide      可以执行      共识过阈值、异议质量低、准则通道不冲突
  conditional 有条件执行    共识够但未过阈值，或存在未落实的前置条件
  defer       暂缓再议      僵局 / 共识过低 / 连众数方案都没有
  escalate    升级裁决      讨论结论与准则排序冲突，且准则评估本身可信
  baseline    仅作基线      投票模式：没有讨论，只有先验聚合，不能定案

程序化裁定的代价是「不会说漂亮话」，收益是同一份事实每次算出来的结论完全一致，
可以写进论文当可复现的判定规则（而不是「秘书发挥」）。
"""

from __future__ import annotations

from typing import Any, Mapping

# 裁定档位：tone 给前端配色用（go=通过 / hold=附条件 / stop=不通过 / flat=基线）
VERDICTS: dict[str, dict[str, str]] = {
    "decide": {"label": "可以执行", "tone": "go"},
    "conditional": {"label": "有条件执行", "tone": "hold"},
    "defer": {"label": "暂缓再议", "tone": "stop"},
    "escalate": {"label": "升级裁决", "tone": "stop"},
    "baseline": {"label": "仅作基线", "tone": "flat"},
}

# 判定用的阈值，集中在这里方便论文里引用同一组数
MIN_MODAL_SHARE = 0.25  # 众数方案连 1/4 支持都拿不到，就不算「有倾向」
# 立场分布通道换成广义 JS 散度后不再饱和（首轮分歧场约 0.6~0.8，收敛后才上 0.9），
# 所以「饱和线」随口径下调：>=0.85 才算分布层面已经高度一致。
SPLIT_DIST = 0.85  # 分布高度一致线（口径：1 - JSD_gen/log2(k)，见 metrics）
SPLIT_JUDGE = 0.70  # 分布高度一致时裁判仍低于这条线，视为「表面一致」
CRITERIA_TRUST = 0.60  # 准则评估一致性低于这条线，准则排序不足以翻案


def _pct(value: float) -> str:
    return f"{value:.0%}"


def _split_signal(dist: float, judge: float) -> dict[str, Any] | None:
    """检测「分布高度一致、裁判仍分歧」的分裂信号。

    main-v4 的 18 场数据里，分布通道几乎恒在 0.99 附近，而裁判分在 0.62~0.82 之间波动，
    两者相关系数是 -0.011。也就是说综合共识≈裁判分的单调变换，
    真正携带信息的是裁判通道。分布饱和但裁判不高，说明大家「说的方案一样、理由不一样」。
    """
    if dist >= SPLIT_DIST and judge < SPLIT_JUDGE:
        return {
            "distribution": round(dist, 4),
            "judge": round(judge, 4),
            "note": (
                "群体在方案层面已高度一致，但观察员判定理由仍有分歧："
                "属于「同意选哪个、不同意为什么」的表面共识，执行时容易在细节上翻车。"
            ),
        }
    return None


def _conditions(unresolved: list[Mapping[str, Any]]) -> list[str]:
    """从异议里抽出可执行的前置条件；没有就返回空。"""
    items: list[str] = []
    for row in unresolved:
        text = str(row.get("would_change_if") or "").strip()
        if text and text not in items:
            items.append(text)
    return items[:4]


def build_decision(facts: Mapping[str, Any]) -> dict[str, Any]:
    """由报告事实推出决策卡。纯函数：同样的 facts 永远得到同样的裁定。"""
    option = str(facts.get("recommended_option") or "").strip()
    prob = float(facts.get("recommended_probability") or 0.0)
    consensus = float(facts.get("consensus") or 0.0)
    threshold = float(facts.get("threshold") or 0.78)
    dist = float(facts.get("distribution_consensus") or 0.0)
    judge = float(facts.get("judge_consensus") or 0.0)
    dissent_mass = float(facts.get("dissent_mass") or 0.0)
    status = str(facts.get("status") or "")
    mode = str(facts.get("mode") or "")
    confidence = str(facts.get("confidence") or "低")
    unresolved = [row for row in (facts.get("unresolved") or []) if isinstance(row, Mapping)]
    scoring = facts.get("scoring") or {}
    comparison = (scoring.get("comparison") or {}) if isinstance(scoring, Mapping) else {}

    conditions = _conditions(unresolved)
    split = _split_signal(dist, judge)
    rationale: list[str] = []
    overturn: list[str] = []

    # ---- 裁定：按优先级逐条判断，命中即停 ----
    verdict = ""
    if mode == "vote":
        verdict = "baseline"
    elif status == "deadlock":
        verdict = "defer"
    elif not option or prob < MIN_MODAL_SHARE:
        verdict = "defer"
    elif (
        comparison
        and not comparison.get("aligned", True)
        and float(scoring.get("agreement") or 0.0) >= CRITERIA_TRUST
        and consensus < threshold
    ):
        verdict = "escalate"
    elif consensus >= threshold and dissent_mass < 0.18 and not conditions:
        verdict = "decide"
    elif consensus >= threshold or (consensus >= 0.65 and prob >= MIN_MODAL_SHARE):
        verdict = "conditional"
    else:
        verdict = "defer"

    # ---- 理由：全部带数字，且只写事实支持的 ----
    rationale.append(
        f"群体最支持「{option or '—'}」，平均支持率 {_pct(prob)}，综合共识 {consensus:.2f}"
        f"（阈值 {threshold:.2f}）。"
    )
    if dist and judge:
        rationale.append(
            f"两个通道分别给出 {dist:.2f} 与 {judge:.2f}："
            + (
                "分布通道已饱和，综合分实际由裁判通道决定，不要当成「全场一致」。"
                if split
                else "分布与裁判大致同向。"
            )
        )
    if status == "deadlock":
        rationale.append("会议被判为僵局：立场持续对撞，没有再收敛的迹象。")
    elif status == "max_rounds":
        rationale.append(f"会议在 {facts.get('rounds_held', 0)} 轮后达到轮数上限，属于「讨论时间用完」而非「达成一致」。")
    if unresolved:
        rationale.append(f"仍有 {len(unresolved)} 条异议未解决，它们是结论的边界条件，不是瑕疵。")
    else:
        rationale.append("没有记录到未解决异议。")
    if comparison:
        aligned = bool(comparison.get("aligned"))
        rationale.append(
            ("准则排序与讨论结论一致，两条独立通道互证。" if aligned else "准则排序与讨论结论不一致，两条通道给出不同答案。")
            + (comparison.get("note") or "")
        )

    # ---- 翻案条件：写清楚「什么情况要回来重开」 ----
    if conditions:
        overturn.append(f"上述 {len(conditions)} 条前置条件有任何一条在执行中落空。")
    else:
        overturn.append("执行侧出现与会议假设不符的现实反馈（成本、竞品、合规口径变化）。")
    if dissent_mass >= 0.18:
        overturn.append(
            f"不支持该方案的 {_pct(dissent_mass)} 概率质量对应的角色提出书面反对并给出触发条件。"
        )
    if split:
        overturn.append("细节层面出现「都同意选它、但不同意怎么做」的分裂，需要重新对齐执行方案。")
    if comparison and not comparison.get("aligned", True):
        trust = float(scoring.get("agreement") or 0.0)
        if trust < CRITERIA_TRUST:
            overturn.append(
                f"准则评估一致性仅 {trust:.2f}，准则本身有歧义；先校准准则权重，否则准则排序不足以推翻讨论结论。"
            )
        else:
            overturn.append("准则权重经复核后仍给出不同排序时，按准则排序改判。")
    if verdict == "baseline":
        overturn.append("需要一次真实讨论（德尔菲或自由群聊）才能把基线升级为决策。")

    # ---- 一句话结论 ----
    if verdict == "decide":
        headline = f"按「{option}」执行，{_pct(prob)} 支持率、共识 {consensus:.2f} 已过阈值。"
    elif verdict == "conditional":
        need = f"{len(conditions)} 项前置条件" if conditions else "明确的执行边界"
        gap = threshold - consensus
        tail = (
            f"共识 {consensus:.2f} 已过阈值 {threshold:.2f}，但执行边界尚未闭合。"
            if gap <= 0
            else f"共识 {consensus:.2f} 距阈值 {threshold:.2f} 仍差 {gap:.2f}。"
        )
        headline = f"可按「{option}」推进，但须先落实{need}；{tail}"
    elif verdict == "defer":
        why = "会议陷入僵局" if status == "deadlock" else "没有形成可执行的多数倾向"
        headline = f"暂不定案：{why}（共识 {consensus:.2f}，最高支持率 {_pct(prob)}），需补信息后再议。"
    elif verdict == "escalate":
        top = str(comparison.get("criteria_top_option") or "")
        headline = f"讨论倾向「{option}」，但准则排序给的是「{top}」，两条通道冲突，建议升级裁决。"
    else:
        headline = f"基线判断倾向「{option}」（{_pct(prob)}），但这场没有讨论过程，不能作为决策依据。"

    return {
        "verdict": verdict,
        "label": VERDICTS[verdict]["label"],
        "tone": VERDICTS[verdict]["tone"],
        "headline": headline,
        "option": option,
        "rationale": rationale,
        "conditions": conditions,
        "overturn": overturn,
        "dissent": [
            {
                "name": str(row.get("name") or row.get("agent") or ""),
                "objection": str(row.get("objection") or ""),
                "speech_id": str((row.get("evidence") or {}).get("speech_id") or "") if isinstance(row.get("evidence"), dict) else "",
                "round": (row.get("evidence") or {}).get("round") if isinstance(row.get("evidence"), dict) else None,
                "excerpt": str((row.get("evidence") or {}).get("excerpt") or "") if isinstance(row.get("evidence"), dict) else "",
            }
            for row in unresolved[:4]
        ],
        "split_signal": split,
        "confidence": confidence,
        "basis": [
            {"label": "综合共识", "value": f"{consensus:.2f}"},
            {"label": "共识阈值", "value": f"{threshold:.2f}"},
            {"label": "最高支持率", "value": _pct(prob)},
            {"label": "异议条数", "value": str(len(unresolved))},
        ],
    }
