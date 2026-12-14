"""S6 溯源：会议里的每一条结论/异议都必须能指回某一句原话。

为什么这层要单独钉测试：

决策卡上写着「风险官反对，因为灰度边界没定」。这句话如果是 LLM 转述的，
读者无法核实——转述本身可能失真。S6 的做法是给每一条发言一个稳定编号
（speech_id = rNN-agent），报告与决策卡都带着这个编号，前端据此跳回逐轮
记录里的原话。编号一旦错位，跳转就会落到别人的发言上，而这种错误在界面上
看起来"能用"，只有对着数据才能发现，所以在这里用纯函数断言钉死。

这里同时覆盖旧存档：speech_id 是后加的字段，2026-12-09 之前的 run 没有它，
读取时必须就地推导出同样的编号，不能因为缺字段就丢掉溯源能力。
"""

from __future__ import annotations

import pytest

from meeting.config import MeetingConfig
from meeting.decision import build_decision
from meeting.graph import build_initial_state, turn_node
from meeting.llm import merge_usage
from meeting.report import _speech_index, _speech_ref, build_report_facts

OPTIONS = ["方案A", "方案B"]


def _config(**overrides) -> MeetingConfig:
    base = {
        "topic": "测试议题",
        "options": OPTIONS,
        "max_rounds": 2,
        "mode": "delphi",
    }
    base.update(overrides)
    return MeetingConfig(**base)


def _turn(round_no: int, agent: str, name: str, speech: str, position: str) -> dict:
    return {
        "round": round_no,
        "agent": agent,
        "name": name,
        "speech": speech,
        "position": position,
        "distribution": {"方案A": 0.5, "方案B": 0.5},
        "confidence": 0.7,
    }


def _state(*, with_speech_id: bool = True) -> dict:
    """两轮、两个角色的最小会议状态。

    with_speech_id=False 用来模拟 2026-12-09 之前的旧存档（那时 graph.py
    还没写 speech_id 字段）。
    """
    turns = []
    for rnd in (0, 1):
        for agent, name, pos in (
            ("risk", "风险官", "方案A"),
            ("market", "市场专家", "方案B"),
        ):
            turn = _turn(rnd, agent, name, f"第{rnd}轮{name}的原话：支持{pos}", pos)
            if with_speech_id:
                turn["speech_id"] = f"r{rnd:02d}-{agent}"
            turns.append(turn)
    return {
        "agents": [
            {"id": "risk", "name": "风险官", "role": "风险"},
            {"id": "market", "name": "市场专家", "role": "市场"},
        ],
        "turns": turns,
        "rounds": [
            {
                "round": 1,
                "status": "converged",
                "consensus": 0.85,
                "distribution_consensus": 0.99,
                "judge_consensus": 0.75,
                "group_distribution": {"方案A": 0.6, "方案B": 0.4},
                "turns": turns[2:],
                "positions": {"risk": "方案A", "market": "方案B"},
                "convictions": {},
                "briefs": {},
                "unresolved": [
                    {
                        "agent": "market",
                        "name": "市场专家",
                        "objection": "保留方案B",
                        "would_change_if": "看到A的收益证据",
                    }
                ],
            }
        ],
        "status": "converged",
    }


class _FakeClient:
    """替身 LLM：只负责把 turn_node 要的 JSON 原样吐回来。"""

    def __init__(self, payload: dict):
        self.payload = payload
        self.calls: list[str] = []

    def chat_json(self, system, user, *, temperature=None, max_tokens=None):
        self.calls.append(user)
        return dict(self.payload), {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}


def test_turn_node_stamps_stable_speech_id(monkeypatch):
    """真实产出路径：turn_node 必须给每条发言写 rNN-agent 形式的编号。

    这是溯源的源头。如果这里没有编号，后面的报告、决策卡、前端跳转
    全部落空，所以直接在生成点断言格式，而不是只在读取端断言。
    """
    config = _config()
    state = build_initial_state(config, ["market", "finance"])
    payload = {
        "speech": "我选方案A。",
        "position": "方案A",
        "distribution": {"方案A": 0.7, "方案B": 0.3},
        "confidence": 0.8,
    }
    monkeypatch.setattr(
        "meeting.graph._client", lambda cfg: _FakeClient(payload)
    )

    update = turn_node(state)
    turns = update["turns"]

    assert len(turns) == 2
    # 开场轮 round_index=0，编号是 r00- 起（两位补零，保证字符串排序等于轮次排序）
    assert [t["speech_id"] for t in turns] == ["r00-market", "r00-finance"]
    # 编号必须唯一：同一轮里两个角色不能撞号
    assert len({t["speech_id"] for t in turns}) == 2
    # usage 仍然要正常累计，别为了加字段弄丢计费
    assert update["usage"]["total_tokens"] == 30


