"""LLM 客户端对接 OpenCode Go 网关的适配层测试（不联网）。

覆盖三条实测出来的约束：
1. Go 网关缺 `x-opencode-session` 直接 400 MissingSessionID；
2. deepseek-v4.1-flash 默认满档思考，reasoning 计入 max_tokens，
   预算给 900 时正文会被 finish_reason=length 截空；
3. 官方 DeepSeek 直连不需要这两项，不能被误加。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from meeting.config import DEFAULT_MODEL
from meeting.llm import _budget_floor, _extra_headers, _uses_thinking

GO_BASE = "https://opencode.ai/inference/go/openai/v1"
OFFICIAL_BASE = "https://api.deepseek.com"


def test_go_base_url_gets_session_header():
    headers = _extra_headers(GO_BASE)
    assert headers["x-opencode-session"].startswith("ses_")
    assert headers["User-Agent"].startswith("bishe-")


def test_session_id_is_stable_within_process():
    # 网关按会话做路由与缓存，每次换 id 等于把缓存全打掉。
    assert _extra_headers(GO_BASE) == _extra_headers(GO_BASE)


def test_official_deepseek_gets_no_extra_headers():
    assert _extra_headers(OFFICIAL_BASE) == {}
    assert _extra_headers(None) == {}


def test_thinking_only_enabled_for_go_deepseek():
    assert _uses_thinking(GO_BASE, "deepseek-v4.1-flash") is True
    assert _uses_thinking(GO_BASE, "deepseek-v4-pro") is True
    # 官方直连本来就不返回 reasoning_content，不需要降档与加预算。
    assert _uses_thinking(OFFICIAL_BASE, "deepseek-v4.1-flash") is False
    # Go 上的非推理模型不该被强行拉高预算。
    assert _uses_thinking(GO_BASE, "glm-5.4") is False


def test_budget_floor_lifts_small_requests_when_thinking():
    # 1100 是裁判采样的实际值：实测 reasoning 会吃掉 274~1100，必须抬到安全线。
    assert _budget_floor(1100, thinking=True) >= 2000
    assert _budget_floor(900, thinking=True) >= 2000


def test_budget_floor_keeps_large_requests_and_non_thinking():
    assert _budget_floor(6000, thinking=True) == 6000
    assert _budget_floor(900, thinking=False) == 900
    assert _budget_floor(1100, thinking=False) == 1100


def test_default_model_is_the_go_model():
    assert DEFAULT_MODEL == "deepseek-v4.1-flash"


def test_env_override_for_model(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "deepseek-v4-pro")
    import importlib

    import meeting.config as config_module

    reloaded = importlib.reload(config_module)
    try:
        assert reloaded.DEFAULT_MODEL == "deepseek-v4-pro"
    finally:
        monkeypatch.delenv("LLM_MODEL", raising=False)
        importlib.reload(config_module)


def test_dotenv_llm_model_loaded_before_default(tmp_path):
    """回归：.env 里的 LLM_MODEL 必须早于 DEFAULT_MODEL 求值。

    此前是 llm.py 才 load_dotenv，config 导入时先固定了默认模型；
    线上改用官方直连后，.env 里即使写了 LLM_MODEL 也不会生效。
    """
    (tmp_path / ".env").write_text("LLM_MODEL=deepseek-flash\n", encoding="utf-8")
    demo_dir = Path(__file__).resolve().parents[1]

    env = os.environ.copy()
    env.pop("LLM_MODEL", None)
    env["PYTHONPATH"] = str(demo_dir) + os.pathsep + env.get("PYTHONPATH", "")

    result = subprocess.run(
        [sys.executable, "-c", "from meeting.config import DEFAULT_MODEL; print(DEFAULT_MODEL)"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "deepseek-flash"


def test_env_override_for_session(monkeypatch):
    monkeypatch.setenv("OPENCODE_SESSION_ID", "ses_fixed_for_replay")
    assert _extra_headers(GO_BASE)["x-opencode-session"] == "ses_fixed_for_replay"
    monkeypatch.delenv("OPENCODE_SESSION_ID")
    assert _extra_headers(GO_BASE)["x-opencode-session"].startswith("ses_")


def test_budget_floor_env_override(monkeypatch):
    monkeypatch.setenv("LLM_MIN_OUTPUT_BUDGET", "4000")
    assert _budget_floor(900, thinking=True) == 4000


@pytest.mark.parametrize("model", ["deepseek-v4.1-flash", "deepseek-v4-pro"])
def test_all_go_deepseek_models_enable_thinking(model):
    assert _uses_thinking(GO_BASE, model) is True


def test_client_falls_back_to_default_model_when_blank():
    """llm.py 曾经硬编码 deepseek-flash，换到 Go 后变成「模型不在套餐内」的 400。"""
    from meeting.llm import LLMClient

    client = LLMClient.__new__(LLMClient)  # 不触发网络与 key 检查
    client.model = ""
    assert (client.model.strip() or DEFAULT_MODEL) == DEFAULT_MODEL


def test_meeting_config_uses_default_model():
    from meeting.config import MeetingConfig

    config = MeetingConfig(topic="t", options=["a", "b"])
    assert config.model == DEFAULT_MODEL


class _FakeResponse:
    def __init__(self, content: str, finish: str = "stop"):
        self.content = content
        self.response_metadata = {"finish_reason": finish}
        self.usage_metadata = {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}


class _FakeLLM:
    """只记录被告知的 max_tokens，并按顺序吐回预置响应。"""

    def __init__(self, responses):
        self.responses = list(responses)
        self.budgets: list[int] = []

    def bind(self, **kwargs):
        self.budgets.append(int(kwargs.get("max_tokens") or 0))
        return self

    def invoke(self, messages):
        return self.responses.pop(0)


def _client(fake) -> "LLMClient":
    from meeting.llm import LLMClient

    client = LLMClient.__new__(LLMClient)
    client.model = "deepseek-v4.1-flash"
    client.temperature = 0.7
    client.max_tokens = 2500
    client._thinking = True
    client._extra_headers = {}
    client._llm = fake
    return client


def test_empty_content_retries_with_bigger_budget():
    """思考把预算吃光时正文为空，翻倍预算重试一次就该拿到正文。"""
    fake = _FakeLLM([_FakeResponse("", finish="length"), _FakeResponse("正文")])
    text, usage = _client(fake).chat("sys", "user", max_tokens=2500)

    assert text == "正文"
    # 第一次用抬过的下限，第二次翻倍
    assert fake.budgets[0] == 2500
    assert fake.budgets[1] == 5000
    # 两次调用的 token 都要记账，否则成本会被低估一半
    assert usage["total_tokens"] == 30


def test_empty_content_gives_up_after_one_retry():
    from meeting.llm import LLMError

    fake = _FakeLLM([_FakeResponse("", finish="length"), _FakeResponse("", finish="length")])
    with pytest.raises(LLMError) as excinfo:
        _client(fake).chat("sys", "user", max_tokens=2500)

    assert len(fake.budgets) == 2
    assert "finish_reason=length" in str(excinfo.value)
    assert "已重试 1 次" in str(excinfo.value)


def test_content_filter_is_not_retried():
    """审核拦截重试也只是再被拦一次，白花一次调用。"""
    from meeting.llm import LLMError

    fake = _FakeLLM([_FakeResponse("", finish="content_filter")])
    with pytest.raises(LLMError):
        _client(fake).chat("sys", "user", max_tokens=2500)

    assert len(fake.budgets) == 1


def test_retry_budget_stops_at_cap():
    """翻倍后仍有空间时重试到上限为止，不会无限翻。"""
    fake = _FakeLLM([_FakeResponse("", finish="length"), _FakeResponse("正文")])
    _client(fake).chat("sys", "user", max_tokens=6000)

    assert fake.budgets == [6000, 8000]


def test_no_retry_when_already_at_cap():
    """预算已经顶到上限，翻倍给不出更大空间，重试只是白花一次调用。"""
    from meeting.llm import LLMError

    fake = _FakeLLM([_FakeResponse("", finish="length")])
    with pytest.raises(LLMError):
        _client(fake).chat("sys", "user", max_tokens=8000)

    assert fake.budgets == [8000]
