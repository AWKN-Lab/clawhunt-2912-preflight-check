"""pytest 共享夹具：跑只读自检脚本、读写临时配置与状态。"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def run_checker(extra_args: list[str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "preflight_check.py")] + (extra_args or []),
        capture_output=True, text=True, timeout=120,
    )


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture()
def temp_config(tmp_path: Path):
    """返回一个写临时配置 JSON 的 helper；可改动后返回路径。"""

    def _make(mutate) -> Path:
        config = load_json(ROOT / "config" / "preflight_config.json")
        mutate(config)
        path = tmp_path / "config.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        return path

    return _make


@pytest.fixture()
def temp_status(tmp_path: Path):
    """返回一个写临时状态 JSON 的 helper；可改动后返回路径。"""

    def _make(mutate) -> Path:
        status = load_json(ROOT / "config" / "status-good.json")
        mutate(status)
        path = tmp_path / "status.json"
        path.write_text(json.dumps(status), encoding="utf-8")
        return path

    return _make


@pytest.fixture()
def temp_env(tmp_path: Path):
    """返回一个写临时 .env 文件的 helper；content 为全文。"""

    def _make(content: str) -> Path:
        path = tmp_path / "test.env"
        path.write_text(content, encoding="utf-8")
        return path

    return _make
