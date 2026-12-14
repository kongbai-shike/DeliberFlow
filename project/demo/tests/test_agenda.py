"""议程模板的单测：阶段定位、轮数约束、提示词拼接、配置校验。

这些断言对应一个具体风险：议程是"提示词层面的软约束"，
一旦 stage_at 定位错位，模型会收到错阶段的硬要求（比如发散阶段收到"必须选方案"），
而这种错误不会抛异常，只会让实验数据悄悄变味。所以定位逻辑必须有测试兜底。
"""

from __future__ import annotations

import pytest

from meeting.agenda import (
    AGENDA_BRAINSTORM,
    AGENDA_NEGOTIATION,
    AGENDA_PLANS,
    AGENDA_REVIEW,
    AGENDA_SINGLE,
    DEFAULT_AGENDA,
    agenda_catalog,
    get_agenda,
    stage_block,
)
from meeting.config import SCENARIO_TEMPLATES, MeetingConfig

TOPIC = "是否跟进降价"
OPTIONS = ["降20%", "降5%", "不降"]


def make_config(**kwargs) -> MeetingConfig:
    base = dict(topic=TOPIC, options=OPTIONS)
    base.update(kwargs)
    return MeetingConfig(**base)


def test_catalog_covers_all_plans():
    ids = [item["id"] for item in agenda_catalog()]
    assert set(ids) == set(AGENDA_PLANS)
    for item in agenda_catalog():
        assert item["name"]
        assert item["total_rounds"] == sum(s["rounds"] for s in item["stages"])
        assert item["stages"]


def test_unknown_agenda_falls_back_to_default():
    assert get_agenda("nonsense").id == DEFAULT_AGENDA
    assert get_agenda(None).id == DEFAULT_AGENDA
    assert get_agenda("").id == DEFAULT_AGENDA


def test_config_accepts_empty_and_known_agendas():
    make_config().validate()  # 空字符串 = 不分阶段
    for agenda_id in AGENDA_PLANS:
        make_config(agenda=agenda_id).validate()


def test_config_rejects_unknown_agenda():
    with pytest.raises(ValueError):
        make_config(agenda="roundtable").validate()


def test_stage_at_walks_cumulative_rounds():
    # brainstorm = 发散 2 + 归类 1 + 收敛 2
    plan = AGENDA_BRAINSTORM
    assert [plan.stage_at(i).id for i in range(5)] == [
        "diverge",
        "diverge",
        "cluster",
        "converge",
        "converge",
    ]
    # 超出议程总轮数时停在最后一个阶段，而不是抛异常或回绕
    assert plan.stage_at(99).id == "converge"


def test_index_at_matches_stage_at():
    for plan in AGENDA_PLANS.values():
        for round_index in range(plan.total_rounds() + 3):
            stage = plan.stage_at(round_index)
            index = plan.index_at(round_index)
            assert plan.stages[index].id == stage.id


def test_stage_block_contains_goal_and_requirement():
    block = stage_block(AGENDA_BRAINSTORM, 0)
    assert "1/3" in block
    assert AGENDA_BRAINSTORM.stages[0].name in block
    assert AGENDA_BRAINSTORM.stages[0].goal in block
    assert "不要急着选方案" in block


def test_stage_block_switches_requirement_between_stages():
    """同一议程的不同阶段，硬要求必须不同——否则分阶段等于没分。"""
    diverge = stage_block(AGENDA_BRAINSTORM, 0)
    converge = stage_block(AGENDA_BRAINSTORM, 3)
    assert diverge != converge
    assert "必须落到选择" in converge
    assert "必须落到选择" not in diverge


def test_all_plans_have_stages_and_positive_rounds():
    for plan in AGENDA_PLANS.values():
        assert plan.stages, f"{plan.id} 没有阶段"
        for stage in plan.stages:
            assert stage.rounds >= 1
            assert stage.name and stage.goal


def test_single_plan_is_one_round():
    assert AGENDA_SINGLE.total_rounds() == 1


def test_review_plan_starts_independent():
    """设计评审第一轮必须强调独立，否则德尔菲模式的"先独立再汇总"就失效了。"""
    first = AGENDA_REVIEW.stages[0]
    assert first.id == "independent"
    assert "独立" in first.requirement


def test_negotiation_plan_ends_with_ruling():
    last = AGENDA_NEGOTIATION.stages[-1]
    assert last.id == "rule"
    assert last.rounds >= 1


def test_scenario_agenda_values_are_valid():
    for item in SCENARIO_TEMPLATES:
        agenda = item.get("agenda", "")
        assert agenda == "" or agenda in AGENDA_PLANS, item["id"]
        # 场景里声明的最大轮数必须够走完议程，否则后几个阶段永远进不去
        if agenda:
            assert item["max_rounds"] >= AGENDA_PLANS[agenda].total_rounds(), item["id"]


def test_scenario_with_stage_requiring_proposals_uses_diverging_agenda():
    """头脑风暴场景必须配发散议程，否则"头脑风暴"只是名字。"""
    brainstorm = [s for s in SCENARIO_TEMPLATES if s["id"] == "product_brainstorm"]
    assert brainstorm
    plan = AGENDA_PLANS[brainstorm[0]["agenda"]]
    assert any(stage.diverge for stage in plan.stages)
