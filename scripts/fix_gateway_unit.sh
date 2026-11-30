#!/bin/bash
# 修正 systemd 用户服务：写成 drop-in，不改主单元。
#
# 为什么用 drop-in：
#   主单元 hermes-gateway.service 会被 `hermes gateway install` 和网关自检**整体重写**，
#   手工改主单元的内容会在下次重启时丢失。systemd 的 drop-in
#   （hermes-gateway.service.d/override.conf）优先级更高，且不受主单元重写影响。
#
# 覆盖三件事：
#   1. ExecStart → 直连我们自己装的 venv（PM 的独立运行时会要求"已提交的依赖环境"，
#      uv 装的没有这个记录 → 启动即报 no dependency environment is committed）
#   2. HERMES_DISABLE_LAZY_INSTALLS=1 → 跳过启动时的依赖自检与前端构建（否则每次启动
#      都联网做依赖同步，国内网络下极慢且会卡死）
#   3. 代理 → 国内网络下飞书长连接与联网搜索需要
set -euo pipefail

DROPIN_DIR="${HOME}/.config/systemd/user/hermes-gateway.service.d"
DROPIN="${DROPIN_DIR}/override.conf"
VENV="${HERMES_VENV:-$HOME/.hermes/hermes-agent/venv}"
PROJECT="${YUNQI_HOME:-$HOME/yunqi-host}"
PROXY="${YUNQI_PROXY:-http://127.0.0.1:7897}"

mkdir -p "$DROPIN_DIR"
NEW_DROPIN="$(mktemp)"
cat > "$NEW_DROPIN" <<EOF
# 由 yunqi-host/scripts/fix_gateway_unit.sh 维护
# 主单元会被 Hermes 整体重写，这个 drop-in 优先级更高，不会被覆盖。
[Service]
ExecStart=
ExecStart="${VENV}/bin/python" -m hermes_cli.main gateway run
WorkingDirectory=${PROJECT}
Environment="HERMES_DISABLE_LAZY_INSTALLS=1"
Environment="HTTP_PROXY=${PROXY}"
Environment="HTTPS_PROXY=${PROXY}"
# 飞书 API 国内直连很快（~0.1s），且代理可能比网关晚启动 → 飞书不走代理
Environment="NO_PROXY=localhost,127.0.0.1,open.feishu.cn,msg-frontier.feishu.cn,.feishu.cn,.larksuite.com"
EOF

# 内容没变就不动服务：重启会打断正在进行的对话
if [[ -f "$DROPIN" ]] && diff -q "$NEW_DROPIN" "$DROPIN" >/dev/null 2>&1; then
  rm -f "$NEW_DROPIN"
  echo "  网关 drop-in 已是最新的，不重启（避免打断对话）"
else
  mv "$NEW_DROPIN" "$DROPIN"
  systemctl --user daemon-reload
  systemctl --user restart hermes-gateway.service
  sleep 5
  echo "  网关 drop-in 已更新并重启：$DROPIN"
fi
echo "  服务状态：$(systemctl --user is-active hermes-gateway.service)"
