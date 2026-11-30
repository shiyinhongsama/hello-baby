#!/bin/bash
# 初始化 ~/.hermes/profiles/yunqi；已有会话、记忆、凭据和 cron 记录不会被覆盖。
set -euo pipefail
umask 077

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HERMES_ROOT="${HERMES_HOME:-$HOME/.hermes}"
PYTHON="${HERMES_PYTHON:-$HERMES_ROOT/hermes-agent/venv/bin/python}"
PROFILE="$HERMES_ROOT/profiles/yunqi"

if [[ ! -x "$PYTHON" ]]; then
  echo "Hermes 尚未安装，先执行：bash $PROJECT/scripts/install_hermes.sh" >&2
  exit 1
fi

mkdir -p "$PROFILE"/{memories,sessions,cron/output,logs,scripts} "$PROJECT/bin"

# 把模板里的容器路径换成宿主机路径。
# 只处理 profile 下的文件；替换常量用拼接写法，避免本脚本被自己改写。
patch_paths() {
  python3 - "$PROJECT" "$PYTHON" "$@" <<'PY'
from pathlib import Path
import sys

project, python, files = sys.argv[1], sys.argv[2], sys.argv[3:]
OLD_PROJECT = "/" + "opt" + "/yunqi"
OLD_PYTHONS = ("/" + "opt" + "/hermes/.venv/bin/python",
               "/" + "opt" + "/hermes/venv/bin/python")

for name in files:
    path = Path(name)
    if path.is_file():
        targets = [path]
    elif path.is_dir():
        targets = sorted(path.rglob("*"))
    else:
        continue
    for target in targets:
        if not target.is_file():
            continue
        try:
            text = original = target.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # 二进制资源不含路径
        text = text.replace(OLD_PROJECT, project)
        for old in OLD_PYTHONS:
            text = text.replace(old, python)
        if text != original:
            target.write_text(text, encoding="utf-8")
PY
}

for template in config.yaml cron/jobs.json scripts/daily_state.sh; do
  if [[ ! -f "$PROFILE/$template" ]]; then
    mkdir -p "$(dirname "$PROFILE/$template")"
    cp "$PROJECT/hermes-profile/$template" "$PROFILE/$template"
  fi
done

# 人格文件跟模板走（模板是单一事实来源）；config.yaml 与 .env 是用户数据，不覆盖。
cp "$PROJECT/hermes-profile/SOUL.md" "$PROFILE/SOUL.md"

# 群里只发最终答复：工具执行过程、思考过程、中间叙述一律不发。
# 必须改 profile 的 config.yaml —— turn 在 profile scope 下跑，读的是它。
"$PYTHON" - "$PROFILE/config.yaml" <<'PY'
import sys
from pathlib import Path

import yaml

p = Path(sys.argv[1])
cfg = yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}
if not isinstance(cfg, dict):
    cfg = {}
d = cfg.get("display")
if not isinstance(d, dict):
    d = {}
d["tool_progress"] = "off"
d["interim_assistant_messages"] = False
d["show_reasoning"] = False
d["show_commentary"] = False
d["background_process_notifications"] = "off"
d["suppress_warning_notifications"] = True
d["tool_progress_grouping"] = "accumulate"
d["friendly_tool_labels"] = True
d["tool_preview_length"] = 60
platforms = d.get("platforms")
if not isinstance(platforms, dict):
    platforms = {}
feishu = platforms.get("feishu")
if not isinstance(feishu, dict):
    feishu = {}
feishu["tool_progress"] = "off"
feishu["live_status"] = "off"
platforms["feishu"] = feishu
d["platforms"] = platforms
cfg["display"] = d

# 显式声明视觉能力。
# 模型 id 在能力表里是 MiniMaxAI/MiniMax-M3.1-Flash（带厂商前缀），而这里配的是
# MiniMax-M3.1-Flash，Hermes 查不到 → 误判为不支持视觉 → 图片根本不传给模型，
# 模型只能去终端乱找。不声明这一项，看报告图片就会跑偏。
model_cfg = cfg.get("model")
if not isinstance(model_cfg, dict):
    model_cfg = {}
model_cfg["supports_vision"] = True
cfg["model"] = model_cfg

# platform_toolsets：去掉没装插件的平台，否则每次启动都刷
# "Home Assistant moved out of core..." / "unknown toolset" 警告。
pts = cfg.get("platform_toolsets")
if not isinstance(pts, dict):
    pts = {}
