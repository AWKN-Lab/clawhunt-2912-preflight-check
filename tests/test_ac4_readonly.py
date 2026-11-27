"""AC4：脚本只做只读检查，代码中没有写操作或配置修改调用。"""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path

from conftest import ROOT, run_checker

SCRIPT = ROOT / "scripts" / "preflight_check.py"

ALLOWED_IMPORTS = {"__future__", "argparse", "json", "re", "subprocess", "sys", "datetime", "pathlib"}


def test_no_write_calls_in_ast():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = ""
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            if name in {"write_text", "write_bytes", "remove", "unlink", "rmdir", "mkdir",
                        "rename", "chmod", "symlink_to", "touch"}:
                violations.append("禁用调用：%s（行 %s）" % (name, node.lineno))
            if name == "open":
                for keyword in node.keywords:
                    if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
                        mode = str(keyword.value.value)
                        if any(ch in mode for ch in "wax+"):
                            violations.append("open 写模式：%s（行 %s）" % (mode, node.lineno))
                for arg in node.args[1:]:
                    if isinstance(arg, ast.Constant) and any(ch in str(arg.value) for ch in "wax+"):
                        violations.append("open 写模式：%s（行 %s）" % (arg.value, node.lineno))
    assert not violations, "; ".join(violations)


def test_only_stdlib_read_imports_and_only_openssl_subprocess():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] in ALLOWED_IMPORTS, "不允许的 import：%s" % alias.name
        if isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] in ALLOWED_IMPORTS, "不允许的 import：%s" % node.module
    source = SCRIPT.read_text(encoding="utf-8")
    assert "urllib" not in source and "requests" not in source and "socket" not in source
    assert "os.environ[" not in source and "os.putenv" not in source
    # 唯一的子进程调用是 openssl 只读解析证书
    assert source.count("subprocess.run") == 1
    assert '"openssl", "x509"' in source


def test_checker_run_does_not_modify_fixtures():
    watched = [
        ROOT / "fixtures" / "env-good.env",
        ROOT / "fixtures" / "env-empty-var.env",
        ROOT / "fixtures" / "certs" / "good-cert.pem",
        ROOT / "fixtures" / "certs" / "expiring-cert.pem",
        ROOT / "config" / "preflight_config.json",
        ROOT / "config" / "status-good.json",
    ]
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
    proc = run_checker([])
    assert proc.returncode == 0, proc.stdout[-1000:]
    after = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
    assert before == after, "自检脚本运行后改动了输入文件"
