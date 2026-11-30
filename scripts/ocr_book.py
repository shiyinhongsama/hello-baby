#!/usr/bin/env python3
"""扫描版书籍的 OCR 定位层：为无文字层的 PDF 生成每页 OCR 文本，供 grep 定位。

和 ocr_scans.py 一样，OCR 文本只用于"定位到哪一页"，引用前必须让视觉模型读原图。
可恢复：已存在的输出文件跳过。

用法:
  python scripts/ocr_book.py 丁香妈妈科学怀孕指南 --pdf data/books/books/丁香妈妈科学怀孕指南.pdf
  python scripts/ocr_book.py 丁香妈妈科学怀孕指南 --status
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OCR = ROOT / "knowledge" / "library" / "_ocr"
BOOKS = ROOT / "data" / "books" / "books"
DPI = 150
TESS = ["tesseract", "-l", "chi_sim", "--psm", "3"]


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def clean(text: str) -> str:
    """去掉汉字之间的空格（tesseract 中文输出的常见噪声）。"""
    t = unicodedata.normalize("NFKC", text)
    t = re.sub(r"(?<=[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef])[ \t]+(?=[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef])", "", t)
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip() + "\n"


def page_count(pdf: Path) -> int:
    out = run(["pdfinfo", str(pdf)]).stdout
    return int(re.search(r"Pages:\s+(\d+)", out).group(1))


def ocr_book(name: str, pdf: Path, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    total = page_count(pdf)
    with tempfile.TemporaryDirectory() as td:
        for p in range(1, total + 1):
            out = out_dir / f"p{p:03d}.txt"
            if out.exists():
                continue
            run(["pdftoppm", "-r", str(DPI), "-gray", "-f", str(p), "-l", str(p), "-png", str(pdf), f"{td}/pg"])
            img = next(Path(td).glob("pg*.png"))
            text = clean(run(TESS + [str(img), "-"]).stdout)
            out.write_text(text, encoding="utf-8")
            img.unlink()
            if p % 20 == 0:
                print(f"[{name}] {p}/{total}", flush=True)
    print(f"[{name}] 完成 {total} 页 → {out_dir}", flush=True)


def build_index(name: str, out_dir: Path) -> int:
    """生成 OCR 定位层索引：页码 → 该页首行，用于快速定位。"""
    rows = []
    for f in sorted(out_dir.glob("p*.txt")):
        text = f.read_text(encoding="utf-8")
        cjk = re.compile(r"[\u4e00-\u9fff]{4,}")
        first = next((ln.strip() for ln in text.splitlines() if cjk.search(ln)), "")
        rows.append((f.stem[1:], first[:50]))
    idx = [f"# {name} OCR 定位层索引（页码 → 首行）", "",
           "> OCR 有错字，只用于定位；引用前读原图。", "",
           "| PDF 页 | 书内页 | 首行 |", "|---|---|---|"]
    for page, first in rows:
        idx.append(f"| {int(page):03d} | {int(page) - 30} | {first} |")
    (out_dir / "INDEX.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
    print(f"{name}：索引 {len(rows)} 条 → {out_dir / 'INDEX.md'}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("name", help="书名（输出目录名）")
    ap.add_argument("--pdf", help="PDF 路径，默认 data/books/books/<name>.pdf")
    ap.add_argument("--status", action="store_true", help="只显示进度")
    ap.add_argument("--index", action="store_true", help="生成 OCR 定位层索引 INDEX.md")
    args = ap.parse_args()

    out_dir = OCR / args.name
    pdf = Path(args.pdf) if args.pdf else BOOKS / f"{args.name}.pdf"
    if args.status:
        if not out_dir.exists():
            print(f"{args.name}：还没有 OCR 结果")
            return 0
        done = len(list(out_dir.glob("p*.txt")))
        print(f"{args.name}：{done} 页 → {out_dir}")
        return 0
    if args.index:
        return build_index(args.name, out_dir)

    if not pdf.exists():
        print(f"找不到 PDF：{pdf}", file=sys.stderr)
        return 1
    os.environ.setdefault("TESSDATA_PREFIX", str(Path.home() / ".local/share/tessdata"))
    ocr_book(args.name, pdf, out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
