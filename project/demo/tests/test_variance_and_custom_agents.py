"""降方差（judge_samples）与自定义角色的回归测试。

降方差这层的风险很具体：把裁判改成采样 k 次之后，
1. 均值必须真的被算进 consensus，否则等于白花钱多调了 k-1 次；
2. 单次采样失败不能毁掉整轮（原实现一次失败就整轮降级）；
3. k=1 时必须退回原来的行为，不能因为改动改变历史实验的可比性。

自定义角色的风险是 id：内置角色按 id 查 AGENT_LIBRARY，自定义角色不在库里，
任何一处仍走"按 id 反查"的路径都会直接 ValueError。
"""

from __future__ import annotations

import pytest

from meeting.config import (
    AGENT_LIBRARY,
    CUSTOM_AGENT_PREFIX,
    MAX_AGENTS,
    MeetingConfig,
    agent_specs,
    custom_agent_id,
    custom_specs,
)
from meeting.graph import _state_specs, build_initial_state

OPTIONS = ["方案A", "方案B"]


def _config(**kwargs) -> MeetingConfig:
    base = dict(topic="要不要降价", options=list(OPTIONS), max_rounds=1)
    base.update(kwargs)
    return MeetingConfig(**base)


def _turn(agent_id: str, name: str, position: str) -> dict:
    return {
        "agent": agent_id,
        "name": name,
        "speech": f"我选{position}。",
        "position": position,
        "distribution": {"方案A": 0.6, "方案B": 0.4},
        "confidence": 0.7,
        "speech_id": f"r00-{agent_id}",
    }


class _SequenceJudge:
    """替身观察员：按给定顺序依次返回不同的 consensus_judge。

    用来验证"k 次采样取均值"确实生效 —— 如果实现只是重复调了 k 次
    却仍然用第一次的值，均值断言就会失败。
    """

    def __init__(self, values: list[float], fail_at: set[int] | None = None):
        self.values = values
        self.fail_at = fail_at or set()
        self.calls = 0

    def chat_json(self, system, user, *, temperature=None, max_tokens=None):
        index = self.calls
        self.calls += 1
        if index in self.fail_at:
            from meeting.llm import LLMError

            raise LLMError(f"第 {index + 1} 次采样超时")
        value = self.values[min(index, len(self.values) - 1)]
        payload = {
            "round_summary": "本轮围绕降价展开。",
            "agents": [
                {"name": "市场专家", "brief": "主张降", "position": "方案A", "conviction": 0.7},
                {"name": "财务顾问", "brief": "反对降", "position": "方案B", "conviction": 0.6},
            ],
            "consensus_judge": value,
            "consensus_reason": "两方分歧明显。",
            "main_disagreement": "降价的代价。",
            "agenda_next": "继续讨论",
            "drift": [],
            "unresolved": [],
            "proposals": [],
        }
        return payload, {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}


def _judge_state(judge_samples: int):
    config = _config(judge_samples=judge_samples)
    state = build_initial_state(config, ["market", "finance"])
    turns = [
        _turn("market", "市场专家", "方案A"),
        _turn("finance", "财务顾问", "方案B"),
    ]
    state.update({"turns": turns, "round_index": 0})
    return config, state


def test_judge_samples_average_is_used(monkeypatch):
    """k=3 时必须用三次采样的均值，而不是第一次的读数。"""
    from meeting import graph

    config, state = _judge_state(judge_samples=3)
    judge = _SequenceJudge([0.2, 0.5, 0.8])  # 均值 0.5
    monkeypatch.setattr(graph, "_client", lambda cfg: judge)

    update = graph.assess_node(state)
    record = update["rounds"][0]

    assert judge.calls == 3, "应当采样 3 次"
    assert record["judge_consensus"] == pytest.approx(0.5, abs=1e-6)
    # 单次读数 0.2 不能被直接采用
    assert record["judge_consensus"] != pytest.approx(0.2, abs=1e-6)


def test_judge_samples_single_call_keeps_old_behavior(monkeypatch):
    """k=1 必须退回原行为，保证历史实验仍可比。"""
    from meeting import graph

    config, state = _judge_state(judge_samples=1)
    judge = _SequenceJudge([0.63])
    monkeypatch.setattr(graph, "_client", lambda cfg: judge)

    update = graph.assess_node(state)
    record = update["rounds"][0]

    assert judge.calls == 1
    assert record["judge_consensus"] == pytest.approx(0.63, abs=1e-6)


def test_partial_judge_failure_still_averages(monkeypatch):
    """中间某次采样失败，只损失一个样本，不能整轮降级。"""
    from meeting import graph

    config, state = _judge_state(judge_samples=3)
    judge = _SequenceJudge([0.2, 0.8], fail_at={1})  # 第 2 次失败
    monkeypatch.setattr(graph, "_client", lambda cfg: judge)

    update = graph.assess_node(state)
    record = update["rounds"][0]

    assert judge.calls == 3, "失败的样本也要计入调用次数"
    assert record["judge_consensus"] == pytest.approx(0.5, abs=1e-6)  # (0.2+0.8)/2
    # 部分失败不算降级：error 必须为空，否则这条会被当成坏数据剔除
    assert not record["error"]


