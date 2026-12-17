"""测试公共 fixture：隔离内存限流器，避免同一进程内跨用例误触发 429。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from backend import main as backend_main  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    backend_main.reset_rate_limiter()
    yield
    backend_main.reset_rate_limiter()