for gone in ("homeassistant", "teams", "google_chat"):
    pts.pop(gone, None)
for plat, tools in {
    "cli": ["hermes-cli"], "telegram": ["hermes-telegram"], "discord": ["hermes-discord"],
    "whatsapp": ["hermes-whatsapp"], "slack": ["hermes-slack"], "signal": ["hermes-signal"],
    "qqbot": ["hermes-qqbot"], "yuanbao": ["hermes-yuanbao"],
}.items():
    pts.setdefault(plat, tools)
cfg["platform_toolsets"] = pts

# 辅助任务全部指向 MiniMax，避免回落到未登录的 Nous Portal。
aux = cfg.get("auxiliary")
if not isinstance(aux, dict):
    aux = {}
for blk_name in ("vision", "compression", "skills_hub", "approval", "mcp",
                 "memory_query_rewrite", "tts_audio_tags", "triage_specifier",
                 "kanban_decomposer", "profile_describer", "goal_judge", "curator",
                 "monitor", "moa_reference", "moa_aggregator"):
    blk = aux.get(blk_name)
    if not isinstance(blk, dict):
        blk = {}
    blk["provider"] = "minimax-cn"
    blk.setdefault("model", "MiniMax-M3.1-Flash")
    aux[blk_name] = blk
cfg["auxiliary"] = aux

p.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False, default_flow_style=False), encoding="utf-8")
print("  群聊显示已设为安静模式：只发最终答复")
PY

# 宿主 profile 的网关配置：多路复用 + 群会话共享。
# 网关实际读的是 ~/.hermes/config.yaml（宿主），不是 yunqi profile 的——
# 只在 yunqi 的 config.yaml 里写 group_sessions_per_user 不生效。
python3 - "$HERMES_ROOT" "$PYTHON" <<'PY'
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1])
python = sys.argv[2]

# yaml 由 Hermes 的 venv 提供（系统 python 可能没有 PyYAML）
script = r"""
import yaml
from pathlib import Path
import sys

root = Path(sys.argv[1])
cfg_path = root / "config.yaml"
cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
if not isinstance(cfg, dict):
    cfg = {}

# 群会话不按发言人隔离：爸爸和宝妈在同一群里共享一份对话上下文
cfg["group_sessions_per_user"] = False
cfg["thread_sessions_per_user"] = False
gateway = cfg.get("gateway")
if not isinstance(gateway, dict):
    gateway = {}
gateway["multiplex_profiles"] = True
cfg["gateway"] = gateway

# 把飞书家庭群路由到 yunqi profile：模型凭据在 profile 的 .env 里，
# 不路由的话消息会落在宿主 profile 上，报"未连接任何 AI provider"。
routes = cfg.get("profile_routes")
if not isinstance(routes, list):
    routes = []
home = root / "profiles" / "yunqi"
if home.is_dir():
    for env_file in (root / ".env", home / ".env"):
        if not env_file.exists():
            continue
        for line in env_file.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s.startswith("FEISHU_HOME_CHANNEL="):
                chat = s.split("=", 1)[1].strip().strip("'\"")
                if not chat.startswith("oc_"):
                    continue
                routes = [r for r in routes if not (
                    isinstance(r, dict) and r.get("platform") == "feishu" and r.get("chat_id") == chat)]
                routes.append({
                    "name": "飞书家庭群",
                    "platform": "feishu",
                    "profile": "yunqi",
                    "chat_id": chat,
                    "enabled": True,
                })
if routes:
    cfg["profile_routes"] = routes

cfg_path.write_text(
    "# 宿主（default）profile 配置 —— 网关实际读取的就是这个文件。\n"
    "# 群会话不按发言人隔离：爸爸和宝妈在同一个群里共享一份对话上下文。\n"
    "# profile_routes：把飞书家庭群的消息路由到 yunqi profile（模型凭据在那里）。\n"
    + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False, default_flow_style=False),
    encoding="utf-8",
)
print("  宿主网关配置已更新：group_sessions_per_user=false（夫妻共享群会话）")
"""
subprocess.run([python, "-c", script, str(root)], check=True)
PY

if [[ ! -f "$PROFILE/.env" ]]; then
  cp "$PROJECT/hermes-profile/.env.example" "$PROFILE/.env"
fi
chmod 600 "$PROFILE/.env"
cp "$PROJECT/hermes-profile/.env.example" "$PROFILE/.env.example"

