"""运行存档：每场会议落盘到 runs/<run_id>/，方便 UI 回看与论文复现。"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from .config import MeetingConfig
from .report import build_report_facts


def _slug(text: str, limit: int = 24) -> str:
    text = re.sub(r"[\\/:*?\"<>|\s]+", "-", text.strip())
    return text[:limit].strip("-") or "meeting"


def new_run_id(config: MeetingConfig) -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{_slug(config.topic)}"


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def validate_run_id(run_id: str) -> str:
    """校验 run_id 不含路径穿越/分隔符，防止 /api/runs/{run_id} 越界读盘。"""
    text = str(run_id or "").strip()
    if (
        not text
        or text in {".", ".."}
        or ".." in text
        or "/" in text
        or "\\" in text
        or "\x00" in text
        or Path(text).name != text
    ):
        raise ValueError("非法的运行记录 ID")
    return text


def run_dir_for(runs_dir: str | Path, run_id: str) -> Path:
    """返回 runs_dir 下经过穿越校验的存档目录（允许目录尚不存在）。"""
    clean = validate_run_id(run_id)
    root = Path(runs_dir).resolve()
    target = (root / clean).resolve()
    if target.parent != root:
        raise ValueError("非法的运行记录 ID")
    return target


def save_run(
    state: Mapping[str, Any],
    config: MeetingConfig,
    run_id: str | None = None,
    *,
    client_id: str = "",
) -> Path:
    runs_dir = Path(config.runs_dir)
    run_id = run_id or new_run_id(config)
    target = runs_dir / run_id
    target.mkdir(parents=True, exist_ok=True)

    facts = build_report_facts(state, config)
    rounds = state.get("rounds", [])

    # 立场选项若没显式配置，这里落盘成「本场实际使用的兜底四档」，
    # 否则回放时只知道有 stance 数值、不知道每个 id 对应什么文案。
    config_dict = config.to_dict()
    if not config_dict.get("stance_options"):
        config_dict["stance_options"] = config.resolve_stance_options()

    _write_json(target / "config.json", config_dict)
    _write_json(target / "agents.json", state.get("agents", []))
    _write_json(target / "transcript.json", state.get("turns", []))
    _write_json(target / "metrics.json", rounds)
    _write_json(target / "facts.json", facts)
    _write_json(target / "usage.json", state.get("usage", {}))
    (target / "report.md").write_text(state.get("report", ""), encoding="utf-8")

    summary = {
        "run_id": run_id,
        "topic": config.topic,
        "mode": config.mode,
        "status": facts.get("status"),
        "status_label": facts.get("status_label"),
        "consensus": facts.get("consensus"),
        "recommended_option": facts.get("recommended_option"),
        "recommended_probability": facts.get("recommended_probability"),
        "confidence": facts.get("confidence"),
        "rounds_held": facts.get("rounds_held"),
        "unresolved_count": len(facts.get("unresolved", [])),
        "drift_count": len([d for d in facts.get("drift", []) if d.get("label") == "drift"]),
        # S5 决策裁定：历史列表要能直接看出「那场会最后裁了什么」，不用点进去读报告。
        "decision_verdict": (facts.get("decision") or {}).get("verdict", ""),
        "decision_label": (facts.get("decision") or {}).get("label", ""),
        "decision_headline": (facts.get("decision") or {}).get("headline", ""),
        "created_at": datetime.now().isoformat(timespec="seconds"),
        # 立场通道是后加的：列表页要能标出「这场有细粒度立场」，
        # 没有这个字段的老存档在界面上不会出现 v2 徽标。
        "stance_options": config_dict.get("stance_options") or [],
        "stance_ready": bool(config_dict.get("stance_options"))
        and any(turn.get("stance_distribution") for turn in state.get("turns", [])),
        # 浏览器本地生成的匿名标识：只用于「仅看本机」筛选，不参与访问控制。
        # 空字符串代表 CLI / 旧存档 / 未带客户端标识的公共历史。
        "owner_client_id": str(client_id or "").strip()[:128],
    }
    _write_json(target / "summary.json", summary)
    return target


def list_runs(
    runs_dir: str = "runs", *, owner_client_id: str | None = None
) -> list[dict[str, Any]]:
    root = Path(runs_dir)
    if not root.exists():
        return []
    items = []
    for path in sorted(root.iterdir(), reverse=True):
        summary_path = path / "summary.json"
        if not summary_path.exists():
            continue
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if owner_client_id is not None:
            owner = str(summary.get("owner_client_id") or "")
            if owner != str(owner_client_id).strip()[:128]:
                continue
        summary["path"] = str(path)
        items.append(summary)
    return items


def load_run(path: str | Path) -> dict[str, Any]:
    target = Path(path)
    data: dict[str, Any] = {"path": str(target)}
    for name in ("config", "agents", "transcript", "metrics", "facts", "usage", "summary"):
        file = target / f"{name}.json"
        if file.exists():
            data[name] = json.loads(file.read_text(encoding="utf-8"))
    report = target / "report.md"
    data["report"] = report.read_text(encoding="utf-8") if report.exists() else ""
    return normalize_loaded_run(data)


def normalize_loaded_run(data: dict[str, Any]) -> dict[str, Any]:
    """旧存档兼容层：缺立场字段时补 null，前端照常渲染、绝不 KeyError。

    新版才有 stance_options / agent_stances / stance_distribution；
    runs/ 与 project/experiments/ 里几十份旧 JSON 都没有这些键，
    在这里统一补齐，比让每个读取方各写一遍 .get() 更可靠。
    """
    config = data.get("config")
    if isinstance(config, dict):
        config.setdefault("stance_options", None)
    if "stance_options" not in data:
        data["stance_options"] = (
            config.get("stance_options") if isinstance(config, dict) else None
        )

    rounds = data.get("metrics")
    if isinstance(rounds, list):
        for item in rounds:
            if not isinstance(item, dict):
                continue
            item.setdefault("stance_options", None)
            item.setdefault("agent_stances", None)
            item.setdefault("mean_stance", None)
            # 旧口径叫 movement；新页面统一读 displacement，这里补一个别名。
            item.setdefault("displacement", item.get("movement"))

    turns = data.get("transcript")
    if isinstance(turns, list):
        for turn in turns:
            if not isinstance(turn, dict):
                continue
            turn.setdefault("stance_distribution", None)
            turn.setdefault("top_stance_id", None)
            turn.setdefault("top_stance_label", None)
            turn.setdefault("top_stance_weight", None)
    return data
