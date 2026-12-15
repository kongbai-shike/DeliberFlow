"""多模式对比实验：同一议题 × 不同收敛模式，量化共识轨迹与成本。

用途对应孔老师意见(2)：「不一定只有一种方法，可能需要多方法比较，需要做实验量化」。
本脚本不做任何 UI，只负责跑批 + 落盘 + 出 CSV，方便论文里画图和写表。

用法（在 project/demo 下）：
    python run_experiment.py --rounds 4                  # 默认：1 个议题 × 3 种模式 × 2 次重复
    python run_experiment.py --topics price_war --repeats 1
    python run_experiment.py --topics all --modes delphi,free_chat --rounds 3

产物：
    experiments/<批次名>/raw.jsonl      每条 run 的完整指标（一行一条，便于后续任意加工）
    experiments/<批次名>/summary.csv    按 (议题, 模式) 聚合后的均值表，可直接进论文
    experiments/<批次名>/README.md      这批实验的口径说明（写论文时抄这段）
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from meeting.config import (
    DEFAULT_CONSENSUS_THRESHOLD,
    PRESET_TOPICS,
    SCENARIO_TEMPLATES,
    MeetingConfig,
)
from meeting.agenda import AGENDA_PLANS, get_agenda
from meeting.graph import run_meeting
from meeting.metrics import STATUS_LABELS
from meeting.store import save_run
from meeting.strategies import STRATEGIES, get_strategy

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EXPERIMENTS_DIR = Path(__file__).resolve().parent.parent / "experiments"

# 对比实验默认用同一组角色，只让"收敛模式"这一个变量变化，
# 否则模式差异会被角色构成差异污染，论文里说不清因果。
DEFAULT_AGENT_IDS = ["market", "finance", "risk"]


def _topic_pool() -> dict[str, dict[str, Any]]:
    pool: dict[str, dict[str, Any]] = {}
    for item in PRESET_TOPICS:
        pool[item["id"]] = {
            "id": item["id"],
            "name": item["name"],
            "topic": item["topic"],
            "context": item.get("context", ""),
            "options": list(item["options"]),
            "feedback": "distribution",
            "agenda": item.get("agenda", ""),
        }
    for item in SCENARIO_TEMPLATES:
        pool.setdefault(
            item["id"],
            {
                "id": item["id"],
                "name": item["name"],
                "topic": item["topic"],
                "context": item.get("context", ""),
                "options": list(item["options"]),
                "feedback": item.get("feedback", "distribution"),
                "agenda": item.get("agenda", ""),
            },
        )
    return pool


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="收敛模式对比实验")
    parser.add_argument(
        "--topics",
        default="price_war",
        help="议题 id，逗号分隔；也可写 all（全部预设议题 + 场景模板）",
    )
    parser.add_argument(
        "--modes",
        default="delphi,free_chat,vote",
        help=f"收敛模式，逗号分隔（可用：{','.join(sorted(STRATEGIES))}）",
    )
    parser.add_argument("--agenda", default="__topic__", help="议程模板：brainstorm / review / negotiation / single；none 表示不分阶段；默认跟随议题自身设定")
    parser.add_argument("--rounds", type=int, default=4, help="辩论轮数（vote 模式固定 1 轮）")
    parser.add_argument("--repeats", type=int, default=2, help="每种组合重复几次（LLM 有随机性）")
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--threshold", type=float, default=DEFAULT_CONSENSUS_THRESHOLD)
    parser.add_argument("--agents", default=",".join(DEFAULT_AGENT_IDS))
    parser.add_argument("--name", default="", help="批次名，默认按时间戳生成")
    parser.add_argument(
        "--append",
        action="store_true",
        help="向同一批次追加样本（补跑其它议题时用）；已有 raw.jsonl 会保留，summary/README 按全量重算",
    )
    parser.add_argument(
        "--regen-only",
        action="store_true",
        help="不跑新样本，只按现有 raw.jsonl 重新生成 summary.csv 与 README（手工合并批次后用）",
    )
    parser.add_argument("--no-save-runs", action="store_true", help="不写入 runs/，只写 experiments/")
    return parser.parse_args()


def _resolve_topics(raw: str) -> list[dict[str, Any]]:
    pool = _topic_pool()
    if raw.strip() == "all":
        return list(pool.values())
    picked = []
    for key in [item.strip() for item in raw.split(",") if item.strip()]:
        if key not in pool:
            raise SystemExit(f"未知议题：{key}（可用：{', '.join(sorted(pool))}）")
        picked.append(pool[key])
    return picked


def effective_repeats(records: list[dict[str, Any]], args: argparse.Namespace) -> int:
    """写进批次 README 的「重复次数」口径。

    追加/重算模式下命令行通常不带 --repeats（分三批跑完再统一 regen），
    这时若直接用 argparse 默认值，README 会把 3 次重复写成 2 次。
    以 raw.jsonl 里实际出现过的最大 repeat 为准，反映的是这批数据本身的重复数。
    """
    if (args.append or args.regen_only) and records:
        return max(int(r.get("repeat", 0) or 0) for r in records)
    return args.repeats


def _run_once(
    topic: dict[str, Any],
    mode: str,
    args: argparse.Namespace,
    agent_ids: list[str],
) -> dict[str, Any]:
    strategy = get_strategy(mode)
    # 议程：默认跟随议题自身设定；--agenda none 表示不分阶段；其他值强制覆盖。
    raw_agenda = str(getattr(args, "agenda", "__topic__") or "").strip()
    if raw_agenda == "__topic__":
        agenda = topic.get("agenda", "") or ""
    elif raw_agenda == "none":
        agenda = ""
    else:
        agenda = raw_agenda
    config = MeetingConfig(
        topic=topic["topic"],
        options=topic["options"],
        context=topic["context"],
        mode=mode,
        agenda=agenda,
        # 投票模式只表态一次，跑多轮没有意义，也浪费 token。
        max_rounds=1 if strategy.single_round else args.rounds,
        consensus_threshold=args.threshold,
        feedback=("none" if strategy.single_round else topic.get("feedback", "distribution")),
        temperature=args.temperature,
    )
    config.validate()
    started = time.time()
    state, _events = run_meeting(config, agent_ids)
    elapsed = time.time() - started

    rounds = state.get("rounds") or []
    usage = state.get("usage") or {}
    final = rounds[-1] if rounds else {}
    # 议程是否真的改变了会议过程：这三个量是「议程有没有用」的直接证据，
    # 只看共识分会得出「分不分阶段都差不多」的错误结论。
    # ① 发散产物数量：议程要求发散时应该更多（S2 方案生成的量化指标）。
    proposal_texts: list[str] = []
    for item in rounds:
        for proposal in item.get("proposals") or []:
            text = str(proposal.get("text", "")).strip()
            if text and text not in proposal_texts:
                proposal_texts.append(text)
    # ② 首轮锁定率：第 0 轮就选中的方案是不是最终方案（提前收敛＝发散被跳过）。
    first_turns = [t for t in (rounds[0].get("turns") or [])] if rounds else []
    final_group = final.get("group_distribution") or {}
    final_top = max(final_group.items(), key=lambda kv: kv[1])[0] if final_group else ""
    first_top = ""
    if first_turns:
        tally: dict[str, float] = {}
        for turn in first_turns:
            tally[turn.get("position", "")] = tally.get(turn.get("position", ""), 0.0) + 1.0
        first_top = max(tally.items(), key=lambda kv: kv[1])[0] if tally else ""
    # ③ 立场变化：整场会议里改过立场的角色数，衡量讨论有没有真的让人动。
    positions_by_agent: dict[str, list[str]] = {}
    for item in rounds:
        for turn in item.get("turns") or []:
            positions_by_agent.setdefault(turn.get("agent", ""), []).append(turn.get("position", ""))
    changed_agents = sum(
        1 for seq in positions_by_agent.values() if len(set(seq)) > 1
    )
    return {
        "topic_id": topic["id"],
        "topic_name": topic["name"],
        "mode": strategy.id,
        "mode_label": strategy.label,
        "peer_visibility": strategy.peer_visibility,
        "agenda": agenda,
        "agenda_rounds": get_agenda(agenda).total_rounds() if agenda else 0,
        "status": state.get("status", ""),
        "status_label": STATUS_LABELS.get(state.get("status", ""), state.get("status", "")),
        "rounds_held": len(rounds),
        "max_rounds": config.max_rounds,
        "final_consensus": round(float(final.get("consensus", 0.0)), 4),
        "final_distribution_consensus": round(float(final.get("distribution_consensus", 0.0)), 4),
        "final_judge_consensus": round(float(final.get("judge_consensus", 0.0)), 4),
        "trajectory": [round(float(item.get("consensus", 0.0)), 4) for item in rounds],
        # 未解决异议存在每轮的 round_record 里（不是 state 顶层），取最后一轮。
        "unresolved_count": len(final.get("unresolved") or []),
        # 议程效果三指标（见上方注释）：发散产物数 / 首轮锁定率 / 改立场角色数
        "proposal_count": len(proposal_texts),
        "first_round_lock": 1 if (first_top and first_top == final_top) else 0,
        "changed_agents": changed_agents,
        "input_tokens": int(usage.get("input_tokens", 0)),
        "output_tokens": int(usage.get("output_tokens", 0)),
        "total_tokens": int(usage.get("total_tokens", 0)),
        "elapsed_sec": round(elapsed, 1),
        # 单位共识成本：跨模式比"性价比"用，避免只看 token 或只看共识。
        "cost_per_consensus": round(
            int(usage.get("total_tokens", 0)) / max(float(final.get("consensus", 0.0)), 1e-6), 1
        ),
        "state": state,
        "config": config,
    }


def main() -> int:
    args = parse_args()
    topics = _resolve_topics(args.topics)
    modes = [item.strip() for item in args.modes.split(",") if item.strip()]
    unknown = [m for m in modes if m not in STRATEGIES]
    if unknown:
        raise SystemExit(f"未知收敛模式：{unknown}（可用：{', '.join(sorted(STRATEGIES))}）")
    agent_ids = [item.strip() for item in args.agents.split(",") if item.strip()]
    if args.repeats < 1:
        raise SystemExit("--repeats 至少为 1")
    raw_agenda = str(getattr(args, "agenda", "__topic__") or "").strip()
    if raw_agenda not in ("__topic__", "none", "") and raw_agenda not in AGENDA_PLANS:
        raise SystemExit(f"未知议程模板：{raw_agenda}（可用：none / {', '.join(sorted(AGENDA_PLANS))}）")

    batch = args.name.strip() or datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = EXPERIMENTS_DIR / batch
    out_dir.mkdir(parents=True, exist_ok=True)

    total = len(topics) * len(modes) * args.repeats
    # 重算模式不按参数跑，表头只报样本数，免得打出「1 议题 × 3 模式 × 2 次」这种与实际不符的行。
    if not args.regen_only:
        print(f"批次：{batch}｜{len(topics)} 议题 × {len(modes)} 模式 × {args.repeats} 次 = {total} 场")
        print(f"角色：{', '.join(agent_ids)}｜轮数上限：{args.rounds}｜温度：{args.temperature}")
        print("=" * 72, flush=True)

    records: list[dict[str, Any]] = []
    raw_path = out_dir / "raw.jsonl"
    # 补跑时把已有样本读回来：summary/README 必须按全量算，
    # 否则第二次追加会把第一批的聚合结果覆盖成只剩后几个议题。
    if (args.append or args.regen_only) and raw_path.exists():
        for line in raw_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            if "error" not in item:
                records.append(item)
        print(f"追加模式：已有 {len(records)} 条成功样本", flush=True)
    if args.regen_only and not records:
        print(f"{raw_path} 里没有成功样本，无法重新生成汇总。")
        return 1
    index = len(records)
    done_before = len(records)
    if args.regen_only:
        print(f"重新生成：{batch}｜{len(records)} 条成功样本", flush=True)
    with raw_path.open("a" if (args.append or args.regen_only) else "w", encoding="utf-8") as fh:
        for topic in ([] if args.regen_only else topics):
            for mode in modes:
                for rep in range(1, args.repeats + 1):
                    index += 1
                    # 补跑时 index 从已有样本数继续，进度按「本次第几场」显示，
                    # 避免出现 [10/9] 这种越界。
                    print(
                        f"[{index - done_before}/{total}] {topic['id']} × {mode} × #{rep}",
                        flush=True,
                    )
                    try:
                        record = _run_once(topic, mode, args, agent_ids)
                    except Exception as exc:  # noqa: BLE001 - 批处理要跑完，不能因单场失败中断
                        print(f"  失败：{exc}", flush=True)
                        fh.write(
                            json.dumps(
                                {"topic_id": topic["id"], "mode": mode, "repeat": rep, "error": str(exc)},
                                ensure_ascii=False,
                            )
                            + "\n"
                        )
                        fh.flush()
                        continue
                    state = record.pop("state")
                    config = record.pop("config")
                    record["repeat"] = rep
                    print(
                        f"  {record['status_label']}｜轮数 {record['rounds_held']}"
                        f"｜共识 {record['final_consensus']:.4f}"
                        f"｜token {record['total_tokens']}"
                        f"｜{record['elapsed_sec']}s",
                        flush=True,
                    )
                    fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                    fh.flush()
                    records.append(record)
                    if not args.no_save_runs:
                        save_run(state, config)

    if not records:
        print("没有任何成功样本，未生成汇总。")
        return 1

    # 按 (议题, 模式) 聚合：论文里要的是"同条件下平均能收敛到什么程度、花了多少轮/token"。
    keys = sorted({(r["topic_id"], r["mode"]) for r in records})
    # 追加/重算时命令行没带 --repeats，用数据里实际出现的最大 repeat 作为批次口径。
    batch_repeats = effective_repeats(records, args)
    summary_path = out_dir / "summary.csv"
    fields = [
        "topic_id",
        "mode",
        "mode_label",
        "agenda",
        "samples",
        "converged_rate",
        "avg_rounds",
        "avg_final_consensus",
        "std_final_consensus",
        "avg_distribution_consensus",
        "avg_judge_consensus",
        "avg_unresolved",
        "avg_proposals",
        "first_round_lock_rate",
        "avg_changed_agents",
        "avg_total_tokens",
        "avg_elapsed_sec",
        "avg_cost_per_consensus",
    ]
    with summary_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for topic_id, mode in keys:
            group = [r for r in records if r["topic_id"] == topic_id and r["mode"] == mode]
            consensuses = [r["final_consensus"] for r in group]
            writer.writerow(
                {
                    "topic_id": topic_id,
                    "mode": mode,
                    "mode_label": group[0]["mode_label"],
                    "agenda": group[0].get("agenda", ""),
                    "samples": len(group),
                    "converged_rate": round(
                        sum(1 for r in group if r["status"] == "converged") / len(group), 3
                    ),
                    "avg_rounds": round(statistics.mean(r["rounds_held"] for r in group), 2),
                    "avg_final_consensus": round(statistics.mean(consensuses), 4),
                    "std_final_consensus": round(
                        statistics.pstdev(consensuses) if len(consensuses) > 1 else 0.0, 4
                    ),
                    "avg_distribution_consensus": round(
                        statistics.mean(r["final_distribution_consensus"] for r in group), 4
                    ),
                    "avg_judge_consensus": round(
                        statistics.mean(r["final_judge_consensus"] for r in group), 4
                    ),
                    "avg_unresolved": round(statistics.mean(r["unresolved_count"] for r in group), 2),
                    "avg_proposals": round(
                        statistics.mean(r.get("proposal_count", 0) for r in group), 2
                    ),
                    "first_round_lock_rate": round(
                        statistics.mean(r.get("first_round_lock", 0) for r in group), 3
                    ),
                    "avg_changed_agents": round(
                        statistics.mean(r.get("changed_agents", 0) for r in group), 2
                    ),
                    "avg_total_tokens": int(statistics.mean(r["total_tokens"] for r in group)),
                    "avg_elapsed_sec": round(statistics.mean(r["elapsed_sec"] for r in group), 1),
                    "avg_cost_per_consensus": int(
                        statistics.mean(r["cost_per_consensus"] for r in group)
                    ),
                }
            )

    readme = [
        f"# 实验批次 {batch}",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        # 补跑时以 raw.jsonl 里实际出现过的议题为准，否则 README 只列出最后一次补的议题。
        f"- 议题：{', '.join(sorted({r['topic_id'] for r in records}))}",
        f"- 收敛模式：{', '.join(sorted({r['mode'] for r in records}))}",
        f"- 议程模板：{raw_agenda if raw_agenda not in ('', '__topic__') else '跟随各议题设定'}",
        f"- 角色：{', '.join(agent_ids)}（所有模式共用同一组角色，只让模式变化）",
        f"- 轮数上限：{args.rounds}（投票模式固定 1 轮）",
        # 追加/重算时命令行没带 --repeats，按数据里实际出现过的最大 repeat 报，
        # 否则 main-v7 这种「三次重复分批跑完」的批次会被写成默认的 2 次。
        f"- 重复次数：{batch_repeats}｜温度：{args.temperature}｜共识阈值：{args.threshold}",
        f"- 成功样本：{len(records)}"
        + (
            "（批次累计，由 raw.jsonl 全量重算）"
            if (args.append or args.regen_only)
            else f"/{total}"
        ),
        "",
        "## 口径说明",
        "",
        "- 综合共识 = 分布共识^(1-w) × 裁判共识^w，w=0.5（几何平均）。",
        "- 分布共识 = 1 − 归一化广义 JS 散度（角色「立场分布」的组内共识；全一致=1，完全对立→0）。",
        "- 旧批次（main-v7 及以前）的分布共识用旧公式且作用于方案分布，与本批不可直接比较。",
        "- 收敛判定：综合共识 ≥ 阈值 且 连续 2 轮位移 < epsilon，或达到轮数上限。",
        "- 投票模式（vote）没有交流，作为「讨论到底有没有用」的对照基线。",
        "",
        "## 文件",
        "",
        "- `raw.jsonl`：每条样本一行，含共识轨迹与 token 用量。",
        "- `summary.csv`：按 (议题, 模式) 聚合的均值表，可直接进论文。",
    ]
    (out_dir / "README.md").write_text("\n".join(readme), encoding="utf-8")

    print("=" * 72)
    print(
        f"完成：{len(records)}"
        + (f" 场（批次累计）" if (args.append or args.regen_only) else f"/{total} 场")
    )
    print(f"明细：{raw_path}")
    print(f"汇总：{summary_path}")
    print(f"说明：{out_dir / 'README.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
