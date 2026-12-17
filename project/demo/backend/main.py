"""FastAPI 后端：多智能体圆桌会议引擎的 HTTP 接口。

接口设计：
- GET  /api/health              健康检查
- GET  /api/meta                角色库 + 预设议题 + 默认配置（前端表单数据源）
- POST /api/meetings/stream     创建并流式跑一场会议（SSE），跑完自动存档
- GET  /api/runs                历史运行列表
- GET  /api/runs/{run_id}       单个运行的完整数据（含报告/指标/发言）

生产环境：本文件同目录下的 ../frontend/dist 由 FastAPI 托管（同端口）。
"""

from __future__ import annotations

import json
import queue
import sys
import threading
from pathlib import Path
from typing import Any, AsyncGenerator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator, model_validator

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR.parent))

from meeting.agenda import DEFAULT_AGENDA, agenda_catalog  # noqa: E402
from meeting.criteria import criteria_catalog  # noqa: E402
from meeting.config import (  # noqa: E402
    AGENT_LIBRARY,
    CUSTOM_AGENT_PREFIX,
    DEFAULT_AGENT_IDS,
    DEFAULT_CONSENSUS_THRESHOLD,
    DEFAULT_MODEL,
    MAX_AGENTS,
    OPTIONAL_AGENT_IDS,
    PRESET_TOPICS,
    SCENARIO_TEMPLATES,
    MeetingConfig,
    agent_specs,
    default_stance_options,
)
from meeting.graph import iter_meeting  # noqa: E402
from meeting.store import list_runs, load_run, save_run  # noqa: E402
from meeting.strategies import DEFAULT_MODE, strategy_catalog  # noqa: E402

app = FastAPI(title="多智能体圆桌会议 API", version="0.1.0")

# 前端产物是单个 ~2.1MB 的 JS，公网不压缩会让首屏卡在「白屏 30 秒」。
# Starlette 1.8 的默认排除表已包含 text/event-stream，SSE 不会被缓冲。
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- 请求模型 ----------


class MeetingRequest(BaseModel):
    topic: str
    options: list[str] = Field(min_length=2)
    context: str = ""
    mode: str = DEFAULT_MODE
    agenda: str = ""  # 议程 id；空字符串 = 不分阶段
    criteria: str = ""  # 评价准则集 id；空字符串 = 不做 S4 多准则评估
    agent_ids: list[str] = Field(min_length=2)
    max_rounds: int = 8
    consensus_threshold: float = DEFAULT_CONSENSUS_THRESHOLD
    stability_epsilon: float = 0.06
    feedback: str = "distribution"
    temperature: float = 0.7
    judge_weight: float = 0.5
    judge_samples: int = 3
    max_tokens: int = 900
    model: str = DEFAULT_MODEL
    # 自定义角色：前端「自己加人」用，与 agent_ids 里的 custom-* id 对应。
    custom_agents: list[dict[str, Any]] = Field(default_factory=list)
    # 互斥立场档位：前端可改文案后回传；为空则用议题内置档位或通用四档。
    stance_options: list[dict[str, Any]] = Field(default_factory=list)
    # 用户微调后的核心论点与讨论边界（可选，非阻塞增强）；为空时提示词不变。
    key_arguments: list[dict[str, Any]] = Field(default_factory=list)
    boundaries: list[str] = Field(default_factory=list)


class ExpandTopicRequest(BaseModel):
    """议题延申请求：用户给一句话种子，由模型补齐论题/背景/方案/角色。"""

    seed: str
    context: str = ""
    existing_agents: list[dict[str, Any]] = Field(default_factory=list)


class StructuredTopicExpandRequest(BaseModel):
    """结构化论题补全请求：raw_topic 必填，且不能是纯空白。"""

    raw_topic: str = Field(min_length=1)
    extra_requirements: str = ""
    existing_agents: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("raw_topic")
    @classmethod
    def _raw_topic_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("原始议题不能为空")
        return value


class ParticipantOut(BaseModel):
    """可映射为 AgentSpec 的参会角色（stance 对应引擎的 prior）。"""

    name: str
    role: str
    stance: str
    persona: str
    mandate: str


class KeyArgumentOut(BaseModel):
    """核心论点/争议焦点：持方 + 论点。"""

    side: str
    point: str


