"""T-009：含义不明输入的拒识、疑问句原样保留，以及有效短语不被误杀。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from meeting import topic as topic_module  # noqa: E402
from meeting.prompts import TOPIC_STRUCTURED_SYSTEM, topic_structured_user  # noqa: E402
from meeting.topic import _detect_unclear_input, expand_topic_structured  # noqa: E402

from backend import main as backend_main  # noqa: E402

CLIENT = TestClient(backend_main.app)


def _full_payload(refined_topic: str = "《我的世界》与《迷你世界》在玩法生态上，哪款更值得选择？") -> dict[str, Any]:
    return {
        "refined_topic": refined_topic,
        "background": "两款沙盒游戏在玩法生态、创作自由度与社区体验上各有侧重。",
        "participants": [
            {
                "name": "沙盒玩家",
                "role": "长期体验者",
                "stance": "支持《我的世界》，看重模组生态",
                "persona": "在意机制深度与模组自由度，说话直接带实例，不听空泛宣传。",
                "mandate": "对玩法生态与长期可玩性有发言权，不替家长判断安全边界。",
            },
            {
                "name": "休闲玩家",
                "role": "轻量社交玩家",
                "stance": "支持《迷你世界》，看重上手与社交",
                "persona": "关注上手速度和朋友一起玩的体验，反感被贴低龄标签。",
                "mandate": "对新手上手与社交场景有发言权，不替硬核创作者判断生态。",
            },
            {
                "name": "生态观察者",
                "role": "内容生态长期观察者",
                "stance": "看谁能持续留住创作者与玩家",
                "persona": "习惯从创作工具、分发机制和社区活跃度看长期变化。",
                "mandate": "对生态可持续性有发言权，但不替玩家决定个人喜好。",
            },
        ],
        "key_arguments": [
            {"side": "支持 MC 派", "point": "模组与地图生态更成熟，长期可玩性由社区持续供给。"},
            {"side": "支持迷你派", "point": "上手门槛更低、内置社交更集中，新手更容易留下来。"},
        ],
        "boundaries": [
            "只比较《我的世界》与《迷你世界》，不延伸到其他沙盒游戏。",
            "基于机制与实例对比，不搞无依据拉踩。",
        ],
        "options": ["选择《我的世界》", "选择《迷你世界》", "按场景分别使用"],
        "stance_options": [
            {
                "id": "strong_mc",
                "label": "明确推荐《我的世界》",
                "short_label": "力荐 MC",
                "description": "开放生态与长期可玩性优先。",
            },
            {
                "id": "lean_mc",
                "label": "倾向《我的世界》",
                "short_label": "偏向 MC",
                "description": "创作与深度玩法选 MC。",
            },
            {
                "id": "lean_mini",
                "label": "倾向《迷你世界》",
                "short_label": "偏向迷你",
                "description": "新手与社交场景选迷你。",
            },
            {
                "id": "strong_mini",
                "label": "明确推荐《迷你世界》",
                "short_label": "力荐迷你",
                "description": "上手与社交体验优先。",
            },
        ],
    }


class _RecordingLLM:
    def __init__(self, payload: dict[str, Any], usage: dict[str, int] | None = None):
        self.payload = payload
        self.usage = usage or {
            "input_tokens": 210,
            "output_tokens": 90,
            "total_tokens": 300,
        }
        self.calls: list[dict[str, Any]] = []

    def chat_json(self, system, user, *, temperature=None, max_tokens=None):
        self.calls.append(
            {
                "system": system,
                "user": user,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        )
        return dict(self.payload), self.usage


def _forbid_llm(*args, **kwargs):
    raise AssertionError("含义不明的输入不应调用大模型")


@pytest.mark.parametrize(
    "seed",
    ["我还活着", "123456", "测试", "你好", "哈哈", "今天好累", "昨天买了瓶水", "……", "a"],
)
def test_precheck_rejects_obviously_unclear_inputs(seed):
    reason = _detect_unclear_input(seed, "")
    assert isinstance(reason, str) and "含义不明" in reason


@pytest.mark.parametrize(
    "seed",
    [
        "MC和迷你那个NB",
        "MC好玩还是迷你好玩",
        "Python 和 Rust 怎么选",
        "公司要不要花300万自建私有化大模型知识库",
        "要不要跟进降价",
        "A 和 B 哪个好",
        "这个方案值得做吗",
    ],
)
def test_precheck_never_blocks_discussion_clues_or_decision_phrases(seed):
    assert _detect_unclear_input(seed, "") is None


def test_precheck_never_blocks_when_extra_requirements_present():
    assert _detect_unclear_input("我还活着", "想聊聊人生规划与下一步方向") is None
    assert _detect_unclear_input("测试", "预算不超过 500 元") is None


def test_precheck_does_not_block_question_with_question_mark_on_state_sentence():
    # 带问号/疑问线索时交给模型语义判断，不在前置阶段一刀切。
    assert _detect_unclear_input("我还活着吗", "") is None
    assert _detect_unclear_input("今天好累，怎么办？", "") is None


def test_rejected_input_short_circuits_without_llm_or_fallback(monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("拒识路径不应调用兜底")

    monkeypatch.setattr(topic_module, "LLMClient", _forbid_llm)
    monkeypatch.setattr(topic_module, "_fallback_participants", _boom)
    monkeypatch.setattr(topic_module, "_fallback_options", _boom)

    result = expand_topic_structured("我还活着", "")

    assert result["rejected"] is True
    assert result["reject_reason"]
    assert "含义不明" in result["reject_reason"]
    assert result["degraded"] is False
    assert result["degraded_reason"] == ""
    assert result["refined_topic"] == ""
    assert result["background"] == ""
    for field in ("participants", "key_arguments", "boundaries", "options", "stance_options"):
        assert result[field] == []
    assert result["usage"] == {}


def test_llm_valid_false_is_passed_through_without_fallback(monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("模型判无效时不应调用兜底")

    monkeypatch.setattr(topic_module, "_fallback_participants", _boom)
    monkeypatch.setattr(topic_module, "_fallback_options", _boom)
    llm = _RecordingLLM(
        {
            "valid": False,
            "reject_reason": "输入内容含义不明（仅为个人状态），无法自动补全。",
        }
    )

    result = expand_topic_structured("我好困啊", "", client=llm)

    assert len(llm.calls) == 1
    assert result["rejected"] is True
    assert result["reject_reason"] == "输入内容含义不明（仅为个人状态），无法自动补全。"
    assert result["degraded"] is False
    assert result["refined_topic"] == ""
    assert result["background"] == ""
    for field in ("participants", "key_arguments", "boundaries", "options", "stance_options"):
        assert result[field] == []
    assert result["usage"]["total_tokens"] == 300


def test_llm_valid_false_without_reason_uses_default_reason():
    llm = _RecordingLLM({"valid": False})
    result = expand_topic_structured("我还活着啊", "", client=llm)
    assert result["rejected"] is True
    assert "含义不明" in result["reject_reason"]


def test_clear_question_keeps_original_question_as_refined_topic():
    seed = "MC好玩还是迷你好玩"
    llm = _RecordingLLM(_full_payload(refined_topic="MC好玩还是迷你好玩？"))

    result = expand_topic_structured(seed, "", client=llm)

    assert len(llm.calls) == 1
    assert seed in llm.calls[0]["user"]
    assert "MC好玩还是迷你好玩" in llm.calls[0]["system"]
    assert "必须直接保留用户原问句作为 refined_topic" in llm.calls[0]["system"]
    assert result["rejected"] is False
    assert result["reject_reason"] == ""
    assert result["degraded"] is False
    assert result["refined_topic"] == "MC好玩还是迷你好玩？"
    assert 3 <= len(result["participants"]) <= 5
    assert 2 <= len(result["options"]) <= 5
    assert result["options"] == ["选择《我的世界》", "选择《迷你世界》", "按场景分别使用"]


def test_comparison_phrase_without_question_mark_still_completes():
    seed = "MC和迷你那个NB"
    llm = _RecordingLLM(_full_payload())

    result = expand_topic_structured(seed, "", client=llm)

    assert len(llm.calls) == 1
    assert result["rejected"] is False
    assert result["degraded"] is False
    assert "我的世界" in result["refined_topic"]
    assert "迷你世界" in result["refined_topic"]
    assert len(result["participants"]) == 3


def test_prompt_contains_step_zero_and_original_question_rule():
    assert "第 0 步" in TOPIC_STRUCTURED_SYSTEM
    assert '"valid": false' in TOPIC_STRUCTURED_SYSTEM
    assert "我还活着" in TOPIC_STRUCTURED_SYSTEM
    assert "MC好玩还是迷你好玩" in TOPIC_STRUCTURED_SYSTEM
    assert "必须直接保留用户原问句作为 refined_topic" in TOPIC_STRUCTURED_SYSTEM
    assert "绝不能因为输入没有问号就拒识" in TOPIC_STRUCTURED_SYSTEM
    assert "第 0 步有效性校验" in topic_structured_user("我还活着")


def test_endpoint_rejects_unclear_input_http_200(monkeypatch):
    monkeypatch.setattr(topic_module, "LLMClient", _forbid_llm)

    response = CLIENT.post("/api/topic/expand", json={"raw_topic": "我还活着", "extra_requirements": ""})

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["rejected"] is True
    assert "含义不明" in data["reject_reason"]
    assert data["degraded"] is False
    assert data["refined_topic"] == ""
    assert data["background"] == ""
    for field in ("participants", "key_arguments", "boundaries", "options", "stance_options"):
        assert data[field] == []
    assert data["usage"] == {}


def test_endpoint_rejects_pure_digits_http_200(monkeypatch):
    monkeypatch.setattr(topic_module, "LLMClient", _forbid_llm)

    response = CLIENT.post("/api/topic/expand", json={"raw_topic": "123456"})

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["rejected"] is True
    assert data["participants"] == [] and data["options"] == []


def test_endpoint_accepts_clear_question_and_returns_full_structure(monkeypatch):
    llm = _RecordingLLM(_full_payload(refined_topic="MC好玩还是迷你好玩？"))
    monkeypatch.setattr(topic_module, "LLMClient", lambda *a, **k: llm)

    response = CLIENT.post(
        "/api/topic/expand",
        json={"raw_topic": "MC好玩还是迷你好玩", "extra_requirements": ""},
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["rejected"] is False
    assert data["reject_reason"] == ""
    assert data["refined_topic"] == "MC好玩还是迷你好玩？"
    assert len(data["participants"]) == 3
    assert len(data["options"]) == 3
    assert data["degraded"] is False


def test_response_schema_requires_shape_only_when_not_rejected():
    from pydantic import ValidationError

    from backend.main import TopicExpandResponse

    rejected = TopicExpandResponse.model_validate(
        {
            "refined_topic": "",
            "background": "",
            "participants": [],
            "key_arguments": [],
            "boundaries": [],
            "options": [],
            "stance_options": [],
            "rejected": True,
            "reject_reason": "含义不明",
        }
    )
    assert rejected.rejected is True and rejected.participants == []

    with pytest.raises(ValidationError):
        TopicExpandResponse.model_validate(
            {
                "refined_topic": "要不要降价",
                "background": "",
                "participants": [],
                "key_arguments": [],
                "boundaries": [],
                "options": [],
                "stance_options": [],
                "rejected": False,
            }
        )
