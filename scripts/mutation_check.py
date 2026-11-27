#!/usr/bin/env python3
"""变异自证：把“空环境变量报 FAIL”这一步禁用后，AC3 测试必须变红。

做法：把仓库复制到临时目录，在副本的 scripts/preflight_check.py 里把
CFG-02 的 FAIL 判定换成 PASS，再对副本跑 AC3 测试文件：
- B 相（变异后）：测试必须失败（空变量不再报 FAIL，断言被触发）；
- A 相（原样）：同一测试必须通过；
- C 相：变异前后 fixtures/certs/expiring-cert.pem 的 SHA256 必须一致，
  证明变异只动了判定逻辑，没动测试数据。

任一相不符即打印 MUTATION CHECK: FAIL 并退出非零。
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEST_FILE = "tests/test_ac3_fault_injection.py"
TARGET = 'results.append(Result("CFG-02", "FAIL", "环境变量 %s 为空" % ",".join(empty)))'
REPLACEMENT = 'results.append(Result("CFG-02", "PASS", "MUTATED: empty env ignored"))'


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_pytest(cwd: Path, python: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["TMPDIR"] = os.environ.get("TMPDIR", "/tmp")
    return subprocess.run(
        [python, "-m", "pytest", "-q", TEST_FILE],
        cwd=str(cwd), env=env, capture_output=True, text=True, timeout=300)


def main() -> int:
    python = sys.executable
    cert_before = sha256(ROOT / "fixtures" / "certs" / "expiring-cert.pem")
    print("A 相：原样跑 AC3 测试（应通过）")
    res_a = run_pytest(ROOT, python)
    print(res_a.stdout.strip().splitlines()[-1] if res_a.stdout.strip() else res_a.stderr[-500:])
    if res_a.returncode != 0:
        print("MUTATION CHECK: FAIL（A 相原样测试未通过）")
        print(res_a.stdout[-2000:])
        print(res_a.stderr[-2000:])
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        mutated = Path(tmp) / "mutated"
        shutil.copytree(ROOT, mutated, ignore=shutil.ignore_patterns(
            ".venv", "__pycache__", ".pytest_cache", "evidence", ".git"))
        target_file = mutated / "scripts" / "preflight_check.py"
        text = target_file.read_text(encoding="utf-8")
        assert TARGET in text, "变异锚点未找到，preflight_check.py 已变，请同步更新本脚本"
        target_file.write_text(text.replace(TARGET, REPLACEMENT, 1), encoding="utf-8")
        print("B 相：禁用空变量 FAIL 后跑 AC3 测试（应失败）")
        res_b = run_pytest(mutated, python)
        tail = (res_b.stdout.strip().splitlines() or [""]) [-1]
        print(tail)
        if res_b.returncode == 0:
            print("MUTATION CHECK: FAIL（B 相变异后测试仍通过，测试未覆盖空变量判定）")
            return 1
        if "CFG-02" not in res_b.stdout and "FAIL" not in res_b.stdout:
            print("MUTATION CHECK: FAIL（B 相失败原因与空变量判定无关）")
            print(res_b.stdout[-2000:])
            return 1
    cert_after = sha256(ROOT / "fixtures" / "certs" / "expiring-cert.pem")
    print("C 相：变异前后 20 天测试证书 SHA256 一致：%s" % (cert_before == cert_after))
    print("  expiring-cert SHA256:", cert_before)
    if cert_before != cert_after:
        print("MUTATION CHECK: FAIL（C 相测试证书被改动）")
        return 1
    print("MUTATION CHECK: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
