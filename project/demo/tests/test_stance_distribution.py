"""细粒度立场分布引擎的回归测试。

这块改造要解决的是「开局伪共识」：旧口径把各角色的方案分布两两做 JS
散度再取平均，4 档位下三方完全分立也能算到 0.95，分布共识长期贴在
0.98~0.995，曲线永远「很团结」，看不出分歧。

测试盯住四件事：
1. normalize_stance_distribution 对模型的各种脏输出都要洗成合法分布；
2. 广义 JS 散度在高度分歧时显著低于阈值，完全一致时才等于 1；
3. 旧存档（没有 stance_options / agent_stances）读取零报错；
4. delphi / free_chat / vote 三种模式都能把 stance 落进发言与轮次记录。
"""

from __future__ import annotations

import json

import pytest

from meeting import graph, store
from meeting.config import AGENT_LIBRARY, MeetingConfig, default_stance_options
from meeting.metrics import (
    distributional_consensus,
    normalize_stance_distribution,
    stance_movement,
    top_stance,
)

STANCE_IDS = ["hold_price", "small_cut", "full_cut", "non_price"]
OPTIONS = ["方案A", "方案B"]

# 三个角色首轮各说各话：市场想全面降价、财务死守毛利、风控偏好非价格反击。
SPLIT_STANCES = {
    "market": {"hold_price": 0.05, "small_cut": 0.20, "full_cut": 0.60, "non_price": 0.15},
    "finance": {"hold_price": 0.65, "small_cut": 0.25, "full_cut": 0.0, "non_price": 0.10},
    "risk": {"hold_price": 0.30, "small_cut": 0.20, "full_cut": 0.05, "non_price": 0.45},
}


# ---------- 归一化纯函数 ----------


def test_floats_are_accepted_and_sum_to_one():
    dist, fallback = normalize_stance_distribution(
        {"hold_price": 0.5, "small_cut": 0.3, "full_cut": 0.2}, STANCE_IDS
    )
    assert fallback is False
    assert dist["hold_price"] == pytest.approx(0.5)
    # 缺失项补 0，总和严格为 1（四位小数）
    assert dist["non_price"] == 0.0
    assert sum(dist.values()) == pytest.approx(1.0, abs=1e-4)


def test_percentages_are_divided_by_100():
    dist, fallback = normalize_stance_distribution(
        {"hold_price": 60, "small_cut": 40}, STANCE_IDS
    )
    assert fallback is False
    assert dist["hold_price"] == pytest.approx(0.60)
    assert dist["small_cut"] == pytest.approx(0.40)


def test_unknown_keys_are_dropped():
    dist, fallback = normalize_stance_distribution(
        {"hold_price": 0.5, "whatever": 0.5}, STANCE_IDS
    )
    assert fallback is False
    assert set(dist) == set(STANCE_IDS)
    # 未知键丢弃后，剩下的唯一有效项被归一成 1.0
    assert dist["hold_price"] == pytest.approx(1.0)


def test_negative_values_are_clamped_to_zero():
    dist, fallback = normalize_stance_distribution(
        {"hold_price": -1, "small_cut": 0.5, "full_cut": 0.5}, STANCE_IDS
    )
    assert fallback is False
    assert dist["hold_price"] == 0.0
    assert dist["small_cut"] == pytest.approx(0.5)


def test_list_form_is_supported():
    dist, fallback = normalize_stance_distribution(
        [{"id": "hold_price", "weight": 0.7}, {"id": "full_cut", "weight": 0.3}],
        STANCE_IDS,
    )
    assert fallback is False
    assert dist["hold_price"] == pytest.approx(0.7)


def test_garbage_falls_back_to_previous_distribution():
    previous = {"hold_price": 0.1, "small_cut": 0.2, "full_cut": 0.6, "non_price": 0.1}
    dist, fallback = normalize_stance_distribution("模型没给结构化输出", STANCE_IDS, fallback=previous)
    assert fallback is True
    assert dist["full_cut"] == pytest.approx(0.6)


def test_first_round_falls_back_to_uniform():
    dist, fallback = normalize_stance_distribution({}, STANCE_IDS)
    assert fallback is True
    assert all(value == pytest.approx(0.25) for value in dist.values())


# ---------- 广义 JS 散度：不再饱和 ----------


def test_split_stances_are_clearly_below_threshold():
    """三人各说各话时，分布共识必须显著低于 0.78 的收敛阈值。"""
    consensus = distributional_consensus(SPLIT_STANCES.values(), STANCE_IDS)
    assert consensus < 0.78
    # 与旧口径「贴 0.98」区分开：这里要明显更有信息量
    assert consensus < 0.85
    assert 0.0 <= consensus <= 1.0


