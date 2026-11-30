#!/usr/bin/env python3
"""把扫描版书籍的 OCR 定位层按章切分成参考书层（library）的 Markdown。

前提：scripts/ocr_book.py 已为该书生成 knowledge/library/_ocr/<书名>/pNNN.txt。

切分依据：目录页里"第X章"之后的小节标题（目录行序可靠），在正文中首次独立成行
出现的位置即为该章起点。页脚书内页码用于交叉校准。

输出：knowledge/library/books/<书名>/<章节>.md + INDEX.md
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "knowledge" / "library"
OCR = LIB / "_ocr"

NUM = re.compile(r"^\d{1,3}$")
CH = re.compile(r"^第([一二三四五六七八九十]+)章\s*[”\"“”]*\s*(.*)$")
# 各章共用的通用小节标题，不能用来定位章起点
GENERIC = {
    "了解这个阶段的检查", "你可能会琢磨的事", "你可能会担心的疾病与不适",
    "常规检查", "常规检查总介绍", "食谱举例", "了解这个阶段的情况",
}


def norm(s: str) -> str:
    return re.sub(r"[\s\"“”‘’'’,，。、:：~～()（）?？!！]", "", s)


def load_pages(name: str) -> dict[int, str]:
    d = OCR / name
    return {int(p.stem[1:]): p.read_text(encoding="utf-8") for p in sorted(d.glob("p*.txt"))}


def toc_sections(pages: dict[int, str], toc_range: range) -> dict[str, tuple[str, list[str]]]:
    """目录页 → {章号: (章标题, [小节标题])}"""
    lines = []
    for n in toc_range:
        for line in pages.get(n, "").splitlines():
            s = line.strip()
            if not s or NUM.match(s):
                continue
            s = re.sub(r"\s*\d{1,3}$", "", s).strip()   # 行尾页码
            if s:
                lines.append(s)
    chapters: dict[str, tuple[str, list[str]]] = {}
    order: list[str] = []
    cur = None
    for s in lines:
        m = CH.match(s)
        if m:
            cur = m.group(1)
            chapters[cur] = (m.group(2).strip(), [])
            order.append(cur)
        elif cur and 3 <= len(s) <= 26 and not re.search(r"[。！？；]", s):
            chapters[cur][1].append(s)
    return chapters


def page_footer(text: str) -> int | None:
    """页脚的书内页码（页首或页尾的独立数字）。"""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    for l in lines[:2] + lines[-2:]:
        if NUM.match(l):
            return int(l)
    return None


def strip_footer(text: str) -> str:
    """去掉页首/页尾孤立的页码数字行（OCR 噪声）。"""
    lines = text.splitlines()
    while lines and (not lines[0].strip() or NUM.match(lines[0].strip())):
        lines.pop(0)
    while lines and (not lines[-1].strip() or NUM.match(lines[-1].strip())):
        lines.pop()
    return "\n".join(lines)


def main() -> int:
    name = sys.argv[1] if len(sys.argv) > 1 else "丁香妈妈科学怀孕指南"
    meta_title = sys.argv[2] if len(sys.argv) > 2 else "丁香妈妈《科学怀孕指南》"
    pages = load_pages(name)
    if not pages:
        print(f"没有 OCR 结果：{OCR / name}", file=sys.stderr)
        return 1

    body_start = min(p for p in pages if "章" in pages[p][:200] and p > 30) if False else 31
    chapters = toc_sections(pages, range(11, 31))
    if not chapters:
        print("目录解析失败", file=sys.stderr)
        return 1

    # 正文每页的归一化行
    body = {n: [norm(l) for l in pages[n].splitlines() if l.strip()] for n in range(body_start, max(pages) + 1)}
    # 目录里出现多次的标题不可用于定位
    from collections import Counter
    freq = Counter(s for _, (_, secs) in chapters.items() for s in secs)

    order = list(chapters)
    starts: dict[str, int] = {}
    last = body_start - 1
    for cn in order:
        _, secs = chapters[cn]
        cands = [s for s in secs if freq[s] == 1 and norm(s) and norm(s) not in {norm(g) for g in GENERIC}
                 and "食谱" not in s and len(norm(s)) >= 4]
        best = None
        for s in sorted(cands, key=lambda x: len(norm(x)), reverse=True):
            key = norm(s)
            for n in sorted(body):
                if n <= last:
                    continue
                if key in body[n]:
                    if best is None or n < best[0]:
                        best = (n, s)
                    break
        if best:
            starts[cn] = best[0]
            last = best[0]

    out_dir = LIB / "books" / name
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, cn in enumerate(order):
        title, secs = chapters[cn]
        start = starts.get(cn)
        if start is None:
            continue
        end = (starts.get(order[i + 1], max(pages) + 1) - 1) if i + 1 < len(order) else max(pages)
        start = max(start - 1, body_start)   # 扉页在前一页
        text_pages = [strip_footer(pages[n]) for n in range(start, end + 1) if n in pages]
        body_text = "\n\n".join(t.strip() for t in text_pages if t.strip())
        if len(body_text) < 500:
            continue
        inner = page_footer(pages.get(start, "")) or page_footer(pages.get(end, ""))
        # 正文页脚的书内页码与 PDF 页码相差 30（由正文页脚校验）
        offset = 30
        if inner is not None and abs(inner - (start - offset)) <= 2:
            offset = start - inner
        head = {
            "title": f"第{cn}章 {title}",
            "source": meta_title,
            "kind": "book",
            "tier": "B",
            "region": "中国",
            "chapter": f"第{cn}章",
            "pdf_pages": f"{start}-{end}",
            "book_pages": f"{start - offset}-{end - offset}",
            "ocr": "true",
            "boundary": ("出版社科普书（丁香妈妈），非临床指南：产检时点、筛查方案、用药、剂量、"
                         "数字和政策一律以 A 级知识条目为准；本文件来自 OCR，文字可能有错，"
                         "引用具体表述前须对照原图。"),
        }
        fm = "".join(f"{k}: {v}\n" for k, v in head.items())
        fname = re.sub(r"[\\/:*?\"<>|\s]+", "_", f"{cn}_{title}")[:60] + ".md"
        (out_dir / fname).write_text(f"---\n{fm}---\n\n{body_text}\n", encoding="utf-8")
        rows.append((cn, title, start, end, fname, secs))

    idx = [f"# {meta_title} 索引", "",
           "> 丁香妈妈等著《科学怀孕指南》，北京科学技术出版社 2022 年 1 月版（2022 年 6 月重印），ISBN 978-7-5714-1952-3。  ",
           "> 等级 B · 地区 中国 · 扫描版，正文由 OCR 生成（`knowledge/library/_ocr/`），文字可能有错。  ",
           "> **只用于解释、生活建议和情绪支持；产检时点、筛查方案、用药、剂量、数字、政策一律查 A 级条目。**", "",
           "| 章 | 标题 | PDF 页 | 目录小节 | 文件 |", "|---|---|---|---|---|"]
    for cn, title, start, end, fname, secs in rows:
        idx.append(f"| 第{cn}章 | {title} | {start}–{end} | {'；'.join(secs[:6])} | `books/{name}/{fname}` |")
    (out_dir / "INDEX.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
    print(f"{meta_title}：{len(rows)} 章 → {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
