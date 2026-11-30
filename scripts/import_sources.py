#!/usr/bin/env python3
"""把 Kimi 的《孕期至产后知识库信息来源清单》解析成 knowledge/sources.yaml 登记簿。

用法: python scripts/import_sources.py "<清单.md 路径>" [--out knowledge/sources.yaml]
幂等：按 URL 去重；重复运行会覆盖同 URL 的条目但保留 kb_ 开头的字段（知识库侧维护的状态）。
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
LINK_RE = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
PRIO_RE = re.compile(r"\b(P[012])\b")
REVIEW_MONTHS = {"P0": 3, "P1": 3, "P2": 6}
REGION_GUESS = [
    ("WHO", "全球"), ("NICE", "英国"), ("NHS", "英国"), ("RCOG", "英国"), ("UKTIS", "英国"), ("BUMPS", "英国"),
    ("ACOG", "美国"), ("SMFM", "美国"), ("CDC", "美国"), ("AAP", "美国"), ("HealthyChildren", "美国"),
    ("NIH", "美国"), ("FDA", "美国"), ("USPSTF", "美国"), ("ISUOG", "国际"), ("ABM", "国际"),
    ("MotherToBaby", "美国"), ("LactMed", "美国"), ("Mayo", "美国"), ("Cochrane", "国际"), ("PubMed", "美国"),
    ("国家卫生健康委", "中国"), ("中国", "中国"), ("中华", "中国"), ("SinoMed", "中国"), ("万方", "中国"),
    ("中国疾控", "中国"), ("国家药品", "中国"), ("中国营养", "中国"), ("中国临床试验", "中国"),
]


def guess_region(text: str) -> str:
    for key, region in REGION_GUESS:
        if key.lower() in text.lower():
            return region
    return "待核验"


def add_months(d: dt.date, months: int) -> dt.date:
    y, m = d.year, d.month + months
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return dt.date(y, m, min(d.day, 28))


def parse(md: str, verified_at: dt.date) -> list[dict]:
    entries: dict[str, dict] = {}
    section = ""
    h2 = ""
    for line in md.splitlines():
        if line.startswith("### "):
            section = f"{h2} › {line[4:].strip()}"
            continue
        if line.startswith("## "):
            h2 = line[3:].strip()
            section = h2
            continue
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2 or set("".join(cells)) <= set("-: "):
            continue
        links = LINK_RE.findall(cells[0])
        if not links:
            continue
        prio = next((m.group(1) for c in cells[1:] for m in [PRIO_RE.search(c)] if m), None)
        if prio is None:
            continue  # 说明性表格（分层表、字段表等），不是来源条目
        title = links[0][0].strip().strip("*").strip() or links[0][1]
        primary_url = links[0][1]
        extra_urls = [u for _, u in links[1:]]
        rest = [c for c in cells[1:] if c]
        region = guess_region(title + " " + " ".join(rest))
        entry = {
            "title": title,
            "organization": guess_org(title, section),
            "url_landing": primary_url,
            "url_extra": extra_urls,
            "source_type": rest[1] if len(rest) > 1 else "",
            "evidence_type": "NA",
            "region": region,
            "audience": [],
            "stage": [],
            "topics": [],
            "risk_context": "",
            "population": "",
            "version": "",
            "published_date": "",
            "reviewed_date": extract_reviewed(" ".join(rest)),
            "identifiers": extract_identifiers(" ".join(rest)),
            "access": "",
            "language": "英文" if region in ("英国", "美国", "全球", "国际") else ("中文" if region == "中国" else "待核验"),
            "status": "待核验",
            "superseded_by": "",
            "related_guideline": [],
            "priority": prio,
            "category": section,
            "verified_at": verified_at.isoformat(),
            "next_review": add_months(verified_at, REVIEW_MONTHS[prio]).isoformat(),
            "notes_boundary": " ｜ ".join(rest[2:]) if len(rest) > 2 else "",
            "kb_units": [],        # 由知识库侧维护：本来源派生出的知识条目路径
            "kb_status": "未抓取",  # 未抓取 / 已抓取待整理 / 已入库 / 链接失效
            "kb_fetched_at": "",
        }
        # 同一 URL 多次出现：合并 category，保留更高优先级
        if primary_url in entries:
            old = entries[primary_url]
            if prio < old["priority"]:
                old["priority"] = prio
            if section not in old["category"]:
                old["category"] += " ｜ " + section
        else:
            entries[primary_url] = entry
    return sorted(entries.values(), key=lambda e: (e["priority"], e["category"], e["title"]))


ORG_NAMES = {
    "国家卫生健康委": "国家卫生健康委", "中国疾控": "中国疾控", "中国营养学会": "中国营养学会", "中华医学会": "中华医学会",
    "WHO": "WHO", "NICE": "NICE", "ACOG": "ACOG", "NHS": "NHS", "RCOG": "RCOG", "SMFM": "SMFM", "ISUOG": "ISUOG",
    "ABM": "ABM", "CDC": "CDC", "AAP": "American Academy of Pediatrics (AAP)", "NIH": "NIH", "FDA": "FDA",
    "USPSTF": "USPSTF", "MotherToBaby": "MotherToBaby (OTIS)", "LactMed": "LactMed (NIH/NLM)", "BUMPS": "BUMPS (UKTIS)",
    "UKTIS": "UKTIS", "Mayo": "Mayo Clinic", "Cochrane": "Cochrane", "PubMed": "PubMed (NLM)", "SinoMed": "SinoMed",
    "万方": "万方数据", "FMF": "FMF", "HealthyChildren": "AAP HealthyChildren", "中国临床试验": "中国临床试验注册中心 ChiCTR",
    "国家药品": "国家药品不良反应监测中心", "国家基本公共卫生": "国家基本公共卫生服务项目管理平台",
}


TITLE_ORG_OVERRIDE = {
    "孕前和孕期保健指南": "中华医学会妇产科学分会产科学组（《中华妇产科杂志》）",
    "Caring for Your Baby": "American Academy of Pediatrics (AAP)",
    "What to Expect": "Workman Publishing",
    "Williams Obstetrics": "McGraw Hill (AccessMedicine)",
    "麦考酚": "国家药品不良反应监测中心",
    "孕妇、乳母核心推荐英文页": "中国营养学会",
}


def guess_org(title: str, section: str) -> str:
    for key, name in TITLE_ORG_OVERRIDE.items():
        if key.lower() in title.lower():
            return name
    in_title = [n for k, n in ORG_NAMES.items() if k.lower() in title.lower()]
    if in_title:
        return in_title[0]
    in_section = [n for k, n in ORG_NAMES.items() if k.lower() in section.lower()]
    if len(in_section) == 1:
        return in_section[0]
    return section.split("：")[0][:30]


def extract_reviewed(text: str) -> str:
    m = re.search(r"Last reviewed[：:]\s*([0-9]{4}-[0-9]{2}-[0-9]{2})", text)
    return m.group(1) if m else ""


def extract_identifiers(text: str) -> list[str]:
    ids = []
    ids += re.findall(r"\b(10\.\d{4,9}/[^\s，；)]+)", text)
    ids += re.findall(r"\bISBN\s*(978[\d]{10})", text)
    ids += re.findall(r"\b(978\d{10})\b", text)
    ids += re.findall(r"\b(NG\d+|CG\d+|Protocol\s*#\d+)\b", text)
    seen, out = set(), []
    for i in ids:
        if i not in seen:
            seen.add(i)
            out.append(i.strip("."))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--out", default=str(ROOT / "knowledge" / "sources.yaml"))
    ap.add_argument("--verified", default="2026-11-13", help="清单的核验日期")
    args = ap.parse_args()

    verified = dt.date.fromisoformat(args.verified)
    entries = parse(Path(args.src).read_text(encoding="utf-8"), verified)

    out = Path(args.out)
    existing: dict[str, dict] = {}
    if out.exists():
        for e in yaml.safe_load(out.read_text(encoding="utf-8")) or []:
            existing[e["url_landing"]] = e
    merged = []
    for e in entries:
        old = existing.get(e["url_landing"])
        if old:
            for k in ("kb_units", "kb_status", "kb_fetched_at", "verified_by", "status"):
                if k in old:
                    e[k] = old[k]
        merged.append(e)

    header = [
        "# 来源登记簿 —— 由 scripts/import_sources.py 从 Kimi《孕期至产后知识库信息来源清单》(2026-11-13) 生成。",
        "# 字段沿用清单第十三节元数据规范；kb_* 与 verified_by 由知识库侧维护。status: 待核验/当前有效/有新版/已替代/链接失效。",
        "",
    ]
    body = yaml.safe_dump(merged, allow_unicode=True, sort_keys=False, width=200)
    out.write_text("\n".join(header) + body, encoding="utf-8")

    by_p: dict[str, int] = {}
    for e in merged:
        by_p[e["priority"]] = by_p.get(e["priority"], 0) + 1
    print(f"写入 {out}: {len(merged)} 条来源  P0={by_p.get('P0',0)} P1={by_p.get('P1',0)} P2={by_p.get('P2',0)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
