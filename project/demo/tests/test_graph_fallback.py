"""回归测试：观察员解析失败时，整场会议必须能降级跑完，而不是崩溃。

背景：2026-12-09 跑 main-v4 批次时，第一场就报 KeyError: 'id'。
根因是 _observation_fallback() 构造的 agent 记录漏了 id 字段，
而 assess_node 用 record["id"] 去写 briefs/positions/convictions。
这条路径本来是"LLM 输出解析失败时的兜底"，结果兜底自己先崩了 —— 
兜底逻辑必须比主路径更结实，所以补两条测试钉住它。
"""

from __future__ import annotations

from meeting.config import agent_specs
from meeting.graph import _observation_fallback, _normalize_observation
from meeting.metrics import distributional_consensus


def _turns():
    options = ["A", "B", "C"]
    return [
        {
            "agent": "market",
            "name": "市场专家",
            "speech": "我选 A，因为份额掉得厉害。",
            "position": "A",
            "distribution": {"A": 0.6, "B": 0.3, "C": 0.1},
            "confidence": 0.7,
        },
        {
            "agent": "finance",
            "name": "财务顾问",
            "speech": "我倾向 B，A 的现金消耗撑不住。",
            "position": "B",
            "distribution": {"A": 0.2, "B": 0.6, "C": 0.2},
            "confidence": 0.6,
        },
    ]


def test_fallback_records_carry_agent_id():
    """兜底记录必须带 id，否则 assess_node 写 briefs 时会 KeyError。"""
    specs = agent_specs(["market", "finance"])
    turns = _turns()
    dist_c = distributional_consensus(
        [t["distribution"] for t in turns], ["A", "B", "C"]
    )
    observation = _observation_fallback(turns, specs, ["A", "B", "C"], dist_c)

    assert observation["agents"], "兜底记录不能为空"
    for record in observation["agents"]:
        assert record.get("id"), f"兜底记录缺 id：{record}"
    assert {r["id"] for r in observation["agents"]} == {"market", "finance"}


def test_assess_bookkeeping_tolerates_missing_id():
    """即使上游给出没有 id 的记录，记账也不能抛异常。"""
    observation = {
        "agents": [
            {"name": "市场专家", "brief": "x", "position": "A", "conviction": 0.5},
            {"id": "finance", "name": "财务顾问", "brief": "y", "position": "B", "conviction": 0.6},
        ]
    }
    briefs: dict[str, str] = {}
    positions: dict[str, str] = {}
    convictions: dict[str, float] = {}
    for record in observation.get("agents", []):
        agent_id = record.get("id")
        if not agent_id:
            continue
        briefs[agent_id] = record.get("brief", "")
        positions[agent_id] = record.get("position") or positions.get(agent_id, "")
        convictions[agent_id] = record.get("conviction", 0.5)

    assert briefs == {"finance": "y"}
    assert positions == {"finance": "B"}


def test_normalize_observation_fills_every_spec():
    """正常路径：观察员只返回部分角色时，也要补齐所有角色，不能留空。"""
    specs = agent_specs(["market", "finance", "risk"])
    turns = _turns() + [
        {
            "agent": "risk",
            "name": "风险官",
            "speech": "有条件推进 A。",
            "position": "A",
            "distribution": {"A": 0.5, "B": 0.3, "C": 0.2},
            "confidence": 0.5,
        }
    ]
    raw = {
        "round_summary": "x",
        "agents": [{"name": "市场专家", "brief": "b", "position": "A", "conviction": 0.7}],
        "consensus_judge": 0.6,
        "unresolved": [],
        "drift": [],
    }
    observation = _normalize_observation(
        raw, specs=specs, options=["A", "B", "C"], previous_briefs={}, turns=turns
    )
    ids = {r["id"] for r in observation["agents"]}
    assert ids == {"market", "finance", "risk"}
