#!/usr/bin/env python3
"""孕周 / 预产期 / 里程碑 计算器。纯确定性计算，不调用任何模型。

用法:
  python scripts/pregnancy_week.py                 # 人读摘要
  python scripts/pregnancy_week.py --json          # 机器可读（含 alerts）
  python scripts/pregnancy_week.py --date 2027-01-05
  python scripts/pregnancy_week.py --alert         # 只输出提醒文本（无提醒则空）

输入: profile/mom.yaml, profile/milestones.yaml
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
MOM_FILE = ROOT / "profile" / "mom.yaml"
MILESTONES_FILE = ROOT / "profile" / "milestones.yaml"
TZ = dt.timezone(dt.timedelta(hours=8))
WEEK_NAMES = "一二三四五六日"
ALERT_BEFORE = (7, 3, 1)  # 窗口开启前第几天提醒


def today_cn() -> dt.date:
    return dt.datetime.now(TZ).date()


def to_date(v) -> dt.date | None:
    if v in (None, "", "None", "?"):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    return dt.date.fromisoformat(str(v).strip())


def ga_str(days: int) -> str:
    return f"{days // 7}周+{days % 7}"


def trimester(days: int) -> str:
    if days < 0:
        return "未怀孕"
    if days <= 13 * 7 + 6:
        return "孕早期"
    if days <= 27 * 7 + 6:
        return "孕中期"
    return "孕晚期"


def fmt_date(d: dt.date) -> str:
    return f"{d.month}月{d.day}日"


def load_inputs() -> tuple[dict, list]:
    mom = yaml.safe_load(MOM_FILE.read_text(encoding="utf-8")) or {}
    ms = yaml.safe_load(MILESTONES_FILE.read_text(encoding="utf-8")) or []
    return mom, ms


def compute(mom: dict, milestones: list, today: dt.date) -> dict:
    preg = mom.get("pregnancy") or {}
    lmp = to_date(preg.get("lmp"))
    ovu = to_date(preg.get("ovulation"))
    method = str(preg.get("edd_method") or "lmp").lower()
    edd_fixed = to_date(preg.get("edd"))

    if method == "ultrasound" and edd_fixed:
        edd = edd_fixed
        anchor = edd - dt.timedelta(days=280)
    elif lmp:
        anchor = lmp
        edd = lmp + dt.timedelta(days=280)
    else:
        raise SystemExit("profile/mom.yaml 缺少 pregnancy.lmp（或 ultrasound 方法下的 pregnancy.edd）")

    ga = (today - anchor).days
    out = {
        "updated": dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M"),
        "today": today.isoformat(),
        "weekday": f"周{WEEK_NAMES[today.weekday()]}",
        "edd_method": method,
        "edd_method_label": "按B超" if method == "ultrasound" else "按末次月经",
        "anchor": anchor.isoformat(),
        "edd": edd.isoformat(),
        "edd_cn": fmt_date(edd),
        "ga_days": ga,
        "ga": ga_str(ga),
        "ga_week": ga // 7,
        "ga_day": ga % 7,
        "trimester": trimester(ga),
        "days_to_edd": (edd - today).days,
        "progress_pct": round(min(max(ga / 280, 0.0), 1.0) * 100, 1),
        "is_new_week": ga >= 0 and ga % 7 == 0,
    }
    if lmp:
        out["lmp"] = lmp.isoformat()
    if ovu:
        ga_ovu = (today - ovu).days + 14
        out["ovulation"] = ovu.isoformat()
        out["ga_by_ovulation"] = ga_str(ga_ovu)
        out["edd_by_ovulation"] = (ovu + dt.timedelta(days=266)).isoformat()

    alerts, open_items, next_item = [], [], None
    for m in milestones:
        if to_date(m.get("done")):
            continue
        s = int(m["start"][0]) * 7 + int(m["start"][1])
        e = int(m["end"][0]) * 7 + int(m["end"][1])
        sdate = anchor + dt.timedelta(days=s)
        edate = anchor + dt.timedelta(days=e)
        item = {
            "id": m["id"],
            "name": m["name"],
            "window": f"{ga_str(s)} ~ {ga_str(e)}",
            "window_dates": [sdate.isoformat(), edate.isoformat()],
            "window_cn": f"{fmt_date(sdate)} ~ {fmt_date(edate)}",
            "note": m.get("note") or "",
        }
        if ga < s:
            item["days_to_open"] = s - ga
            if next_item is None:
                next_item = item
            if (s - ga) in ALERT_BEFORE:
                item["kind"] = "before_window"
                item["alert"] = f"还有 {s - ga} 天进入窗口（{fmt_date(sdate)} 起）"
                alerts.append(item)
        elif ga <= e:
            item["in_window"] = True
            item["days_left"] = e - ga
            item["alert"] = f"窗口期内，到 {fmt_date(edate)}（{ga_str(e)}）为止"
            open_items.append(item)
            # 窗口内：开启当天、以及关闭前 3/1 天标记为需要提醒；其余天由 daily_state 按间隔补提醒
            if ga == s or (e - ga) in (3, 1):
                item["kind"] = "opening" if ga == s else "closing"
                alerts.append(item)
            if next_item is None:
                next_item = item

    out["next_milestone"] = next_item
    out["open_milestones"] = open_items
    out["alerts"] = alerts
    return out


def render_summary(d: dict) -> str:
    lines = [
        f"今天 {d['today']}（{d['weekday']}）：孕 {d['ga']} · {d['trimester']} · "
        f"预产期 {d['edd']}（{d['edd_method_label']}）",
        f"距预产期 {d['days_to_edd']} 天 · 进度 {d['progress_pct']}%",
    ]
    if "ga_by_ovulation" in d:
        lines.append(f"按排卵日（{d['ovulation']}）估算：孕 {d['ga_by_ovulation']} · 预产期 {d['edd_by_ovulation']}")
    nm = d.get("next_milestone")
    if nm:
        tag = "进行中" if nm.get("in_window") else f"还有 {nm['days_to_open']} 天"
        lines.append(f"下一个里程碑：{nm['name']} — {tag}（窗口 {nm['window_cn']}）")
    return "\n".join(lines)


def alert_line(a: dict) -> str:
    line = f"🔔 {a['name']}：{a['alert']}。"
    if a.get("note"):
        line += f"{a['note']}。"
    return line


def render_alert(d: dict) -> str:
    """给飞书群看的提醒文本。没有需要提醒的事就返回空字符串。"""
    parts: list[str] = []
    if d["is_new_week"]:
        parts.append(new_week_line(d))
    for a in d["alerts"]:
        parts.append(alert_line(a))
    return "\n".join(parts)


def new_week_line(d: dict) -> str:
    return f"📅 今天进入孕 {d['ga']}（{d['trimester']}），距预产期还有 {d['days_to_edd']} 天。"


def _quick_profile(mom: dict) -> list[str]:
    """从 mom.yaml 抽几行最常用的信息，放进 current.md，让助手开场只读一个文件。"""
    basic = mom.get("basic") or {}
    preg = mom.get("pregnancy") or {}
    pref = mom.get("preferences") or {}
    lines = ["", "## 快速画像（来自 mom.yaml，详情读完整文件）", ""]
    lines.append(f"- 称呼：{basic.get('called_as') or '宝妈'}" + (f" · 语气偏好：{pref.get('tone')}" if pref.get("tone") else ""))
    if basic.get("allergies"):
        lines.append(f"- 过敏：{'、'.join(map(str, basic['allergies']))}")
    if basic.get("medications"):
        lines.append(f"- 在用药物/保健品：{'、'.join(map(str, basic['medications']))}")
    if preg.get("current_symptoms"):
        lines.append("- 最近症状：")
        lines.extend(f"  - {s}" for s in preg["current_symptoms"])
    if pref.get("dislikes"):
        lines.append(f"- 忌讳/不爱听：{'、'.join(map(str, pref['dislikes']))}")
    if pref.get("worry_points"):
        lines.append("- 最近担心：")
        lines.extend(f"  - {w}" for w in pref["worry_points"])
    if preg.get("hospital"):
        lines.append(f"- 产检医院：{preg['hospital']}")
    return lines


def render_current_md(d: dict, mom: dict | None = None) -> str:
    lines = [
        "# 当前状态（脚本生成，勿手改）",
        "",
        f"- 更新：{d['updated']}",
        f"- 今天：{d['today']} {d['weekday']}",
        f"- 孕周：**{d['ga']}** · {d['trimester']}（第 {d['ga_week']} 孕周，第 {d['ga_day'] + 1} 天）",
        f"- 预产期：**{d['edd']}**（{d['edd_method_label']}）· 距预产期 {d['days_to_edd']} 天 · 进度 {d['progress_pct']}%",
    ]
    if "ga_by_ovulation" in d:
        lines.append(
            f"- 参考：按排卵日 {d['ovulation']} 估算为孕 {d['ga_by_ovulation']}，"
            f"预产期 {d['edd_by_ovulation']}（首次 B 超后以医生给的预产期为准）")
    lines += ["", "## 里程碑", ""]
    for a in d["open_milestones"]:
        lines.append(f"- ▶ **{a['name']}** — {a['alert']}" + (f"；{a['note']}" if a.get("note") else ""))
    for a in d["alerts"]:
        if not a.get("in_window"):
            lines.append(f"- • **{a['name']}** — {a['alert']}" + (f"；{a['note']}" if a.get("note") else ""))
    nm = d.get("next_milestone")
    if nm and not nm.get("in_window") and "alert" not in nm:
        lines.append(f"- ○ {nm['name']} — 还有 {nm['days_to_open']} 天（窗口 {nm['window_cn']}）")
    lines += ["", "完整的里程碑列表见 profile/milestones.yaml（完成一项就把 done 填上日期）。"]
    if mom:
        lines += _quick_profile(mom)
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="以指定日期计算（默认今天，Asia/Shanghai）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--alert", action="store_true", help="只输出提醒文本（无提醒则空）")
    ap.add_argument("--write", action="store_true", help="写入 profile/current.json 与 current.md")
    args = ap.parse_args()

    today = to_date(args.date) or today_cn()
    mom, ms = load_inputs()
    d = compute(mom, ms, today)

    if args.write:
        (ROOT / "profile" / "current.json").write_text(
            json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (ROOT / "profile" / "current.md").write_text(render_current_md(d, mom), encoding="utf-8")

    if args.json:
        print(json.dumps(d, ensure_ascii=False, indent=2))
    elif args.alert:
        print(render_alert(d))
    else:
        print(render_summary(d))
    return 0


if __name__ == "__main__":
    sys.exit(main())
