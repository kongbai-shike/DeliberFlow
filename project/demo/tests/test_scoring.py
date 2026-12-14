"""S1/S4 的单元测试：准则集、打分归一化、加权聚合、与共识结论的对照。"""

from __future__ import annotations

import pytest

from meeting.config import SCENARIO_TEMPLATES, MeetingConfig
from meeting.criteria import CRITERIA_SETS, criteria_catalog, get_criteria_set
from meeting.scoring import aggregate_scores, compare_with_consensus, normalize_scores

OPTIONS = ["方案A", "方案B", "方案C"]


def test_criteria_catalog_covers_all_sets():
    catalog = criteria_catalog()
    assert {item["id"] for item in catalog} == set(CRITERIA_SETS)
    for item in catalog:
        assert item["criteria"], f"{item['id']} 没有准则"
        weights = [c["normalized_weight"] for c in item["criteria"]]
        assert abs(sum(weights) - 1.0) < 1e-6, f"{item['id']} 权重没归一化"
        for criterion in item["criteria"]:
            # 准则必须可测量：有描述、有打分口径，否则不同角色会理解成不同尺度。
            assert criterion["description"].strip()
            assert criterion["scoring_hint"].strip()


def test_get_criteria_set_returns_none_for_empty_and_unknown():
    assert get_criteria_set("") is None
    assert get_criteria_set(None) is None
    assert get_criteria_set("  ") is None
    # 未知 id 不静默回退到 general：否则「没配准则」和「配了 general」报告会长得一样。
    assert get_criteria_set("nope") is None
    assert get_criteria_set("review") is CRITERIA_SETS["review"]


def test_config_accepts_and_rejects_criteria():
    MeetingConfig(topic="t", options=["a", "b"], criteria="").validate()
    MeetingConfig(topic="t", options=["a", "b"], criteria="budget").validate()
    with pytest.raises(ValueError):
        MeetingConfig(topic="t", options=["a", "b"], criteria="nope").validate()


def test_normalize_scores_fills_missing_with_middle():
    criteria = CRITERIA_SETS["review"]
    raw = {
        "方案A": {"用户价值": {"score": 5}, "实现成本": 2},
        # 方案B 完全没给：应当补中位数 3，而不是 0（0 会让漏答看起来更差）。
        "不存在的方案": {"用户价值": 1},
    }
    scores = normalize_scores(raw, criteria, OPTIONS)
    assert set(scores) == set(OPTIONS)
    assert scores["方案A"]["用户价值"] == 5.0
    assert scores["方案A"]["实现成本"] == 2.0
    assert scores["方案B"]["用户价值"] == 3.0
    assert scores["方案C"]["可回滚性"] == 3.0


def test_normalize_scores_clamps_out_of_range():
    criteria = CRITERIA_SETS["general"]
    raw = {"方案A": {"预期收益": 9, "投入成本": -3, "下行风险": "abc"}}
    scores = normalize_scores(raw, criteria, OPTIONS)
    assert scores["方案A"]["预期收益"] == 5.0
    assert scores["方案A"]["投入成本"] == 1.0
    # 非数字按"没说"处理，补中位数。
    assert scores["方案A"]["下行风险"] == 3.0


def test_aggregate_scores_weights_and_ranking():
    criteria = CRITERIA_SETS["review"]
    # 三个评估者：两人看好 A，一人看好 B，用来验证加权而不是简单多数。
    agent1 = normalize_scores(
        {"方案A": {"用户价值": 5, "实现成本": 2, "可回滚性": 5, "一致性风险": 3}}, criteria, OPTIONS
    )
    agent2 = normalize_scores(
        {"方案A": {"用户价值": 4, "实现成本": 3, "可回滚性": 4, "一致性风险": 3}}, criteria, OPTIONS
    )
    agent3 = normalize_scores(
        {"方案B": {"用户价值": 3, "实现成本": 5, "可回滚性": 5, "一致性风险": 5}}, criteria, OPTIONS
    )
    result = aggregate_scores([agent1, agent2, agent3], criteria, OPTIONS)
    assert result["ranking"][0] == result["top_option"]
    assert len(result["options"]) == len(OPTIONS)
    for row in result["options"]:
        assert 1.0 <= row["weighted_score"] <= 5.0
        assert 0.0 <= row["normalized"] <= 1.0
    # 权重最大的准则（用户价值 0.3）应当反映在加权分里。
    top = result["options"][0]
    assert top["weighted_score"] >= result["options"][-1]["weighted_score"]


def test_aggregate_scores_agreement_detects_disagreement():
    criteria = CRITERIA_SETS["general"]
    same = normalize_scores(
        {"方案A": {"预期收益": 4, "投入成本": 3, "下行风险": 2, "可执行性": 5}}, criteria, OPTIONS
    )
    # 完全一致：标准差为 0，一致性应该是满分。
    unanimous = aggregate_scores([same, same], criteria, OPTIONS)
    assert unanimous["agreement"] == 1.0
    # 极端分歧：一人全 5 一人全 1，一致性应明显下降。
    high = normalize_scores(
        {"方案A": {"预期收益": 5, "投入成本": 5, "下行风险": 5, "可执行性": 5}}, criteria, OPTIONS
    )
    low = normalize_scores(
        {"方案A": {"预期收益": 1, "投入成本": 1, "下行风险": 1, "可执行性": 1}}, criteria, OPTIONS
    )
    split = aggregate_scores([high, low], criteria, OPTIONS)
    assert split["agreement"] < unanimous["agreement"]
    assert split["mean_cell_std"] > 0
    assert split["most_divisive_criterion"]


def test_compare_with_consensus_flags_mismatch():
    criteria = CRITERIA_SETS["review"]
    agent = normalize_scores(
        {"方案B": {"用户价值": 5, "实现成本": 5, "可回滚性": 5, "一致性风险": 5}}, criteria, OPTIONS
    )
    result = aggregate_scores([agent], criteria, OPTIONS)
    aligned = compare_with_consensus(result, result["top_option"])
    assert aligned["aligned"] is True
    mismatch = compare_with_consensus(result, "方案C")
    assert mismatch["aligned"] is False
    # 不一致时必须给出可读的解释，而不是只留一个 False。
    assert "方案C" in mismatch["note"] and result["top_option"] in mismatch["note"]


def test_compare_with_consensus_handles_empty_scoring():
    note = compare_with_consensus({}, "方案A")
    assert note["aligned"] is False
    assert "未做多准则评估" in note["note"]


def test_scenarios_carry_valid_criteria_ids():
    for item in SCENARIO_TEMPLATES:
        criteria = item.get("criteria", "")
        assert criteria == "" or criteria in CRITERIA_SETS, f"{item['id']} 的准则集非法"
