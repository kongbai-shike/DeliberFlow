"""结构化论题 AI 智能补全接口（POST /api/topic/expand）的端到端测试。

这层最容易出的问题是「模型输出不合规但接口照单全收」：论题空着、
角色不够 3 人、选项只有 1 个、背景写成 500 字小作文。前端拿到这样的
结果没法直接建会，所以这里用替身 LLM 把正常、Markdown 包裹、降级、
空白入参几条路径全部钉死。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from meeting import topic as topic_module  # noqa: E402
from meeting.llm import LLMError, parse_json_loose  # noqa: E402

from backend import main as backend_main  # noqa: E402

CLIENT = TestClient(backend_main.app)


def _full_payload() -> dict[str, Any]:
    return {
        "refined_topic": "在现金流只够支撑 9 个月的前提下，是否应把线下门店从 40 家收缩到 22 家？",
        "background": "线下客流连续三个季度下滑，租金与人力刚性支出挤压现金流；收缩会丢掉部分城市心智，但又必须止血。",
        "participants": [
            {
                "name": "运营副总裁",
                "role": "门店运营与区域团队",
                "stance": "支持收缩到 22 家，但要求保留核心商圈门店",
                "persona": "常年盯坪效与关店执行，最不信「再等等客流会回来」，会追问关店损失怎么算。",
                "mandate": "对门店数量与区域布局有发言权，不替财务决定融资。",
            },
            {
                "name": "财务总监",
                "role": "现金流与租赁负债",
                "stance": "反对一次性关 18 家，要求先谈降租、分批止损",
                "persona": "算账型，先问关店违约金和租约剩余期，只认现金流测算。",
                "mandate": "对预算、现金流和租约处置有最终把关权。",
            },
            {
                "name": "区域督导",
                "role": "一线门店执行",
                "stance": "反对一刀切关店，要求按单店盈亏逐店裁决",
                "persona": "常年在门店巡店，知道每个商圈客流差异，最反感总部的平均数决策。",
                "mandate": "对关店执行难度、员工安置和门店交接有发言权。",
            },
        ],
        "key_arguments": [
            {
                "side": "支持收缩",
                "point": "现金流只够 9 个月，不收缩就可能在明年二季度断档，止血优先于保留城市心智。",
            },
            {
                "side": "反对方",
                "point": "关 18 家要付违约金与员工补偿，且核心门店客流会被同城其他门店分流，损失被低估。",
            },
            {
                "side": "务实派",
                "point": "先和房东谈降租与短租，按单店贡献毛利排序，只关连续 3 个季度为负且无降租可能的店。",
            },
        ],
        "boundaries": [
            "只讨论直营门店收缩，不讨论加盟体系转让",
            "预算上限 2000 万元，6 个月内完成",
            "不讨论裁员方案之外的人员安置细则",
        ],
        "options": [
            "收缩到 22 家",
            "维持 40 家并逐店谈降租",
            "先关 8 家、6 个月后再评估",
        ],
        "stance_options": [
            {
                "id": "full_shrink",
                "label": "立即收缩到 22 家",
                "short_label": "立即收缩",
                "description": "按名单一年内关到 22 家。",
            },
            {
                "id": "phased",
                "label": "先改租约再决定是否关店",
                "short_label": "先谈降租",
                "description": "逐店谈降租与短租，再按现金流排序。",
            },
            {
                "id": "hold",
                "label": "维持 40 家，先不关店",
                "short_label": "维持不关",
                "description": "保留门店网络，接受现金流压力。",
            },
        ],
    }


class _StubLLM:
    """替身 LLM：吐回固定结构化数据，并记录收到的提示词。"""

    def __init__(
        self,
        *,
        payload: dict[str, Any] | None = None,
        text: str | None = None,
        error: Exception | None = None,
        usage: dict[str, int] | None = None,
    ) -> None:
        self.payload = payload
        self.text = text
        self.error = error
        self.usage = usage or {
            "input_tokens": 120,
            "output_tokens": 80,
            "total_tokens": 200,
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
        if self.error is not None:
            raise self.error
        if self.text is not None:
            # 模型真实返回代码块时，由正式解析器负责剥壳；替身不替它解析。
            return parse_json_loose(self.text), self.usage
        return dict(self.payload or {}), self.usage


@pytest.fixture
def install_stub(monkeypatch):
    def install(stub: _StubLLM) -> _StubLLM:
        # expand_topic_structured 内部会用 LLMClient() 建客户端；只替换这个入口。
        monkeypatch.setattr(topic_module, "LLMClient", lambda *a, **k: stub)
        return stub

    return install


def test_expand_endpoint_parses_markdown_fenced_json(install_stub):
    """模型把 JSON 包在 ```json 代码块里也必须能正常解析。"""
    payload = _full_payload()
    fenced = "```json\n" + json.dumps(payload, ensure_ascii=False, indent=2) + "\n```"
    stub = install_stub(_StubLLM(text=fenced))

    response = CLIENT.post(
        "/api/topic/expand",
        json={
            "raw_topic": "线下门店要不要收缩",
            "extra_requirements": "只讨论直营门店，预算不超过 2000 万元",
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["refined_topic"] == payload["refined_topic"]
    assert data["background"] == payload["background"]
    assert data["key_arguments"] == payload["key_arguments"]
    assert data["boundaries"] == payload["boundaries"]
    assert data["options"] == payload["options"]
    assert data["stance_options"] == payload["stance_options"]
    assert data["degraded"] is False
    assert data["degraded_reason"] == ""
    assert data["usage"]["total_tokens"] == 200
    # 返回的每个角色都必须能直接映射成 AgentSpec 的字段（stance → prior）。
    for participant in data["participants"]:
        assert set(participant) == {"name", "role", "stance", "persona", "mandate"}
        assert all(str(value).strip() for value in participant.values())

    call = stub.calls[0]
    assert "只讨论直营门店，预算不超过 2000 万元" in call["user"]
    assert "对抗式会议设计顾问" in call["system"]
    assert call["temperature"] == 0.7
    assert call["max_tokens"] == 4500


def test_expand_endpoint_parses_plain_json(install_stub):
    """正常 JSON（无代码块）路径：字段原样返回，Schema 完整。"""
    payload = _full_payload()
    install_stub(_StubLLM(payload=payload))

    response = CLIENT.post("/api/topic/expand", json={"raw_topic": "线下门店要不要收缩"})

    assert response.status_code == 200, response.text
    data = response.json()
    assert {
        "refined_topic",
        "background",
        "participants",
        "key_arguments",
        "boundaries",
        "options",
        "stance_options",
        "degraded",
        "degraded_reason",
        "usage",
    } <= set(data)
    assert 3 <= len(data["participants"]) <= 5
    assert 2 <= len(data["options"]) <= 5
    assert 3 <= len(data["stance_options"]) <= 4
    assert data["degraded"] is False


@pytest.mark.parametrize(
    "body",
    [
        {"raw_topic": ""},
        {"raw_topic": "   \n\t "},
        {"extra_requirements": "预算 500 万"},
        {},
    ],
)
def test_expand_endpoint_rejects_blank_raw_topic(install_stub, body):
    """raw_topic 缺失/空串/纯空白都返回 422，而且不能去调模型。"""
    stub = install_stub(_StubLLM(payload=_full_payload()))

    response = CLIENT.post("/api/topic/expand", json=body)

    assert response.status_code == 422, response.text
    assert stub.calls == []


def test_expand_endpoint_degrades_when_llm_fails(install_stub):
    """模型挂掉不能抛 500：必须降级成确定性兜底，并带上 degraded 标记。"""
    install_stub(_StubLLM(error=LLMError("网关 502")))

    response = CLIENT.post(
        "/api/topic/expand",
        json={
            "raw_topic": "要不要把客服中心整体外包",
            "extra_requirements": "只讨论自建客服的替代方案",
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["degraded"] is True
    assert "网关 502" in data["degraded_reason"]
    assert data["refined_topic"] == "要不要把客服中心整体外包"
    assert len(data["background"]) <= 100
    assert 3 <= len(data["participants"]) <= 5
    assert 2 <= len(data["options"]) <= 5
    assert 2 <= len(data["key_arguments"]) <= 6
    assert 2 <= len(data["boundaries"]) <= 6
    assert 3 <= len(data["stance_options"]) <= 4
    # 补充要求必须落进兜底的讨论边界，不能随着模型失败一起丢掉。
    assert any("只讨论自建客服的替代方案" in boundary for boundary in data["boundaries"])


def test_expand_endpoint_preserves_existing_agents(install_stub):
    """前端已勾选/已微调的角色必须原样保留在前，并补足到至少 3 人。"""
    payload = _full_payload()
    payload["participants"] = payload["participants"][:1]
    stub = install_stub(_StubLLM(payload=payload))

    response = CLIENT.post(
        "/api/topic/expand",
        json={
            "raw_topic": "线下门店要不要收缩",
            "existing_agents": [
                {
                    "name": "一线店长",
                    "role": "门店执行",
                    "stance": "反对一刀切关店，要求逐店评估",
                    "persona": "只关心排班与顾客流失。",
                    "mandate": "对关店执行与员工安置有发言权。",
                }
            ],
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["participants"][0]["name"] == "一线店长"
    assert data["participants"][0]["stance"] == "反对一刀切关店，要求逐店评估"
    assert len({p["name"] for p in data["participants"]}) == len(data["participants"])
    assert 3 <= len(data["participants"]) <= 5
    assert "立场：反对一刀切关店" in stub.calls[0]["user"]


def test_expand_endpoint_clamps_runaway_values(install_stub):
    """模型给出超长背景、1 个角色、1 个选项时，接口要修成可用的合法结构。"""
    payload = _full_payload()
    payload["background"] = "很长的背景" * 100
    payload["participants"] = [payload["participants"][0]]
    payload["options"] = ["只有一项"]
    payload["key_arguments"] = []
    payload["boundaries"] = []
    payload["stance_options"] = []
    install_stub(_StubLLM(payload=payload))

    response = CLIENT.post("/api/topic/expand", json={"raw_topic": "线下门店要不要收缩"})

    assert response.status_code == 200, response.text
    data = response.json()
    assert 1 <= len(data["background"]) <= 100
    assert 3 <= len(data["participants"]) <= 5
    assert 2 <= len(data["options"]) <= 5
    assert data["options"][0] == "只有一项"
    assert 2 <= len(data["key_arguments"]) <= 6
    assert 2 <= len(data["boundaries"]) <= 6
    assert 3 <= len(data["stance_options"]) <= 4
    # options / key_arguments / boundaries 三项里有两项整块缺失，是输出被截断的形态，必须上报 degraded。
    assert data["degraded"] is True
    assert "截断" in data["degraded_reason"]
    assert "缺少" in data["degraded_reason"]


def test_expand_endpoint_flags_truncated_participants_only_payload(install_stub):
    """模拟复现现场：角色已写出、后半段 options/key_arguments/boundaries 整块缺失。"""
    payload = {
        "refined_topic": "公司要不要花 300 万自建私有化大模型知识库",
        "background": "预算有限，需要同时兼顾数据合规与现金流安全。",
        "participants": _full_payload()["participants"],
        "persona": "第 3 个角色写到一半时被 max_tokens 截断。",
    }
    stub = install_stub(_StubLLM(payload=payload))

    response = CLIENT.post(
        "/api/topic/expand",
        json={
            "raw_topic": "公司要不要花 300 万自建私有化大模型知识库",
            "extra_requirements": "重点考虑现金流安全与数据合规",
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert stub.calls[0]["max_tokens"] == 4500
    assert data["degraded"] is True
    assert "截断" in data["degraded_reason"]
    for field in ("options", "key_arguments", "boundaries"):
        assert field in data["degraded_reason"]
    # 兜底仍保持合法可提交的结构。
    assert 2 <= len(data["options"]) <= 5
    assert 2 <= len(data["key_arguments"]) <= 6
    assert 2 <= len(data["boundaries"]) <= 6


def test_expand_endpoint_single_missing_field_is_not_flagged_as_truncated(install_stub):
    """只缺 options 一项时可能只是模型漏写，不应误报整段截断。"""
    payload = _full_payload()
    payload["options"] = []
    install_stub(_StubLLM(payload=payload))

    response = CLIENT.post("/api/topic/expand", json={"raw_topic": "线下门店要不要收缩"})

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["degraded"] is False
    assert data["degraded_reason"] == ""
    assert 2 <= len(data["options"]) <= 5


def test_normalizer_survives_non_mapping_output():
    """模型返回的不是对象（字符串/列表）时，规范化函数也不能崩。"""
    from meeting.topic import normalize_structured_expansion

    result = normalize_structured_expansion("这不是一个对象", "种子议题")  # type: ignore[arg-type]

    assert result["refined_topic"] == "种子议题"
    assert len(result["background"]) <= 100
    assert 3 <= len(result["participants"]) <= 5
    assert 2 <= len(result["options"]) <= 5
    assert 2 <= len(result["key_arguments"]) <= 6
    assert 2 <= len(result["boundaries"]) <= 6
    assert 3 <= len(result["stance_options"]) <= 4
