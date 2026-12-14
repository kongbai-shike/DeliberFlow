"""命令行跑一场会议：python run_cli.py --preset 1 --rounds 3"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from meeting.config import (
    DEFAULT_AGENT_IDS,
    PRESET_TOPICS,
    SCENARIO_TEMPLATES,
    MeetingConfig,
    agent_specs,
)
from meeting.agenda import AGENDA_PLANS, agenda_catalog, get_agenda
from meeting.criteria import CRITERIA_SETS, get_criteria_set
from meeting.graph import iter_meeting
from meeting.metrics import STATUS_LABELS
from meeting.store import save_run
from meeting.strategies import DEFAULT_MODE, STRATEGIES, get_strategy

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="多智能体圆桌会议原型")
    parser.add_argument("--preset", type=int, default=1, help="预设议题编号 1~3")
    parser.add_argument(
        "--scenario",
        default="",
        help="场景模板 id：design_review / product_brainstorm / quick_poll（会覆盖 mode/agents/rounds）",
    )
    parser.add_argument(
        "--mode",
        choices=sorted(STRATEGIES),
        default=None,
        help="收敛模式：delphi 同步德尔菲 / free_chat 自由群聊 / vote 投票聚合；留空跟随场景模板",
    )
    parser.add_argument(
        "--agenda",
        default="",
        help="议程模板：brainstorm / review / negotiation / single；留空 = 不分阶段",
    )
    parser.add_argument(
        "--criteria",
        default="",
        help="评价准则集：general / review / budget；留空 = 不做 S4 多准则评估",
    )
    parser.add_argument("--topic", default="", help="自定义议题（覆盖 preset）")
    parser.add_argument("--options", default="", help="自定义方案，用逗号分隔")
    parser.add_argument("--context", default="", help="自定义背景")
    parser.add_argument(
        "--agents",
        default=",".join(DEFAULT_AGENT_IDS),
        help="角色 id，逗号分隔：market,finance,risk,product,legal",
    )
    # rounds/feedback 的默认值留空：留空 = 跟随场景模板，场景没给才落回全局默认
    parser.add_argument("--rounds", type=int, default=None, help="辩论轮数（不含开场轮），1~20；留空跟随场景模板")
    parser.add_argument("--feedback", choices=["distribution", "none"], default=None, help="群体分布反馈；留空跟随场景模板")
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--no-save", action="store_true", help="不写入 runs/")
    return parser.parse_args()


def _scenario(name: str) -> dict | None:
    for item in SCENARIO_TEMPLATES:
        if item["id"] == name.strip():
            return item
    return None


def build_config(args: argparse.Namespace) -> MeetingConfig:
    scenario = _scenario(args.scenario) if args.scenario else None
    base = scenario or PRESET_TOPICS[max(0, min(len(PRESET_TOPICS) - 1, args.preset - 1))]
    topic = args.topic.strip() or base["topic"]
    options = (
        [item.strip() for item in args.options.split(",") if item.strip()]
        if args.options.strip()
        else list(base["options"])
    )
    context = args.context.strip() or (base.get("context", "") if not args.topic.strip() else "")
    agenda = args.agenda.strip() or base.get("agenda", "")
    criteria = args.criteria.strip() or base.get("criteria", "")
    # 优先级：显式命令行参数 > 场景模板 > 全局默认
    mode = args.mode or str(base.get("mode") or DEFAULT_MODE)
    rounds = args.rounds if args.rounds is not None else int(base.get("max_rounds", 8))
    feedback = args.feedback or str(base.get("feedback", "distribution"))
    return MeetingConfig(
        topic=topic,
        options=options,
        context=context,
        mode=mode,
        agenda=agenda,
        criteria=criteria,
        max_rounds=rounds,
        feedback=feedback,
        temperature=args.temperature,
    )


def main() -> int:
    args = parse_args()
    if args.scenario and _scenario(args.scenario) is None:
        print(f"未知场景模板：{args.scenario}（可用：{[s['id'] for s in SCENARIO_TEMPLATES]}）")
        return 2
    if args.agenda and args.agenda.strip() not in AGENDA_PLANS:
        print(f"未知议程模板：{args.agenda}（可用：{sorted(AGENDA_PLANS)}）")
        return 2
    if args.criteria and args.criteria.strip() not in CRITERIA_SETS:
        print(f"未知准则集：{args.criteria}（可用：{sorted(CRITERIA_SETS)}）")
        return 2
    config = build_config(args)
    agent_ids = [item.strip() for item in args.agents.split(",") if item.strip()]
    try:
        config.validate()
        agent_specs(agent_ids, config.custom_agents)
    except ValueError as exc:
        print(f"配置错误：{exc}")
        return 2

    strategy = get_strategy(config.mode)
    print(f"议题：{config.topic}")
    print(f"方案：{' / '.join(config.options)}")
    print(f"角色：{', '.join(s.name for s in agent_specs(agent_ids, config.custom_agents))}")
    print(f"收敛模式：{strategy.label}（{strategy.id}）｜可见性：{strategy.peer_visibility}")
    if config.agenda:
        plan = get_agenda(config.agenda)
        stages = " → ".join(f"{s.name}({s.rounds}轮)" for s in plan.stages)
        print(f"议程：{plan.name}｜{stages}｜共 {plan.total_rounds()} 轮")
    criteria_set = get_criteria_set(config.criteria)
    if criteria_set:
        weights = criteria_set.normalized_weights()
        detail = "、".join(f"{c.name} {weights[c.id]:.0%}" for c in criteria_set.criteria)
        print(f"多准则评估：{criteria_set.name}（{detail}）")
    else:
        print("多准则评估：不做（未指定准则集）")
    print(f"轮数：开场 + {config.max_rounds} 轮辩论｜反馈：{config.feedback}")
    print("=" * 72, flush=True)

    final_state = {}
    for event in iter_meeting(config, agent_ids):
        kind = event.get("type")
        if kind == "meeting_start":
            print(f"模式说明：{event.get('mode_description', '')}", flush=True)
        elif kind == "round_start":
            label = "开场轮" if event["round"] == 0 else f"第 {event['round']} 轮"
            print(f"\n### {label}")
            if event.get("stage_name"):
                print(f"议程阶段：{event.get('stage_index', 0) + 1}/{event.get('stage_total', 1)} {event['stage_name']}")
        elif kind == "agent_speech":
            turn = event["turn"]
            print(
                f"\n[{turn['name']}｜{turn['role']}] 立场：{turn['position']}"
                f"｜置信 {turn['confidence']:.2f}"
                + ("｜可见他人原话" if turn.get("saw_peers_verbatim") else "")
            )
            print(turn["speech"])
            dist = "，".join(f"{k} {v:.0%}" for k, v in turn["distribution"].items())
            print(f"分布：{dist}")
        elif kind == "round_assessed":
            record = event["round_record"]
            print(
                f"\n-- 评估：分布共识 {record['distribution_consensus']:.2f}"
                f"｜裁判 {record['judge_consensus']:.2f}"
                f"｜综合 {record['consensus']:.2f}"
                f"｜位移 {record['movement']:.2f}"
                f"｜状态 {STATUS_LABELS.get(record['status'], record['status'])}"
            )
            if record["main_disagreement"]:
                print(f"核心分歧：{record['main_disagreement']}")
            drifts = [d for d in record["drift"] if d["label"] == "drift"]
            if drifts:
                print("偏题提醒：" + "；".join(f"{d['name']}（{d['evidence'][:30]}）" for d in drifts))
            if record["unresolved"]:
                print("未解决异议：" + "；".join(u["name"] for u in record["unresolved"]))
        elif kind == "scoring_start":
            print(f"\n-- 多准则评估开始：{event.get('criteria_name', '')}")
        elif kind == "scorer_done":
            print(f"   {event.get('name')} 打分完成")
        elif kind == "scoring_done":
            scoring = event.get("scoring") or {}
            print("\n-- 多准则评估结果（加权分）")
            for row in scoring.get("options", []):
                print(f"   {row['option']}：{row['weighted_score']:.2f}")
            print(
                f"   评估一致性 {float(scoring.get('agreement', 0.0)):.2f}"
                f"｜分歧最大准则：{scoring.get('most_divisive_criterion', '')}"
            )
            note = (scoring.get("comparison") or {}).get("note", "")
            if note:
                print(f"   对照：{note}")
        elif kind == "warning":
            print(f"[警告] {event.get('message')}")
        elif kind == "report":
            print("\n" + "=" * 72)
            print("最终报告\n")
            print(event["markdown"])
        elif kind == "final":
            final_state = event.get("state", {})

    usage = final_state.get("usage", {})
    print(
        f"\nToken 用量：输入 {usage.get('input_tokens', 0)}｜"
        f"输出 {usage.get('output_tokens', 0)}｜合计 {usage.get('total_tokens', 0)}"
    )
    if not args.no_save and final_state:
        path = save_run(final_state, config)
        print(f"已保存：{path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
