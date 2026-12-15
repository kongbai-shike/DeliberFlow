"""补齐实验批次里缺的样本（单场重跑，不重跑整个批次）。

为什么需要它：`run_experiment.py` 的批处理是「整批重跑」，一场失败意味着
那个 (议题, 模式) 只剩 2 个样本。而汇总表是按 (议题, 模式) 聚合的，样本数
不齐会让均值口径不一致——比失败本身更麻烦。这里只跑缺的那一场，把记录
按同样的字段写回批次的 raw.jsonl，随后用 `run_experiment.py --regen-only`
重算汇总即可。

用法（在 project/demo 下）：
    python fill_gap.py --append-to main-v7 --topic price_war --mode vote --runs 1
    python fill_gap.py --append-to main-v7 --topic price_war --mode free_chat --runs 1 --repeat-start 2

`--repeat-start` 只影响写进记录的 repeat 编号（保持与原批次一致），不影响结果。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from meeting.config import DEFAULT_CONSENSUS_THRESHOLD
from meeting.store import save_run
from run_experiment import EXPERIMENTS_DIR, _resolve_topics, _run_once


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="补齐批次里缺的单场样本")
    parser.add_argument("--append-to", required=True, help="批次目录名，例如 main-v7")
    parser.add_argument("--topic", required=True, help="议题 id，例如 price_war")
    parser.add_argument("--mode", required=True, help="收敛模式，例如 free_chat")
    parser.add_argument("--runs", type=int, default=1, help="补几场")
    parser.add_argument("--repeat-start", type=int, default=1, help="起始的 repeat 编号")
    parser.add_argument("--rounds", type=int, default=4)
    parser.add_argument(
        "--threshold",
        type=float,
        default=DEFAULT_CONSENSUS_THRESHOLD,
        help="与 run_experiment.py / MeetingConfig 保持同一个默认值；不要在这里另写一个数",
    )
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--agenda", default="__topic__", help="__topic__ / none / 议程模板名")
    parser.add_argument("--no-save-runs", action="store_true", help="不落地 runs/ 目录")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    # _run_once 只用到这几个字段，这里造一个同形状的命名空间即可，
    # 不必去解析 run_experiment 的完整参数表。
    run_args = argparse.Namespace(
        rounds=args.rounds,
        threshold=args.threshold,
        temperature=args.temperature,
        agenda=args.agenda,
    )
    topics = _resolve_topics(args.topic)
    if not topics:
        print(f"未知议题：{args.topic}")
        return 1
    topic = topics[0]
    from meeting.config import DEFAULT_AGENT_IDS

    agent_ids = list(DEFAULT_AGENT_IDS)
    raw_path = EXPERIMENTS_DIR / args.append_to / "raw.jsonl"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"批次：{args.append_to}｜补 {args.runs} 场 {args.topic} × {args.mode}")

    written = 0
    for offset in range(args.runs):
        rep = args.repeat_start + offset
        print(f"[{offset + 1}/{args.runs}] {args.topic} × {args.mode} × #{rep}", flush=True)
        try:
            record = _run_once(topic, args.mode, run_args, agent_ids)
        except Exception as exc:  # noqa: BLE001 - 单场失败也要如实记一条，便于事后核对
            print(f"  失败：{exc}", flush=True)
            with raw_path.open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        {"topic_id": topic["id"], "mode": args.mode, "repeat": rep, "error": str(exc)},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            continue
        state = record.pop("state")
        config = record.pop("config")
        record["repeat"] = rep
        print(
            f"  {record['status_label']}｜轮数 {record['rounds_held']}"
            f"｜共识 {record['final_consensus']:.4f}｜token {record['total_tokens']}"
            f"｜{record['elapsed_sec']}s",
            flush=True,
        )
        with raw_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        if not args.no_save_runs:
            save_run(state, config)
        written += 1

    print(f"补齐完成：{written}/{args.runs} 场写回 {raw_path}")
    print("下一步：python run_experiment.py --name <批次> --regen-only")
    return 0 if written == args.runs else 1


if __name__ == "__main__":
    raise SystemExit(main())
