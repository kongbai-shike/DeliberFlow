"""S5 决策裁定的判定规则测试。

这一层是纯函数，所以每条规则都可以直接断言"给定这组数字，必须判成这一档"。
论文里引用的判定阈值如果改了，这里应当先红。
"""

from __future__ import annotations

import pytest

from meeting.decision import (
    CRITERIA_TRUST,
    MIN_MODAL_SHARE,
    SPLIT_DIST,
    SPLIT_JUDGE,
    VERDICTS,
    build_decision,
)


def make_facts(**overrides):
    facts = {
        "recommended_option": "小幅降价5%~10%",
        "recommended_probability": 0.62,
        "consensus": 0.82,
        "threshold": 0.78,
        "distribution_consensus": 0.99,
        "judge_consensus": 0.66,
        "dissent_mass": 0.38,
        "status": "converged",
        "mode": "delphi",
        "confidence": "中",
        "rounds_held": 4,
        "unresolved": [],
        "scoring": {},
    }
    facts.update(overrides)
    return facts


def test_decide_requires_threshold_low_dissent_and_no_conditions():
    facts = make_facts(dissent_mass=0.12, unresolved=[])
    card = build_decision(facts)
    assert card["verdict"] == "decide"
    assert card["tone"] == "go"
    assert card["conditions"] == []


def test_high_consensus_with_open_conditions_is_conditional_not_decide():
    """共识过了阈值但还有「什么条件下会改变」，就不能直接判可以执行。"""
    unresolved = [{"name": "风险官", "objection": "灰度边界未定", "would_change_if": "补齐回滚与灰度边界"}]
    card = build_decision(make_facts(dissent_mass=0.10, unresolved=unresolved))
    assert card["verdict"] == "conditional"
    assert card["conditions"] == ["补齐回滚与灰度边界"]


def test_below_threshold_but_reasonable_share_is_conditional():
    card = build_decision(make_facts(consensus=0.74, recommended_probability=0.55))
    assert card["verdict"] == "conditional"
    # 差额要写进 headline，读者才知道离阈值多远
    assert "0.04" in card["headline"]


def test_conditional_headline_does_not_claim_gap_when_above_threshold():
    """共识已过阈值、只是执行条件没闭合时，不能写成「仍差 0.00」（这是自相矛盾的措辞）。"""
    unresolved = [{"name": "风险官", "objection": "边界未定", "would_change_if": "补齐灰度边界"}]
    card = build_decision(make_facts(consensus=0.93, dissent_mass=0.30, unresolved=unresolved))
    assert card["verdict"] == "conditional"
    assert "已过阈值" in card["headline"]
    assert "仍差" not in card["headline"]


def test_deadlock_is_defer_regardless_of_numbers():
    card = build_decision(make_facts(status="deadlock", consensus=0.60))
    assert card["verdict"] == "defer"
    assert "僵局" in card["headline"]


def test_no_modal_option_is_defer():
    card = build_decision(make_facts(recommended_option="", recommended_probability=0.0))
    assert card["verdict"] == "defer"


def test_modal_share_below_floor_is_defer():
    """最高支持率低于 MIN_MODAL_SHARE 说明群体根本没有倾向，不能硬凑一个结论。"""
    card = build_decision(
        make_facts(recommended_probability=MIN_MODAL_SHARE - 0.01, consensus=0.66)
    )
    assert card["verdict"] == "defer"


def test_criteria_conflict_escalates_when_criteria_are_trustworthy():
    scoring = {
        "agreement": CRITERIA_TRUST + 0.05,
        "comparison": {"aligned": False, "criteria_top_option": "维持现价", "note": "准则更看重现金流。"},
    }
    card = build_decision(make_facts(consensus=0.70, scoring=scoring))
    assert card["verdict"] == "escalate"
    assert "维持现价" in card["headline"]


def test_criteria_conflict_does_not_escalate_when_criteria_are_unreliable():
    """准则评估本身一致性差（准则有歧义），不足以推翻讨论结论。"""
    scoring = {
        "agreement": CRITERIA_TRUST - 0.1,
        "comparison": {"aligned": False, "criteria_top_option": "维持现价"},
    }
    card = build_decision(make_facts(consensus=0.70, scoring=scoring))
    assert card["verdict"] != "escalate"
    assert any("准则本身有歧义" in item for item in card["overturn"])


def test_vote_mode_never_decides():
    """投票模式没有讨论过程，只能当基线——哪怕数字很好看。"""
    card = build_decision(
        make_facts(mode="vote", status="converged", consensus=0.86, dissent_mass=0.10)
    )
    assert card["verdict"] == "baseline"
    assert "不能作为决策依据" in card["headline"]


def test_split_signal_detected_when_distribution_saturates():
    card = build_decision(
        make_facts(distribution_consensus=SPLIT_DIST + 0.01, judge_consensus=SPLIT_JUDGE - 0.05)
    )
    assert card["split_signal"] is not None
    assert "表面共识" in card["split_signal"]["note"]
    assert any("细节层面" in item for item in card["overturn"])


def test_no_split_signal_when_judge_is_high():
    card = build_decision(make_facts(distribution_consensus=0.99, judge_consensus=0.85))
    assert card["split_signal"] is None


def test_rationale_always_mentions_numbers_not_adjectives():
    card = build_decision(make_facts())
    assert card["rationale"]
    joined = " ".join(card["rationale"])
    assert "0.82" in joined or "82" in joined


def test_max_rounds_is_described_as_time_up_not_agreement():
    card = build_decision(make_facts(status="max_rounds", consensus=0.80))
    assert any("轮数上限" in item for item in card["rationale"])


def test_all_verdicts_have_label_and_tone():
    for key, meta in VERDICTS.items():
        assert meta["label"] and meta["tone"]
        assert key in ("decide", "conditional", "defer", "escalate", "baseline")


def test_decision_is_deterministic():
    """同一份事实必须算出同一张卡——这是它能写进论文的前提。"""
    facts = make_facts()
    assert build_decision(facts) == build_decision(dict(facts))


@pytest.mark.parametrize("mode", ["delphi", "free_chat", "vote"])
def test_every_mode_produces_a_card(mode):
    card = build_decision(make_facts(mode=mode))
    assert card["verdict"] in VERDICTS
    assert card["headline"]
    assert card["basis"]