def test_speech_index_keys_by_round_and_agent():
    """索引以 (轮次, 角色) 为键：同一角色不同轮次必须能区分开。"""
    index = _speech_index(_state()["turns"])

    assert set(index) == {(0, "risk"), (0, "market"), (1, "risk"), (1, "market")}
    assert index[(1, "risk")]["speech_id"] == "r01-risk"
    assert index[(0, "market")]["name"] == "市场专家"
    # 全文要留在索引里，只留摘要就无法「跳回原文」
    assert "第1轮风险官的原话" in index[(1, "risk")]["speech"]


def test_speech_index_derives_id_for_legacy_turns():
    """旧存档没有 speech_id 字段，必须就地推导出与新版一致的编号。"""
    index = _speech_index(_state(with_speech_id=False)["turns"])

    assert index[(1, "risk")]["speech_id"] == "r01-risk"
    assert index[(0, "market")]["speech_id"] == "r00-market"


def test_speech_ref_prefers_exact_round_over_latest():
    """精确命中轮次时不能用"最新一轮"顶替，否则跳转会落到错的原话上。"""
    index = _speech_index(_state()["turns"])

    ref = _speech_ref(index, "risk", 0)
    assert ref["speech_id"] == "r00-risk"
    assert ref["round"] == 0

    ref = _speech_ref(index, "risk", 1)
    assert ref["speech_id"] == "r01-risk"
    assert ref["round"] == 1


def test_speech_ref_falls_back_to_latest_round():
    """异议记的是最终轮，但该角色可能没在最终轮发言——退到最近一轮。"""
    index = _speech_index(_state()["turns"])

    ref = _speech_ref(index, "market", 9)  # 不存在的轮次
    assert ref["speech_id"] == "r01-market"
    assert ref["round"] == 1


def test_speech_ref_returns_none_for_unknown_agent():
    """查不到就是查不到，不能编一个空壳引用让前端以为能跳。"""
    assert _speech_ref(_speech_index(_state()["turns"]), "ghost", 1) is None
    assert _speech_ref({}, "risk", 0) is None


def test_speech_ref_excerpt_is_truncated():
    """excerpt 只用于卡片上的一句预览，超过 120 字要截断。"""
    long_speech = "很长的发言。" * 40
    index = _speech_index([_turn(1, "risk", "风险官", long_speech, "方案A")])

    ref = _speech_ref(index, "risk", 1)
    assert len(ref["excerpt"]) == 120
    assert ref["excerpt"] == long_speech[:120]


def test_report_facts_exposes_flat_speech_index():
    """facts 里给前端的是扁平的 speech_id -> 定位信息，前端拿编号就能查。"""
    facts = build_report_facts(_state(), _config())
    index = facts["speech_index"]

    assert len(index) == 4
    assert index["r01-risk"] == {"round": 1, "agent": "risk", "name": "风险官"}


def test_unresolved_evidence_points_to_source():
    """报告里每条异议都要带原文出处，这是"结论可追溯"的核心承诺。"""
    facts = build_report_facts(_state(), _config())

    evidence = facts["unresolved"][0]["evidence"]
    assert evidence["speech_id"] == "r01-market"
    assert evidence["round"] == 1
    assert "原话" in evidence["excerpt"]


def test_legacy_state_still_yields_evidence():
    """旧存档没有 speech_id，也要能给出可跳转的出处（编号就地推导）。"""
    facts = build_report_facts(_state(with_speech_id=False), _config())

    evidence = facts["unresolved"][0]["evidence"]
    assert evidence["speech_id"] == "r01-market"
    assert evidence["round"] == 1


def test_decision_dissent_carries_trace():
    """决策卡上的异议是最终呈现层，编号与摘要必须透传到这里。"""
    facts = build_report_facts(_state(), _config())
    dissent = build_decision(facts)["dissent"]

    assert dissent, "决策卡应当列出异议"
    first = dissent[0]
    assert first["speech_id"] == "r01-market"
    assert first["round"] == 1
    assert "原话" in first["excerpt"]
    # 异议原文（objection）与出处摘要是两个字段，不能混成一个
    assert first["objection"]


@pytest.mark.parametrize("with_speech_id", [True, False])
def test_dissent_ids_resolve_to_turns_in_round_records(with_speech_id):
    """前端「跳原文」的真实契约：决策卡里的编号必须能在轮次记录的 turns 里命中。

    report.py 生成 speech_index/dissent 的编号，graph.py 把编号写进 turns，
    两边是各自拼的字符串。只要有一边改了格式，界面上点「跳原文」就会找不到
    目标——而接口层看不出来（两个字段都还在），只能靠这条交叉断言兜住。
    新存档走 turn 自带字段，旧存档两边都按 rNN-agent 就地推导，必须同样命中。
    """
    state = _state(with_speech_id=with_speech_id)
    facts = build_report_facts(state, _config())
    dissent = build_decision(facts)["dissent"]

    assert dissent, "决策卡应当列出异议"
    for row in dissent:
        located = facts["speech_index"][row["speech_id"]]
        record = next(r for r in state["rounds"] if r["round"] == located["round"])
        ids = [
            turn.get("speech_id")
            or f"r{int(turn.get('round', record['round'])):02d}-{turn.get('agent', '')}"
            for turn in record["turns"]
        ]
        assert row["speech_id"] in ids, (
            f"决策卡里的 {row['speech_id']} 在轮次 {record['round']} 的发言里找不到，"
            f"可用的编号是 {ids}"
        )


