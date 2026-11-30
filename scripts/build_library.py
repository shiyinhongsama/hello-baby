#!/usr/bin/env python3
"""把本地电子书 / 课程 PDF 转成知识库的"参考书层"（library）：按章节/课程切成 markdown，生成索引。

library 定位：B 级参考书与课程，只用于解释、生活建议、情绪支持；
产检时点、筛查方案、用药、剂量、数字、政策一律不引用（见 knowledge/library/README.md）。
全文不进 git（.gitignore），索引与规则进 git。

用法:
  python scripts/build_library.py course   # 丁香妈妈《孕期全攻略》79 课
  python scripts/build_library.py pumc     # 协和怀孕大百科（按 Part/节）
  python scripts/build_library.py sears    # 西尔斯怀孕百科（按章）
  python scripts/build_library.py weekly   # 怀孕每周吃什么（按周）
  python scripts/build_library.py index    # 汇总 library/INDEX.md 并登记 sources.yaml
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "knowledge" / "library"
SRC = Path(os.environ.get("YUNQI_BOOKS_DIR", ROOT / "data" / "books"))

BOOKS = {
    "pumc": {
        "pdf": SRC / "books" / "协和怀孕大百科.pdf",
        "out": LIB / "books" / "协和怀孕大百科",
        "title": "协和怀孕大百科",
        "meta": "何萃华 编著，中国人口出版社 2014 年 9 月第 1 版，ISBN 978-7-5101-2638-3",
        "region": "中国", "tier": "B",
        "boundary": "2014 年版：产检时点、筛查项目、补充剂建议可能已被 2018 指南/WS/T 801 等更新，只作解释与背景；中国语境的参考书。",
    },
    "sears": {
        "pdf": SRC / "books" / "西尔斯怀孕百科.pdf",
        "out": LIB / "books" / "西尔斯怀孕百科",
        "title": "西尔斯怀孕百科",
        "meta": "威廉·西尔斯 等（The Pregnancy Book 中文版）；版本信息以 PDF 版权页为准",
        "region": "美国", "tier": "B",
        "boundary": "美国情境：产检安排、筛查、用药、补充剂剂量、统计数字与中国不同，不作依据；只取生活方式、情绪、家庭支持类内容。",
    },
    "weekly": {
        "pdf": SRC / "books" / "怀孕每周吃什么.pdf",
        "out": LIB / "books" / "怀孕每周吃什么",
        "title": "怀孕每周吃什么",
        "meta": "按孕周组织的食谱书；版本信息以 PDF 版权页为准",
        "region": "中国", "tier": "B",
        "boundary": "食谱与饮食建议参考；营养素数值不引用，以《孕期妇女膳食指南》与 WS/T 801 为准。",
    },
}
COURSE = {
    "root": SRC / "孕期全攻略",
    "out": LIB / "courses" / "孕期全攻略",
    "title": "丁香妈妈《孕期全攻略》",
    "meta": "丁香妈妈课程，卓正医疗 陈立立斌医生主讲；每课含音频与图文，本层为图文 PDF 的文字",
    "region": "中国", "tier": "B",
    "boundary": "权威平台科普，中文、按孕周、实操性强；时点与政策仍以 A 级条目为准。",
}

ODD = lambda c: 0x2E80 <= ord(c) <= 0x2FDF or 0xF900 <= ord(c) <= 0xFAFF
H = lambda p: p[3:] if p.startswith("## ") else p  # 去掉小标题标记再匹配


def pdf_pages(pdf: Path) -> list[str]:
    out = subprocess.run(["pdftotext", str(pdf), "-"], check=True, capture_output=True, text=True).stdout
    return out.split("\f")


def clean(text: str) -> str:
    text = "".join(c for c in text if not ODD(c))
    text = text.replace("\u3000", " ")
    text = re.sub(r"(?<=[\u4e00-\u9fff，。、；：？！）“”‘’（])[ \t]+(?=[\u4e00-\u9fff，。、；：？！）“”‘’（])", "", text)
    return text


def paragraphs(page: str) -> list[str]:
    """非 layout 模式：空行分段，段内逐行拼接。丢掉页眉页脚（纯数字/过短行）。"""
    paras, buf = [], []
    for raw in clean(page).split("\n"):
        line = raw.strip()
        if not line:
            if buf:
                paras.append("".join(buf)); buf = []
            continue
        if re.fullmatch(r"[\d\s\-—·.]+", line) and len(line) != 2:
            continue
        if len(line) <= 24 and not line.endswith(tuple(TERMINAL)) and not line.startswith(("•", "·", "-", "➊", "◆", "◎", "●")) and not re.match(r"^\d+[.、，,]", line):
            if buf:
                paras.append("".join(buf)); buf = []
            paras.append("## " + line); continue
        buf.append(line)
    if buf:
        paras.append("".join(buf))
    return paras


def summary(text: str, n: int = 70) -> str:
    t = re.sub(r"\s+", "", text)
    return t[:n] + ("…" if len(t) > n else "")


def write_md(path: Path, head: dict, body_paras: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fm = "".join(f"{k}: {v}\n" for k, v in head.items())
    path.write_text(f"---\n{fm}---\n\n" + "\n\n".join(body_paras) + "\n", encoding="utf-8")


# ---------------- 课程 ----------------

AD_RE = re.compile(r"(领取免费课程|微信\s*[:：]?\s*\d{5,}|阿里云盘|资源大合集|网盘|扫码|加群|QQ群)", re.I)
TERMINAL = "。？！…”"


def pdf_lines_bbox(pdf: Path) -> list[tuple[float, float, str]]:
    """用 -bbox-layout 取每一行的 yMin/yMax/文本（单栏），供课程 PDF 分段与识别小标题。"""
    out = subprocess.run(["pdftotext", "-bbox-layout", str(pdf), "-"], check=True, capture_output=True, text=True).stdout
    lines = []
    for body in re.findall(r"<line[^>]*>(.*?)</line>", out, re.S):
        words = re.findall(r"<word[^>]*>(.*?)</word>", body, re.S)
        t = "".join(words)
        t = clean(t)
        ym = re.search(r'yMin="([\d.]+)"', body); yx = re.search(r'yMax="([\d.]+)"', body)
        if ym and yx and t.strip():
            lines.append((float(ym.group(1)), float(yx.group(1)), t.strip()))
    return lines


def course_paragraphs(pdf: Path) -> list[str]:
    lines = pdf_lines_bbox(pdf)
    paras: list[str] = []
    cur: list[str] = []
    prev_end = None
    prev_text = ""
    for i, (y0, y1, t) in enumerate(lines):
        if AD_RE.search(t):
            continue
        gap = y0 - prev_end if prev_end is not None else 999
        prev_line_closed = prev_text.endswith(tuple(TERMINAL))
        this_open = not t.endswith(tuple(TERMINAL))
        is_heading = (gap < 30 and gap > 0 and prev_line_closed and this_open and cur
                      and len(t) <= 30 and not t.startswith(("•", "·", "-", "➊", "➋")))
        if gap >= 30 or is_heading:
            if cur:
                paras.append("".join(cur)); cur = []
        if is_heading:
            paras.append("## " + t)
            prev_end, prev_text = y1, t
            continue
        cur.append(t)
        prev_end, prev_text = y1, t
    if cur:
        paras.append("".join(cur))
    # 以 "## " 开头的段独立成段，合并到输出
    return paras


def build_course() -> None:
    out = COURSE["out"]
    lessons = []
    for pdf in sorted(COURSE["root"].rglob("*.pdf")):
        section_dir = pdf.parent.name
        m = re.match(r"(\d+)[\.\s]*(.*)", pdf.stem)
        num = int(m.group(1)) if m and m.group(1).isdigit() else None
        title = re.sub(r"^[0-9]+[\.\s]*", "", pdf.stem).strip()
        paras = course_paragraphs(pdf)
        body = [p for p in paras if not p.startswith("## ")]
        if len("".join(body)) < 200:
            continue
        speaker = next((p for p in body[:3] if "医生" in p), "")
        m2 = re.search(r"我是(.{2,30}?)医生", speaker)
        safe = re.sub(r"[\\/:*?\"<>|\s]+", "_", title)[:60]
        fname = f"{num:02d}_{safe}.md" if num is not None else f"x_{safe}.md"
        sec_safe = re.sub(r"[\\/:*?\"<>|]+", "_", section_dir)
        rel = Path("courses/孕期全攻略") / sec_safe / fname
        head = {
            "title": title, "source": COURSE["title"], "kind": "course", "tier": COURSE["tier"],
            "region": COURSE["region"], "section": section_dir, "lesson": num,
            "speaker": m2.group(1) if m2 else "", "ocr": False,
            "boundary": COURSE["boundary"],
        }
        write_md(out / sec_safe / fname, head, paras)
        heads = [p[3:] for p in paras if p.startswith("## ")]
        lessons.append((section_dir, num, title, str(rel), "；".join(heads[:4]) or summary(body[1] if len(body) > 1 else body[0])))
    idx = ["# 丁香妈妈《孕期全攻略》课程索引", "",
           f"> {COURSE['meta']}  ", f"> 等级 {COURSE['tier']} · 地区 {COURSE['region']} · {COURSE['boundary']}", "",
           "| 章节 | 课 | 标题 | 文件 | 小标题 |", "|---|---|---|---|---|"]
    for s_, n, t, rel, sm in sorted(lessons, key=lambda x: (x[0], x[1] if x[1] is not None else 999)):
        idx.append(f"| {s_} | {n if n is not None else ''} | {t} | `{rel}` | {sm} |")
    (out / "INDEX.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
    print(f"课程：{len(lessons)} 课 → {out}")


# ---------------- 书籍 ----------------

def paragraphs_lines(page: str) -> list[str]:
    """窄栏书（每周吃什么）：无空行分段，按"上行以句末标点结束或本行以标签开头"切段。"""
    paras, buf = [], []
    label = re.compile(r"^(原料|做法|早餐|午餐|晚餐|加餐|宵夜|注意事项|孕\d+(~\d+)?周|\d+\s|[一二三四五六七八九十]+、)")
    for raw in clean(page).split("\n"):
        line = raw.strip()
        if not line:
            if buf: paras.append("".join(buf)); buf = []
            continue
        if re.fullmatch(r"[\d\s\-—·.]+", line) or len(line) <= 1:
            continue
        if buf and (buf[-1].endswith(tuple(TERMINAL)) or label.match(line)
                    or (len(buf[-1]) <= 22 and not buf[-1].endswith(tuple(TERMINAL)))):
            paras.append("".join(buf)); buf = []
        buf.append(line)
    if buf: paras.append("".join(buf))
    return paras


def second_occurrence(texts, pred, start=0):
    first = next(i for i in range(start, len(texts)) for p in texts[i] if pred(H(p)))
    return first, next(i for i in range(first + 1, len(texts)) for p in texts[i] if pred(H(p)))


def split_book(key: str) -> None:
    b = BOOKS[key]
    pages = pdf_pages(b["pdf"])
    if key == "weekly":
        texts = [paragraphs_lines(p) for p in pages]
        sec_re = re.compile(r"^孕(\d+)(?:~(\d+))?周$")
        body = next(i for i in range(10, len(texts)) for p in texts[i] if H(p) and sec_re.match(H(p)))
        iterate_sections(key, b, texts, body, part_re=None, sec_re=sec_re, sec_titles=None)
    elif key == "pumc":
        texts = [paragraphs(p) for p in pages]
        part_re = re.compile(r"^Part\s*(\d+)(?:\s+(.*))?$")
        # 正文扉页是单独一行 "Part 1"（目录页是 "Part 1 标题"），用精确匹配避开目录里的 Part 10/11…
        body = next(i for i, ps in enumerate(texts) for p in ps if re.fullmatch(r"Part 1", H(p)))
        # 目录：Part 标题 + 两位数编号的节标题（目录里 "01 营养准备：…" 在同一行）
        part_titles, sec_titles, cur = {}, [], None
        toc = [p for ps in texts[:body] for p in ps]
        for k, p in enumerate(toc):
            hp = H(p)
            if (m := re.match(r"^Part\s*(\d+)\s+(.+)$", hp)):
                cur = int(m.group(1)); part_titles[cur] = m.group(2).strip()
            elif (m := re.fullmatch(r"Part\s*(\d+)", hp)):  # 目录里 Part 号与标题分两行（可能跨页）
                cur = int(m.group(1))
                nxt = next((H(q) for q in toc[k + 1:k + 3] if not re.fullmatch(r"\d{2}", H(q))), "")
                if nxt: part_titles[cur] = nxt.strip()
                elif (m := re.match(r"^(\d{2})\s+(.+)$", hp)) and cur is not None:
                    sec_titles.append((cur, m.group(1), m.group(2).strip()))
                elif (m := re.fullmatch(r"\d{2}", hp)) and cur is not None and k + 1 < len(ps):
                    sec_titles.append((cur, hp, H(ps[k + 1]).strip()))
        iterate_sections(key, b, texts, body, part_re=part_re, sec_re=re.compile(r"^(\d{2})\s+(.+)$"), sec_titles=(part_titles, sec_titles))
    else:  # sears
        texts = [paragraphs(p) for p in pages]
        part_re = re.compile(r"^第[一二三四五六七八九十]+部分\s*(.+)$")
        sec_re = re.compile(r"^第(\d+)章\s*(.+)$")
        _, body = second_occurrence(texts, lambda h: h.startswith("第一部分"))
        iterate_sections(key, b, texts, body, part_re=part_re, sec_re=sec_re, sec_titles=None)


def iterate_sections(key, b, texts, body, part_re, sec_re, sec_titles) -> None:
    cur_part, cur_sec = None, None
    part_no = 0
    files: dict[Path, dict] = {}
    order: list[Path] = []
    part_titles, sec_list = sec_titles if sec_titles else ({}, [])
    for i in range(body, len(texts)):
        paras = texts[i]
        if not paras:
            continue
        hit = None
        for j, p in enumerate(paras[:5]):
            hp = H(p)
            if part_re and (m := part_re.match(hp)):
                hit = ("part", m, j); break
            if sec_re and (m := sec_re.match(hp)) and len(hp) <= 60:
                hit = ("sec", m, j); break
            if key == "pumc" and re.fullmatch(r"\d{2}", hp) and j + 1 < len(paras) and not re.fullmatch(r"\d{2}", H(paras[j + 1])):
                hit = ("sec", re.match(r"^(\d{2})(?:\s+(.*))?$", hp), j); break
            if sec_list and not hp.startswith("Part"):
                # 协和：节标题与目录一致（去掉可能的尾随空白）
                match = next((t for t in sec_list if hp == t[2] or hp.startswith(t[2])), None)
                if match and len(hp) <= 40:
                    hit = ("sec_toc", match, j); break
        if hit:
            kind, m, j = hit
            if kind == "part":
                part_no += 1
                if key == "sears":
                    title = m.group(1).strip()
                else:
                    title = (m.group(2) if m.lastindex and m.lastindex >= 2 else "") or ""
                if not title:
                    for jj in range(j + 1, min(j + 3, len(paras))):
                        if not re.fullmatch(r"\d{2}", H(paras[jj])):
                            title = H(paras[jj]); j = jj; break
                title = part_titles.get(part_no) or title or f"Part{part_no}"
                cur_part = (part_no, title)
                cur_sec = None
                rest = paras[j + 1:]
            else:
                if cur_part is None:
                    cur_part = (0, "未分类")
                if kind == "sec_toc":
                    _, num, title = m
                elif key == "pumc":
                    num = m.group(1); title = (m.group(2) or "").strip()
                    if not title:
                        for jj in range(j + 1, min(j + 3, len(paras))):
                            if not re.fullmatch(r"\d{2}", H(paras[jj])):
                                title = H(paras[jj]); j = jj; break
                elif key == "sears":
                    num, title = m.group(1), m.group(2).strip()  # 章：第N章 + 标题
                else:
                    num = m.group(1) + ("~" + m.group(2) if m.group(2) else "")
                    title = f"孕{num}周"
                    sub = [H(x) for x in paras[j + 1:j + 3] if len(H(x)) <= 24 and not x.startswith("## ")]
                    if sub:
                        title += " " + "".join(sub); j += len(sub)
                cur_sec = (num, title)
                rest = paras[j + 1:]
            if cur_sec is None:
                continue
            pname = re.sub(r"[\\/:*?\"<>|\s]+", "_", f"{cur_part[0]:02d}_{cur_part[1]}")[:40]
            sname = re.sub(r"[\\/:*?\"<>|\s]+", "_", f"{cur_sec[0]}_{cur_sec[1]}")[:70]
            path = b["out"] / pname / f"{sname}.md"
            files[path] = {"part": cur_part, "sec": cur_sec, "paras": rest, "pages": [i + 1, i + 1]}
            order.append(path)
            continue
        if cur_sec is None:
            continue
        f = files[path]
        f["paras"].extend(paras); f["pages"][1] = i + 1

    rows = []
    for p in order:
        f = files[p]
        if len("".join(f["paras"])) < 80:
            continue
        head = {
            "title": f["sec"][1], "source": b["title"], "kind": "book", "tier": b["tier"], "region": b["region"],
            "part": f"{f['part'][0]} {f['part'][1]}", "section": f"{f['sec'][0]} {f['sec'][1]}",
            "pages": f"{f['pages'][0]}-{f['pages'][1]}", "ocr": False, "boundary": b["boundary"],
        }
        write_md(p, head, f["paras"])
        rel = str(p.relative_to(LIB))
        rows.append((f['part'][0], f['part'][1], f['sec'][0], f['sec'][1], f['pages'][0], f['pages'][1], rel, summary("".join(x for x in f["paras"][:2] if not x.startswith("## ")))))
    idx = [f"# {b['title']} 索引", "", f"> {b['meta']}  ", f"> 等级 {b['tier']} · 地区 {b['region']} · {b['boundary']}", "",
           "| 部分 | 节 | 标题 | PDF 页 | 文件 | 摘要 |", "|---|---|---|---|---|---|"]
    for r in rows:
        idx.append(f"| {r[0]} {r[1]} | {r[2]} | {r[3]} | {r[4]}–{r[5]} | `{r[6]}` | {r[7]} |")
    (b["out"] / "INDEX.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
    print(f"{b['title']}：{len(rows)} 个文件 → {b['out']}")


# ---------------- 汇总索引 + 登记簿 ----------------

def build_index() -> None:
    lines = ["# 参考书层（library）索引与使用规则", "",
             "> 全文在 `knowledge/library/`（不进 git，搬机器时 rsync）。每个文件头部有 tier/region/boundary。",
             "> **规则：参考书只用于解释、生活建议、情绪支持；产检时点、筛查方案、用药、剂量、数字、政策一律不引用参考书，查 A 级条目。**",
             "> OCR 文本（`_ocr/`）只用于定位页码，引用前让视觉模型读原图或人工对照。",
             "> 扫描书原书 PDF 在 `data/books/`：海蒂 `books/海蒂怀孕大百科（全新第5版）.pdf`、马良坤讲座 `超强孕期指南/`、丁香妈妈 `books/丁香妈妈科学怀孕指南.pdf`。", ""]
    for sub in sorted(LIB.rglob("INDEX.md")):
        lines.append(f"- `{sub.relative_to(ROOT)}`")
    lines += ["", "## 按孕周找参考（助手用）", "",
              "- 课程：`courses/孕期全攻略/<章节>/`，章节目录名含孕周范围（如 `03孕早期 5-8周`）",
              "- 协和：`books/协和怀孕大百科/NN_PartN孕X月/`，每月一个 Part",
              "- 西尔斯：`books/西尔斯怀孕百科/`，第 10–19 章对应第 1–9 个月",
              "- 每周吃什么：`books/怀孕每周吃什么/`，按 `孕N周` 分文件",
              "- 丁香妈妈科学怀孕指南：`books/丁香妈妈科学怀孕指南/`，按第 X 章分文件（第三至六章为孕早期、第七至十章为孕中期、第十一至十三章为孕晚期）",
              "- 马良坤讲座（OCR）：`_ocr/maliangkun/NNN.txt`；海蒂（OCR）：`_ocr/heidi/pNNN.txt`（页码 = PDF 页）",
              "- 丁香妈妈科学怀孕指南（OCR）：`_ocr/丁香妈妈科学怀孕指南/pNNN.txt`（页码 = PDF 页；书内页码 = PDF 页 − 30）",
              "",
              "## 读原图（render）",
              "",
              "原书已就位，`ocr_index.py render` 可正常出图；OCR 文本只定位，出图后读原图再作答。",
              "",
              "```bash",
              "python scripts/ocr_index.py render 海蒂 57      # 4 张切图：左栏上/下、右栏上/下",
              "python scripts/ocr_index.py render 讲座 8       # 3 段切图",
              "```",
              "",
              "读完直接回答，不要再裁切、不要反复放大。", ""]
    (LIB / "README.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"library 索引 → {LIB/'README.md'}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd in ("course", "all"): build_course()
    for k in BOOKS:
        if cmd in (k, "all"): split_book(k)
    if cmd in ("index", "all"): build_index()
