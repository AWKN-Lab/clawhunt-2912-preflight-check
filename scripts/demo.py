#!/usr/bin/env python3
"""演示：好夹具全过、坏夹具分别报 FAIL。

- 好夹具：fixtures/env-good.env + status-good.json + 365 天证书 → 退出码 0。
- 空变量夹具：fixtures/env-empty-var.env → CFG-02 报 FAIL，退出码 1。
- 20 天证书夹具：把 mp 域名的证书换成 fixtures/certs/expiring-cert.pem
  的临时配置 → CRT-04 报 FAIL，退出码 1。
三段都符合预期才打印 DEMO: PASS。
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_checker(extra_args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "preflight_check.py")] + extra_args,
        capture_output=True, text=True, timeout=120,
    )


def main() -> int:
    print("演示 1/3：好夹具（应全 PASS，退出码 0）")
    good = run_checker([])
    print(good.stdout.strip().splitlines()[-1])
    if good.returncode != 0:
        print("DEMO: FAIL（好夹具应退出 0）")
        print(good.stdout[-2000:])
        return 1

    print("演示 2/3：空环境变量夹具（应 CFG-02 FAIL，退出码 1）")
    bad_env = run_checker(["--env-file", str(ROOT / "fixtures" / "env-empty-var.env")])
    fail_lines = [line for line in bad_env.stdout.splitlines() if line.startswith("FAIL CFG-02")]
    print(fail_lines[0] if fail_lines else "(未见 FAIL CFG-02)")
    if bad_env.returncode == 0 or not fail_lines:
        print("DEMO: FAIL（空变量夹具应报 FAIL 且退出码非 0）")
        print(bad_env.stdout[-2000:])
        return 1

    print("演示 3/3：20 天后过期的测试证书（应 CRT-04 FAIL，退出码 1）")
    config = json.loads((ROOT / "config" / "preflight_config.json").read_text(encoding="utf-8"))
    for domain in config["domains"]:
        if domain["id"] == "CRT-04":
            domain["cert"] = "fixtures/certs/expiring-cert.pem"
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        json.dump(config, tmp)
        tmp_config = tmp.name
    bad_cert = run_checker(["--config", tmp_config])
    fail_lines = [line for line in bad_cert.stdout.splitlines() if line.startswith("FAIL CRT-04")]
    print(fail_lines[0] if fail_lines else "(未见 FAIL CRT-04)")
    if bad_cert.returncode == 0 or not fail_lines:
        print("DEMO: FAIL（20 天证书夹具应报 FAIL 且退出码非 0）")
        print(bad_cert.stdout[-2000:])
        return 1

    print("DEMO: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