class TopicExpandResponse(BaseModel):
    """POST /api/topic/expand 的结构化返回（同时也是模型输出的校验层）。

    rejected=True 时表示输入含义不明，后端拒绝补全：允许所有结构字段为空，
    不塞任何兜底角色/方案；rejected=False 时维持原有 3~5/2~5/3~4 的结构校验。
    """

    refined_topic: str
    background: str = Field(max_length=100)
    participants: list[ParticipantOut] = Field(default_factory=list)
    key_arguments: list[KeyArgumentOut] = Field(default_factory=list)
    boundaries: list[str] = Field(default_factory=list)
    options: list[str] = Field(default_factory=list)
    stance_options: list[dict[str, Any]] = Field(default_factory=list)
    degraded: bool = False
    degraded_reason: str = ""
    rejected: bool = False
    reject_reason: str = ""
    usage: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_structured_shape(self) -> "TopicExpandResponse":
        if self.rejected:
            return self
        if not self.refined_topic.strip():
            raise ValueError("refined_topic 不能为空")
        if not 3 <= len(self.participants) <= 5:
            raise ValueError("participants 需为 3~5 位角色")
        if not 2 <= len(self.options) <= 5:
            raise ValueError("options 需为 2~5 个方案")
        if not 3 <= len(self.stance_options) <= 4:
            raise ValueError("stance_options 需为 3~4 档立场")
        return self


def _config_from_request(body: MeetingRequest) -> MeetingConfig:
    config = MeetingConfig(
        topic=body.topic.strip(),
        options=[o.strip() for o in body.options if o.strip()],
        context=body.context.strip(),
        mode=body.mode.strip() or DEFAULT_MODE,
        agenda=body.agenda.strip(),
        criteria=body.criteria.strip(),
        max_rounds=body.max_rounds,
        consensus_threshold=body.consensus_threshold,
        stability_epsilon=body.stability_epsilon,
        feedback=body.feedback,
        temperature=body.temperature,
        judge_weight=body.judge_weight,
        judge_samples=body.judge_samples,
        max_tokens=body.max_tokens,
        model=body.model,
        runs_dir=str(BACKEND_DIR.parent / "runs"),
        custom_agents=[dict(a) for a in body.custom_agents],
        stance_options=[dict(s) for s in body.stance_options],
        key_arguments=[dict(a) for a in body.key_arguments],
        boundaries=[str(b) for b in body.boundaries],
    )
    config.validate()
    agent_specs(body.agent_ids, config.custom_agents)
    return config


def _clean_event(event: dict[str, Any]) -> dict[str, Any]:
    """剔除不可 JSON 序列化的内容（final state 里的 graph 对象等）。"""
    if event.get("type") == "final":
        state = dict(event.get("state", {}))
        state.pop("graph", None)
        return {"type": "final", "state": state}
    return event