def test_dissent_tolerates_missing_evidence():
    """观察员直接给的异议可能没有 evidence，决策卡不能因此崩掉。"""
    facts = build_report_facts(_state(), _config())
    facts["unresolved"] = [
        {"name": "市场专家", "objection": "保留方案B", "would_change_if": ""},
        {"name": "风险官", "objection": "灰度未定", "evidence": "不是字典"},
    ]

    dissent = build_decision(facts)["dissent"]

    assert len(dissent) == 2
    for row in dissent:
        assert row["speech_id"] == ""
        assert row["round"] is None
        assert row["excerpt"] == ""


def test_dissent_is_capped_at_four():
    """决策卡是给人看的一页结论，异议超过 4 条就不再堆列表。"""
    facts = build_report_facts(_state(), _config())
    facts["unresolved"] = [
        {"name": f"角色{i}", "objection": f"异议{i}"} for i in range(7)
    ]

    assert len(build_decision(facts)["dissent"]) == 4


class TestTraceAppendix:
    """导出的 markdown 报告也要能反查，不能只有界面可点。

    界面跳转依赖 speech_index 和前端的 DOM，报告文件是另一条交付路径：
    论文附录、发给别人的 md 都没有前端。如果编号只活在 facts 里，
    收到文件的人就没法核对你引用的到底是哪一句。
    """

    def test_appendix_lists_each_unresolved_with_its_id(self):
        from meeting.report import trace_appendix

        facts = build_report_facts(_state(), _config())
        appendix = trace_appendix(facts)

        assert "## 异议出处（程序生成）" in appendix
        assert "`r01-market`" in appendix
        assert "第 1 轮" in appendix

    def test_appendix_is_empty_when_nothing_is_traceable(self):
        # 没有可溯源信息时不要追加空小节：报告里出现一个只有标题的
        # 「异议出处」比没有这一节更让人怀疑数据丢了。
        from meeting.report import trace_appendix

        facts = build_report_facts(_state(), _config())
        facts["unresolved"] = [{"name": "市场专家", "objection": "保留方案B"}]

        assert trace_appendix(facts) == ""

    def test_appendix_skips_malformed_evidence(self):
        from meeting.report import trace_appendix

        facts = build_report_facts(_state(), _config())
        facts["unresolved"] = [
            {"name": "风险官", "objection": "灰度未定", "evidence": "不是字典"},
            {"name": "市场专家", "objection": "保留方案B", "evidence": {"speech_id": ""}},
        ]

        assert trace_appendix(facts) == ""

    def test_appendix_truncates_long_excerpt_visually(self):
        # 摘录在 report 层已经截到 120 字；这里确认附录原样使用它，
        # 不会因为拼接而把整段发言塞进报告。
        from meeting.report import trace_appendix

        facts = build_report_facts(_state(), _config())
        appendix = trace_appendix(facts)
        for line in appendix.splitlines():
            assert len(line) < 400


def test_report_node_appends_appendix_on_llm_path(monkeypatch):
    """LLM 正常出稿时也要带出处。

    这是最容易漏的一条路径：模型写成功了，就没人再看 fallback，
    如果只在 fallback 里拼出处，线上跑的恰好是这条路径，报告里
    反而一条编号都没有。
    """
    import meeting.graph as graph

    config = _config()
    state = build_initial_state(config, ["market", "finance"])
    state["turns"] = _state()["turns"]
    state["rounds"] = [{"round": 1, "round_summary": "收敛"}]

    class _ReportClient:
        def chat(self, system, user, *, temperature=None, max_tokens=None):
            return "## 决策\n\n可以执行。", {"total_tokens": 7}

    monkeypatch.setattr("meeting.graph._client", lambda cfg: _ReportClient())

    update = graph.report_node(state)
    markdown = update["report"]

    assert "## 决策" in markdown
    assert "## 异议出处（程序生成）" in markdown
    assert "`r01-market`" in markdown
    # 追加在正文之后，不能插在开头把「决策」挤下去
    assert markdown.index("## 决策") < markdown.index("## 异议出处")


def test_report_node_appends_appendix_on_fallback_path(monkeypatch):
    """LLM 挂了走程序化报告时，出处同样要在，且只出现一次。"""
    import meeting.graph as graph

    config = _config()
    state = build_initial_state(config, ["market", "finance"])
    state["turns"] = _state()["turns"]
    state["rounds"] = [{"round": 1, "round_summary": "收敛"}]

    class _BrokenClient:
        def chat(self, system, user, *, temperature=None, max_tokens=None):
            raise graph.LLMError("模型超时")

    monkeypatch.setattr("meeting.graph._client", lambda cfg: _BrokenClient())

    update = graph.report_node(state)
    markdown = update["report"]

    assert markdown.count("## 异议出处（程序生成）") == 1
    assert "`r01-market`" in markdown
