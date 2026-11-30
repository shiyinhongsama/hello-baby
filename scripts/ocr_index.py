#!/usr/bin/env python3
"""OCR 定位层的索引与检索。

  python scripts/ocr_index.py                    # 生成 _ocr/maliangkun/INDEX.md 与 _ocr/heidi/INDEX.md
  python scripts/ocr_index.py lookup 海蒂 胎动   # 在海蒂 OCR 里找关键词，列出页码 + 片段
  python scripts/ocr_index.py lookup 讲座 建卡
  python scripts/ocr_index.py render 海蒂 123     # 海蒂第 123 页 → 4 张切图（L_top/L_bot/R_top/R_bot），各读一次
  python scripts/ocr_index.py render 讲座 8        # 第 08 期 → 3 段切图

OCR 文本只用于"定位到哪一页"，引用前必须让视觉模型读原图（render 输出）或人工对照。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OCR = ROOT / "knowledge" / "library" / "_ocr"
SRC = Path(os.environ.get("YUNQI_BOOKS_DIR", ROOT / "data" / "books"))
TARGETS = {
    "海蒂": {"dir": OCR / "heidi", "pdf": SRC / "books" / "海蒂怀孕大百科（全新第5版）.pdf", "unit": "page"},
    "讲座": {"dir": OCR / "maliangkun", "pdf": SRC / "超强孕期指南", "unit": "lecture"},
}


def build_indexes() -> None:
    for name, t in TARGETS.items():
        d = t["dir"]
        if not d.exists():
            continue
        rows = []
        for f in sorted(d.glob("*.txt")):
            text = f.read_text(encoding="utf-8")
            cjk = re.compile(r"[\u4e00-\u9fff]{6,}")
            title_line = next((ln.strip("# ").strip() for ln in text.splitlines() if ln.startswith("# ")), "")
            first = title_line or next((ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith(">") and cjk.search(ln)), "")
            rows.append((f.stem, first[:60]))
        idx = d / "INDEX.md"
        idx.write_text(f"# {name} OCR 定位层索引（页码/讲次 → 首行）\n\n> OCR 有错字，只用于定位；引用前读原图。\n\n| {t['unit']} | 首行 |\n|---|---|\n"
                       + "\n".join(f"| {a} | {b} |" for a, b in rows) + "\n", encoding="utf-8")
        print(f"{name}: {len(rows)} 条 → {idx}")


def lookup(name: str, *keywords: str) -> None:
    d = TARGETS[name]["dir"]
    pat = re.compile("|".join(re.escape(k) for k in keywords))
    hits = []
    for f in sorted(d.glob("*.txt")):
        text = f.read_text(encoding="utf-8")
        ms = list(pat.finditer(text))
        if not ms:
            continue
        m = ms[0]
        snippet = re.sub(r"\s+", "", text[max(0, m.start() - 30): m.end() + 40])
        hits.append((f.stem, len(ms), snippet))
    print(f"{name}：「{'/'.join(keywords)}」命中 {len(hits)} 个{'页' if name == '海蒂' else '讲'}")
    for stem, n, snip in hits[:25]:
        print(f"  {stem}  ×{n}  …{snip}…")
    if len(hits) > 25:
        print(f"  …还有 {len(hits) - 25} 个，请细化关键词")


def render(name: str, page: str, dpi: int = 150) -> None:
    """海蒂：输出 4 张切图（左栏上/下、右栏上/下），每张一次 vision_analyze 即可读；
    讲座：输出整页（单栏长图，分 3 段）。打印文件路径。"""
    t = TARGETS[name]
    td = Path(tempfile.gettempdir())
    if name == "海蒂":
        prefix = td / f"yunqi_heidi_p{int(page):03d}"
        subprocess.run(["pdftoppm", "-r", str(dpi), "-f", page, "-l", page, "-png", str(t["pdf"]), str(prefix)], check=True)
        full = next(td.glob(f"yunqi_heidi_p{int(page):03d}-*.png"))
        w, h = (int(x) for x in subprocess.run(["identify", "-format", "%w %h", str(full)], capture_output=True, text=True).stdout.split())
        # 双栏：中间留 2% 作沟；上下各 52% 重叠一点
        cols = {"L": (0, int(w * 0.50)), "R": (int(w * 0.50), w)}
        outs = []
        for c, (x0, x1) in cols.items():
            for part, (y0, y1) in {"top": (0, int(h * 0.53)), "bot": (int(h * 0.47), h)}.items():
                out = td / f"yunqi_heidi_p{int(page):03d}_{c}_{part}.png"
                subprocess.run(["magick", str(full), "-crop", f"{x1 - x0}x{y1 - y0}+{x0}+{y0}", "+repage", str(out)], check=True)
                outs.append(out)
        full.unlink()
        for o in outs:
            print(o)
    else:
        pdfs = sorted(t["pdf"].glob(f"第{int(page):02d}期*.pdf"))
        if not pdfs:
            print("找不到该讲"); return
        prefix = td / f"yunqi_lec_{int(page):02d}"
        subprocess.run(["pdftoppm", "-r", "150", "-png", str(pdfs[0]), str(prefix)], check=True)
        full = next(td.glob(f"yunqi_lec_{int(page):02d}-*.png"))
        w, h = (int(x) for x in subprocess.run(["identify", "-format", "%w %h", str(full)], capture_output=True, text=True).stdout.split())
        n = 3
        for i in range(n):
            y0, y1 = int(h * i / n), int(h * (i + 1) / n) + (40 if i < n - 1 else 0)
            out = td / f"yunqi_lec_{int(page):02d}_{i + 1}of{n}.png"
            subprocess.run(["magick", str(full), "-crop", f"{w}x{y1 - y0}+0+{y0}", "+repage", str(out)], check=True)
            print(out)
        full.rename(td / f"yunqi_lec_{int(page):02d}_full.png")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "index"
    if cmd == "index":
        build_indexes()
    elif cmd == "lookup" and len(sys.argv) >= 4:
        lookup(sys.argv[2], *sys.argv[3:])
    elif cmd == "render" and len(sys.argv) == 4:
        render(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