def test_identical_stances_give_one():
    same = {agent: {"hold_price": 0.0, "small_cut": 0.0, "full_cut": 1.0, "non_price": 0.0}
            for agent in ("market", "finance", "risk")}
    assert distributional_consensus(same.values(), STANCE_IDS) == pytest.approx(1.0)


def test_four_option_opposition_approaches_zero():
    """两人在四档上完全对立时，旧口径会给 0.5 左右，新口径必须更低。"""
    opposed = [
        {"hold_price": 0.9, "small_cut": 0.05, "full_cut": 0.04, "non_price": 0.01},
        {"hold_price": 0.01, "small_cut": 0.04, "full_cut": 0.05, "non_price": 0.9},
    ]
    consensus = distributional_consensus(opposed, STANCE_IDS)
    assert consensus < 0.5


def test_stance_movement_is_mean_tvd():
    previous = {"market": {"hold_price": 1.0, "small_cut": 0.0, "full_cut": 0.0, "non_price": 0.0}}
    current = {"market": {"hold_price": 0.0, "small_cut": 0.0, "full_cut": 1.0, "non_price": 0.0}}
    assert stance_movement(previous, current) == pytest.approx(1.0)
    assert stance_movement(None, current) == pytest.approx(1.0)


def test_top_stance_picks_dominant_option():
    option, weight = top_stance(SPLIT_STANCES["market"])
    assert option == "full_cut"
    assert weight == pytest.approx(0.60)


# ---------- 旧存档兼容 ----------


def test_loaded_run_without_stance_fields_gets_nulls():
    legacy = {
        "config": {"topic": "旧议题", "options": ["方案A", "方案B"]},
        "metrics": [{"round": 0, "movement": 0.42}],
        "transcript": [{"agent": "market", "speech": "旧发言"}],
    }
    out = store.normalize_loaded_run(legacy)
    assert out["stance_options"] is None
    assert out["config"]["stance_options"] is None
    assert out["metrics"][0]["agent_stances"] is None
    assert out["metrics"][0]["stance_options"] is None
    # 旧字段 movement 补成新页面读的 displacement
    assert out["metrics"][0]["displacement"] == pytest.approx(0.42)
    assert out["transcript"][0]["stance_distribution"] is None


def test_load_run_reads_legacy_directory(tmp_path):
    run_dir = tmp_path / "legacy-run"
    run_dir.mkdir()
    (run_dir / "config.json").write_text(json.dumps({"topic": "旧议题"}), encoding="utf-8")
    (run_dir / "metrics.json").write_text(json.dumps([{"round": 0}]), encoding="utf-8")
    (run_dir / "transcript.json").write_text(json.dumps([{"agent": "market"}]), encoding="utf-8")
    (run_dir / "summary.json").write_text(json.dumps({"run_id": "legacy-run"}), encoding="utf-8")

    data = store.load_run(run_dir)
    assert data["config"]["stance_options"] is None
    assert data["metrics"][0]["agent_stances"] is None
    assert data["transcript"][0]["stance_distribution"] is None


# ---------- 三种模式都要落盘 ----------


class _TurnClient:
    """按 system 里的角色名返回不同立场向量的替身发言模型。"""

    def __init__(self, stances: dict[str, dict[str, float]]):
        self.stances = stances
        self.systems: list[str] = []

    def chat_json(self, system, user, *, temperature=None, max_tokens=None):
        self.systems.append(system)
        stance: dict[str, float] = {}
        for name, vector in self.stances.items():
            if name in system:
                stance = vector
                break
        payload = {
            "speech": "本轮观点。",
            "position": "方案A",
            "distribution": {"方案A": 0.6, "方案B": 0.4},
            "stance_distribution": stance,
            "top_stance": max(stance, key=stance.get) if stance else "",
            "confidence": 0.7,
            "responds_to": "",
            "concession": "",
            "new_point": "",
            "on_topic_selfcheck": "",
            "proposal": "",
        }
        return payload, {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}


class _JudgeClient:
    def chat_json(self, system, user, *, temperature=None, max_tokens=None):
        payload = {
            "round_summary": "本轮围绕降价展开。",
            "agents": [
                {"name": "市场专家", "brief": "主张降", "position": "方案A", "conviction": 0.7},
            ],
            "consensus_judge": 0.6,
            "consensus_reason": "分歧仍在。",
            "main_disagreement": "降价的代价。",
            "agenda_next": "继续讨论",
            "drift": [],
            "unresolved": [],
            "proposals": [],
        }
        return payload, {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}


