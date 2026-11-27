#!/usr/bin/env python3
"""生产上线前只读自检脚本（ClawHunt #2912，S4-GO-009）。

只做只读检查：读 .env 文件、读只读状态 JSON、读证书文件（openssl 只读解析）、
读待扫描目录的文本文件。脚本不修改任何配置或数据，不写任何文件，
不调用任何写接口，不执行任何写命令。

用法：
    python3 scripts/preflight_check.py \
        --env-file fixtures/env-good.env \
        --staging-env-file fixtures/env-staging.env \
        --config config/preflight_config.json \
        --status config/status-good.json \
        --scan-dir fixtures/scan-clean

输出：每个检查项一行 ``PASS|FAIL|SKIP <检查编号> <原因>``；
存在 FAIL 时退出码为 1，否则为 0。末尾一行 SUMMARY 汇总计数。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PLACEHOLDERS = {
    "change_me", "changeme", "todo", "placeholder", "xxx",
    "123456", "password", "test", "your-password", "your_password",
    "your-secret", "your_secret", "none", "null",
}

SECRET_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY"),
    re.compile(r"(?i)(?:password|passwd|secret|api[_-]?key)\s*=\s*['\"]?[A-Za-z0-9_\-]{8,}"),
]


class Result:
    def __init__(self, check_id: str, status: str, reason: str) -> None:
        self.check_id = check_id
        self.status = status
        self.reason = reason

    def line(self) -> str:
        return "%s %s %s" % (self.status, self.check_id, self.reason)


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def is_placeholder(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered in PLACEHOLDERS:
        return True
    return any(token in lowered for token in ("change_me", "changeme", "placeholder", "todo"))


def cert_days_left(cert_path: Path) -> int | None:
    """只读解析证书过期时间，返回剩余整天数；解析失败返回 None。"""
    proc = subprocess.run(
        ["openssl", "x509", "-in", str(cert_path), "-noout", "-enddate"],
        capture_output=True, text=True, timeout=30,
    )
    if proc.returncode != 0:
        return None
    text = proc.stdout.strip()
    if "=" not in text:
        return None
    date_text = text.split("=", 1)[1].strip()
    try:
        expiry = datetime.strptime(date_text, "%b %d %H:%M:%S %Y %Z")
    except ValueError:
        return None
    expiry = expiry.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    return int((expiry - now).total_seconds() // 86400)


def scan_dir_for_secrets(scan_dir: Path) -> list[str]:
    hits: list[str] = []
    for path in sorted(scan_dir.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix not in {".py", ".js", ".ts", ".json", ".yaml", ".yml", ".env", ".txt", ".md"}:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="strict")
        except (UnicodeDecodeError, OSError):
            continue
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                hits.append("%s: %s" % (path.name, pattern.pattern[:40]))
                break
    return hits


def run_checks(env_file: Path, staging_env_file: Path, config_path: Path,
               status_path: Path, scan_dir: Path) -> list[Result]:
    results: list[Result] = []
    config = read_json(config_path)
    status = read_json(status_path)
    env = read_env_file(env_file)
    example = read_env_file(ROOT / config["env_example"])
    staging = read_env_file(staging_env_file)

    # ---- ① 配置组 ----
    missing = sorted(set(example) - set(env))
    if missing:
        results.append(Result("CFG-01", "FAIL", "缺少环境变量：%s" % ",".join(missing)))
    else:
        results.append(Result("CFG-01", "PASS", "环境变量与 .env.example 一一对应，共 %d 项" % len(example)))
    empty = sorted(k for k, v in env.items() if v == "")
    if empty:
        results.append(Result("CFG-02", "FAIL", "环境变量 %s 为空" % ",".join(empty)))
    else:
        results.append(Result("CFG-02", "PASS", "全部 %d 个环境变量均非空" % len(env)))
    placeholders = sorted(k for k, v in env.items() if is_placeholder(v))
    if placeholders:
        results.append(Result("CFG-03", "FAIL", "环境变量 %s 为占位值" % ",".join(placeholders)))
    else:
        results.append(Result("CFG-03", "PASS", "无占位值"))
    debug = env.get("DEBUG", "")
    if debug.lower() in {"false", "0", "no", "off"}:
        results.append(Result("CFG-04", "PASS", "DEBUG 已关闭（DEBUG=%s）" % debug))
    else:
        results.append(Result("CFG-04", "FAIL", "DEBUG 未关闭（DEBUG=%s）" % debug))
    log_level = env.get("LOG_LEVEL", "")
    if log_level == "INFO":
        results.append(Result("CFG-05", "PASS", "日志级别为 INFO"))
    else:
        results.append(Result("CFG-05", "FAIL", "日志级别为 %s，不是 INFO" % log_level))

    # ---- ② 密钥组（自动项）----
    for key, check_id in (("DATABASE_PASSWORD", "KEY-01"), ("JWT_SECRET", "KEY-02"),
                          ("OBJECT_STORAGE_ACCESS_KEY", "KEY-03")):
        prod_value = env.get(key, "")
        staging_value = staging.get(key, "")
        if not prod_value:
            results.append(Result(check_id, "FAIL", "%s 为空" % key))
        elif prod_value == staging_value:
            results.append(Result(check_id, "FAIL", "%s 与试运行环境相同，不是生产专用" % key))
        else:
            results.append(Result(check_id, "PASS", "%s 为生产专用，与试运行不同" % key))
    hits = scan_dir_for_secrets(scan_dir)
    if hits:
        results.append(Result("KEY-04", "FAIL", "扫描到疑似密钥：%s" % "; ".join(hits)))
    else:
        results.append(Result("KEY-04", "PASS", "扫描 %s 未发现密钥" % scan_dir.name))

    # ---- ③ 证书与域名组 ----
    for domain in config["domains"]:
        cert_path = ROOT / domain["cert"]
        if not cert_path.exists():
            results.append(Result(domain["id"], "FAIL", "%s 证书文件缺失：%s" % (domain["name"], domain["cert"])))
            continue
        days = cert_days_left(cert_path)
        if days is None:
            results.append(Result(domain["id"], "SKIP", "%s 证书过期时间解析失败" % domain["name"]))
        elif days >= 30:
            results.append(Result(domain["id"], "PASS", "%s 证书剩余 %d 天，不少于 30 天" % (domain["name"], days)))
        else:
            results.append(Result(domain["id"], "FAIL", "%s 证书剩余 %d 天，少于 30 天" % (domain["name"], days)))
    hsts = status.get("hsts", {})
    hsts_bad = [d["name"] for d in config["domains"] if not hsts.get(d["name"], False)]
    if hsts_bad:
        results.append(Result("CRT-05", "FAIL", "未开启 HSTS：%s" % ",".join(hsts_bad)))
    else:
        results.append(Result("CRT-05", "PASS", "全部 %d 个域名已开启 HSTS" % len(config["domains"])))
    configured = set(status.get("wechat_domains_configured", []))
    expected = config["expected_wechat_domains"]
    missing_wechat = [d for d in expected if d not in configured]
    if missing_wechat:
        results.append(Result("CRT-06", "FAIL", "小程序合法域名未配置：%s" % ",".join(missing_wechat)))
    else:
        results.append(Result("CRT-06", "PASS", "小程序合法域名已配置：%s" % ",".join(expected)))

    # ---- ④ 数据库组 ----
    pg_version = str(status.get("postgres_version", ""))
    if pg_version.startswith("16."):
        results.append(Result("DB-01", "PASS", "PostgreSQL 版本为 %s" % pg_version))
    else:
        results.append(Result("DB-01", "FAIL", "PostgreSQL 版本为 %s，不是 16" % pg_version))
    pgvector = str(status.get("pgvector_version", ""))
    if pgvector:
        results.append(Result("DB-02", "PASS", "pgvector 扩展版本为 %s" % pgvector))
    else:
        results.append(Result("DB-02", "FAIL", "pgvector 扩展未安装"))
    if status.get("alembic_head") is True:
        results.append(Result("DB-03", "PASS", "Alembic 版本为 head"))
    else:
        results.append(Result("DB-03", "FAIL", "Alembic 版本不是 head"))
    pool_max = status.get("pool_max")
    if isinstance(pool_max, int) and 0 < pool_max <= int(config["pool_max_limit"]):
        results.append(Result("DB-04", "PASS", "连接池上限为 %d，不超过 %d" % (pool_max, int(config["pool_max_limit"]))))
    else:
        results.append(Result("DB-04", "FAIL", "连接池上限为 %s，不在 1-%d 内" % (pool_max, int(config["pool_max_limit"]))))
    if status.get("slow_query_log") is True:
        results.append(Result("DB-05", "PASS", "慢查询日志已开启"))
    else:
        results.append(Result("DB-05", "FAIL", "慢查询日志未开启"))

    # ---- ⑤ 容量组 ----
    cpu_used = status.get("cpu_used_pct")
    if isinstance(cpu_used, (int, float)) and cpu_used <= 60:
        results.append(Result("CAP-01", "PASS", "CPU 已用 %s%%，余量不少于 40%%" % cpu_used))
    else:
        results.append(Result("CAP-01", "FAIL", "CPU 已用 %s%%，余量少于 40%%" % cpu_used))
    mem_used = status.get("mem_used_pct")
    if isinstance(mem_used, (int, float)) and mem_used <= 60:
        results.append(Result("CAP-02", "PASS", "内存已用 %s%%，余量不少于 40%%" % mem_used))
    else:
        results.append(Result("CAP-02", "FAIL", "内存已用 %s%%，余量少于 40%%" % mem_used))
    disk_free = status.get("disk_free_pct")
    if isinstance(disk_free, (int, float)) and disk_free >= 40:
        results.append(Result("CAP-03", "PASS", "磁盘余量为 %s%%，不少于 40%%" % disk_free))
    else:
        results.append(Result("CAP-03", "FAIL", "磁盘余量为 %s%%，少于 40%%" % disk_free))
    per_contact = int(config["per_contact_bytes"])
    required = 100 * 10 * 3 * per_contact
    available = status.get("storage_available_bytes")
    if isinstance(available, int) and available >= required:
        results.append(Result("CAP-04", "PASS", "存储按 100 家 x 10 联系人 x 3 倍冗余估算需 %d 字节，可用 %d 字节" % (required, available)))
    else:
        results.append(Result("CAP-04", "FAIL", "存储按 100 家 x 10 联系人 x 3 倍冗余估算需 %d 字节，可用 %s 字节" % (required, available)))

    # ---- ⑥ 备份组 ----
    if status.get("backup_enabled") is True:
        results.append(Result("BKP-01", "PASS", "自动备份策略已启用"))
    else:
        results.append(Result("BKP-01", "FAIL", "自动备份策略未启用"))
    if status.get("last_restore_drill_ok") is True:
        results.append(Result("BKP-02", "PASS", "最近一次恢复演练成功"))
    else:
        results.append(Result("BKP-02", "FAIL", "最近一次恢复演练未成功"))
    retention = status.get("backup_retention_days")
    if isinstance(retention, int) and retention >= int(config["backup_retention_days_min"]):
        results.append(Result("BKP-03", "PASS", "备份保留期为 %d 天" % retention))
    else:
        results.append(Result("BKP-03", "FAIL", "备份保留期为 %s 天，少于 %d 天" % (retention, int(config["backup_retention_days_min"]))))

    # ---- ⑦ 安全组 ----
    groups = status.get("security_groups", [])
    public_ports = sorted(g["port"] for g in groups if g.get("public") is True)
    if public_ports == [443]:
        results.append(Result("SEC-01", "PASS", "安全组对公网只开放 443"))
    else:
        results.append(Result("SEC-01", "FAIL", "安全组对公网开放端口为 %s，不只是 443" % public_ports))
    admin_ports = set(config["admin_ports"])
    public_admin = sorted(admin_ports & set(public_ports))
    if not public_admin:
        results.append(Result("SEC-02", "PASS", "管理端口 %s 均未对公网开放" % sorted(admin_ports)))
    else:
        results.append(Result("SEC-02", "FAIL", "管理端口对公网开放：%s" % public_admin))
    if status.get("bucket_public") is False:
        results.append(Result("SEC-03", "PASS", "对象存储桶非公开"))
    else:
        results.append(Result("SEC-03", "FAIL", "对象存储桶为公开"))

    # ---- 需人工核验项：一律 SKIP 并写明原因 ----
    for manual in config["manual"]:
        results.append(Result(manual["id"], "SKIP", manual["reason"]))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生产上线前只读自检（只读，不改配置与数据）")
    parser.add_argument("--env-file", default=str(ROOT / "fixtures" / "env-good.env"))
    parser.add_argument("--staging-env-file", default=str(ROOT / "fixtures" / "env-staging.env"))
    parser.add_argument("--config", default=str(ROOT / "config" / "preflight_config.json"))
    parser.add_argument("--status", default=str(ROOT / "config" / "status-good.json"))
    parser.add_argument("--scan-dir", default=str(ROOT / "fixtures" / "scan-clean"))
    args = parser.parse_args(argv)
    results = run_checks(Path(args.env_file), Path(args.staging_env_file),
                         Path(args.config), Path(args.status), Path(args.scan_dir))
    for result in results:
        print(result.line())
    n_pass = sum(1 for r in results if r.status == "PASS")
    n_fail = sum(1 for r in results if r.status == "FAIL")
    n_skip = sum(1 for r in results if r.status == "SKIP")
    print("SUMMARY: %d PASS, %d FAIL, %d SKIP" % (n_pass, n_fail, n_skip))
    return 1 if n_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
