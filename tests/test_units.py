"""单元测试：各检查项的判定边界（占位值、DEBUG、证书、容量、安全、备份等）。"""

from __future__ import annotations

import sys

import pytest

from conftest import ROOT, SCRIPTS, run_checker

sys.path.insert(0, str(SCRIPTS))
import preflight_check  # noqa: E402


def fail_ids(output: str) -> list[str]:
    return [line.split()[1] for line in output.splitlines() if line.startswith("FAIL ")]


def pass_ids(output: str) -> list[str]:
    return [line.split()[1] for line in output.splitlines() if line.startswith("PASS ")]


@pytest.mark.parametrize("value", ["CHANGE_ME", "change_me", "TODO", "xxx", "placeholder", "123456"])
def test_placeholder_values_detected(value):
    assert preflight_check.is_placeholder(value) is True


@pytest.mark.parametrize("value", ["prod-db-pass-EXAMPLE-ONLY-1", "s3cr3t-value-9", "INFO"])
def test_normal_values_not_placeholders(value):
    assert preflight_check.is_placeholder(value) is False


def test_good_cert_has_at_least_30_days_left():
    days = preflight_check.cert_days_left(ROOT / "fixtures" / "certs" / "good-cert.pem")
    assert days is not None and days >= 30, "好证书剩余 %s 天" % days


def test_expiring_cert_has_less_than_30_days_left():
    days = preflight_check.cert_days_left(ROOT / "fixtures" / "certs" / "expiring-cert.pem")
    assert days is not None and 0 <= days < 30, "20 天证书剩余 %s 天" % days


def test_debug_true_fails_cfg04(temp_env):
    env_path = temp_env((ROOT / "fixtures" / "env-good.env").read_text(encoding="utf-8").replace("DEBUG=false", "DEBUG=true"))
    proc = run_checker(["--env-file", str(env_path)])
    assert "CFG-04" in fail_ids(proc.stdout)


def test_log_level_debug_fails_cfg05(temp_env):
    env_path = temp_env((ROOT / "fixtures" / "env-good.env").read_text(encoding="utf-8").replace("LOG_LEVEL=INFO", "LOG_LEVEL=DEBUG"))
    proc = run_checker(["--env-file", str(env_path)])
    assert "CFG-05" in fail_ids(proc.stdout)


def test_missing_env_key_fails_cfg01(temp_env):
    content = (ROOT / "fixtures" / "env-good.env").read_text(encoding="utf-8")
    content = "\n".join(line for line in content.splitlines() if not line.startswith("REDIS_URL"))
    env_path = temp_env(content + "\n")
    proc = run_checker(["--env-file", str(env_path)])
    assert "CFG-01" in fail_ids(proc.stdout)


def test_staging_same_jwt_secret_fails_key02(temp_env):
    staging = temp_env((ROOT / "fixtures" / "env-good.env").read_text(encoding="utf-8"))
    proc = run_checker(["--staging-env-file", str(staging)])
    assert "KEY-02" in fail_ids(proc.stdout)


def test_secret_scan_bad_dir_fails_key04():
    proc = run_checker(["--scan-dir", str(ROOT / "fixtures" / "scan-bad")])
    assert "KEY-04" in fail_ids(proc.stdout)


def test_secret_scan_clean_dir_passes_key04():
    proc = run_checker([])
    assert "KEY-04" in pass_ids(proc.stdout)


def test_pool_max_over_limit_fails_db04(temp_status):
    status_path = temp_status(lambda s: s.update({"pool_max": 200}))
    proc = run_checker(["--status", str(status_path)])
    assert "DB-04" in fail_ids(proc.stdout)


def test_alembic_not_head_fails_db03(temp_status):
    status_path = temp_status(lambda s: s.update({"alembic_head": False}))
    proc = run_checker(["--status", str(status_path)])
    assert "DB-03" in fail_ids(proc.stdout)


def test_cpu_over_60_fails_cap01(temp_status):
    status_path = temp_status(lambda s: s.update({"cpu_used_pct": 80}))
    proc = run_checker(["--status", str(status_path)])
    assert "CAP-01" in fail_ids(proc.stdout)


def test_disk_free_low_fails_cap03(temp_status):
    status_path = temp_status(lambda s: s.update({"disk_free_pct": 25}))
    proc = run_checker(["--status", str(status_path)])
    assert "CAP-03" in fail_ids(proc.stdout)


def test_storage_estimate_shortage_fails_cap04(temp_status):
    status_path = temp_status(lambda s: s.update({"storage_available_bytes": 1000}))
    proc = run_checker(["--status", str(status_path)])
    assert "CAP-04" in fail_ids(proc.stdout)


def test_backup_drill_failed_fails_bkp02(temp_status):
    status_path = temp_status(lambda s: s.update({"last_restore_drill_ok": False}))
    proc = run_checker(["--status", str(status_path)])
    assert "BKP-02" in fail_ids(proc.stdout)


def test_extra_public_port_fails_sec01_and_sec02(temp_status):
    def mutate(s):
        s["security_groups"].append({"port": 22, "public": True})
    status_path = temp_status(mutate)
    proc = run_checker(["--status", str(status_path)])
    assert "SEC-01" in fail_ids(proc.stdout)
    assert "SEC-02" in fail_ids(proc.stdout)


def test_public_bucket_fails_sec03(temp_status):
    status_path = temp_status(lambda s: s.update({"bucket_public": True}))
    proc = run_checker(["--status", str(status_path)])
    assert "SEC-03" in fail_ids(proc.stdout)


def test_hsts_missing_fails_crt05(temp_status):
    status_path = temp_status(lambda s: s["hsts"].update({"api.example.test": False}))
    proc = run_checker(["--status", str(status_path)])
    assert "CRT-05" in fail_ids(proc.stdout)


def test_wechat_domain_missing_fails_crt06(temp_status):
    status_path = temp_status(lambda s: s.update({"wechat_domains_configured": ["api.example.test"]}))
    proc = run_checker(["--status", str(status_path)])
    assert "CRT-06" in fail_ids(proc.stdout)
