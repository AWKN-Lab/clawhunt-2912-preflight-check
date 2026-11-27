"""AC1：检查表不少于 35 项，覆盖 7 组。"""

from __future__ import annotations

import re
from pathlib import Path

from conftest import ROOT

CHECKLIST = ROOT / "CHECKLIST.md"
GROUPS = {"CFG", "KEY", "CRT", "DB", "CAP", "BKP", "SEC"}


def checklist_ids() -> list[str]:
    text = CHECKLIST.read_text(encoding="utf-8")
    return re.findall(r"\| ((?:CFG|KEY|CRT|DB|CAP|BKP|SEC)-\d\d) \|", text)


def test_checklist_has_at_least_35_items():
    ids = checklist_ids()
    assert len(ids) >= 35, "检查表只有 %d 项，少于 35 项" % len(ids)


def test_checklist_covers_all_7_groups():
    prefixes = {item.split("-")[0] for item in checklist_ids()}
    assert prefixes == GROUPS, "缺组：%s" % (GROUPS - prefixes)


def test_checklist_ids_unique():
    ids = checklist_ids()
    assert len(ids) == len(set(ids)), "检查表编号有重复"


def test_each_group_has_6_items():
    ids = checklist_ids()
    for group in sorted(GROUPS):
        count = sum(1 for item in ids if item.startswith(group))
        assert count == 6, "%s 组只有 %d 项，应为 6 项" % (group, count)
