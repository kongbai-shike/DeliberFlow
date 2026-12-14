"""LLM 客户端：OpenAI 兼容接口 + 稳健 JSON 解析 + token 统计。"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from typing import Any

from dotenv import find_dotenv, load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from meeting.config import DEFAULT_MODEL

load_dotenv(find_dotenv(usecwd=True))


class LLMError(RuntimeError):
    pass


def _env(*names: str) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value and value.strip():
            return value.strip()
    return None


# OpenCode Go 要求每个请求带稳定会话 ID（缺了直接 400 MissingSessionID）。
# 用进程级随机串 + 线程号，保证同一进程同一线程复用同一个会话，便于网关侧缓存。
_SESSION_ID = f"ses_dsh_{uuid.uuid4().hex[:16]}"


def _extra_headers(base_url: str | None) -> dict[str, str]:
    if not base_url or "opencode.ai" not in base_url:
        return {}
    session = os.getenv("OPENCODE_SESSION_ID", "").strip() or (
        f"{_SESSION_ID}_{threading.get_ident()}"
    )
    return {
        "x-opencode-session": session,
        "User-Agent": "bishe-meeting/1.0",
    }


def _uses_thinking(base_url: str | None, model: str) -> bool:
    """deepseek-v4.1-flash / v4-pro 走 Go 网关时默认带推理，其余模型不需要特殊处理。"""
    if not base_url or "opencode.ai" not in base_url:
        return False
    return "deepseek" in (model or "").lower()


def _budget_floor(wanted: int, *, thinking: bool) -> int:
    """给推理模型留出思考空间。

    实测 Go 网关上的 deepseek-v4.1-flash 把 reasoning 计入 max_tokens：
    裁判提示词给 1100 时 reasoning 吃掉 274~1100，正文被 finish_reason=length
    截空，进而触发 JSON 解析失败。这里抬一个下限，同时不压缩本来就要得多的请求。
    """
    if not thinking:
        return wanted
    floor = int(os.getenv("LLM_MIN_OUTPUT_BUDGET", "2500") or 2500)
    return max(wanted, floor)


# 正文被思考挤空时的重试策略。2026-12-10 的 v7 批次里 free_chat 有一次
# max_tokens=2500 被 reasoning 吃光、content 为空，整场会议因此作废。
_EMPTY_RETRIES = 1
_EMPTY_RETRY_BUDGET_CAP = 8000


def usage_from_response(response: Any) -> dict[str, int]:
    raw = getattr(response, "usage_metadata", None) or {}
    if not isinstance(raw, dict):
        return {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    input_tokens = int(raw.get("input_tokens") or raw.get("prompt_tokens") or 0)
    output_tokens = int(raw.get("output_tokens") or raw.get("completion_tokens") or 0)
    total = int(raw.get("total_tokens") or input_tokens + output_tokens)
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total,
    }


def merge_usage(*usages: dict[str, int] | None) -> dict[str, int]:
    total = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    for usage in usages:
        if not usage:
            continue
        for key in total:
            total[key] += int(usage.get(key, 0) or 0)
    return total


def parse_json_loose(text: str) -> dict[str, Any]:
    """从模型输出里尽量抠出第一个完整 JSON 对象。"""
    if not text or not text.strip():
        raise ValueError("模型返回为空")
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise ValueError(f"找不到 JSON 对象：{text[:200]}")
    candidate = cleaned[start : end + 1]
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        # 常见问题：中文引号、尾逗号、注释。做最小修复再试一次。
        repaired = candidate.replace("“", '"').replace("”", '"')
        repaired = re.sub(r",\s*([}\]])", r"\1", repaired)
        repaired = re.sub(r"//[^\n]*", "", repaired)
        data = json.loads(repaired)
    if not isinstance(data, dict):
        raise ValueError("JSON 顶层不是对象")
    return data


class LLMClient:
    def __init__(
        self,
        model: str = "",
        temperature: float = 0.7,
        max_tokens: int = 900,
        timeout: int = 120,
    ) -> None:
        api_key = _env("OPENAI_API_KEY", "API_KEY", "DEEPSEEK_API_KEY")
        base_url = _env("OPENAI_BASE_URL", "BASE_URL", "DEEPSEEK_BASE_URL")
        if not api_key:
            raise LLMError(
                "没有找到 API Key。请在 demo 目录的 .env 里设置 OPENAI_API_KEY（或 API_KEY）。"
            )
        # 留空跟随 config.DEFAULT_MODEL，避免这里再硬编码一份默认模型，
        # 换网关时漏改就会变成「模型不在套餐内」的 400。
        model = model.strip() or DEFAULT_MODEL
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        # OpenCode Go 用 /inference/go 网关：缺 x-opencode-session 会被直接 400，
        # 且 reasoning 计入 max_tokens（开推理时 900 会被思考吃光，正文为空）。
        self._extra_headers = _extra_headers(base_url)
        self._thinking = _uses_thinking(base_url, model)
        kwargs: dict[str, Any] = {}
        if self._thinking:
            # 不显式降档的话，Go 网关默认满档思考：实测同一裁判提示词
            # reasoning 吃掉 274/1100，正文被挤到 finish_reason=length。
            kwargs["reasoning_effort"] = os.getenv("LLM_REASONING_EFFORT", "low").strip() or "low"
        self._llm = ChatOpenAI(
            model=model,
            temperature=temperature,
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=2,
            default_headers=self._extra_headers or None,
            **kwargs,
        )

    def _budget(self, max_tokens: int | None) -> int:
        """给推理模型留出思考空间，否则正文会被 finish_reason=length 截空。"""
        wanted = self.max_tokens if max_tokens is None else max_tokens
        return _budget_floor(wanted, thinking=self._thinking)

    def chat(
        self,
        system: str,
        user: str,
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> tuple[str, dict[str, int]]:
        """调用模型；正文被思考挤空时自动加预算重试一次。

        deepseek-v4.1-flash 满档思考，reasoning 与正文共享 max_tokens：
        实测 2500 的预算下偶尔整段预算被思考吃掉，finish_reason=length 而
        content 为空。这种失败与「模型不会答」无关，纯粹是预算问题，所以
        不抛错、直接把预算翻倍再来一次——实验批次里一次这样的失败会丢掉
        整场会议，重试回来的成本远低于重跑。
        """
        base = self._budget(max_tokens)
        budget = base
        started = time.time()
        totals: dict[str, int] = {}
        finish = ""
        for attempt in range(_EMPTY_RETRIES + 1):
            llm = self._llm.bind(
                temperature=self.temperature if temperature is None else temperature,
                max_tokens=budget,
            )
            try:
                response = llm.invoke([SystemMessage(content=system), HumanMessage(content=user)])
            except Exception as exc:  # noqa: BLE001 - 把底层异常统一成可读错误
                raise LLMError(f"LLM 调用失败：{exc}") from exc
            for key, value in usage_from_response(response).items():
                if isinstance(value, int):
                    totals[key] = totals.get(key, 0) + value
            content = response.content
            if isinstance(content, list):
                content = "".join(str(part) for part in content)
            if str(content).strip():
                totals["latency_ms"] = int((time.time() - started) * 1000)
                return str(content), totals
            # 空正文在推理模型上有两个常见成因，错误信息里带出来才查得动：
            # finish_reason=length 是思考把 max_tokens 吃光，content_filter 是审核拦截。
            meta = getattr(response, "response_metadata", None) or {}
            finish = str(meta.get("finish_reason") or "")
            if finish == "content_filter":
                break
            next_budget = min(budget * 2, _EMPTY_RETRY_BUDGET_CAP)
            if next_budget <= budget or attempt == _EMPTY_RETRIES:
                break
            budget = next_budget
        totals["latency_ms"] = int((time.time() - started) * 1000)
        raise LLMError(
            f"LLM 返回空内容（model={self.model}｜finish_reason={finish or '未知'}｜"
            f"max_tokens={base}→{budget}，已重试 {attempt} 次）"
        )

    def chat_json(
        self,
        system: str,
        user: str,
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> tuple[dict[str, Any], dict[str, int]]:
        text, usage = self.chat(
            system, user, temperature=temperature, max_tokens=max_tokens
        )
        try:
            return parse_json_loose(text), usage
        except Exception:  # noqa: BLE001
            repair_system = (
                "你是一个 JSON 修复器。只输出一个合法的 JSON 对象，不要解释，"
                "不要 Markdown 代码块。保留原内容的意思，补齐缺失的括号和引号。"
            )
            repair_user = f"请把下面的内容修复成合法 JSON：\n\n{text[:6000]}"
            fixed, usage2 = self.chat(
                repair_system, repair_user, temperature=0.0, max_tokens=max_tokens
            )
            merged = merge_usage(usage, usage2)
            try:
                return parse_json_loose(fixed), merged
            except Exception as exc:  # noqa: BLE001
                raise LLMError(f"无法解析模型 JSON：{exc}\n原始输出：{text[:500]}") from exc
