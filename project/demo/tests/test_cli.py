"""run_cli 的参数继承：命令行 > 场景模板 > 全局默认。

踩过的坑：--rounds 曾经硬编码默认 8，把 quick_poll 场景的「单轮」和 design_review 的
「4 轮」全部覆盖成 8 轮，跑出来的成本和实验报告里的场景描述对不上。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run_cli  # noqa: E402


def _cfg(*argv: str):
    old = sys.argv
    sys.argv = ["run_cli.py", *argv]
    try:
        return run_cli.build_config(run_cli.parse_args())
    finally:
        sys.argv = old


def test_scenario_supplies_mode_rounds_feedback():
    config = _cfg("--scenario", "quick_poll")
    assert config.mode == "vote"
    assert config.max_rounds == 1
    assert config.feedback == "none"


def test_scenario_free_chat_keeps_distribution_feedback():
    config = _cfg("--scenario", "product_brainstorm")
    assert config.mode == "free_chat"
    assert config.feedback == "distribution"


def test_cli_flags_win_over_scenario():
    config = _cfg("--scenario", "design_review", "--rounds", "2", "--mode", "free_chat")
    assert config.mode == "free_chat"
    assert config.max_rounds == 2


def test_plain_preset_uses_global_defaults():
    config = _cfg("--preset", "2")
    assert config.mode == "delphi"
    assert config.max_rounds == 8
    assert config.feedback == "distribution"


@pytest.mark.parametrize("scenario", ["design_review", "budget_decision", "product_brainstorm", "quick_poll"])
def test_every_scenario_builds_a_valid_config(scenario):
    config = _cfg("--scenario", scenario)
    config.validate()
