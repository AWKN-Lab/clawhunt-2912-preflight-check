"""AC2：脚本对每个可自动化项输出 PASS / FAIL / SKIP 与原因，存在 FAIL 时退出码非 0。"""

from __future__ import annotations

import json
import re
from pathlib import Path

from conftest import ROOT, load_json, run_checker

LINE_RE = re.compile(r"^(PASS|FAIL|SKIP) ([A-Z]+-\d\d) (.+)$")
MANUAL_IDS = {m["id"] for m in load_json(ROOT / "config" / "preflight_config.json")["manual"]}


def item_lines(output: str) -> list[tuple[str, str, str]]:
    lines = []
    for line in output.splitlines():
        match = LINE_RE.match(line)
        if match:
            lines.append((match.group(1), match.group(2), match.group(3)))
    return lines


def test_good_fixture_exits_zero_with_42_item_lines():
    proc = run_checker([])
    assert proc.returncode == 0, proc.stdout[-2000:]
    lines = item_lines(proc.stdout)
    assert len(lines) == 42, "应输出 42 行检查项，实际 %d 行" % len(lines)


def test_good_fixture_summary_counts():
    proc = run_checker([])
    assert "SUMMARY: 30 PASS, 0 FAIL, 12 SKIP" in proc.stdout, proc.stdout[-500:]


def test_each_reason_non_empty_and_ids_cover_checklist():
    proc = run_checker([])
    lines = item_lines(proc.stdout)
    assert all(reason.strip() for _, _, reason in lines), "有检查项没有写原因"
    ids = {check_id for _, check_id, _ in lines}
    text = (ROOT / "CHECKLIST.md").read_text(encoding="utf-8")
    checklist_ids = set(re.findall(r"(CFG|KEY|CRT|DB|CAP|BKP|SEC)-\d\d", text))
    checklist_ids = {"%s-%s" % (g, n) for g, n in
                     re.findall(r"(CFG|KEY|CRT|DB|CAP|BKP|SEC)-(\d\d)", text)}
    assert ids == checklist_ids, "脚本输出编号与检查表不一致，缺 %s，多 %s" % (
        checklist_ids - ids, ids - checklist_ids)


def test_fail_exit_code_nonzero(temp_status):
    status_path = temp_status(lambda s: s.update({"disk_free_pct": 25}))
    proc = run_checker(["--status", str(status_path)])
    assert proc.returncode != 0, "磁盘余量不足应退出非 0"
    fail_lines = [line for line in proc.stdout.splitlines() if line.startswith("FAIL CAP-03")]
    assert fail_lines, "磁盘余量不足应报 FAIL CAP-03：%s" % proc.stdout[-1000:]


def test_manual_items_are_skip_with_reason():
    proc = run_checker([])
    lines = item_lines(proc.stdout)
    skipped = {check_id for status, check_id, _ in lines if status == "SKIP"}
    assert skipped == MANUAL_IDS, "人工项应全部 SKIP，实际 SKIP 为 %s" % skipped
    for status, check_id, reason in lines:
        if status == "SKIP":
            assert "需人工核验" in reason, "%s 的 SKIP 原因未写明需人工核验" % check_id
