#!/usr/bin/env python3
"""生成睡前提醒用的温馨插图（MiniMax image-01）。

用法:
  python scripts/night_image.py            # 今天已有图就直接复用
  python scripts/night_image.py --force    # 重新生成

输出：图片的绝对路径（供 cron 回复里写 MEDIA:<路径>）。
失败时打印一行说明并正常退出，助手据此跳过图片、只发文字提醒。
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "images" / "night"
MMX = shutil.which("mmx") or os.path.expanduser("~/.local/bin/mmx")

# 温馨治愈系的提示词：夜晚、柔和、安静、适合孕期
PROMPTS = [
    "温馨治愈插画：夜晚的卧室床头，一盏暖黄色小夜灯，窗外月光柔和，"
    "一只毛茸茸的小猫蜷在柔软的被子里安睡，暖色调，柔和光影，安静治愈，扁平插画风格",
    "温馨治愈插画：深夜的窗台，一杯温热的牛奶和一小束满天星，窗外是安静的星空和远处的城市灯火，"
    "暖橘色调，柔和朦胧，宁静安心，水彩质感",
    "温馨治愈插画：安静的房间，月光透过纱帘洒进来，床头放着一双小袜子和平静的水杯，"
    "整体温暖柔和，宁静治愈，简约手绘插画",
    "温馨治愈插画：夜晚的摇篮和小毛毯，暖色台灯，角落里一盆小绿植，"
    "柔和的暖光，温馨安静，治愈系绘本风格",
]


def today_str() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d")


def newest_image() -> Path | None:
    if not OUT_DIR.exists():
        return None
    imgs = sorted(OUT_DIR.glob("night_*.jpg"), key=lambda p: p.stat().st_mtime)
    return imgs[-1] if imgs else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="忽略当天缓存，重新生成")
    args = ap.parse_args()

    if not args.force:
        # 当天的图直接复用，避免重复消耗生图额度
        todays = sorted(OUT_DIR.glob(f"night_{today_str()}*.jpg")) if OUT_DIR.exists() else []
        if todays:
            print(todays[-1])
            return 0

    if not MMX or not Path(MMX).exists():
        print("图片不可用（mmx 未安装）")
        return 0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # 按日期轮换提示词，同一天内风格稳定
    day_idx = dt.date.today().toordinal() % len(PROMPTS)
    prompt = PROMPTS[day_idx]
    prefix = f"night_{today_str()}"

    cmd = [MMX, "image", "generate",
           "--prompt", prompt,
           "--aspect-ratio", "16:9",
           "--out-dir", str(OUT_DIR),
           "--out-prefix", prefix,
           "--quiet", "--non-interactive"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        print("图片不可用（生图超时）")
        return 0
    except OSError as exc:
        print(f"图片不可用（{exc}）")
        return 0

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip().splitlines()
        print(f"图片不可用（mmx 退出码 {proc.returncode}：{err[-1] if err else '无输出'}）")
        return 0

    out = [l.strip() for l in proc.stdout.splitlines() if l.strip()]
    candidates = [OUT_DIR / p for p in out] if out else []
    candidates = [p for p in candidates if p.exists()]
    if not candidates:
        candidates = sorted(OUT_DIR.glob(f"{prefix}*"), key=lambda p: p.stat().st_mtime)
    if not candidates:
        print("图片不可用（没有产出文件）")
        return 0
    print(candidates[-1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
