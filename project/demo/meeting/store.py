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


def save_run(
    state: Mapping[str, Any],
    config: MeetingConfig,
    run_id: str | None = None,
) -> Path:
    runs_dir = Path(config.runs_dir)
    run_id = run_id or new_run_id(config)
    target = runs_dir / run_id
    target.mkdir(parents=True, exist_ok=True)

    facts = build_report_facts(state, config)
    rounds = state.get("rounds", [])

    _write_json(target / "config.json", config.to_dict())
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
    }
    _write_json(target / "summary.json", summary)
    return target


def list_runs(runs_dir: str = "runs") -> list[dict[str, Any]]:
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
    return data
