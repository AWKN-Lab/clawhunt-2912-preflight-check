# clawhunt-2912-preflight-check

ClawHunt #2912（S4-GO-009）最小可验证样品：会员空间平台生产上线前技术检查表与只读自检脚本。

## 交付内容

- `CHECKLIST.md`：技术检查表，42 项，分 7 组（配置、密钥、证书与域名、数据库、容量、备份、安全），每组 6 项。
- `scripts/preflight_check.py`：只读自检脚本。读 .env 文件、只读状态 JSON、证书文件（openssl 只读解析）与待扫描目录；不修改任何配置或数据，不写任何文件，不调用任何写接口。每个检查项输出一行 `PASS / FAIL / SKIP` 与原因，存在 FAIL 时退出码非 0。
- `tests/`：pytest 测试 42 项，覆盖 5 条验收标准与各检查项判定边界。
- `config/`：自检配置（域名与证书、手动核验项清单）与只读状态样例（mock 接口替身）。
- `fixtures/`：好夹具、空变量夹具、20 天后过期的测试证书（openssl 自签，CN 为虚构域名）、密钥扫描干净/坏夹具。只用虚构测试数据。

## 一键复跑

```bash
bash setup.sh
```

自测四步：演示（好夹具全过、空变量与 20 天证书分别报 FAIL）→ pytest → 变异自证 → MANIFEST 核验；全部通过末尾打印 `SELFTEST: PASS`。

实测（Python 3.12.3，pytest，OpenSSL 3.0.13）：

- pytest：42 passed in 7.91s（见 `evidence/pytest-20261127.log`）
- 演示：DEMO: PASS（见 `evidence/demo-20261127.log`）
- 变异自证：MUTATION CHECK: PASS（见 `evidence/mutation-20261127.log`）
- MANIFEST：sha256sum -c 全 OK（见 setup.sh 输出）
- 好夹具自检：SUMMARY: 30 PASS, 0 FAIL, 12 SKIP（30 项自动检查全过，12 项人工核验项为 SKIP）

## 直接跑自检脚本

```bash
python3 scripts/preflight_check.py
python3 scripts/preflight_check.py --env-file fixtures/env-empty-var.env  # 应报 FAIL CFG-02，退出码 1
```

参数：`--env-file`（生产 .env）、`--staging-env-file`（试运行 .env，用于比对密钥是否生产专用）、`--config`（检查配置）、`--status`（只读状态 JSON）、`--scan-dir`（待扫描代码目录）。

## 哪些项需人工核验

12 项人工项脚本输出 SKIP 并写明原因，见 `CHECKLIST.md` 与 `config/preflight_config.json` 的 `manual` 清单：CFG-06、KEY-05、KEY-06、DB-06、CAP-05、CAP-06、BKP-04、BKP-05、BKP-06、SEC-04、SEC-05、SEC-06。人工项须在 T-1 天执行前全部核验完毕并留记录，SKIP 不是通过。

## 对接点（生产落库时换真实接口）

- `--status` 指向的只读状态 JSON 是 mock 接口替身：生产改为读真实只读接口（PostgreSQL 版本、Alembic head、连接池、慢查询日志、容量、安全组、备份状态、HSTS、小程序合法域名）。
- `--env-file` / `--staging-env-file` 改为读真实生产与试运行环境变量（只读，不写回）。
- 证书路径改到真实证书文件；密钥扫描的 `--scan-dir` 改为真实代码仓库检出目录，镜像层扫描（KEY-05）仍须人工用开源扫描工具跑并附报告。
- 容量估算口径：100 家会员企业 × 平均 10 名联系人 × 3 倍冗余 × 单联系人 20480 字节 = 61440000 字节，见 CAP-04。

## 只读保证

`scripts/preflight_check.py` 只用 `open` 读、`path.read_text`、json 解析与一次 `openssl x509 -noout -enddate` 只读调用；测试 `tests/test_ac4_readonly.py` 用 AST 扫描禁止一切写调用，并核对运行前后夹具文件 SHA256 不变。
