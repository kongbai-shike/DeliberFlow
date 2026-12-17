"""论题微调结果（key_arguments / boundaries / stance）接入决策引擎的测试。

覆盖四层：
1. MeetingConfig 新增字段可默认、可序列化往返；
2. MeetingRequest 接收微调字段，custom_agents 的 stance 映射为 AgentSpec.prior；
3. build_initial_state 把 fields 原样写入 state（含自定义角色）；
4. turn_node 调用提示词时真的把边界与核心论点带进去（不只是「存起来了」）。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from meeting import prompts  # noqa: E402
from meeting.config import MeetingConfig, agent_specs  # noqa: E402
from meeting.graph import build_initial_state, turn_node  # noqa: E402
from meeting.graph import _state_specs  # noqa: E402

from backend.main import MeetingRequest, _config_from_request  # noqa: E402

KEY_ARGUMENTS = [
    {"side": "支持收缩", "point": "现金流只够 9 个月，不收缩就可能在明年断档。"},
    {"side": "反对方", "point": "关店违约金与补偿可能被低估，核心商圈客流会被同城分流。"},
]
BOUNDARIES = [
    "只讨论直营门店收缩，不讨论加盟体系转让",
    "预算上限 2000 万元，6 个月内完成",
]


def _calibrated_config() -> MeetingConfig:
    return MeetingConfig(
        topic="是否把线下门店从 40 家收缩到 22 家？",
        options=["收缩到 22 家", "维持 40 家"],
        key_arguments=[dict(item) for item in KEY_ARGUMENTS],
        boundaries=list(BOUNDARIES),
    )


def test_meeting_config_accepts_and_roundtrips_calibration_fields():
    config = _calibrated_config()
    config.validate()

    assert config.key_arguments == KEY_ARGUMENTS
    assert config.boundaries == BOUNDARIES

    restored = MeetingConfig.from_dict(config.to_dict())
    assert restored.key_arguments == KEY_ARGUMENTS
    assert restored.boundaries == BOUNDARIES

    blank = MeetingConfig(topic="t", options=["A", "B"])
    assert blank.key_arguments == []
    assert blank.boundaries == []


def test_custom_agent_stance_maps_to_prior_and_request_carries_calibration():
    """前端微调后的 participants.stance 必须能直接当 AgentSpec.prior 用。"""
    request = MeetingRequest(
        topic="是否把线下门店从 40 家收缩到 22 家？",
        options=["收缩到 22 家", "维持 40 家"],
        agent_ids=["custom-name:门店督导", "finance"],
        custom_agents=[
            {
                "name": "门店督导",
                "role": "一线门店执行",
                "stance": "反对一刀切关店，要求先试点 3 家",
                "persona": "常年在门店巡店，只看执行成本。",
                "mandate": "评估关店执行与员工安置。",
            }
        ],
        key_arguments=[dict(item) for item in KEY_ARGUMENTS],
        boundaries=list(BOUNDARIES),
    )
    config = _config_from_request(request)

    assert config.key_arguments == KEY_ARGUMENTS
    assert config.boundaries == BOUNDARIES

    specs = agent_specs(list(request.agent_ids), config.custom_agents)
    coach = next(spec for spec in specs if spec.name == "门店督导")
    assert coach.id.startswith("custom-")
    assert coach.prior == "反对一刀切关店，要求先试点 3 家"

    # stance 优先于旧字段 prior；只给 prior 时要继续兼容。
    config.validate()
    preferred = MeetingConfig(
        topic="t",
        options=["A", "B"],
        custom_agents=[
            {"name": "新角色", "role": "r", "stance": "新立场", "prior": "旧立场"}
        ],
    )
    legacy = MeetingConfig(
        topic="t",
        options=["A", "B"],
        custom_agents=[{"name": "旧角色", "role": "r", "prior": "旧立场"}],
    )
    assert preferred.resolve_custom_agents()[0].prior == "新立场"
    assert legacy.resolve_custom_agents()[0].prior == "旧立场"


def test_meeting_request_defaults_keep_calibration_optional():
    """老前端不传新字段时，默认必须为空，不阻断原有建会流程。"""
    request = MeetingRequest(
        topic="t", options=["A", "B"], agent_ids=["market", "finance"]
    )

    assert request.key_arguments == []
    assert request.boundaries == []
    config = _config_from_request(request)
    assert config.key_arguments == []
    assert config.boundaries == []


def test_build_initial_state_writes_calibration_and_stance():
    request = MeetingRequest(
        topic="是否把线下门店从 40 家收缩到 22 家？",
        options=["收缩到 22 家", "维持 40 家"],
        agent_ids=["custom-name:门店督导", "finance"],
        custom_agents=[
            {
                "name": "门店督导",
                "role": "一线门店执行",
                "stance": "反对一刀切关店，要求先试点 3 家",
                "persona": "只看执行成本。",
                "mandate": "评估关店执行与员工安置。",
            }
        ],
        key_arguments=[dict(item) for item in KEY_ARGUMENTS],
        boundaries=list(BOUNDARIES),
    )
    config = _config_from_request(request)

    state = build_initial_state(config, list(request.agent_ids))

    assert state["config"]["key_arguments"] == KEY_ARGUMENTS
    assert state["config"]["boundaries"] == BOUNDARIES
    custom = next(a for a in state["agents"] if a["name"] == "门店督导")
    assert custom["prior"] == "反对一刀切关店，要求先试点 3 家"
    # 从 state 重建角色时字段不能丢（自定义角色不在内置库里）。
    rebuilt = next(spec for spec in _state_specs(state) if spec.name == "门店督导")
    assert rebuilt.prior == "反对一刀切关店，要求先试点 3 家"


def test_prompt_functions_inject_boundaries_and_key_arguments():
    specs = agent_specs(["market", "finance"])
    spec = specs[0]

    system_prompt = prompts.agent_system(
        spec,
        ["收缩到 22 家", "维持 40 家"],
        key_arguments=KEY_ARGUMENTS,
        boundaries=BOUNDARIES,
    )
    assert "【用户校准的讨论约束（优先于你个人想延伸的话题）】" in system_prompt
    assert "讨论边界是硬约束" in system_prompt
    # 具体边界/焦点内容由用户消息承载，系统提示词负责纪律。
    assert "只讨论直营门店收缩，不讨论加盟体系转让" not in system_prompt

    user_prompt = prompts.agent_user(
        spec=spec,
        specs=specs,
        topic="是否把线下门店从 40 家收缩到 22 家？",
        context="",
        options=["收缩到 22 家", "维持 40 家"],
        round_index=1,
        agenda="",
        briefs={},
        positions={},
        convictions={},
        own_history=[],
        main_disagreement="",
        group_distribution=None,
        feedback="none",
        key_arguments=KEY_ARGUMENTS,
        boundaries=BOUNDARIES,
    )
    assert "【讨论边界（用户设定，必须遵守）】" in user_prompt
    assert "【支持收缩】现金流只够 9 个月，不收缩就可能在明年断档。" in user_prompt

    analyst_prompt = prompts.analyst_user(
        topic="是否把线下门店从 40 家收缩到 22 家？",
        options=["收缩到 22 家", "维持 40 家"],
        context="",
        prior_summary="",
        round_index=1,
        speeches=[],
        prior_unresolved=[],
        key_arguments=KEY_ARGUMENTS,
        boundaries=BOUNDARIES,
    )
    assert "【讨论边界（用户设定，必须遵守）】" in analyst_prompt
    assert "预算上限 2000 万元，6 个月内完成" in analyst_prompt

    # 老调用（不传新字段）生成的提示词不出现校准段，保持向后兼容。
    legacy_system = prompts.agent_system(spec, ["A", "B"])
    assert "【用户校准的讨论约束" not in legacy_system


class _RecordingLLM:
    """记录 graph 实际传给模型的系统/用户提示词，不碰网络。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def chat_json(self, system, user, *, temperature=None, max_tokens=None):
        self.calls.append((system, user))
        return (
            {
                "speech": "我先给判断：现金流只够 9 个月，必须先止血。",
                "position": "收缩到 22 家",
                "distribution": {"收缩到 22 家": 1.0, "维持 40 家": 0.0},
                "confidence": 0.8,
            },
            {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
        )


def test_turn_node_passes_calibration_into_model_prompts(monkeypatch):
    config = _calibrated_config()
    state = build_initial_state(config, ["market", "finance"])
    recorder = _RecordingLLM()
    monkeypatch.setattr("meeting.graph._client", lambda cfg: recorder)

    turn_node(state)

    assert len(recorder.calls) == 2
    for system, user in recorder.calls:
        assert "【用户校准的讨论约束（优先于你个人想延伸的话题）】" in system
        assert "讨论边界是硬约束" in system
        assert "【讨论边界（用户设定，必须遵守）】" in user
        assert "只讨论直营门店收缩，不讨论加盟体系转让" in user
        assert "【核心论点与争议焦点（用户校准，必须围绕）】" in user
        assert "【反对方】关店违约金与补偿可能被低估" in user
