#!/bin/bash
# Hermes cron (no_agent) 入口：刷新孕周状态，有提醒则输出到 stdout（cron 原样投递到飞书群）。
exec ~/.hermes/hermes-agent/venv/bin/python ~/yunqi/scripts/daily_state.py "$@"
