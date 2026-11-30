#!/usr/bin/env python3
"""用无头 Chromium 做网页检索/渲染，返回标题与正文片段。

给凌晨的知识整理任务用：web_search 抓不到、需要 JS 渲染或反爬时走这条路。

用法:
  python scripts/chromium_fetch.py <url> [--wait 3000] [--max-chars 6000]
  python scripts/chromium_fetch.py --search "关键词" [--limit 8]

输出：纯文本（URL + 标题 + 正文）。失败时打印一行说明并正常退出，调用方据此跳过。
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BROWSER_DIR = ROOT / "tools" / "browser"
SEARCH_URL = "https://www.bing.com/search?q={q}&setlang=zh-Hans"


def run_node(script: str, *args: str, timeout: int = 120) -> tuple[int, str, str]:
    env = os.environ.copy()
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(Path.home() / ".cache/ms-playwright")
    try:
        proc = subprocess.run(
            ["node", str(BROWSER_DIR / script), *args],
            capture_output=True, text=True, timeout=timeout, env=env, cwd=str(BROWSER_DIR),
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "超时"
    except OSError as exc:
        return 1, "", str(exc)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url", nargs="?", help="要抓取的 URL")
    ap.add_argument("--search", help="改用搜索引擎检索这个关键词")
    ap.add_argument("--wait", type=int, default=3000, help="页面加载后等待毫秒")
    ap.add_argument("--max-chars", type=int, default=6000, help="正文最多输出多少字符")
    ap.add_argument("--limit", type=int, default=8, help="检索结果条数")
    args = ap.parse_args()

    if not args.url and not args.search:
        print("需要 URL 或 --search")
        return 2

    script = "search.mjs" if args.search else "fetch.mjs"
    argv = [args.search] if args.search else [args.url]
    argv += ["--wait", str(args.wait), "--max-chars", str(args.max_chars)]
    if args.search:
        argv += ["--limit", str(args.limit)]

    code, out, err = run_node(script, *argv)
    if code != 0:
        detail = (err or out or "").strip().splitlines()
        print(f"chromium 不可用（退出码 {code}：{detail[-1] if detail else '无输出'}）")
        return 0
    text = out.strip()
    if not text:
        print("chromium 没有取到内容")
        return 0
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
