"""Streamlit 界面：会议配置、实时过程、共识曲线、方案占比、异议与报告。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from meeting.config import (  # noqa: E402
    AGENT_LIBRARY,
    DEFAULT_AGENT_IDS,
    OPTIONAL_AGENT_IDS,
    OPTION_COLORS,
    PRESET_TOPICS,
    AgentSpec,
    MeetingConfig,
    agent_specs,
)
from meeting.graph import iter_meeting  # noqa: E402
from meeting.metrics import STATUS_LABELS  # noqa: E402
from meeting.report import build_report_facts  # noqa: E402
from meeting.store import list_runs, load_run, save_run  # noqa: E402

st.set_page_config(page_title="多智能体圆桌会议", page_icon="🗣️", layout="wide")

AGENT_IDS = DEFAULT_AGENT_IDS + OPTIONAL_AGENT_IDS


def _agent_label(agent_id: str) -> str:
    spec = AGENT_LIBRARY.get(agent_id)
    return f"{spec.name}·{spec.role}" if spec else agent_id


def _init_state() -> None:
    preset = PRESET_TOPICS[0]
    defaults = {
        "preset_idx": 0,
        "topic_text": preset["topic"],
        "context_text": preset["context"],
        "options_text": "\n".join(preset["options"]),
        "agent_ids": list(DEFAULT_AGENT_IDS),
        "rounds_slider": 8,
        "feedback_choice": "distribution",
        "temperature_slider": 0.7,
        "result": None,
        "run_log": "",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def _apply_preset() -> None:
    preset = PRESET_TOPICS[int(st.session_state["preset_idx"])]
    st.session_state["topic_text"] = preset["topic"]
    st.session_state["context_text"] = preset["context"]
    st.session_state["options_text"] = "\n".join(preset["options"])


_init_state()


def _colors_for(options: list[str]) -> list[str]:
    return [OPTION_COLORS[i % len(OPTION_COLORS)] for i in range(len(options))]


def _short_label(label: str, limit: int = 8) -> str:
    return label if len(label) <= limit else label[: limit - 1] + "…"


def _legend_html(options: list[str]) -> str:
    colors = _colors_for(options)
    parts = [
        f"<span style='color:{color};font-size:0.9rem'>●</span>"
        f"<span style='font-size:0.78rem;color:#4b5563;margin-right:10px'>{_short_label(option, 12)}</span>"
        for option, color in zip(options, colors)
    ]
    return "".join(parts)


def _pie(dist: dict, options: list[str], title: str, height: int = 240) -> alt.Chart:
    ordered = [o for o in options if o in dist] + [o for o in dist if o not in options]
    df = pd.DataFrame(
        {
            "方案": ordered,
            "支持度": [float(dist.get(o, 0.0)) for o in ordered],
        }
    )
    base = alt.Chart(df).encode(
        theta=alt.Theta("支持度:Q", stack=True),
        color=alt.Color(
            "方案:N",
            scale=alt.Scale(domain=options, range=_colors_for(options)),
            legend=None,
        ),
        tooltip=["方案:N", alt.Tooltip("支持度:Q", format=".1%")],
    )
    return (
        base.mark_arc(innerRadius=height * 0.28, outerRadius=height * 0.46, stroke="#fff")
        .properties(title=title, height=height, width=height + 60)
    )


def _consensus_chart(rounds: list[dict], threshold: float) -> alt.Chart:
    rows = []
    for item in rounds:
        rows.append(
            {
                "轮次": int(item.get("round", 0)),
                "综合共识": float(item.get("consensus", 0.0)),
                "分布共识": float(item.get("distribution_consensus", 0.0)),
                "裁判共识": float(item.get("judge_consensus", 0.0)),
            }
        )
    df = pd.DataFrame(rows)
    melted = df.melt(id_vars="轮次", var_name="指标", value_name="共识度")
    line = (
        alt.Chart(melted)
        .mark_line(point=alt.OverlayMarkDef(size=70), strokeWidth=2.4)
        .encode(
            x=alt.X("轮次:O", title="轮次（0=开场）"),
            y=alt.Y("共识度:Q", scale=alt.Scale(domain=[0, 1]), title="共识度"),
            color=alt.Color(
                "指标:N",
                scale=alt.Scale(
                    domain=["综合共识", "分布共识", "裁判共识"],
                    range=["#1f77b4", "#2ca02c", "#ff7f0e"],
                ),
            ),
            tooltip=["轮次:O", "指标:N", alt.Tooltip("共识度:Q", format=".3f")],
        )
    )
    rule = (
        alt.Chart(pd.DataFrame({"y": [threshold]}))
        .mark_rule(strokeDash=[6, 4], color="#d62728")
        .encode(y="y:Q")
    )
    return (line + rule).properties(height=320, title="共识度变化（红线=收敛阈值）")


def _movement_chart(rounds: list[dict]) -> alt.Chart:
    df = pd.DataFrame(
        [
            {"轮次": int(item.get("round", 0)), "位移": float(item.get("movement", 0.0))}
            for item in rounds
        ]
    )
    return (
        alt.Chart(df)
        .mark_bar(color="#8c8c8c", cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
        .encode(
            x=alt.X("轮次:O", title="轮次"),
            y=alt.Y("位移:Q", title="最大立场位移"),
            tooltip=["轮次:O", alt.Tooltip("位移:Q", format=".3f")],
        )
        .properties(height=200, title="每轮位移（越小越稳定）")
    )


def _persona_chart(rounds: list[dict]) -> alt.Chart | None:
    rows = []
    for item in rounds:
        for record in item.get("agents", []):
            rows.append(
                {
                    "轮次": int(item.get("round", 0)),
                    "角色": record.get("name", record.get("id")),
                    "人设一致性": float(record.get("persona_consistency", 0.0)),
                }
            )
    if not rows:
        return None
    df = pd.DataFrame(rows)
    return (
        alt.Chart(df)
        .mark_line(point=True, strokeWidth=2)
        .encode(
            x=alt.X("轮次:O", title="轮次"),
            y=alt.Y("人设一致性:Q", scale=alt.Scale(domain=[0, 1])),
            color=alt.Color("角色:N"),
            tooltip=["轮次:O", "角色:N", alt.Tooltip("人设一致性:Q", format=".2f")],
        )
        .properties(height=260, title="角色一致性（是否还像他自己）")
    )


def _support_chart(rounds: list[dict], options: list[str]) -> alt.Chart:
    rows = []
    for item in rounds:
        dist = item.get("group_distribution") or {}
        for option in options:
            rows.append(
                {
                    "轮次": int(item.get("round", 0)),
                    "方案": option,
                    "群体支持率": float(dist.get(option, 0.0)),
                }
            )
    df = pd.DataFrame(rows)
    return (
        alt.Chart(df)
        .mark_area(opacity=0.85, line=True)
        .encode(
            x=alt.X("轮次:Q", title="轮次", axis=alt.Axis(values=[0, 1, 2, 3])),
            y=alt.Y("群体支持率:Q", stack="normalize", scale=alt.Scale(domain=[0, 1])),
            color=alt.Color(
                "方案:N",
                scale=alt.Scale(domain=options, range=_colors_for(options)),
                legend=None,
            ),
            tooltip=["轮次:Q", "方案:N", alt.Tooltip("群体支持率:Q", format=".1%")],
        )
        .properties(height=260, title="方案支持率如何迁移")
    )


def _render_distributions(rounds: list[dict], state: dict) -> None:
    if not rounds:
        return
    config = MeetingConfig.from_dict(state["config"])
    options = list(config.options)
    labels = {int(item["round"]): ("开场轮" if int(item["round"]) == 0 else f"第{item['round']}轮") for item in rounds}
    picked = st.selectbox(
        "查看哪一轮的分布",
        options=[int(item["round"]) for item in rounds],
        format_func=lambda value: labels.get(value, str(value)),
    )
    record = next(item for item in rounds if int(item["round"]) == picked)
    group_dist = record.get("group_distribution") or {}
    option, prob = max(group_dist.items(), key=lambda kv: kv[1]) if group_dist else ("", 0.0)

    left, right = st.columns([1, 2])
    with left:
        st.altair_chart(_pie(group_dist, options, "群体平均占比"), use_container_width=False)
        st.markdown(_legend_html(options), unsafe_allow_html=True)
        st.metric("当前最支持方案", option, f"{prob:.0%}")
    with right:
        st.altair_chart(_support_chart(rounds, options), use_container_width=True)
        st.markdown(_legend_html(options), unsafe_allow_html=True)

    st.subheader("单个智能体的判断占比")
    # 直接用 state 里的完整 spec 重建：自定义角色不在 AGENT_LIBRARY 里，
    # 按 id 反查会 ValueError（与 graph._state_specs 同理）。
    specs = [AgentSpec.from_dict(a) for a in state["agents"]]
    columns = st.columns(min(3, len(specs)))
    for index, spec in enumerate(specs):
        turn = next(
            (t for t in record.get("turns", []) if t.get("agent") == spec.id), None
        )
        if not turn:
            continue
        with columns[index % len(columns)]:
            st.altair_chart(
                _pie(turn["distribution"], options, spec.name, height=220),
                use_container_width=False,
            )
            st.markdown(_legend_html(options), unsafe_allow_html=True)
            st.caption(
                f"立场：{turn['position']}｜置信 {turn['confidence']:.0%}｜"
                f"分布：{'、'.join(f'{k}{v:.0%}' for k, v in turn['distribution'].items())}"
            )


def _render_rounds(rounds: list[dict]) -> None:
    for record in rounds:
        round_no = int(record.get("round", 0))
        label = "开场轮" if round_no == 0 else f"第 {round_no} 轮"
        drifts = [d for d in record.get("drift", []) if d.get("label") == "drift"]
        title = (
            f"{label}｜共识 {record.get('consensus', 0):.2f}"
            f"｜{STATUS_LABELS.get(record.get('status', ''), record.get('status', ''))}"
        )
        with st.expander(title, expanded=(round_no == 0)):
            st.markdown(f"**观察员摘要**：{_md(record.get('round_summary') or '（无）')}")
            cols = st.columns(3)
            cols[0].metric("分布共识", f"{record.get('distribution_consensus', 0):.2f}")
            cols[1].metric("裁判共识", f"{record.get('judge_consensus', 0):.2f}")
            cols[2].metric("位移", f"{record.get('movement', 0):.2f}")
            if record.get("main_disagreement"):
                st.info(f"核心分歧：{record['main_disagreement']}")
            if drifts:
                st.warning(
                    "偏题提醒："
                    + "；".join(f"{d.get('name')}（{d.get('evidence', '')[:40]}）" for d in drifts)
                )
            for turn in record.get("turns", []):
                st.markdown(
                    f"**{turn['name']}**｜立场：`{turn['position']}`｜置信 {turn['confidence']:.0%}"
                )
                st.markdown(_md(turn.get("speech", "")))
                st.caption(
                    "分布："
                    + "，".join(f"{k} {v:.0%}" for k, v in turn["distribution"].items())
                    + (f"｜回应：{turn['responds_to']}" if turn.get("responds_to") else "")
                    + (f"｜让步：{turn['concession']}" if turn.get("concession") else "")
                )
            if record.get("agenda_next"):
                st.caption(f"下一轮议程：{record['agenda_next']}")


def _md(text: str) -> str:
    """避免 Streamlit 把成对的 ~ 误渲染成删除线，并清理落单的 ** 标记。"""
    text = text.replace("~", r"\~")
    if text.count("**") % 2:
        index = text.rfind("**")
        text = text[:index] + text[index + 2 :]
    return text


def _metric(label: str, value: str, sub: str = "") -> None:
    st.markdown(
        "<div style='font-size:0.78rem;color:#6b7280;margin-bottom:2px'>{}</div>"
        "<div style='font-size:1.45rem;font-weight:600;line-height:1.35'>{}</div>"
        "<div style='font-size:0.78rem;color:#9ca3af'>{}</div>".format(label, value, sub),
        unsafe_allow_html=True,
    )


def render_meeting(state: dict) -> None:
    config = MeetingConfig.from_dict(state["config"])
    rounds = state.get("rounds", [])
    facts = build_report_facts(state, config)

    st.divider()
    status = facts.get("status", "unknown")
    cols = st.columns(5)
    with cols[0]:
        _metric("会议状态", STATUS_LABELS.get(status, status))
    with cols[1]:
        _metric("综合共识", f"{facts.get('consensus', 0):.2f}")
    with cols[2]:
        _metric(
            "群体最支持方案",
            facts.get("recommended_option", "—"),
            f"平均支持率 {facts.get('recommended_probability', 0):.0%}",
        )
    with cols[3]:
        _metric("未解决异议", str(len(facts.get("unresolved", []))))
    with cols[4]:
        _metric("置信度", facts.get("confidence", "低"))

    st.caption(
        f"分布共识 {facts.get('distribution_consensus', 0):.2f}｜"
        f"裁判共识 {facts.get('judge_consensus', 0):.2f}｜"
        f"阈值 {facts.get('threshold', 0):.2f}｜"
        f"{facts.get('round_numbering', '')}"
    )

    tab_consensus, tab_dist, tab_rounds, tab_report, tab_data = st.tabs(
        ["共识与一致性", "观点占比", "逐轮记录", "最终报告", "原始数据"]
    )

    with tab_consensus:
        if rounds:
            st.altair_chart(
                _consensus_chart(rounds, facts.get("threshold", 0.78)),
                use_container_width=True,
            )
            left, right = st.columns(2)
            with left:
                st.altair_chart(_movement_chart(rounds), use_container_width=True)
            with right:
                chart = _persona_chart(rounds)
                if chart is not None:
                    st.altair_chart(chart, use_container_width=True)
        drift_rows = facts.get("drift_history", [])
        if drift_rows:
            st.subheader("偏题判定")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "轮次": item.get("round"),
                            "角色": item.get("name"),
                            "判定": item.get("label"),
                            "依据": item.get("evidence"),
                        }
                        for item in drift_rows
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        st.subheader("最终未解决异议")
        unresolved = facts.get("unresolved", [])
        if unresolved:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "角色": item.get("name") or item.get("agent"),
                            "异议": item.get("objection"),
                            "什么条件下会改变": item.get("would_change_if"),
                        }
                        for item in unresolved
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.success("没有记录到未解决异议。")

    with tab_dist:
        _render_distributions(rounds, state)

    with tab_rounds:
        _render_rounds(rounds)

    with tab_report:
        st.markdown(_md(state.get("report") or "（报告尚未生成）"))
        bundle = {
            "config": state.get("config"),
            "agents": state.get("agents"),
            "turns": state.get("turns"),
            "rounds": rounds,
            "facts": facts,
            "report": state.get("report"),
            "usage": state.get("usage"),
        }
        st.download_button(
            "下载本场 JSON",
            data=json.dumps(bundle, ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="meeting.json",
            mime="application/json",
        )
        st.download_button(
            "下载报告 Markdown",
            data=(state.get("report") or "").encode("utf-8"),
            file_name="report.md",
            mime="text/markdown",
        )

    with tab_data:
        st.json(
            {
                "facts": facts,
                "usage": state.get("usage"),
                "positions": state.get("positions"),
                "briefs": state.get("briefs"),
            }
        )


def sidebar() -> MeetingConfig | None:
    with st.sidebar:
        st.header("会议设置")
        st.selectbox(
            "预设议题",
            options=list(range(len(PRESET_TOPICS))),
            format_func=lambda i: f"{i + 1}. {PRESET_TOPICS[i]['name']}",
            key="preset_idx",
            on_change=_apply_preset,
        )
        st.text_area("议题", key="topic_text", height=80)
        st.text_area("背景", key="context_text", height=100)
        st.text_area(
            "可选方案（每行一个，至少两个）", key="options_text", height=120
        )
        st.multiselect(
            "参与角色",
            options=AGENT_IDS,
            format_func=_agent_label,
            key="agent_ids",
        )
        st.slider(
            "辩论轮数（不含开场轮）",
            1,
            20,
            key="rounds_slider",
            help="最多轮数；一旦综合共识达到阈值且连续两轮稳定，会提前结束。每轮约 4 次模型调用，轮数越大越慢。",
        )
        st.radio(
            "群体分布反馈（A/B 实验）",
            options=["distribution", "none"],
            format_func=lambda v: "显示匿名群体分布" if v == "distribution" else "不显示",
            key="feedback_choice",
            help="显示分布可能加速收敛，也可能造成从众；可用两档对比验证 JEV 式反馈的作用。",
        )
        st.slider("发言温度", 0.0, 1.0, 0.05, key="temperature_slider")

        options = [line.strip() for line in st.session_state["options_text"].splitlines() if line.strip()]
        config = MeetingConfig(
            topic=st.session_state["topic_text"].strip(),
            options=options,
            context=st.session_state["context_text"].strip(),
            max_rounds=int(st.session_state["rounds_slider"]),
            feedback=st.session_state["feedback_choice"],
            temperature=float(st.session_state["temperature_slider"]),
        )
        try:
            config.validate()
            agent_specs(st.session_state["agent_ids"], config.custom_agents)
            valid = True
        except ValueError as exc:
            st.error(str(exc))
            valid = False

        run = st.button("开始会议", type="primary", disabled=not valid, use_container_width=True)
        st.caption("同步德尔菲式轮次：同轮互不可见，跨轮只共享观察员摘要。")

        st.divider()
        st.subheader("历史运行")
        runs = list_runs(config.runs_dir)
        if runs:
            labels = {
                item["run_id"]: f"{item.get('created_at', '')[:16]}｜{item.get('topic', '')[:18]}｜{item.get('status_label', '')}"
                for item in runs
            }
            picked = st.selectbox("选择历史记录", options=list(labels), format_func=lambda k: labels[k])
            if st.button("载入历史记录", use_container_width=True):
                loaded = load_run(Path(config.runs_dir) / picked)
                rounds_data = loaded.get("metrics", [])
                last_round = rounds_data[-1] if rounds_data else {}
                st.session_state["result"] = {
                    "config": loaded.get("config", {}),
                    "agents": loaded.get("agents", []),
                    "turns": loaded.get("transcript", []),
                    "rounds": rounds_data,
                    "report": loaded.get("report", ""),
                    "usage": loaded.get("usage", {}),
                    "positions": last_round.get("positions", {}),
                    "briefs": last_round.get("briefs", {}),
                }
                st.session_state["last_saved"] = str(Path(config.runs_dir) / picked)
                st.rerun()
        else:
            st.caption("还没有历史运行。")

    if run:
        agents = list(st.session_state["agent_ids"])
        if len(agents) < 2:
            st.error("至少选择两个角色。")
            return None
        try:
            config.validate()
            agent_specs(agents, config.custom_agents)
        except ValueError as exc:
            st.error(str(exc))
            return None
        return config
    return None


def run_meeting_ui(config: MeetingConfig) -> dict | None:
    agents = list(st.session_state["agent_ids"])
    final_state: dict = {}
    log_lines: list[str] = []
    with st.status("会议进行中…", expanded=True) as status:
        placeholder = st.empty()
        try:
            for event in iter_meeting(config, agents):
                kind = event.get("type")
                if kind == "round_start":
                    label = "开场轮" if event["round"] == 0 else f"第 {event['round']} 轮"
                    log_lines.append(f"### {label}")
                    if event.get("agenda"):
                        log_lines.append(f"议程：{event['agenda']}")
                elif kind == "agent_speech":
                    turn = event["turn"]
                    log_lines.append(
                        f"**{turn['name']}**｜立场：{turn['position']}｜置信 {turn['confidence']:.0%}"
                    )
                    log_lines.append(turn["speech"][:400])
                elif kind == "round_assessed":
                    record = event["round_record"]
                    log_lines.append(
                        f"评估：综合共识 {record['consensus']:.2f}"
                        f"（分布 {record['distribution_consensus']:.2f} / 裁判 {record['judge_consensus']:.2f}）"
                        f"｜{event.get('status_label')}"
                    )
                elif kind == "warning":
                    log_lines.append(f"⚠️ {event.get('message')}")
                elif kind == "report":
                    log_lines.append("---\n报告已生成。")
                placeholder.markdown("\n\n".join(log_lines[-24:]))
                if kind == "final":
                    final_state = event.get("state", {})
            status.update(label="会议完成", state="complete", expanded=False)
        except Exception as exc:  # noqa: BLE001 - 界面要展示完整错误
            status.update(label="会议中断", state="error", expanded=True)
            st.error(f"运行失败：{exc}")
            st.exception(exc)
            return None

    if final_state:
        try:
            path = save_run(final_state, config)
            st.session_state["last_saved"] = str(path)
        except Exception as exc:  # noqa: BLE001
            st.warning(f"存档失败：{exc}")
        st.session_state["result"] = final_state
        return final_state
    return None


config = sidebar()
if config is not None:
    run_meeting_ui(config)

result = st.session_state.get("result")
if result:
    st.title("多智能体圆桌会议")
    st.caption(f"议题：{result.get('config', {}).get('topic', '')}")
    if st.session_state.get("last_saved"):
        st.caption(f"已存档：{st.session_state['last_saved']}")
    render_meeting(result)
else:
    st.title("多智能体圆桌会议")
    st.markdown(
        """
        每个角色拥有**独立的对话历史**：它只看得到自己的发言，以及观察员整理的
        他人累计摘要，看不到别人的原文。每轮结束时，观察员会更新议程、记录
        偏题与未解决异议，并给出共识判断。

        点击左侧「开始会议」跑一场；下面的指标会告诉你三件事：
        **方案占比**（谁支持什么）、**共识度变化**（有没有真的靠拢）、
        **未解决异议**（哪些没谈拢）。
        """
    )