# 技能是项目代码的一部分，可随 setup 更新；对话和记忆不在此目录。
mkdir -p "$PROFILE/skills"
cp -a "$PROJECT/hermes-profile/skills/." "$PROFILE/skills/"

patch_paths "$PROJECT" "$PYTHON" \
  "$PROFILE/config.yaml" \
  "$PROFILE/SOUL.md" \
  "$PROFILE/cron/jobs.json" \
  "$PROFILE/scripts/daily_state.sh" \
  "$PROFILE/skills"

chmod +x "$PROFILE/scripts/daily_state.sh"

# profile 级命令（对话、cron、状态）
cat > "$PROJECT/bin/yunqi" <<EOF
#!/bin/bash
# 宝宝巴适 · profile 级命令（对话、cron、状态）
#
# HERMES_DISABLE_LAZY_INSTALLS=1 与官方 Docker 镜像一致：跳过启动时的依赖自检和
# 前端构建。Python 依赖已由 scripts/install_hermes.sh 装好，不需要联网重装。
export HERMES_HOME="\${HERMES_HOME:-$HERMES_ROOT}"
export HERMES_DISABLE_LAZY_INSTALLS=1
export PATH="$HERMES_ROOT/hermes-agent/venv/bin:\$PATH"
exec "$PYTHON" -m hermes_cli.main -p yunqi "\$@"
EOF

# 宿主网关：每主机只有一个入站进程，多路复用服务所有 profile（含 yunqi）
cat > "$PROJECT/bin/yunqi-gateway" <<EOF
#!/bin/bash
# 宝宝巴适 · 宿主网关
#
# 这个 Hermes 版本每主机只有一个入站网关进程，由宿主 profile 启动，
# 多路复用服务所有 profile（含 yunqi）。飞书凭据写在
# ~/.hermes/profiles/yunqi/.env，网关会加载该 profile 的配置。
export HERMES_HOME="\${HERMES_HOME:-$HERMES_ROOT}"
export HERMES_DISABLE_LAZY_INSTALLS=1
export PATH="$HERMES_ROOT/hermes-agent/venv/bin:\$PATH"
exec "$PYTHON" -m hermes_cli.main "\$@"
EOF

chmod +x "$PROJECT/bin/yunqi" "$PROJECT/bin/yunqi-gateway"

# 安装到 PATH：hermes / yunqi / yunqi-gateway
# 官方自动生成的 hermes wrapper 走 PM 的独立运行时，会校验依赖提交状态而失败；
# 这里改为直连已装好的 venv，并带上跳过自检的开关。
BIN_DIR="$HOME/.local/bin"
mkdir -p "$BIN_DIR"
for name in yunqi yunqi-gateway; do
  ln -sfn "$PROJECT/bin/$name" "$BIN_DIR/$name"
done
cat > "$BIN_DIR/hermes" <<EOF
#!/bin/sh
# 宝宝巴适专用 Hermes 启动器（由 setup_host.sh 生成）
# 官方 wrapper 依赖 PM 提交的运行环境；本项目用 uv 直接安装依赖，
# 因此直连 venv，并跳过启动时的依赖自检与前端构建。
export HERMES_HOME="\${HERMES_HOME:-$HERMES_ROOT}"
export HERMES_DISABLE_LAZY_INSTALLS=1
exec "$PYTHON" -m hermes_cli.main "\$@"
EOF
chmod +x "$BIN_DIR/hermes"

"$PYTHON" "$PROJECT/scripts/pregnancy_week.py" --write

# systemd 单元可能被 `hermes gateway install` 重置（ExecStart 回到 PM 路径、
# 丢掉 HERMES_DISABLE_LAZY_INSTALLS）。装了服务就顺手修回来。
if [[ -f "$HERMES_ROOT/.config/systemd/user/hermes-gateway.service" ]]; then
  bash "$PROJECT/scripts/fix_gateway_unit.sh" || echo "  （网关服务修正失败，可稍后手动跑 scripts/fix_gateway_unit.sh）"
fi

echo "宿主机 profile 已就绪：$PROFILE"
echo "对话、记忆、日志和 cron 输出均保存在该目录，不会因重启丢失。"
echo
echo "启动网关：$PROJECT/bin/yunqi-gateway gateway run"
echo "终端对话：$PROJECT/bin/yunqi chat"
echo "定时任务：bash $PROJECT/scripts/setup_cron.sh"
echo "凭据文件：$PROFILE/.env"
echo "PATH 命令：hermes / yunqi / yunqi-gateway（已装到 $BIN_DIR）"