def _json_line(event: dict[str, Any]) -> str:
    try:
        return json.dumps(_clean_event(event), ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        return json.dumps(
            _clean_event(event), ensure_ascii=False, default=str, allow_nan=True
        )


# ---------- 会议流式执行 ----------


def _run_in_thread(
    q: queue.Queue[Any], config: MeetingConfig, agent_ids: list[str]
) -> None:
    """在线程里逐事件跑会议，通过队列传给 async 侧。"""
    try:
        for event in iter_meeting(config, agent_ids):
            q.put(event)
        q.put(None)
    except Exception as exc:  # noqa: BLE001 - 边界异常也要送回前端
        q.put({"type": "error", "message": str(exc)})
        q.put(None)


async def _event_stream(
    config: MeetingConfig, agent_ids: list[str]
) -> AsyncGenerator[str, None]:
    q: queue.Queue[Any] = queue.Queue()
    thread = threading.Thread(
        target=_run_in_thread, args=(q, config, agent_ids), daemon=True
    )
    thread.start()
    while True:
        try:
            event = await _await_queue(q)
        except Exception as exc:  # noqa: BLE001
            yield f"event: error\ndata: {json.dumps({'type': 'error', 'message': str(exc)}, ensure_ascii=False)}\n\n"
            break
        if event is None:
            break
        yield f"event: message\ndata: {_json_line(event)}\n\n"


async def _await_queue(q: queue.Queue[Any]) -> Any:
    """在 async 侧阻塞等待线程队列（用轮询避免跨线程 asyncio 纠缠）。"""
    import asyncio

    while True:
        try:
            return q.get_nowait()
        except queue.Empty:
            await asyncio.sleep(0.05)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/meta")
def meta() -> dict[str, Any]:
    return {
        "agents": {
            agent_id: spec.to_dict() for agent_id, spec in AGENT_LIBRARY.items()
        },
        "default_agent_ids": list(DEFAULT_AGENT_IDS),
        "optional_agent_ids": list(OPTIONAL_AGENT_IDS),
        "presets": PRESET_TOPICS,
        "scenarios": SCENARIO_TEMPLATES,
        # 自定义议题没有专用档位时，前端先拿这四档占位（与 topic.py 兜底一致）。
        "stance_fallback_options": default_stance_options(),
        "modes": strategy_catalog(),
        "default_mode": DEFAULT_MODE,
        "agendas": agenda_catalog(),
        "default_agenda": DEFAULT_AGENDA,
        "criteria_sets": criteria_catalog(),
        "default_criteria": "",
        "limits": {"max_agents": MAX_AGENTS, "custom_prefix": CUSTOM_AGENT_PREFIX},
        "default_config": MeetingConfig(
            topic=PRESET_TOPICS[0]["topic"],
            options=PRESET_TOPICS[0]["options"],
            context=PRESET_TOPICS[0]["context"],
        ).to_dict(),
        "status_labels": {
            "continue": "继续讨论",
            "converged": "已收敛",
            "stable_partial": "稳定但未完全收敛",
            "deadlock": "僵局",
            "max_rounds": "达到轮数上限",
            "voted": "已投票",
        },
    }


@app.post("/api/topics/expand")
def expand_topic(body: ExpandTopicRequest) -> dict[str, Any]:
    """把用户的一句话议题延申成完整会议配置。

    刻意不抛 500：模型挂了也要让用户能建会，所以 expand_topic 内部
    降级成确定性兜底，这里只在种子为空时返回 422。
    """
    from meeting.topic import expand_topic as _expand

    try:
        return _expand(
            body.seed,
            body.context,
            body.existing_agents,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/topic/expand", response_model=TopicExpandResponse)
def topic_expand(body: StructuredTopicExpandRequest) -> TopicExpandResponse:
    """结构化论题 AI 智能补全：产出论题/背景/角色/核心论点/边界/方案/立场档位。

    与旧的 /api/topics/expand 并存（旧接口保持 100% 兼容）。模型挂了同样不抛 500：
    expand_topic_structured 内部降级成确定性兜底并在返回里标记 degraded；
    输入含义不明时返回 rejected=True + reject_reason（结构字段全空，HTTP 200）；
    这里只在 raw_topic 空白（Pydantic 校验）时返回 422。
    """
    from meeting.topic import expand_topic_structured as _expand_structured

    try:
        result = _expand_structured(
            body.raw_topic,
            body.extra_requirements,
            body.existing_agents,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return TopicExpandResponse.model_validate(result)


@app.post("/api/meetings/stream")
async def stream_meeting(body: MeetingRequest) -> StreamingResponse:
    try:
        config = _config_from_request(body)
        agent_ids = [a.strip() for a in body.agent_ids if a.strip()]
        config.validate()
        agent_specs(agent_ids, config.custom_agents)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    async def generate() -> AsyncGenerator[str, None]:
        final_state: dict[str, Any] = {}
        async for chunk in _event_stream(config, agent_ids):
            # SSE 块是 "event: message\ndata: {...}\n\n"，不能只看首行前缀，
            # 否则 final 事件永远解析不到，网页上跑的会议就从来不会被存档。
            for line in chunk.splitlines():
                if not line.startswith("data: "):
                    continue
                try:
                    event = json.loads(line[6:])
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "final":
                    final_state = event.get("state", {})
            yield chunk
        # 会议结束（无论收敛与否）自动存档，便于回看
        if final_state:
            try:
                path = save_run(final_state, config)
                yield f"event: message\ndata: {json.dumps({'type': 'saved', 'path': str(path)}, ensure_ascii=False)}\n\n"
            except Exception as exc:  # noqa: BLE001
                yield f"event: message\ndata: {json.dumps({'type': 'save_failed', 'message': str(exc)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/runs")
def runs() -> list[dict[str, Any]]:
    return list_runs(str(BACKEND_DIR.parent / "runs"))


@app.get("/api/runs/{run_id}")
def run_detail(run_id: str) -> dict[str, Any]:
    root = BACKEND_DIR.parent / "runs"
    target = root / run_id
    if not target.exists() or not (target / "summary.json").exists():
        raise HTTPException(status_code=404, detail=f"未找到运行记录：{run_id}")
    return load_run(target)


# ---------- 生产静态托管 ----------

DIST = BACKEND_DIR.parent / "frontend" / "dist"


class CachedStaticFiles(StaticFiles):
    """给带 hash 的构建产物加长缓存；文件名一变 URL 就变，可以放心 immutable。"""

    def file_response(self, *args: Any, **kwargs: Any):
        response = super().file_response(*args, **kwargs)
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
        return response


if DIST.exists():
    app.mount("/assets", CachedStaticFiles(directory=str(DIST / "assets")), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str) -> FileResponse:
        candidate = DIST / full_path
        if full_path and candidate.is_file():
            # index.html 不缓存（要能拿到新的资源 hash），带 hash 的资源长期缓存
            cache = "public, max-age=31536000, immutable" if full_path.startswith("assets/") else "no-cache"
            return FileResponse(str(candidate), headers={"Cache-Control": cache})
        return FileResponse(str(DIST / "index.html"), headers={"Cache-Control": "no-cache"})
