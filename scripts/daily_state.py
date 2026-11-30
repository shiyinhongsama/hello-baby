#!/usr/bin/env python3
"""每日 00:05 由 Hermes cron（no_agent）运行：重算孕周，写入 profile/current.json|md，
按去重规则把提醒文本打到 stdout（cron 会原样投递到飞书群）。空输出 = 不打扰。

提醒去重（状态存 profile/.alert_state.json，记录每个里程碑上次提醒的日期）：
- 窗口开启前 7 / 3 / 1 天：各提醒一次
- 窗口开启当天、关闭前 3 / 1 天：各提醒一次
- 窗口期内其他日子：距上次提醒满 NUDGE_AFTER_DAYS 天补一次
- 里程碑在 milestones.yaml 里填了 done 就不再提醒
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pregnancy_week import (  # noqa: E402
    ROOT, alert_line, compute, load_inputs, new_week_line, render_current_md, to_date, today_cn,
)

STATE_FILE = ROOT / "profile" / ".alert_state.json"
NUDGE_AFTER_DAYS = 10


def main() -> int:
    today = today_cn()
    mom, ms = load_inputs()
    d = compute(mom, ms, today)

    (ROOT / "profile" / "current.json").write_text(
        json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "profile" / "current.md").write_text(render_current_md(d, mom), encoding="utf-8")

    state: dict = {}
    if STATE_FILE.exists():
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf-8")) or {}
        except json.JSONDecodeError:
            state = {}

    lines: list[str] = []
    if d["is_new_week"] and state.get("_new_week") != d["ga_week"]:
        lines.append(new_week_line(d))
        state["_new_week"] = d["ga_week"]

    alerted_ids: set[str] = set()
    for a in d["alerts"]:
        if a.get("kind") in ("before_window", "opening", "closing"):
            lines.append(alert_line(a))
            state[a["id"]] = today.isoformat()
            alerted_ids.add(a["id"])

    # 窗口期内其他日子：从未提醒过（比如窗口在助手上线前就开了）或距上次提醒满 NUDGE_AFTER_DAYS 天，补一次
    for a in d["open_milestones"]:
        if a["id"] in alerted_ids:
            continue
        last = to_date(state.get(a["id"]))
        if last is None or (today - last).days >= NUDGE_AFTER_DAYS:
            lines.append(alert_line(a))
            state[a["id"]] = today.isoformat()

    # 清掉已完成或已过期的状态
    done_ids = {m["id"] for m in ms if to_date(m.get("done"))}
    state = {k: v for k, v in state.items() if k not in done_ids}
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if lines:
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
