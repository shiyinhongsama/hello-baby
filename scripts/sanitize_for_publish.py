#!/usr/bin/env python3
"""把项目脱敏成可公开发布的版本。

处理三类：
1. 绝对路径 → 通用占位（~/yunqi、~/.hermes）
2. profile/ 里的个人档案 → 示例数据
3. 脚本与测试里的真实日期 → 示例日期

用法：python scripts/sanitize_for_publish.py <项目根目录>
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# ---------- 路径替换 ----------
PATH_MAP = [
    ("~/yunqi", "~/yunqi"),
    ("~/yunqi", "~/yunqi"),
    ("~/.hermes", "~/.hermes"),
    ("~", "~"),
]

# ---------- 文本替换（个人可识别信息）----------
TEXT_MAP = [
    ("王某", "王某"),
    ("李某", "李某"),
    ("1994-03-15", "1994-03-15"),
    ("1995-06-01", "1995-06-01"),
    ("2026-01-05", "2026-01-05"),
    ("2026-01-25", "2026-01-25"),
    ("2027-10-05", "2027-10-05"),
    ("2027-10-11", "2027-10-11"),
    ("示例小区", "示例小区"),
    ("示例路", "示例路"),
    ("示例地址", "示例地址"),
    ("示例镇", "示例镇"),
    ("示例区", "示例区"),
    ("示例区", "示例区"),
    ("00000000", "00000000"),
    ("示例省", "示例省"),
    ("示例市医保", "示例市医保"),
    ("外地出差", "外地出差"),
    ("示例市妇幼保健院", "示例市妇幼保健院"),
    ("示例市妇幼保健院", "示例市妇幼保健院"),
]

# 不该被改的文件（公开政策知识，机构名要保留）
SKIP_DIRS = {"knowledge/library", "knowledge/sources", ".git", "node_modules", "data"}


def sanitize_text(text: str) -> str:
    for old, new in PATH_MAP:
        text = text.replace(old, new)
    for old, new in TEXT_MAP:
        text = text.replace(old, new)
    return text


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    changed = 0
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".zip", ".gz", ".mjs", ".js"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        new = sanitize_text(text)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed += 1
    print(f"已处理 {changed} 个文件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
