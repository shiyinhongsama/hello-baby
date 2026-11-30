#!/usr/bin/env python3
"""一次调用扫完整个知识库：A 级条目 / B 级参考书 / OCR 定位层 / 来源登记簿。

主题词会自动用 knowledge/terms.yaml 的同义词表扩展，避免漏检。

用法:
  python scripts/search_kb.py 孕吐
  python scripts/search_kb.py 建卡 --top 6
  python scripts/search_kb.py 情绪 --terms-only

输出按层分组，每组给出可直接打开的路径；OCR 层给出页码（需 render 读原图）。
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
KB = ROOT / "knowledge"
TERMS = KB / "terms.yaml"

A_LEVEL = ("medical", "policy")
B_TEXT = ("library/books", "library/courses")
OCR_DIRS = {"海蒂": "library/_ocr/heidi", "讲座": "library/_ocr/maliangkun"}
TERMINAL = "。？！…”"


def load_terms() -> dict[str, list[str]]:
    if not TERMS.exists():
        return {}
    data = yaml.safe_load(TERMS.read_text(encoding="utf-8")) or {}
    out: dict[str, list[str]] = {}
    for topic, words in data.items():
        if isinstance(words, str):
            words = [words]
        seen, items = set(), []
        for w in words or []:
            for part in str(w).split("|"):
                part = part.strip()
                if part and part not in seen:
                    seen.add(part)
                    items.append(part)
        if items:
            out[topic] = items
    return out


def expand(topic: str, terms: dict[str, list[str]]) -> list[str]:
    """主题词 → 近义词并集（含主题本身的别名）。"""
    words = [topic]
    for name, aliases in terms.items():
        if topic == name or topic in aliases or any(topic in a for a in aliases):
            words.extend(aliases)
    seen, out = set(), []
    for w in words:
        if w not in seen:
            seen.add(w)
            out.append(w)
    return out


def rg(pattern: str, paths: list[str], limit: int) -> list[tuple[str, int]]:
    """在给定目录里搜，返回 (相对路径, 命中数)。"""
    existing = [str(KB / p) for p in paths if (KB / p).exists()]
    if not existing:
        return []
    try:
        proc = subprocess.run(
            ["rg", "--no-ignore", "--count-matches", "--no-heading", "-i", "-e", pattern, *existing],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    rows = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        path, _, count = line.rpartition(":")
        if not path:
            continue
        try:
            n = int(count)
        except ValueError:
            n = 1
        rows.append((str(Path(path).relative_to(ROOT)), n))
    rows.sort(key=lambda x: (-x[1], x[0]))
    return rows[:limit]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("topic", help="主题词，如 孕吐 / 建卡 / 情绪")
    ap.add_argument("--top", type=int, default=5, help="每层最多返回几条")
    ap.add_argument("--terms-only", action="store_true", help="只打印展开后的检索词")
    args = ap.parse_args()

    # 调用埋点：便于事后核对助手是否走了这个入口
    try:
        import datetime as dt
        with open("/tmp/search_kb.log", "a", encoding="utf-8") as fh:
            fh.write(f"{dt.datetime.now().isoformat(timespec='seconds')} topic={args.topic}\n")
    except OSError:
        pass

    terms = load_terms()
    words = expand(args.topic, terms)
    if args.terms_only:
        print(" | ".join(words))
        return 0

    # 正则：词之间用 | 并列；按长度降序，避免短词先匹配吃掉长词
    ordered = sorted(words, key=len, reverse=True)
    pattern = "|".join(re.escape(w) for w in ordered)

    print(f"主题：{args.topic}")
    print(f"检索词（{len(words)}）：{' | '.join(words)}")
    print()

    print("=== A 级条目（可作依据：产检时点、用药、数字、政策）===")
    a_rows = rg(pattern, list(A_LEVEL), args.top)
    cand_rows = [r for r in a_rows if "_candidates" in r[0] or "_inbox" in r[0]]
    a_rows = [r for r in a_rows if r not in cand_rows]
    if a_rows:
        for path, n in a_rows:
            print(f"  {path}  （命中 {n} 处）")
    else:
        print("  （无）")
    if cand_rows:
        print()
        print("  ⚠ 以下是候选资料（C 级，不可作依据；要先整理成正式条目）：")
        for path, n in cand_rows:
            print(f"    {path}  （命中 {n} 处）")

    print()
    print("=== B 级 参考书（只作解释、生活建议、情绪支持）===")
    b_rows = rg(pattern, list(B_TEXT), args.top)
    if b_rows:
        for path, n in b_rows:
            print(f"  {path}  （命中 {n} 处）")
    else:
        print("  （无）")

    print()
    print("=== OCR 定位层（需 render 读原图后才能引用）===")
    for name, sub in OCR_DIRS.items():
        d = KB / sub
        if not d.exists():
            continue
        hits = []
        for f in sorted(d.glob("*.txt")):
            try:
                text = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            n = sum(text.lower().count(w.lower()) for w in words)
            if n:
                hits.append((f.stem, n))
        hits.sort(key=lambda x: (-x[1], x[0]))
        if hits:
            pages = ", ".join(p for p, _ in hits[:6])
            print(f"  {name}：{pages}  → render {name} <页码>")
    print()
    print("提示：A 级命中就直接作答；B 级补充解释并注明来源；OCR 层需 render 读原图再引用。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
