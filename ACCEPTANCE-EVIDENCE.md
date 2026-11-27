# 验收证据（ClawHunt #2912，S4-GO-009）

实测环境：Python 3.12.3，pytest，OpenSSL 3.0.13。证据日志在 `evidence/`。

## AC1：检查表不少于 35 项，覆盖配置、密钥、证书与域名、数据库、容量、备份、安全 7 组

- `CHECKLIST.md` 共 42 项，每组 6 项：配置 CFG-01–CFG-06、密钥 KEY-01–KEY-06、证书与域名 CRT-01–CRT-06、数据库 DB-01–DB-06、容量 CAP-01–CAP-06、备份 BKP-01–BKP-06、安全 SEC-01–SEC-06。
- 测试 `tests/test_ac1_checklist.py`：4 项通过（总数不少于 35、7 组齐全、编号唯一、每组 6 项）。

## AC2：脚本对每个可自动化项输出 PASS / FAIL / SKIP 与原因，存在 FAIL 时退出码非 0

- 好夹具运行：42 行检查项输出，每行 `PASS|FAIL|SKIP <编号> <原因>`，汇总 `SUMMARY: 30 PASS, 0 FAIL, 12 SKIP`（30 项自动检查全过，12 项人工核验项为 SKIP）。
- 故障夹具运行：磁盘余量 25% 时报 `FAIL CAP-03`，退出码 1（见 `tests/test_ac2_output.py`）。
- 测试 `tests/test_ac2_output.py`：5 项通过。

## AC3：故意设置 1 个空环境变量和 1 张 20 天后过期的测试证书，脚本分别报 FAIL（附测试输出）

- 空环境变量（`fixtures/env-empty-var.env`，DATABASE_PASSWORD 为空）：
  - `FAIL CFG-02 环境变量 DATABASE_PASSWORD 为空`
  - `SUMMARY: 28 PASS, 2 FAIL, 12 SKIP`，退出码 1
  - 完整输出见 `evidence/ac3-empty-env-20261127.log`
- 20 天后过期的测试证书（`fixtures/certs/expiring-cert.pem`，openssl 自签，notAfter=Dec 17 15:28:59 2026 GMT）：
  - `FAIL CRT-04 mp.example.test 证书剩余 19 天，少于 30 天`
  - `SUMMARY: 29 PASS, 1 FAIL, 12 SKIP`，退出码 1
  - 完整输出见 `evidence/ac3-expiring-cert-20261127.log`
- 测试 `tests/test_ac3_fault_injection.py`：3 项通过。

## AC4：脚本只做只读检查，代码中没有写操作或配置修改调用

- `scripts/preflight_check.py` 只读：读 .env 文件、读只读状态 JSON、读证书文件（一次 `openssl x509 -noout -enddate` 只读调用）、读待扫描目录文本文件；无写文件、无写接口、无写命令调用。
- 测试 `tests/test_ac4_readonly.py`：3 项通过——AST 扫描无写调用（open 写模式、write_text/write_bytes、remove/unlink/rmdir/mkdir/rename/chmod 均无）；import 白名单（argparse/json/re/subprocess/sys/datetime/pathlib/__future__）；运行前后 6 个夹具与配置文件 SHA256 不变。

## AC5：pytest 测试全部通过并附运行结果

- `42 passed in 7.91s`，完整输出见 `evidence/pytest-20261127.log`。
- 测试分布：AC1 4 项、AC2 5 项、AC3 3 项、AC4 3 项、单元判定边界 27 项（含占位值 9 项参数化、证书天数 2 项、其余 16 项）。

## 变异自证与一键复跑

- 变异自证：MUTATION CHECK: PASS（A 相 AC3 原样 3 passed；B 相禁用空变量 FAIL 后 AC3 测试 2 failed、1 passed；C 相变异前后 20 天测试证书 SHA256 一致 512c6ac843d7ea640538710ee70a1cabfc8c51d13ee8e820c3db89a946e79b8a）。见 `evidence/mutation-20261127.log`。
- 演示：DEMO: PASS（好夹具全过、空变量报 FAIL CFG-02、20 天证书报 FAIL CRT-04）。见 `evidence/demo-20261127.log`。
- 一键复跑：`bash setup.sh`，末尾打印 `SELFTEST: PASS`。MANIFEST 清单不含 MANIFEST 自身与自测输出日志 `evidence/selftest-setup-sh-20261127.log`（后者写入即改变自身哈希，无法列入清单自证；该日志仍在仓内，README 已写明）。
