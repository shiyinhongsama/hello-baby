#!/usr/bin/env python3
"""扫描版资料的 OCR 定位层（路径 B）：为无文字层的 PDF 生成"每页/每讲 OCR 文本"，供 grep 定位；
真正引用时让视觉模型读原图（或人工对照）。OCR 文本有错字，不得直接引用。

对象:
  - books/海蒂怀孕大百科（全新第5版）.pdf      → library/_ocr/heidi/pNNN.txt   （每页一个，psm 1 自动分栏）
  - 超强孕期指南/第NN期 *.pdf                   → library/_ocr/maliangkun/NNN.txt（长截图切块 psm 6）
可恢复：已存在的输出文件跳过。

用法: nohup python scripts/ocr_scans.py > /tmp/ocr_scans.log 2>&1 &
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(os.environ.get("YUNQI_BOOKS_DIR", ROOT / "data" / "books"))
OUT = ROOT / "knowledge" / "library" / "_ocr"
TESS = ["tesseract", "-l", "chi_sim", "--psm"]
DPI_HEIDI = 100
TILE_H = 2200
DPI_LEC = 150


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def clean(text: str) -> str:
    # tesseract 中文输出字间空格：去掉汉字之间的空格，保留英文/数字间空格
    t = unicodedata.normalize("NFKC", text)
    t = re.sub(r"(?<=[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef])[ \t]+(?=[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef])", "", t)
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip() + "\n"


def ocr_heidi() -> None:
    pdf = SRC / "books" / "海蒂怀孕大百科（全新第5版）.pdf"
    out_dir = OUT / "heidi"
    out_dir.mkdir(parents=True, exist_ok=True)
    n_pages = int(re.search(r"Pages:\s+(\d+)", run(["pdfinfo", str(pdf)]).stdout).group(1))
    done = 0
    with tempfile.TemporaryDirectory() as td:
        for p in range(1, n_pages + 1):
            out = out_dir / f"p{p:03d}.txt"
            if out.exists():
                continue
            run(["pdftoppm", "-r", str(DPI_HEIDI), "-gray", "-f", str(p), "-l", str(p), "-png", str(pdf), f"{td}/pg"])
            img = next(Path(td).glob("pg*.png"))
            r = run(TESS + ["1", str(img), "-"])
            out.write_text(clean(r.stdout), encoding="utf-8")
            img.unlink()
            done += 1
            if done % 20 == 0:
                print(f"[heidi] {p}/{n_pages}", flush=True)
    print(f"[heidi] 完成 {n_pages} 页", flush=True)


def ocr_lectures() -> None:
    out_dir = OUT / "maliangkun"
    out_dir.mkdir(parents=True, exist_ok=True)
    pdfs = sorted((SRC / "超强孕期指南").glob("第*期*.pdf"))
    with tempfile.TemporaryDirectory() as td:
        for pdf in pdfs:
            m = re.search(r"第(\d+)期", pdf.name)
            num = m.group(1) if m else pdf.stem[:3]
            title = re.sub(r"^第\d+期\s*", "", pdf.stem)
            out = out_dir / f"{num}.txt"
            if out.exists():
                continue
            tdir = Path(td) / num
            tdir.mkdir(exist_ok=True)
            run(["pdftoppm", "-r", str(DPI_LEC), "-gray", "-png", str(pdf), str(tdir / "pg")])
            parts = []
            for img in sorted(tdir.glob("pg*.png")):
                w, h = (int(x) for x in run(["identify", "-format", "%w %h", str(img)]).stdout.split())
                tiles = []
                for i, y in enumerate(range(0, h, TILE_H), 1):
                    tile = tdir / f"t{i:02d}.png"
                    run(["magick", str(img), "-crop", f"{w}x{TILE_H}+0+{y}", "+repage", str(tile)])
                    tiles.append(tile)
                for tile in tiles:
                    parts.append(run(TESS + ["6", str(tile), "-"]).stdout)
            text = clean("\n".join(parts))
            out.write_text(f"# 第{num}期 {title}\n\n> OCR 定位文本（马良坤医师讲座截图），有错字，引用前对照原图：{pdf}\n\n{text}", encoding="utf-8")
            print(f"[ lectures ] 第{num}期 {title}  {len(text)} chars", flush=True)
    print(f"[lectures] 完成 {len(pdfs)} 讲", flush=True)


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("lectures", "all"):
        ocr_lectures()
    if which in ("heidi", "all"):
        ocr_heidi()
