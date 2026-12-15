"""v7/v8 分布通道的同一把尺子对比（报告里「旧批重算」数字的来源）。

背景：417b70a 同时改了三件事——
  1) distributional_consensus 的算法（两两 JS 半散度平均 → 归一化广义 JSD）；
  2) 被算的对象（候选方案分布 → 立场分布，方案分布降为辅助字段 option_consensus）；
  3) 立场引擎（角色立场档位、KPI/红线/倾向、首轮反和稀泥提示词）。

所以直接把 v8 的 final_distribution_consensus 和 v7 存档里的旧值对比是不公平的。
本脚本从 runs/ 读出两批实验每场每轮的 metrics（每轮都存了各角色分布），用当前
代码的 distributional_consensus 重算：

  - v7：方案分布（旧批唯一的分布通道）在「新算法」下的分布共识；
  - v8：立场分布（新分布通道）与方案分布（辅助通道）在「新算法」下的分布共识。

另外输出：首轮角色间立场/方案的平均 TVD（分化度）、stance 解析回退的场次与轮次、
以及存档里每个 run 的 facts.json 阈值（核对批次阈值是否一致）。

v7 存档的阈值是混的（25 场 0.78 + 2 场 0.85，见 docs/实验报告-收敛模式对比-v7.md
文末更正）：补跑工具 fill_gap.py 当时默认 0.85，而 run_experiment.py 默认 0.78。
这个脚本只负责把事实摆出来；v8 已统一为 0.78。

用法（在 project/demo 下）：
    python analyze_v7_v8_distribution.py            # main-v7 与 main-v8 都算
    python analyze_v7_v8_distribution.py main-v8    # 只算一批
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

DEMO = Path(__file__).resolve().parent
sys.path.insert(0, str(DEMO))
from meeting.metrics import distributional_consensus, total_variation  # noqa: E402

EXPERIMENTS = DEMO.parent / "experiments"
RUNS = DEMO / "runs"

MODE_ORDER = ["vote", "delphi", "free_chat"]


def load_raw(batch: str) -> list[dict]:
    rows = []
    for line in (EXPERIMENTS / batch / "raw.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            item = json.loads(line)
            if "error" not in item:
                rows.append(item)
    return rows


def load_metrics_matching(records: list[dict]) -> dict[tuple, tuple[str, list[dict]]]:
    """按末轮三通道值 + 逐轮轨迹把 raw 记录配回 runs/<dir>/metrics.json。"""
    candidates = []
    for d in RUNS.iterdir():
        if not d.is_dir():
            continue
        try:
            m = json.loads((d / "metrics.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(m, list) or not m:
            continue
        candidates.append((d.name, m))
    matched: dict[tuple, tuple[str, list[dict]]] = {}
    for rec in records:
        hits = []
        for name, m in candidates:
            last = m[-1]
            if last.get("mode") != rec["mode"] or len(m) != rec["rounds_held"]:
                continue
            if abs(last.get("consensus", -9) - rec["final_consensus"]) > 6e-4:
                continue
            if abs(last.get("distribution_consensus", -9) - rec["final_distribution_consensus"]) > 6e-4:
                continue
            if abs(last.get("judge_consensus", -9) - rec["final_judge_consensus"]) > 6e-4:
                continue
            traj = [r.get("consensus", -9) for r in m]
            if len(traj) != len(rec["trajectory"]):
                continue
            if any(abs(a - b) > 1.5e-3 for a, b in zip(traj, rec["trajectory"])):
                continue
            hits.append((name, m))
        if len(hits) != 1:
            print(f"  !! 命中 {len(hits)} 个 run: {rec['topic_id']} {rec['mode']} #{rec['repeat']}")
            continue
        matched[(rec["topic_id"], rec["mode"], rec["repeat"])] = hits[0]
    return matched


def per_round(run_metrics: list[dict], stance: bool) -> dict[str, list[float]]:
    """返回该场逐轮的两种分布共识（stance/option）。"""
    out = {"stance": [], "option": []}
    for r in run_metrics:
        turns = r.get("turns", [])
        if stance:
            out["stance"].append(float(r.get("distribution_consensus", 0.0)))
        # 方案分布：两种批次都存在；用当前算法重算，保证与 v7 可比。
        dists = [t.get("distribution") for t in turns if t.get("distribution")]
        if len(dists) >= 2:
            opts = list(dists[0].keys())
            out["option"].append(distributional_consensus(dists, opts))
        else:
            out["option"].append(1.0)
    return out


def first_round_tvd(turns: list[dict], field: str) -> float | None:
    dists = [t.get(field) for t in turns if t.get(field)]
    if len(dists) < 2:
        return None
    vals = []
    for i in range(len(dists)):
        for j in range(i + 1, len(dists)):
            common = set(dists[i]) | set(dists[j])
            vals.append(total_variation(dists[i], dists[j]))
    return sum(vals) / len(vals)


def main() -> int:
    wanted = sys.argv[1:] or ["main-v7", "main-v8"]
    for batch in wanted:
        stance = batch != "main-v7"
        print(f"\n===== {batch} (stance channel={stance}) =====")
        records = load_raw(batch)
        matched = load_metrics_matching(records)
        print(f"raw 成功样本 {len(records)} 条，匹配到 run {len(matched)} 条")

        thresholds: Counter[object] = Counter()
        for name, _m in matched.values():
            try:
                facts = json.loads((RUNS / name / "facts.json").read_text(encoding="utf-8"))
                thresholds[facts.get("threshold")] += 1
            except Exception:
                thresholds[None] += 1
        print("存档阈值分布:", dict(sorted(thresholds.items(), key=lambda x: str(x[0]))))

        by_mode = defaultdict(list)
        fallback_details: list[tuple] = []
        first_tvds = {"stance": [], "option": []}
        for rec in records:
            key = (rec["topic_id"], rec["mode"], rec["repeat"])
            hit = matched.get(key)
            if not hit:
                continue
            _name, m = hit
            pr = per_round(m, stance)
            first_turns = m[0].get("turns", [])
            row = {
                "topic": rec["topic_id"],
                "repeat": rec["repeat"],
                "first": pr["stance"][0] if stance else pr["option"][0],
                "final": pr["stance"][-1] if stance else pr["option"][-1],
                "option_first": pr["option"][0],
                "option_final": pr["option"][-1],
                "stance_series": pr["stance"],
                "option_series": pr["option"],
                "first_combined": rec["trajectory"][0],
                "final_combined": rec["final_consensus"],
                "final_judge": rec["final_judge_consensus"],
                "first_judge": m[0].get("judge_consensus"),
                "fallback": bool(m[-1].get("stance_fallback_agents")),
            }
            by_mode[rec["mode"]].append(row)
            for idx, rnd in enumerate(m):
                agents = rnd.get("stance_fallback_agents") or []
                if agents:
                    fallback_details.append(
                        (rec["topic_id"], rec["mode"], rec["repeat"], idx + 1, list(agents))
                    )
            for field, name in (("stance_distribution", "stance"), ("distribution", "option")):
                tvd = first_round_tvd(first_turns, field)
                if tvd is not None:
                    first_tvds[name].append(tvd)
        for mode in MODE_ORDER:
            rows = by_mode.get(mode, [])
            if not rows:
                continue
            if stance:
                first = [r["first"] for r in rows]
                final = [r["final"] for r in rows]
                print(
                    f"{mode:10s} n={len(rows):2d} 立场分布 首轮 {statistics.mean(first):.4f} "
                    f"[{min(first):.4f},{max(first):.4f}] → 末轮 {statistics.mean(final):.4f} "
                    f"[{min(final):.4f},{max(final):.4f}]"
                )
            ofirst = [r["option_first"] for r in rows]
            ofinal = [r["option_final"] for r in rows]
            print(
                f"{mode:10s}      方案分布 首轮 {statistics.mean(ofirst):.4f} "
                f"[{min(ofirst):.4f},{max(ofirst):.4f}] → 末轮 {statistics.mean(ofinal):.4f} "
                f"[{min(ofinal):.4f},{max(ofinal):.4f}]  综合 首轮 {statistics.mean([r['first_combined'] for r in rows]):.4f} → 末轮 {statistics.mean([r['final_combined'] for r in rows]):.4f}  裁判 首轮 {statistics.mean([r['first_judge'] for r in rows]):.4f} → 末轮 {statistics.mean([r['final_judge'] for r in rows]):.4f}"
            )
        if first_tvds["stance"]:
            print(
                f"首轮角色间平均 TVD（立场分布）: {statistics.mean(first_tvds['stance']):.4f} "
                f"[n={len(first_tvds['stance'])}]"
            )
        if first_tvds["option"]:
            print(
                f"首轮角色间平均 TVD（方案分布）: {statistics.mean(first_tvds['option']):.4f} "
                f"[n={len(first_tvds['option'])}]"
            )
        if fallback_details:
            print(f"stance 解析回退: {len(fallback_details)} 个角色·轮次，明细：")
            for topic, mode, rep, rnd, agents in fallback_details:
                print(f"  - {topic} {mode} #{rep} 第 {rnd} 轮: {', '.join(agents)}")
        else:
            print("stance 解析回退: 0 个角色·轮次")
        # 每格最小/最大值
        allf = [
            v
            for rows in by_mode.values()
            for v in ([r["first"] for r in rows] if stance else [r["option_first"] for r in rows])
        ]
        alll = [
            v
            for rows in by_mode.values()
            for v in ([r["final"] for r in rows] if stance else [r["option_final"] for r in rows])
        ]
        print(f"全部首轮 [{min(allf):.4f},{max(allf):.4f}] 全部末轮 [{min(alll):.4f},{max(alll):.4f}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
