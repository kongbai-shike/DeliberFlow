from __future__ import annotations

import pytest

from meeting.config import SCENARIO_TEMPLATES, MeetingConfig, agent_specs
from meeting.strategies import (
    DEFAULT_MODE,
    STRATEGIES,
    get_strategy,
    strategy_catalog,
)

TOPIC = "是否跟进降价"
OPTIONS = ["降20%", "降5%", "不降"]


def make_config(**kwargs) -> MeetingConfig:
    base = dict(topic=TOPIC, options=OPTIONS)
    base.update(kwargs)
    return MeetingConfig(**base)


def test_catalog_covers_three_modes():
    ids = [item["id"] for item in strategy_catalog()]
    assert ids == ["delphi", "free_chat", "vote"]
    assert set(ids) == set(STRATEGIES)
    for item in strategy_catalog():
        assert item["label"]
        assert item["hint"]
        assert item["peer_visibility"] in {"summary", "verbatim", "none"}


def test_unknown_mode_falls_back_to_default():
    assert get_strategy("nonsense").id == DEFAULT_MODE
    assert get_strategy(None).id == DEFAULT_MODE


def test_config_rejects_unknown_mode():
    config = make_config(mode="roundtable")
    with pytest.raises(ValueError):
        config.validate()


def test_config_accepts_known_modes():
    for mode in STRATEGIES:
        assert make_config(mode=mode).mode == mode


@pytest.mark.parametrize("mode", ["delphi", "free_chat", "vote"])
def test_mechanism_mentions_visibility(mode):
    strategy = get_strategy(mode)
    text = strategy.mechanism()
    assert text.strip()
    if strategy.peer_visibility == "none":
        assert "看不到" in text or "没有" in text
    if strategy.peer_visibility == "verbatim":
        assert "原话" in text


def test_delphi_peers_are_summaries_only():
    strategy = get_strategy("delphi")
    specs = agent_specs(["market", "finance"])
    section = strategy.peers_section(
        spec=specs[0],
        specs=specs,
        briefs={"finance": "财务认为毛利压力大"},
        positions={"finance": "降5%"},
        convictions={"finance": 0.6},
        round_turns=[{"agent": "finance", "speech": "这段原话不应该出现"}],
    )
    assert "财务认为毛利压力大" in section
    assert "这段原话不应该出现" not in section


def test_free_chat_shows_verbatim_for_earlier_speakers():
    strategy = get_strategy("free_chat")
    specs = agent_specs(["market", "finance", "risk"])
    section = strategy.peers_section(
        spec=specs[2],
        specs=specs,
        briefs={"finance": "财务摘要"},
        positions={"finance": "降5%"},
        convictions={"finance": 0.6},
        round_turns=[{"agent": "finance", "speech": "我先说：降5%能守住毛利"}],
    )
    assert "我先说：降5%能守住毛利" in section
    assert "财务摘要" in section


def test_vote_hides_everything():
    strategy = get_strategy("vote")
    specs = agent_specs(["market", "finance"])
    section = strategy.peers_section(
        spec=specs[0],
        specs=specs,
        briefs={"finance": "不该出现"},
        positions={"finance": "降5%"},
        convictions={"finance": 0.9},
        round_turns=[{"agent": "finance", "speech": "也不该出现"}],
    )
    assert "不该出现" not in section
    assert "降5%" not in section


def test_vote_is_single_round_and_has_own_status():
    strategy = get_strategy("vote")
    config = make_config(mode="vote", consensus_threshold=0.8)
    assert strategy.single_round is True
    assert strategy.finalize_status("continue", consensus=0.81, config=config) == "converged"
    assert strategy.finalize_status("continue", consensus=0.60, config=config) == "voted"
    # 单轮跑完时 decide_status 会给出 max_rounds，投票模式要把它改写成按阈值判定的结果，
    # 否则界面上会显示"达到轮数上限"，看起来像没跑完。
    assert strategy.finalize_status("max_rounds", consensus=0.85, config=config) == "converged"
    assert strategy.finalize_status("max_rounds", consensus=0.50, config=config) == "voted"
    # 已经定下的状态（如 deadlock）不应被投票模式改写
    assert strategy.finalize_status("deadlock", consensus=0.2, config=config) == "deadlock"


def test_delphi_keeps_status_unchanged():
    strategy = get_strategy("delphi")
    config = make_config()
    assert strategy.finalize_status("continue", consensus=0.99, config=config) == "continue"


def test_scenarios_reference_valid_modes_and_agents():
    for scenario in SCENARIO_TEMPLATES:
        assert scenario["mode"] in STRATEGIES
        assert len(scenario["options"]) >= 2
        assert len(scenario["agents"]) >= 2
        # 场景里的角色必须真的存在，否则前端一键套用会直接 400
        agent_specs(scenario["agents"])
        if STRATEGIES[scenario["mode"]].single_round:
            assert scenario["max_rounds"] == 1
