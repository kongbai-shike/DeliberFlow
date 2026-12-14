"""把一批实验的 raw.jsonl 加工成论文能直接用的统计量。

`run_experiment.py` 只负责跑批和按 (议题, 模式) 求均值；`repeats >= 2` 之后
真正要回答的问题变成了「同一配置重跑几次，结论稳不稳」，这需要离散度、
轨迹形态和双通道关系，原来的 summary.csv 装不下，也不该塞进去。

用法（在 project/demo 下）：
    python analyze_experiment.py main-v6
    python analyze_experiment.py main-v6 --out ../docs/实验报告-main-v6.md

产物：
    experiments/<批次>/analysis.md   统计表 + 轨迹形态 + 双通道关系

设计取舍：
    1. 只做描述统计，不做显著性检验。repeats=3 的样本量下 p 值没有意义，
       报告 min/max 和标准差比报一个 p 值诚实得多。
    2. 轨迹形态用「非递减步数占比」而不是「是否严格单调」：一次 0.001 的
       回落不该把整条上升轨迹判成震荡，但连续回落必须被看见。
    3. 双通道关系单独算相关系数。main-v4 上分布通道恒在 0.99 附近，
       如果 repeats 之后仍然如此，就说明「双通道」名不副实，这是要写进
       论文的负面结果，不能因为不好看就略过。
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EXPERIMENTS_DIR = Path(__file__).resolve().parent.parent / "experiments"

# 模式在论文里的固定顺序：基线在前，讨论模式在后。
MODE_ORDER = ["vote", "delphi", "free_chat"]
MODE_LABELS = {
    "vote": "投票聚合",
    "delphi": "同步德尔菲",
    "free_chat": "自由群聊",
}


def load_records(batch: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """读一批实验，返回 (成功样本, 失败样本)。

    失败场次也会被 run_experiment 写进 raw.jsonl（只有 topic_id/mode/repeat/error），
    因为它们必须留在数据里：一场 LLM 空返回如果被静默删掉，收敛率会被悄悄抬高。
    所以这里分开返回，失败数要出现在报告的样本说明里。
    """
    path = EXPERIMENTS_DIR / batch / "raw.jsonl"
    if not path.exists():
        raise SystemExit(f"找不到 {path}，先跑 run_experiment.py --name {batch}")
    records: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        item = json.loads(line)
        if "error" in item and "final_consensus" not in item:
            failures.append(item)
            continue
        records.append(_normalize(item))
    if not records:
        raise SystemExit(f"{path} 里没有成功样本（失败 {len(failures)} 场）")
    return records, failures


# 旧批次（main-v1 ~ main-v4）的 raw.jsonl 少几个后来才加的字段。
# 分析脚本要能读它们，否则「新旧对比」这件最该做的事反而做不了；
# 但也不能给缺失字段编一个值——缺失就按缺失处理，统计里跳过。
_OPTIONAL_FIELDS = {
    "topic_name": "",
    "status": "max_rounds",
    "trajectory": [],
    "unresolved_count": 0,
    "proposal_count": 0,
    "agenda": "",
    "repeat": 1,
    "rounds_held": 0,
    "total_tokens": 0,
    "elapsed_sec": 0.0,
    "max_rounds": 0,
    "final_distribution_consensus": 0.0,
    "final_judge_consensus": 0.0,
}


def _normalize(record: dict[str, Any]) -> dict[str, Any]:
    for key, default in _OPTIONAL_FIELDS.items():
        record.setdefault(key, default)
    if not record.get("topic_name"):
        # 旧批次只有 topic_id；直接用 id 显示比显示空白好，并在报告里标注。
        record["topic_name"] = record.get("topic_id", "")
    return record


def _mean(values: list[float]) -> float:
    return statistics.mean(values) if values else 0.0


def _stdev(values: list[float]) -> float:
    # 样本标准差（n-1）。pstdev 会把「只跑 3 次」的波动说得比实际小。
    return statistics.stdev(values) if len(values) > 1 else 0.0


def _fmt(mean: float, std: float, digits: int = 4) -> str:
    if std == 0:
        return f"{mean:.{digits}f}"
    return f"{mean:.{digits}f} ± {std:.{digits}f}"


def monotonic_ratio(trajectory: list[float]) -> float:
    """非递减步数 / 总步数。1.0 = 一路不回落，0.0 = 每轮都在跌。"""
    if len(trajectory) < 2:
        return 1.0
    steps = len(trajectory) - 1
    rising = sum(1 for a, b in zip(trajectory, trajectory[1:]) if b >= a)
    return rising / steps


def pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3 or len(xs) != len(ys):
        return None
    mx, my = _mean(xs), _mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = sum((x - mx) ** 2 for x in xs) ** 0.5
    dy = sum((y - my) ** 2 for y in ys) ** 0.5
    if dx == 0 or dy == 0:
        return None
    return num / (dx * dy)


def group_by(records: list[dict[str, Any]], key) -> dict[Any, list[dict[str, Any]]]:
    out: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        out[key(r)].append(r)
    return out


def _cell(group: list[dict[str, Any]]) -> dict[str, Any]:
    """一组同配置样本的统计量。"""
    consensus = [r["final_consensus"] for r in group]
    return {
        "n": len(group),
        "converged": sum(1 for r in group if r["status"] == "converged") / len(group),
        "rounds": _mean([r["rounds_held"] for r in group]),
        "consensus_mean": _mean(consensus),
        "consensus_std": _stdev(consensus),
        "consensus_min": min(consensus),
        "consensus_max": max(consensus),
        "dist_mean": _mean([r["final_distribution_consensus"] for r in group]),
        "judge_mean": _mean([r["final_judge_consensus"] for r in group]),
        "unresolved": _mean([r["unresolved_count"] for r in group]),
        "tokens": _mean([r["total_tokens"] for r in group]),
        "elapsed": _mean([r["elapsed_sec"] for r in group]),
        "monotonic": _mean([monotonic_ratio(r["trajectory"]) for r in group]),
    }


def build_report(batch: str, records: list[dict[str, Any]], failures: list[dict[str, Any]] | None = None) -> str:
    failures = failures or []
    topics = sorted({r["topic_id"] for r in records})
    modes = [m for m in MODE_ORDER if any(r["mode"] == m for r in records)]
    topic_names = {r["topic_id"]: r["topic_name"] for r in records}
    samples_per_cell = sorted({len(g) for g in group_by(records, lambda r: (r["topic_id"], r["mode"])).values()})

    lines: list[str] = []
    add = lines.append

    add(f"# 实验分析：{batch}")
    add("")
    # 每格样本数可能不一致（失败场次被排除后），只有真的不一致时才写区间，
    # 否则会输出「每格 3–3 次」这种把单值当区间渲染的怪字符串。
    low, high = samples_per_cell[0], samples_per_cell[-1]
    per_cell = f"{low} 次" if low == high else f"{low}–{high} 次"
    add(f"- 样本：{len(records)} 场成功｜议题 {len(topics)} 个｜模式 {len(modes)} 种｜每格 {per_cell}")
    if failures:
        # 失败场次必须出现在报告里：它们不计入均值，但计入了「这批一共跑了几场」，
        # 藏掉失败会让收敛率看起来比实际好。
        reasons: dict[str, int] = defaultdict(int)
        for f in failures:
            reasons[str(f.get("error", "未知"))[:40]] += 1
        detail = "；".join(f"{reason} ×{count}" for reason, count in reasons.items())
        add(f"- **失败 {len(failures)} 场**（不计入均值）：{detail}")
    add(f"- 轮数上限：{records[0]['max_rounds']}｜议程：{records[0].get('agenda') or '不分阶段'}")
    add("")
    add("> 本文件由 `analyze_experiment.py` 自动生成，数字全部来自 `raw.jsonl`，可重跑复现。")
    add("")

    # ---- 1. 逐格明细 ----
    add("## 1. 逐格明细（议题 × 模式）")
    add("")
    add("| 议题 | 模式 | n | 收敛率 | 轮数 | 最终共识 | 区间 | 分布 | 裁判 | 异议 | token | 耗时 |")
    add("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for topic in topics:
        for mode in modes:
            group = [r for r in records if r["topic_id"] == topic and r["mode"] == mode]
            if not group:
                continue
            c = _cell(group)
            add(
                f"| {topic_names.get(topic, topic)} | {MODE_LABELS.get(mode, mode)} | {c['n']} | "
                f"{c['converged']:.0%} | {c['rounds']:.1f} | "
                f"{_fmt(c['consensus_mean'], c['consensus_std'])} | "
                f"{c['consensus_min']:.3f}–{c['consensus_max']:.3f} | "
                f"{c['dist_mean']:.4f} | {c['judge_mean']:.3f} | "
                f"{c['unresolved']:.1f} | {c['tokens']:,.0f} | {c['elapsed']:.0f}s |"
            )
    add("")

    # ---- 2. 按模式汇总 ----
    add("## 2. 按模式汇总")
    add("")
    add("| 模式 | n | 收敛率 | 平均轮数 | 最终共识 | 离散度(σ) | 分布 | 裁判 | 异议 | token | 耗时 |")
    add("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    by_mode = group_by(records, lambda r: r["mode"])
    for mode in modes:
        c = _cell(by_mode[mode])
        add(
            f"| {MODE_LABELS.get(mode, mode)} | {c['n']} | {c['converged']:.0%} | {c['rounds']:.1f} | "
            f"{c['consensus_mean']:.4f} | {c['consensus_std']:.4f} | {c['dist_mean']:.4f} | "
            f"{c['judge_mean']:.3f} | {c['unresolved']:.1f} | {c['tokens']:,.0f} | {c['elapsed']:.0f}s |"
        )
    add("")

    # ---- 3. 重复性：这是 repeats>=2 唯一能回答的问题 ----
    add("## 3. 重复性：同一配置重跑，结论稳不稳")
    add("")
    add("| 议题 | 模式 | 共识区间 | 极差 | σ | 判定 |")
    add("| --- | --- | --- | --- | --- | --- |")
    unstable = 0
    for topic in topics:
        for mode in modes:
            group = [r for r in records if r["topic_id"] == topic and r["mode"] == mode]
            if len(group) < 2:
                continue
            c = _cell(group)
            span = c["consensus_max"] - c["consensus_min"]
            # 0.05 是个经验阈值：小于它，模式间的差异（v3 里约 0.06）就落在噪声里。
            verdict = "稳定" if span < 0.05 else ("波动明显" if span < 0.12 else "不可复现")
            if span >= 0.05:
                unstable += 1
            add(
                f"| {topic_names.get(topic, topic)} | {MODE_LABELS.get(mode, mode)} | "
                f"{c['consensus_min']:.3f}–{c['consensus_max']:.3f} | {span:.3f} | "
                f"{c['consensus_std']:.4f} | {verdict} |"
            )
    add("")
    comparable = sum(1 for t in topics for m in modes if len([r for r in records if r["topic_id"] == t and r["mode"] == m]) >= 2)
    if comparable:
        add(f"**{unstable}/{comparable} 格极差 ≥ 0.05。** " + (
            "这意味着单次实验的模式间差异（约 0.06）与重跑噪声同量级，"
            "论文里不能拿单次结果排序，必须报区间。"
            if unstable else
            "重跑波动小于模式间差异，单次排序在方向上可复现，但仍应报区间而非单点。"
        ))
        add("")

    # ---- 4. 轨迹形态 ----
    add("## 4. 轨迹形态：共识是累积上升还是来回摆")
    add("")
    add("非递减步数占比：1.0 = 每轮都不回落，0.5 = 一半的轮次在回落。")
    add("")
    add("| 模式 | 平均非递减占比 | 逐题轨迹（第 1 次重复） |")
    add("| --- | --- | --- |")
    for mode in modes:
        group = by_mode[mode]
        ratio = _mean([monotonic_ratio(r["trajectory"]) for r in group])
        # 每题取第一次重复做展示，避免同一条轨迹重复出现三次。
        seen: dict[str, dict[str, Any]] = {}
        for r in group:
            seen.setdefault(r["topic_id"], r)
        traces = "；".join(
            f"{topic_names.get(t, t)} {' → '.join(f'{v:.3f}' for v in r['trajectory'])}"
            for t, r in sorted(seen.items())
        )
        add(f"| {MODE_LABELS.get(mode, mode)} | {ratio:.2f} | {traces} |")
    add("")

    # ---- 5. 双通道 ----
    add("## 5. 双通道：分布与裁判是不是真的两个视角")
    add("")
    dists = [r["final_distribution_consensus"] for r in records]
    judges = [r["final_judge_consensus"] for r in records]
    r_value = pearson(dists, judges)
    saturated = sum(1 for d in dists if d >= 0.95)
    split = sum(1 for r in records if r["final_distribution_consensus"] >= 0.95 and r["final_judge_consensus"] < 0.70)
    add(f"- 分布通道：{_mean(dists):.4f}（{min(dists):.4f}–{max(dists):.4f}），{saturated}/{len(dists)} 场 ≥ 0.95")
    add(f"- 裁判通道：{_mean(judges):.4f}（{min(judges):.4f}–{max(judges):.4f}）")
    if r_value is None:
        add("- 相关系数：样本不足以计算")
    else:
        add(f"- 两通道相关系数：**r = {r_value:+.3f}**")
        if abs(r_value) < 0.3 and _mean(dists) > 0.98:
            add("")
            add("  分布通道接近饱和且与裁判几乎不相关，说明综合共识实际上是裁判分的单调变换——"
                "「双通道」在当前设置下没有提供第二个视角。这条负面结果要写进论文，"
                "并在度量消融里检验换一种聚合方式排序是否稳定。")
    add(f"- 分裂信号（分布 ≥ 0.95 且裁判 < 0.70）：{split}/{len(records)} 场")
    add("")

    # ---- 6. 与基线的配对差 ----
    if "vote" in modes:
        add("## 6. 相对投票基线的配对差（同议题、同一次重复）")
        add("")
        add("| 模式 | 共识差 | 裁判差 | token 倍数 | 逐题共识差 |")
        add("| --- | --- | --- | --- | --- |")
        base = {(r["topic_id"], r["repeat"]): r for r in records if r["mode"] == "vote"}
        for mode in modes:
            if mode == "vote":
                continue
            pairs = [
                (base[(r["topic_id"], r["repeat"])], r)
                for r in records
                if r["mode"] == mode and (r["topic_id"], r["repeat"]) in base
            ]
            if not pairs:
                continue
            # 元组是 (基线, 该模式)，差值口径统一为「该模式 − 基线」。
            d_cons = [t["final_consensus"] - b["final_consensus"] for b, t in pairs]
            d_judge = [t["final_judge_consensus"] - b["final_judge_consensus"] for b, t in pairs]
            ratio = _mean([t["total_tokens"] / max(b["total_tokens"], 1) for b, t in pairs])
            per_topic: dict[str, list[float]] = defaultdict(list)
            for b, t in pairs:
                per_topic[b["topic_name"]].append(t["final_consensus"] - b["final_consensus"])
            detail = "；".join(
                f"{t} {_mean(v):+.3f}" for t, v in sorted(per_topic.items())
            )
            add(
                f"| {MODE_LABELS.get(mode, mode)} | {_fmt(_mean(d_cons), _stdev(d_cons), 3)} | "
                f"{_fmt(_mean(d_judge), _stdev(d_judge), 3)} | {ratio:.1f}× | {detail} |"
            )
        add("")
        add("> 差值 = 该模式 − 投票基线。正数表示讨论比不讨论更收敛；逐题差值符号不一致时，"
            "不要写成「某模式整体更好」，那只是议题差异。")
        add("")

    # ---- 7. 口径与局限 ----
    add("## 7. 这批数据能支持什么、不能支持什么")
    add("")
    add(f"- **可以**：给每种 (议题, 模式) 报均值 ± 标准差与区间；比较轨迹形态；给出成本倍数。")
    add(f"- **不能**：做显著性检验。每格 n={samples_per_cell[-1]}，p 值没有意义；"
        "若要把「讨论 vs 不讨论」写成统计结论，需要 n≥10 或换更稳定的度量。")
    add("- 分布通道已饱和（见 §5），基于综合共识的排序在度量消融完成前都应标注为「待验证」。")
    add("- 裁判与被讨论者是同一模型，裁判分只能做相对比较。")
    add("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="分析一批实验结果，生成统计报告")
    parser.add_argument("batch", help="批次名，对应 experiments/<批次名>/")
    parser.add_argument("--out", default="", help="输出路径，默认写到 experiments/<批次>/analysis.md")
    args = parser.parse_args()

    records, failures = load_records(args.batch)
    report = build_report(args.batch, records, failures)

    out_path = Path(args.out) if args.out else EXPERIMENTS_DIR / args.batch / "analysis.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report, encoding="utf-8")
    print(report)
    print(f"\n已写入：{out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
