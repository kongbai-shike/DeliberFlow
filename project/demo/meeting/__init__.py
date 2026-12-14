"""多智能体圆桌会议原型：独立历史视图 + 分布共识 + 未解决异议。"""

from .config import (
    AGENT_LIBRARY,
    DEFAULT_AGENT_IDS,
    OPTIONAL_AGENT_IDS,
    PRESET_TOPICS,
    AgentSpec,
    MeetingConfig,
    agent_specs,
)
from .graph import build_graph, build_initial_state, iter_meeting, run_meeting

__all__ = [
    "AGENT_LIBRARY",
    "DEFAULT_AGENT_IDS",
    "OPTIONAL_AGENT_IDS",
    "PRESET_TOPICS",
    "AgentSpec",
    "MeetingConfig",
    "agent_specs",
    "build_graph",
    "build_initial_state",
    "iter_meeting",
    "run_meeting",
]
