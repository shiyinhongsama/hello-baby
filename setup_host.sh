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

cfg_path.write_text(
    "# 宿主（default）profile 配置 —— 网关实际读取的就是这个文件。\n"
    "# 群会话不按发言人隔离：爸爸和宝妈在同一个群里共享一份对话上下文。\n"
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

echo "宿主机 profile 已就绪：$PROFILE"
echo "对话、记忆、日志和 cron 输出均保存在该目录，不会因重启丢失。"
echo
echo "启动网关：$PROJECT/bin/yunqi-gateway gateway run"
echo "终端对话：$PROJECT/bin/yunqi chat"
echo "定时任务：bash $PROJECT/scripts/setup_cron.sh"
echo "凭据文件：$PROFILE/.env"
echo "PATH 命令：hermes / yunqi / yunqi-gateway（已装到 $BIN_DIR）"