class _RoutedClient:
    """同一个替身既能当发言模型（看 system 里有角色名），也能当观察员。"""

    def __init__(self):
        self.turn_client = _TurnClient(
            {
                AGENT_LIBRARY["market"].name: SPLIT_STANCES["market"],
                AGENT_LIBRARY["finance"].name: SPLIT_STANCES["finance"],
                AGENT_LIBRARY["risk"].name: SPLIT_STANCES["risk"],
            }
        )
        self.judge_client = _JudgeClient()

    def chat_json(self, system, user, *, temperature=None, max_tokens=None):
        # 发言 system 里也会出现「观察员」三个字（提示词说明谁在读发言），
        # 所以用观察员提示词独有的身份句来分流，避免把发言当裁判调。
        if "独立观察员兼记录员" in system:
            return self.judge_client.chat_json(system, user, temperature=temperature, max_tokens=max_tokens)
        return self.turn_client.chat_json(system, user, temperature=temperature, max_tokens=max_tokens)


def _stance_options() -> list[dict[str, str]]:
    """把测试用的四个 id 包成前端/提示词要的档位结构。"""
    return [
        {"id": sid, "label": f"{sid} 完整文案", "short_label": sid, "description": ""}
        for sid in STANCE_IDS
    ]


def _config(mode: str = "delphi", max_rounds: int = 1) -> MeetingConfig:
    return MeetingConfig(
        topic="要不要跟进降价 20%",
        options=list(OPTIONS),
        mode=mode,
        max_rounds=max_rounds,
        judge_samples=1,
        stance_options=_stance_options(),
    )


@pytest.mark.parametrize("mode", ["delphi", "free_chat", "vote"])
def test_stance_lands_in_turn_record(monkeypatch, mode):
    client = _RoutedClient()
    monkeypatch.setattr(graph, "_client", lambda cfg: client)
    config = _config(mode=mode)
    state = graph.build_initial_state(config, ["market", "finance", "risk"])

    update = graph.turn_node(state)
    turns = update["turns"]
    assert len(turns) == 3
    for turn in turns:
        stance = turn["stance_distribution"]
        assert set(stance) == set(STANCE_IDS)
        assert sum(stance.values()) == pytest.approx(1.0, abs=1e-4)
        assert turn["top_stance_id"] in STANCE_IDS
        assert turn["top_stance_weight"] > 0
        assert turn["stance_parse_fallback"] is False


def test_stance_and_metrics_are_emitted_per_round(monkeypatch):
    events: list[dict] = []
    monkeypatch.setattr(graph, "_emit", lambda payload: events.append(dict(payload)))
    monkeypatch.setattr(graph, "_client", lambda cfg: _RoutedClient())

    config = _config(mode="delphi", max_rounds=2)
    state = graph.build_initial_state(config, ["market", "finance", "risk"])
    turn_update = graph.turn_node(state)
    state.update(turn_update)

    assess_update = graph.assess_node(state)
    record = assess_update["rounds"][0]

    # 轮次记录：立场快照与位移都要在
    assert record["agent_stances"]["market"]["full_cut"] == pytest.approx(0.60)
    assert record["mean_stance"]["hold_price"] == pytest.approx((0.05 + 0.65 + 0.30) / 3, abs=1e-4)
    assert record["stance_options"] == _stance_options()
    assert record["displacement"] == record["movement"] == pytest.approx(1.0)
    assert record["stance_fallback_agents"] == []
    # 分布共识走立场向量，而不是旧的高饱和方案分布
    assert record["distribution_consensus"] < 0.85

    # SSE：round_assessed 必须带扁平字段，前端双图直接读
    assessed = [e for e in events if e.get("type") == "round_assessed"][-1]
    for key in (
        "round",
        "dist_consensus",
        "judge_consensus",
        "combined_consensus",
        "displacement",
        "threshold",
        "stance_options",
        "agent_stances",
        "mean_stance",
    ):
        assert key in assessed
    assert assessed["displacement"] == pytest.approx(1.0)
    assert assessed["threshold"] == pytest.approx(config.consensus_threshold)


def test_save_run_persists_resolved_stance_options(monkeypatch, tmp_path):
    monkeypatch.setattr(graph, "_client", lambda cfg: _RoutedClient())
    config = _config(mode="delphi")
    config.runs_dir = str(tmp_path)
    state = graph.build_initial_state(config, ["market", "finance", "risk"])
    state.update(graph.turn_node(state))
    rounds = graph.assess_node(state)["rounds"]
    state["rounds"] = rounds

    target = store.save_run(state, config, run_id="stance-run")
    saved_config = json.loads((target / "config.json").read_text(encoding="utf-8"))
    assert len(saved_config["stance_options"]) == 4
    assert saved_config["stance_options"][0]["id"] == STANCE_IDS[0]

    loaded = store.load_run(target)
    assert loaded["config"]["stance_options"][0]["id"] == STANCE_IDS[0]
    assert loaded["metrics"][0]["agent_stances"]["finance"]["full_cut"] == 0.0
    assert loaded["transcript"][0]["stance_distribution"]
