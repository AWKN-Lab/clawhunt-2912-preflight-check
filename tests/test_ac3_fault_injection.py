"""AC3：故意设置 1 个空环境变量和 1 张 20 天后过期的测试证书，脚本分别报 FAIL。"""

from __future__ import annotations

from conftest import ROOT, run_checker


def test_empty_env_var_reports_fail(tmp_path=None):
    proc = run_checker(["--env-file", str(ROOT / "fixtures" / "env-empty-var.env")])
    assert proc.returncode != 0, "空环境变量应退出非 0"
    fail_lines = [line for line in proc.stdout.splitlines() if line.startswith("FAIL CFG-02")]
    assert fail_lines, "空环境变量应报 FAIL CFG-02：%s" % proc.stdout[-1000:]
    assert "DATABASE_PASSWORD" in fail_lines[0], "FAIL 原因应指明是哪个变量为空"


def test_expiring_cert_reports_fail(temp_config):
    config_path = temp_config(lambda c: [
        d.update({"cert": "fixtures/certs/expiring-cert.pem"})
        for d in c["domains"] if d["id"] == "CRT-04"
    ])
    proc = run_checker(["--config", str(config_path)])
    assert proc.returncode != 0, "20 天证书应退出非 0"
    fail_lines = [line for line in proc.stdout.splitlines() if line.startswith("FAIL CRT-04")]
    assert fail_lines, "20 天证书应报 FAIL CRT-04：%s" % proc.stdout[-1000:]
    assert "少于 30 天" in fail_lines[0], "FAIL 原因应写明少于 30 天"


def test_both_faults_report_two_fails(temp_config):
    config_path = temp_config(lambda c: [
        d.update({"cert": "fixtures/certs/expiring-cert.pem"})
        for d in c["domains"] if d["id"] == "CRT-04"
    ])
    proc = run_checker([
        "--env-file", str(ROOT / "fixtures" / "env-empty-var.env"),
        "--config", str(config_path),
    ])
    assert proc.returncode != 0
    fail_ids = [line.split()[1] for line in proc.stdout.splitlines() if line.startswith("FAIL ")]
    assert "CFG-02" in fail_ids and "CRT-04" in fail_ids, "两处故障应分别报 FAIL：%s" % fail_ids
