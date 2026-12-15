"""共识阈值的默认值只能有一个来源。

踩过的坑：`fill_gap.py` 的 `--threshold` 曾自己写死 0.85，而 `run_experiment.py`
与 `MeetingConfig` 默认 0.78。结果 v7 的两场补跑、v8 的一场补跑都按 0.85 判定
收敛，汇总表的收敛率混进了另一个阈值的样本。现在三个入口都引用
`meeting.config.DEFAULT_CONSENSUS_THRESHOLD`，用测试钉住。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fill_gap  # noqa: E402
import run_experiment  # noqa: E402
from meeting.config import DEFAULT_CONSENSUS_THRESHOLD, MeetingConfig  # noqa: E402


def test_config_default_threshold():
    config = MeetingConfig(topic="测试议题", options=["方案一", "方案二"])
    assert config.consensus_threshold == 0.78
    assert config.consensus_threshold == DEFAULT_CONSENSUS_THRESHOLD


def test_run_experiment_default_threshold():
    old = sys.argv
    sys.argv = ["run_experiment.py"]
    try:
        args = run_experiment.parse_args()
    finally:
        sys.argv = old
    assert args.threshold == DEFAULT_CONSENSUS_THRESHOLD


def test_fill_gap_default_threshold():
    old = sys.argv
    sys.argv = [
        "fill_gap.py",
        "--append-to",
        "probe",
        "--topic",
        "price_war",
        "--mode",
        "vote",
    ]
    try:
        args = fill_gap.parse_args()
    finally:
        sys.argv = old
    assert args.threshold == DEFAULT_CONSENSUS_THRESHOLD
