#!/usr/bin/env python3
"""一次性测试：在指定文件清单（白名单）内回答用户问题，验证"够用就停"。
模拟 cron 的隔离会话（只给 AGENTS.md + 提示词），不经过 chat 对话历史。
用法: python scripts/test_oneoff.py <prompt 文件> [timeout 秒]
"""
import json, subprocess, sys, tempfile, time
from pathlib import Path

prompt = Path(sys.argv[1]).read_text(encoding="utf-8")
timeout = int(sys.argv[2]) if len(sys.argv) > 2 else 240
start = time.time()
p = subprocess.run(["yunqi", "chat", "-q", prompt, "--oneshot"], capture_output=True, text=True, timeout=timeout)
print(p.stdout)
print(p.stderr[-2000:], file=sys.stderr)
print(f"\n--- {time.time() - start:.0f}s ---", file=sys.stderr)
