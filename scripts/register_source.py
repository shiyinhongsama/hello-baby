#!/usr/bin/env python3
"""登记 / 更新来源登记簿 knowledge/sources.yaml 的一个条目（幂等，按 url_landing 匹配）。

用法:
  python scripts/register_source.py --url URL --title T [--org ORG] [--type TYPE] [--evidence EV]
      [--region R] [--language L] [--priority P0|P1|P2] [--category C] [--version V]
      [--published D] [--reviewed D] [--ids a,b] [--access A] [--boundary TXT]
      [--status 待核验|当前有效|有新版|已替代|链接失效|历史版本] [--superseded-by URL]
      [--related URL] [--unit knowledge/medical/xxx.md] [--kb-status 未抓取|已抓取待整理|已入库|链接失效]
      [--archive path] [--fetched D] [--verified-by TXT]
字段值可用 --field key=value 追加任意字段。
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
REG = ROOT / "knowledge" / "sources.yaml"


def main() -> int:
    ap = argparse.ArgumentParser()
    for a in ("url title org type evidence region language priority category version published reviewed "
              "access boundary status superseded-by fetched verified-by kb-status archive notes").split():
        ap.add_argument(f"--{a}")
    ap.add_argument("--ids", default="")
    ap.add_argument("--related", default="")
    ap.add_argument("--unit", action="append", default=[])
    ap.add_argument("--extra-url", action="append", default=[])
    ap.add_argument("--field", action="append", default=[])
    args = ap.parse_args()
    if not args.url:
        ap.error("--url 必填")

    text = REG.read_text(encoding="utf-8") if REG.exists() else ""
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.startswith("- ")), len(lines))
    body = "\n".join(lines[start:])
    entries = (yaml.safe_load(body) or []) if body.strip() else []
    if not isinstance(entries, list) or not all(isinstance(x, dict) for x in entries):
        raise SystemExit(f"{REG} 不是条目列表，请用 scripts/import_sources.py 重新生成后再登记")
    today = dt.date.today().isoformat()

    e = next((x for x in entries if x.get("url_landing") == args.url), None)
    created = e is None
    if created:
        e = {k: "" for k in ("title organization url_landing url_extra source_type evidence_type region audience stage "
                             "topics risk_context population version published_date reviewed_date identifiers access "
                             "language status superseded_by related_guideline priority category verified_at next_review "
                             "notes_boundary kb_units kb_status kb_fetched_at archive_copy verified_by").split()}
        for k in ("url_extra audience stage topics identifiers related_guideline kb_units").split():
            e[k] = []
        e["url_landing"] = args.url
        e["verified_at"] = today
        e["kb_fetched_at"] = args.fetched or today

    mapping = {"title": "title", "org": "organization", "type": "source_type", "evidence": "evidence_type",
               "region": "region", "language": "language", "priority": "priority", "category": "category",
               "version": "version", "published": "published_date", "reviewed": "reviewed_date",
               "access": "access", "boundary": "notes_boundary", "status": "status",
               "superseded-by": "superseded_by", "fetched": "kb_fetched_at", "verified-by": "verified_by",
               "kb-status": "kb_status", "archive": "archive_copy", "notes": "kb_notes"}
    src = {k.replace("-", "_"): v for k, v in vars(args).items()}
    for a, key in mapping.items():
        v = src[a.replace("-", "_")]
        if v:
            e[key] = v
    if args.ids:
        e["identifiers"] = [s.strip() for s in args.ids.split(",") if s.strip()]
    if args.related:
        e["related_guideline"] = [s.strip() for s in args.related.split(",") if s.strip()]
    if args.extra_url:
        e["url_extra"] = list(args.extra_url)
    for u in args.unit:
        if u not in e.setdefault("kb_units", []):
            e["kb_units"].append(u)
    for f in args.field:
        k, v = f.split("=", 1)
        k, v = k.strip(), v.strip()
        # list 字段：接受 "[a, b]" 或 "a,b" 形式，保持 list 类型
        if isinstance(e.get(k), list) and v.startswith("[") and v.endswith("]"):
            e[k] = [x.strip() for x in v[1:-1].split(",") if x.strip()]
        else:
            e[k] = v
    if e.get("kb_units") and e.get("kb_status") in ("", "未抓取", "已抓取待整理"):
        e["kb_status"] = "已入库"

    prio = e.get("priority") or "P1"
    months = {"P0": 3, "P1": 3}.get(prio, 6)
    d = dt.date.fromisoformat(str(e["verified_at"]))
    y, m = d.year, d.month + months
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    e["next_review"] = dt.date(y, m, min(d.day, 28)).isoformat()

    summary = ("新增" if created else "更新") + f": {e['title'][:60]}  [{prio}] status={e['status']} kb={e['kb_status']} units={len(e['kb_units'])}"
    if created:
        entries.append(e)
    entries.sort(key=lambda x: (x.get("priority") or "P9", x.get("category") or "", x.get("title") or ""))
    header = [
        "# 来源登记簿 —— 由 scripts/import_sources.py 从 Kimi《孕期至产后知识库信息来源清单》(2026-11-13) 生成；",
        "# 新增/更新用 scripts/register_source.py。字段沿用清单第十三节元数据规范；kb_* 与 verified_by 由知识库侧维护。",
        "# status: 待核验/当前有效/有新版/已替代/链接失效/历史版本。", "",
    ]
    REG.write_text("\n".join(header) + yaml.safe_dump(entries, allow_unicode=True, sort_keys=False, width=200),
                   encoding="utf-8")
    print(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
