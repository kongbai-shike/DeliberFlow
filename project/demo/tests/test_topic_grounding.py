"""T-008：论题补全不编造前提，以及对比型议题的确定性兜底。"""

from __future__ import annotations

from meeting.prompts import TOPIC_STRUCTURED_SYSTEM, topic_structured_user
from meeting.topic import (
    _comparison_choices,
    _fallback_options,
    expand_topic_structured,
    normalize_structured_expansion,
)


class _RecordingLLM:
    def __init__(self, payload):
        self.payload = payload
        self.calls: list[dict] = []

    def chat_json(self, system, user, *, temperature=None, max_tokens=None):
        self.calls.append(
            {
                "system": system,
                "user": user,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        )
        return dict(self.payload), {
            "input_tokens": 100,
            "output_tokens": 50,
            "total_tokens": 150,
        }


def test_prompt_forbids_fabricated_premises_and_digits():
    """系统提示词必须明确：只有用户写出过的数字/前提才能进论题与边界。"""
    assert "对抗式会议设计顾问" in TOPIC_STRUCTURED_SYSTEM
    assert "原始议题与补充要求是唯一的事实来源" in TOPIC_STRUCTURED_SYSTEM
    assert "绝不允许自行编造" in TOPIC_STRUCTURED_SYSTEM
    assert "《我的世界（MC）》" in TOPIC_STRUCTURED_SYSTEM
    assert "《迷你世界》" in TOPIC_STRUCTURED_SYSTEM
    assert "不强制硬塞「维持现状/不行动」" in TOPIC_STRUCTURED_SYSTEM
    # 旧版里诱导模型编造数字的示例不能再留在提示词里。
    assert "获客成本 180 元" not in TOPIC_STRUCTURED_SYSTEM
    assert "从 40 家收缩到 22 家" not in TOPIC_STRUCTURED_SYSTEM


def test_prompt_user_includes_omitted_requirements_and_seed():
    text = topic_structured_user("MC和迷你那个NB", extra_requirements="")
    assert "MC和迷你那个NB" in text
    assert "（无）" in text
    assert "不凭空添加前提与数字" in text


def test_comparison_choices_handles_slang_and_plain_names():
    assert _comparison_choices("MC和迷你那个NB") == ["MC", "迷你"]
    assert _comparison_choices("和平精英和王者荣耀哪个好玩") == ["和平精英", "王者荣耀"]
    assert _comparison_choices("Python 和 Rust 怎么选") == ["Python", "Rust"]
    assert _comparison_choices("《我的世界》和《迷你世界》哪个更好玩") == ["我的世界", "迷你世界"]
    assert _comparison_choices("要不要降价") == []


def test_fallback_options_for_comparison_do_not_force_status_quo():
    assert _fallback_options("MC和迷你那个NB") == [
        "选择「MC」",
        "选择「迷你」",
        "按场景分别使用",
    ]
    assert _fallback_options("要不要降价") == ["推进", "维持现状"]


def test_normalize_uses_comparison_fallback_when_model_omits_options():
    """对比题模型漏了 options 时，兜底应是 A/B，而不是「推进 / 维持现状」。"""
    result = normalize_structured_expansion(
        {
            "refined_topic": "《我的世界（MC）》与《迷你世界》在玩法生态与社区体验上，哪款更值得选择？",
            "background": "两款沙盒游戏在玩法机制与创作生态上各有侧重。",
            "participants": [
                {"name": "沙盒玩家", "role": "体验者", "stance": "支持 MC"},
                {"name": "模组创作者", "role": "内容生产者", "stance": "支持迷你"},
                {"name": "生态观察者", "role": "长期观察", "stance": "看谁能留住创作者"},
            ],
            "key_arguments": [
                {"side": "支持 MC 派", "point": "模组与红石生态更成熟，长期可玩性更强。"},
                {"side": "支持迷你派", "point": "上手门槛更低，社交与创作工具更集中。"},
            ],
            "boundaries": ["基于机制与实例对比，不搞无依据拉踩"],
            "options": [],
            "stance_options": [],
        },
        "MC和迷你那个NB",
    )
    assert result["options"] == ["选择「MC」", "选择「迷你」"]
    # 用户没给数字，兜底里也不能出现虚构数字。
    assert not any(ch.isdigit() for ch in " ".join(result["boundaries"]))


def test_user_constraint_is_preserved_without_inventing_numbers():
    """用户写出过的数字约束必须保留；没有写出的不能出现在兜底里。"""
    with_constraint = normalize_structured_expansion(
        {
            "refined_topic": "在预算不超过 5000 元、两个月内交付的前提下，是否采购现成方案？",
            "participants": [],
            "options": [],
            "key_arguments": [],
            "boundaries": [],
        },
        "要不要采购现成方案",
        extra_requirements="预算不超过 5000 元，两个月内交付",
    )
    assert any("预算不超过 5000 元，两个月内交付" in item for item in with_constraint["boundaries"])

    without_constraint = normalize_structured_expansion(
        {
            "refined_topic": "要不要采购现成方案替代自研？",
            "participants": [],
            "options": [],
            "key_arguments": [],
            "boundaries": [],
        },
        "要不要采购现成方案替代自研",
    )
    assert not any(ch.isdigit() for ch in " ".join(without_constraint["boundaries"]))


def test_expand_topic_structured_passes_grounded_prompt_for_comparison_seed():
    llm = _RecordingLLM(
        {
            "refined_topic": "《我的世界（MC）》与《迷你世界》在玩法生态与社区体验上，哪款更值得选择？",
            "background": "两款沙盒游戏在玩法机制与创作生态上各有侧重。",
            "participants": [
                {"name": "沙盒玩家", "role": "体验者", "stance": "支持 MC"},
                {"name": "模组创作者", "role": "内容生产者", "stance": "支持迷你"},
                {"name": "生态观察者", "role": "长期观察", "stance": "看谁能留住创作者"},
            ],
            "key_arguments": [
                {"side": "支持 MC 派", "point": "模组与红石生态更成熟，长期可玩性更强。"},
                {"side": "支持迷你派", "point": "上手门槛更低，社交与创作工具更集中。"},
            ],
            "boundaries": ["基于机制与实例对比，不搞无依据拉踩"],
            "options": ["选择 MC", "选择迷你", "按场景分别使用"],
            "stance_options": [],
        }
    )
    result = expand_topic_structured("MC和迷你那个NB", client=llm)

    assert llm.calls and llm.calls[0]["max_tokens"] == 4500
    assert "MC和迷你那个NB" in llm.calls[0]["user"]
    assert "不捏造任何前提" in llm.calls[0]["system"]
    assert result["degraded"] is False
    assert "我的世界" in result["refined_topic"]
    assert "迷你世界" in result["refined_topic"]
    assert result["options"] == ["选择 MC", "选择迷你", "按场景分别使用"]
