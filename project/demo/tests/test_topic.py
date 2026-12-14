"""议题延申（meeting/topic.py）的回归测试。

这层最容易出的问题是"模型输出不合规但程序照单全收"：
选项只有一个、选项重复、角色全员同名、角色一个都没给。
这些情况如果漏过去，会议要么开不起来（配置校验失败），
要么开起来但所有人立场一样（结论没有信息量）。
所以这里全部用替身 LLM 把坏输入钉死。
"""

from __future__ import annotations

import pytest

from meeting.topic import (
    MAX_AGENTS,
    MAX_OPTION_LEN,
    MIN_AGENTS,
    _clean_agents,
    _clean_options,
    expand_topic,
    normalize_expansion,
)


class _FakeLLM:
    """替身 LLM：吐回固定 JSON，并记录被调用过几次。"""

    def __init__(self, payload, *, error: Exception | None = None):
        self.payload = payload
        self.error = error
        self.calls = 0

    def chat_json(self, system, user, *, temperature=None, max_tokens=None):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return dict(self.payload), {"input_tokens": 100, "output_tokens": 50, "total_tokens": 150}


def test_clean_options_dedupes_and_keeps_order():
    """重复选项必须去掉，且保留模型给出的先后顺序（第一个通常是主推方案）。"""
    assert _clean_options(["降 20%", "降 20%", "", "  维持现状  "]) == ["降 20%", "维持现状"]


def test_clean_options_truncates_runaway_option():
    """超长"选项"其实是句子，必须截断，否则前端选项按钮会被撑破。"""
    long_text = "把价格降到比竞品低百分之二十，同时追加三千万市场费用，并重签全部经销商合同，另外再补贴三个月"
    assert len(long_text) > MAX_OPTION_LEN  # 前提：确实超长
    (only,) = _clean_options([long_text])
    assert len(only) <= MAX_OPTION_LEN + 1  # +1 是省略号
    assert only.endswith("…")


def test_clean_options_ignores_non_list():
    """模型偶尔会返回字符串而不是数组，不能把它按字符拆成选项。"""
    assert _clean_options("降价") == []
    assert _clean_options(None) == []


def test_clean_agents_drops_duplicate_names():
    """重名角色必须丢弃后者：角色名是提示词里的身份标识，重名会让观察员混淆。"""
    agents = _clean_agents(
        [
            {"name": "渠道总监", "role": "渠道"},
            {"name": "渠道总监", "role": "重复的那个"},
            {"name": "财务", "role": "成本"},
        ]
    )
    assert [a["name"] for a in agents] == ["渠道总监", "财务"]
    assert agents[0]["role"] == "渠道"


def test_normalize_fills_missing_options():
    """模型只给一个选项时，补一个对照项，保证会议能投票。"""
    result = normalize_expansion({"topic": "要不要降价", "options": ["降价"]}, "种子")
    assert len(result["options"]) >= 2
    assert result["options"][0] == "降价"


def test_normalize_pads_agents_to_minimum():
    """角色不足时用兜底角色补足，但已给出的角色必须保留在前。"""
    result = normalize_expansion(
        {"agents": [{"name": "渠道总监", "role": "渠道"}]}, "种子"
    )
    assert len(result["agents"]) == MIN_AGENTS
    assert result["agents"][0]["name"] == "渠道总监"


def test_normalize_caps_agent_count():
    """角色太多会顶爆观察员的输出上限，必须截断。"""
    many = [{"name": f"角色{i}", "role": "x"} for i in range(12)]
    result = normalize_expansion({"agents": many}, "种子")
    assert len(result["agents"]) == MAX_AGENTS


def test_normalize_keeps_seed_as_topic_when_model_omits_it():
    """模型漏了 topic 时，用用户的种子顶上，而不是给出空议题。"""
    result = normalize_expansion({"options": ["A", "B"]}, "要不要把工厂搬到东南亚")
    assert result["topic"] == "要不要把工厂搬到东南亚"


def test_expand_topic_returns_model_output(monkeypatch):
    """正常路径：模型输出经清洗后原样可用。"""
    payload = {
        "topic": "是否在三甲医院试点 AI 分诊？",
        "context": "门诊量年增 12%，导诊台人力已到瓶颈。",
        "options": ["全面试点", "单科室试点", "暂不推进"],
        "agents": [
            {"name": "信息科主任", "role": "系统集成", "persona": "p1", "mandate": "m1", "prior": "稳"},
            {"name": "门诊部主任", "role": "一线效率", "persona": "p2", "mandate": "m2", "prior": "推"},
            {"name": "医务处", "role": "医疗质量", "persona": "p3", "mandate": "m3", "prior": "慎"},
        ],
    }
    fake = _FakeLLM(payload)
    result = expand_topic("医院要不要上 AI 分诊", client=fake)

    assert fake.calls == 1
    assert result["topic"] == payload["topic"]
    assert result["options"] == payload["options"]
    assert [a["name"] for a in result["agents"]] == ["信息科主任", "门诊部主任", "医务处"]
    assert result["degraded"] is False
    assert result["usage"]["total_tokens"] == 150


def test_expand_topic_degrades_when_llm_fails():
    """LLM 挂了不能把用户挡在门外：降级成兜底配置，并标记 degraded。"""
    from meeting.llm import LLMError

    fake = _FakeLLM({}, error=LLMError("接口 500"))
    result = expand_topic("要不要裁员 10%", client=fake)

    assert result["degraded"] is True
    assert "接口 500" in result["degraded_reason"]
    # 种子仍是最起码的议题，选项和角色由兜底补齐
    assert result["topic"] == "要不要裁员 10%"
    assert len(result["options"]) >= 2
    assert len(result["agents"]) >= MIN_AGENTS


def test_expand_topic_rejects_blank_seed():
    """空种子没有任何可延申的内容，直接报错而不是烧一次调用。"""
    fake = _FakeLLM({})
    with pytest.raises(ValueError, match="议题不能为空"):
        expand_topic("   ", client=fake)
    assert fake.calls == 0