def test_all_judge_samples_failing_falls_back(monkeypatch):
    """全部采样失败时才降级，并且记录错误信息。"""
    from meeting import graph

    config, state = _judge_state(judge_samples=2)
    judge = _SequenceJudge([0.5], fail_at={0, 1})
    monkeypatch.setattr(graph, "_client", lambda cfg: judge)

    update = graph.assess_node(state)
    record = update["rounds"][0]

    assert record.get("error")
    # 降级后仍要有可用的共识读数（用分布共识兜底）
    assert 0.0 <= record["consensus"] <= 1.0


def test_judge_samples_validated():
    """采样次数必须在 1~9 之间，越界要在校验阶段就拦下。"""
    with pytest.raises(ValueError, match="裁判采样次数"):
        _config(judge_samples=0).validate()
    with pytest.raises(ValueError, match="裁判采样次数"):
        _config(judge_samples=10).validate()


# ---------- 自定义角色 ----------


def test_custom_agent_id_is_stable_across_processes():
    """id 必须跨进程稳定。

    这里刻意不用内置 hash()：Python 的 hash() 每个进程加随机盐，
    同一个配置重启后 id 会变，存档重放和报告溯源就全断了。
    断言具体值即可锁死实现。
    """
    assert custom_agent_id("财务顾问") == custom_agent_id("财务顾问")
    assert custom_agent_id("财务顾问") != custom_agent_id("法务顾问")
    assert custom_agent_id("财务顾问").startswith(CUSTOM_AGENT_PREFIX)
    assert custom_agent_id("财务顾问") == "custom-f0d9"


def test_custom_specs_fill_id_and_color():
    """自定义角色缺 id/颜色时自动补全，人设字段原样保留。"""
    specs = custom_specs(
        [{"name": "行业老兵", "role": "二十年渠道", "persona": "老派", "mandate": "渠道", "prior": "稳"}]
    )
    assert len(specs) == 1
    spec = specs[0]
    assert spec.id.startswith(CUSTOM_AGENT_PREFIX)
    assert spec.color  # 补了调色板颜色
    assert spec.persona == "老派"  # 不替用户改写人设
    assert spec.prior == "稳"


def test_agent_specs_resolves_custom_ids():
    """内置 + 自定义混排必须都能解析出来。"""
    custom = [{"id": "custom-x", "name": "行业老兵", "role": "渠道"}]
    specs = agent_specs(["market", "finance", "custom-x"], custom)
    assert [s.id for s in specs] == ["market", "finance", "custom-x"]
    assert specs[-1].name == "行业老兵"


def test_agent_specs_rejects_unknown_id():
    """不存在的 id 要报错，而不是悄悄少一个人。"""
    with pytest.raises(ValueError, match="未知角色"):
        agent_specs(["market", "nobody"])


def test_agent_specs_caps_agent_count():
    """角色数上限必须真的生效（T-018 起上限为 MAX_AGENTS=10）。"""
    ids = list(AGENT_LIBRARY)  # 库里 5 个，用自定义补到超限
    extra_count = MAX_AGENTS - len(ids) + 1
    extra = [
        {"name": f"角色{i}", "role": "x", "id": f"custom-{i}"} for i in range(extra_count)
    ]
    with pytest.raises(ValueError, match="最多"):
        agent_specs(ids + [f"custom-{i}" for i in range(extra_count)], extra)


def test_build_initial_state_accepts_custom_agent(monkeypatch):
    """这是最关键的一条：自定义角色必须能一路走到 build_initial_state。

    原实现按 id 反查 AGENT_LIBRARY，自定义角色在这里必 ValueError，
    整场会议根本起不来。
    """
    config = _config(custom_agents=[{"name": "行业老兵", "role": "二十年渠道"}])
    state = build_initial_state(config, ["market", "custom-" + custom_agent_id("行业老兵")[7:]])
    # 上面这样拼太脆，直接用 resolve_custom_agents 拿真实 id
    custom_id = config.resolve_custom_agents()[0].id
    state = build_initial_state(config, ["market", custom_id])

    ids = [a["id"] for a in state["agents"]]
    assert ids == ["market", custom_id]
    assert state["agents"][1]["name"] == "行业老兵"


def test_state_specs_rebuilds_custom_agent_from_state():
    """回放路径：_state_specs 必须能从 state 里重建自定义角色。

    会议跑到第二轮、报告、评分都走这个函数，任何一处炸掉都会让
    自定义角色的会议在半途失败。
    """
    config = _config(custom_agents=[{"name": "行业老兵", "role": "二十年渠道"}])
    custom_id = config.resolve_custom_agents()[0].id
    state = build_initial_state(config, ["market", custom_id])

    specs = _state_specs(state)
    assert [s.id for s in specs] == ["market", custom_id]
    assert specs[1].name == "行业老兵"
    assert specs[1].role == "二十年渠道"


def test_state_specs_falls_back_for_legacy_state():
    """旧存档（agents 里没有 persona 字段）仍要能回放。"""
    state = {
        "agents": [
            {"id": "market", "name": "市场专家"},
            {"id": "finance", "name": "财务顾问"},
        ],
        "config": _config().to_dict(),
    }
    specs = _state_specs(state)
    assert [s.id for s in specs] == ["market", "finance"]
    # 回落到库里查，persona 等字段应被补齐
    assert specs[0].persona
