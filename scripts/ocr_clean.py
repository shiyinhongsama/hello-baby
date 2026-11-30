#!/usr/bin/env python3
"""清理 OCR 定位层的噪声：讲座文件去掉开场白之前的报头噪声。幂等。"""
import re
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "knowledge" / "library" / "_ocr" / "maliangkun"
START = re.compile(r"(大家好|各位|我是.*医生|欢迎|欢迎来到)")

for f in sorted(D.glob("*.txt")):
    lines = f.read_text(encoding="utf-8").splitlines()
    head = []
    while lines and (lines[0].startswith("#") or lines[0].startswith(">") or not lines[0].strip()):
        if lines[0].strip():
            head.append(lines.pop(0))
        else:
            lines.pop(0)
    while lines and not lines[0].strip():
        lines.pop(0)
    idx = next((i for i, ln in enumerate(lines[:60]) if START.search(ln)), None)
    body = lines[idx:] if idx is not None else lines
    new = "\n".join(head + body).rstrip() + "\n"
    if new != f.read_text(encoding="utf-8"):
        f.write_text(new, encoding="utf-8")
        print("cleaned", f.name)
