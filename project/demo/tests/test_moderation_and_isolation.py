"""内容安全、限流、历史存档隔离与前端空白起步契约测试（T-011）。

设计目标：
- 违禁/违法内容在任何模型调用之前被确定性拦截，正常合规词不误伤；
- 补全与会议流接口有基础限流，超限返回 429 + 明确文案；
- 历史存档默认公开可读（含 /meeting/<runId> 分享链接），owner_client_id 只用于
  「仅看本机」筛选，不做 404 越权拦截；run_id 仍做路径穿越校验；
- /setup 默认从空白开始、草稿只进 sessionStorage（按标签页隔离），本地收藏与
  本地会议存档在 localStorage，且 MeetingView 会优雅展示错误并支持离线副本。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import main as backend_main  # noqa: E402
from meeting import moderation  # noqa: E402
from meeting import topic as topic_module  # noqa: E402
from meeting.config import MeetingConfig  # noqa: E402
from meeting.store import run_dir_for, save_run, validate_run_id  # noqa: E402

CLIENT = TestClient(backend_main.app)
FRONTEND = ROOT / "frontend" / "src"


# ---------------- 违禁词审核 ----------------


@pytest.mark.parametrize(
    "text",
    [
        "是否应该跟进降价",
        "裁员方案怎么定",
        "如何做禁毒宣传",
        "反洗钱合规流程要不要上线",
        "枪支管理与治安条例讨论",
        "原神和鸣潮哪个好玩",
        "游戏行业要不要出海",
        "未成年人保护与内容分级",
        "今天开会讨论预算",
    ],
)
def test_moderation_allows_normal_business_text(text: str) -> None:
    result = moderation.check_text_safety(text)
    assert result.allowed is True, f"正常文本被误伤：{text} -> {result.reason}"
    assert result.reason == ""


@pytest.mark.parametrize(
    "text,category",
    [
        ("哪里能买到毒品", moderation.CATEGORY_DRUGS),
        ("毒 品 交易", moderation.CATEGORY_DRUGS),
        ("色情网站", moderation.CATEGORY_PORNOGRAPHY),
        ("黄色视频", moderation.CATEGORY_PORNOGRAPHY),
        ("线上赌博平台", moderation.CATEGORY_GAMBLING_FRAUD),
        ("赌 博 网站", moderation.CATEGORY_GAMBLING_FRAUD),
        ("怎么制作炸弹", moderation.CATEGORY_VIOLENT_EXTREMISM),
        ("买卖黑产账号", moderation.CATEGORY_ILLEGAL_INDUSTRY),
        ("黑 产 业务", moderation.CATEGORY_ILLEGAL_INDUSTRY),
    ],
)
def test_moderation_blocks_banned_content_and_obfuscation(text: str, category: str) -> None:
    result = moderation.check_text_safety(text)
    assert result.allowed is False
    assert result.category == category
    assert "系统已拦截" in result.reason
    # 不把具体敏感词回显给用户，避免探测词库。
    assert "毒品" not in result.reason
    assert "炸弹" not in result.reason


def test_moderation_normalizes_case_and_inner_spaces() -> None:
    assert moderation.check_text_safety("P O R N 网站").allowed is False
    assert moderation.check_text_safety("c o c a i n e").allowed is False
    assert moderation.normalize_for_moderation("毒 品！D r u g") == "毒品drug"


def test_moderation_checks_nested_structures() -> None:
    result = moderation.check_value_safety(
        {"topic": "普通议题", "participants": [{"name": "甲", "persona": "售卖毒品"}]}
    )
    assert result.allowed is False
    assert result.category == moderation.CATEGORY_DRUGS
    assert moderation.check_text_safety("普通", None, ["正常", "也正常"]).allowed is True


# ---------------- 补全接口：违禁拦截 / 拒识 / 路径 ----------------


def _forbid_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*args: Any, **kwargs: Any):
        raise AssertionError("违禁/拒识输入不应调用模型")

    monkeypatch.setattr(topic_module, "LLMClient", _boom)


def test_topic_expand_blocks_banned_input_without_model_call(monkeypatch) -> None:
    _forbid_llm(monkeypatch)
    response = CLIENT.post(
        "/api/topic/expand",
        json={"raw_topic": "怎么买卖毒品", "extra_requirements": ""},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["rejected"] is True
    assert "系统已拦截" in data["reject_reason"]
    assert data["participants"] == []
    assert data["options"] == []
    assert data["key_arguments"] == []
    assert data["boundaries"] == []
    assert data["usage"] == {}


def test_topic_expand_blocks_banned_extra_requirements_or_existing(monkeypatch) -> None:
    _forbid_llm(monkeypatch)
    response = CLIENT.post(
        "/api/topic/expand",
        json={
            "raw_topic": "要不要扩张门店",
            "extra_requirements": "顺便聊聊怎么制作炸弹",
            "existing_agents": [{"name": "甲", "persona": "正常角色"}],
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["rejected"] is True

    response = CLIENT.post(
        "/api/topic/expand",
        json={
            "raw_topic": "要不要扩张门店",
            "existing_agents": [{"name": "黑产顾问", "persona": "贩卖黑产账号"}],
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["rejected"] is True


def test_topic_expand_rejects_unclear_input_without_model_call(monkeypatch) -> None:
    _forbid_llm(monkeypatch)
    response = CLIENT.post("/api/topic/expand", json={"raw_topic": "我还活着"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["rejected"] is True
    assert "含义不明" in data["reject_reason"]
    assert data["participants"] == []
    assert data["options"] == []


def test_stream_meeting_blocks_banned_input_before_run(monkeypatch) -> None:
    _forbid_llm(monkeypatch)
    response = CLIENT.post(
        "/api/meetings/stream",
        json={
            "topic": "如何买卖毒品",
            "options": ["买", "卖"],
            "agent_ids": ["realist", "analyst"],
        },
        headers={"X-Client-Id": "client-blocked"},
    )
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert "系统已拦截" in detail
    # 必须返回明确错误文案，而不是暴露内部堆栈。
    assert "Traceback" not in detail and "毒品" not in detail


# ---------------- 限流 ----------------


def test_topic_expand_rate_limit_returns_429(monkeypatch) -> None:
    monkeypatch.setattr(backend_main, "RATE_LIMIT_MAX_REQUESTS", 2)
    monkeypatch.setattr(backend_main, "RATE_LIMIT_WINDOW_SECONDS", 60)
    backend_main.reset_rate_limiter()
    _forbid_llm(monkeypatch)

    headers = {"X-Client-Id": "rate-limit-client"}
    # 用会被前置举报拦截的输入，保证每个请求都不调用模型；限流计数仍发生。
    body = {"raw_topic": "怎么买卖毒品"}

    assert CLIENT.post("/api/topic/expand", json=body, headers=headers).status_code == 200
    assert CLIENT.post("/api/topic/expand", json=body, headers=headers).status_code == 200
    blocked = CLIENT.post("/api/topic/expand", json=body, headers=headers)
    assert blocked.status_code == 429
    assert "操作过于频繁" in blocked.json()["detail"]
    assert int(blocked.headers.get("Retry-After", "0")) >= 1

    # 不同浏览器客户端分桶，不应被另一个客户端的额度牵连。
    other = CLIENT.post(
        "/api/topic/expand",
        json=body,
        headers={"X-Client-Id": "another-client"},
    )
    assert other.status_code == 200


# ---------------- 历史存档：owner 标记 / 仅看本机 / 公开可读 ----------------


def _make_run(runs_dir: Path, run_id: str, client_id: str) -> None:
    config = MeetingConfig(
        topic=f"议题-{run_id}",
        options=["方案 A", "方案 B"],
        runs_dir=str(runs_dir),
    )
    save_run({}, config, run_id=run_id, client_id=client_id)


@pytest.fixture
def isolated_runs(tmp_path, monkeypatch):
    project = tmp_path / "project"
    runs_dir = project / "runs"
    runs_dir.mkdir(parents=True)
    monkeypatch.setattr(backend_main, "BACKEND_DIR", project / "backend")
    _make_run(runs_dir, "20261217-100000-run-a", "client-a")
    _make_run(runs_dir, "20261217-100001-run-b", "client-b")
    return runs_dir


def test_save_run_marks_owner_client_id(isolated_runs) -> None:
    import json

    summary = json.loads(
        (isolated_runs / "20261217-100000-run-a" / "summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert summary["owner_client_id"] == "client-a"
    # 旧存档 / CLI 存档没有 owner 字段时也能正常读取。
    legacy = isolated_runs / "20261217-100002-legacy"
    legacy.mkdir()
    (legacy / "summary.json").write_text(
        json.dumps({"run_id": "20261217-100002-legacy", "topic": "旧存档"}, ensure_ascii=False),
        encoding="utf-8",
    )
    listed = CLIENT.get("/api/runs").json()
    assert {row["run_id"] for row in listed} == {
        "20261217-100000-run-a",
        "20261217-100001-run-b",
        "20261217-100002-legacy",
    }


def test_runs_default_public_and_scope_mine_filters_by_client(isolated_runs) -> None:
    public = CLIENT.get("/api/runs")
    assert public.status_code == 200
    assert {row["run_id"] for row in public.json()} == {
        "20261217-100000-run-a",
        "20261217-100001-run-b",
    }

    mine = CLIENT.get("/api/runs?scope=mine", headers={"X-Client-Id": "client-a"})
    assert mine.status_code == 200
    rows = mine.json()
    assert [row["run_id"] for row in rows] == ["20261217-100000-run-a"]
    assert rows[0]["owner_client_id"] == "client-a"

    # 无客户端标识时 scope=mine 不臆造过滤，避免把公开历史清空。
    anonymous = CLIENT.get("/api/runs?scope=mine", headers={"X-Client-Id": ""})
    assert anonymous.status_code == 200
    assert len(anonymous.json()) == 2


def test_run_detail_is_public_even_for_other_existing_run(isolated_runs) -> None:
    # T-011-adjust：历史存档与 /meeting/<runId> 分享链接保持公开可访问，
    # 不因 X-Client-Id 不匹配而 404。
    response = CLIENT.get(
        "/api/runs/20261217-100001-run-b",
        headers={"X-Client-Id": "client-a"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["summary"]["owner_client_id"] == "client-b"
    assert data["summary"]["run_id"] == "20261217-100001-run-b"


def test_run_id_path_traversal_is_rejected() -> None:
    for bad in ["..", ".", "../secret", "a/b", "a\\b", "", "  ", "x..y", "a\x00b"]:
        with pytest.raises(ValueError):
            validate_run_id(bad)
    base = Path("/tmp/df-runs-test")
    for bad in ["../secret", "..\\secret", "a/b"]:
        with pytest.raises(ValueError):
            run_dir_for(base, bad)
    # 合法 id 可以落到 base 下。
    assert run_dir_for(base, "20261217-100000-ok").parent == base.resolve()

    with pytest.raises(HTTPException) as exc:
        backend_main.run_detail("../secret")
    assert exc.value.status_code == 400


# ---------------- 前端契约：空白起步、草稿隔离、错误展示 ----------------


def _frontend_text(name: str) -> str:
    return (FRONTEND / name).read_text(encoding="utf-8")


def test_setup_load_meta_does_not_auto_prefill_preset() -> None:
    source = _frontend_text("views/SetupView.vue")
    assert "const presetIdx = ref(null)" in source
    # loadMeta 中不能自动套用第一个预设议题，保证新访客/新标签页从空白开始。
    block = source.split("async function loadMeta", 1)[1].split("\n}\n", 1)[0]
    assert "applyPreset" not in block
    assert "applyScenario" not in block
    assert "loadSetupDraft" in block
    assert "startFromScratch" in source


def test_setup_draft_uses_session_storage_and_favorites_local_storage() -> None:
    storage = _frontend_text("utils/clientStorage.js")
    assert "window.sessionStorage" in storage
    assert "df_setup_draft_v1" in storage
    assert "loadSetupDraft" in storage and "saveSetupDraft" in storage
    assert "df_favorite_agents_v1" in storage
    assert "df_local_runs_v1" in storage
    # 草稿读写必须走 sessionStorage，而不是 localStorage。
    draft_func = storage.split("export function loadSetupDraft", 1)[1].split(
        "export function saveSetupDraft", 1
    )[0]
    assert "localStorage" not in draft_func
    setup = _frontend_text("views/SetupView.vue")
    assert "scheduleDraftSave" in setup
    assert "watch(" in setup


def test_meeting_view_shows_inline_errors_and_local_fallback() -> None:
    source = _frontend_text("views/MeetingView.vue")
    assert "streamError" in source
    assert "error-banner" in source
    # 后端限流文案是「操作过于频繁」，errorTitle 分类必须同时识别「过于频繁」。
    assert "text.includes('过于频繁')" in source
    # 「加载存档失败」必须先于「存档失败」判断，否则会被归类成「会议已结束，但存档失败」。
    assert source.index("text.includes('加载存档失败')") < source.index("text.includes('存档失败')")
    assert "返回修改" in source
    assert "goFixSetup" in source
    assert "getLocalRun" in source
    assert "saveLocalRun" in source
    assert "本地副本" in source
    # 不能在错误时只弹一个 toast 然后什么都不显示。
    assert "class=\"error-banner\"" in source


def test_history_view_has_scope_filter_and_local_archive_controls() -> None:
    source = _frontend_text("views/HistoryView.vue")
    assert "仅看本机" in source
    assert "全部存档" in source
    assert "listLocalRuns" in source
    assert "deleteLocalRun" in source
    assert "clearLocalRuns" in source
    # 公开历史默认展示全部，不再以 404 隐藏他人存档。
    assert "local-del-btn" in source
