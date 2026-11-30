#!/bin/bash
# 在宿主机安装独立 Hermes，不使用 Docker。
set -euo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HERMES_ROOT="${HERMES_HOME:-$HOME/.hermes}"
HERMES_SRC="$HERMES_ROOT/hermes-agent"
PYTHON="$HERMES_SRC/venv/bin/python"
VERSION="${HERMES_VERSION:-v0.21.6}"
PYTHON_VERSION="${PYTHON_VERSION:-3.14}"
UV="${UV:-$HOME/.local/bin/uv}"

if [[ ! -x "$UV" ]]; then
  UV="$(command -v uv)"
fi
if [[ ! -f "$HERMES_SRC/pyproject.toml" ]]; then
  if [[ -e "$HERMES_SRC" && -n "$(ls -A "$HERMES_SRC" 2>/dev/null)" ]]; then
    echo "$HERMES_SRC 已存在但不是 Hermes 源码目录" >&2
    exit 1
  fi
  mkdir -p "$HERMES_ROOT"
  git clone --depth 1 --branch "$VERSION" https://github.com/NousResearch/hermes-agent.git "$HERMES_SRC"
fi

if [[ -x "$PYTHON" ]] && ! "$PYTHON" -c "import sys; sys.exit(sys.version_info[:2] != tuple(map(int, '$PYTHON_VERSION'.split('.'))))"; then
  echo "重建 Python $PYTHON_VERSION 虚拟环境..."
  rm -rf "$HERMES_SRC/venv"
fi
if [[ ! -x "$PYTHON" ]]; then
  "$UV" venv "$HERMES_SRC/venv" --python "$PYTHON_VERSION"
  cd "$HERMES_SRC"
  UV_PROJECT_ENVIRONMENT="$HERMES_SRC/venv" "$UV" sync --frozen --no-install-project \
    --extra all --extra messaging --extra anthropic
  "$UV" pip install --python "$PYTHON" --no-deps -e .
  "$UV" pip install --python "$PYTHON" \
    'lark-oapi==1.6.8' 'qrcode==7.4.2' 'websockets==15.0.1'
fi

# 项目自身的确定性脚本还需要 PyYAML；Hermes 的 all extras 不保证包含它。
"$UV" pip install --python "$PYTHON" -r "$PROJECT/requirements.txt"

"$PYTHON" -c 'import hermes_cli, yaml; print("Hermes Python 环境正常")'
echo "Hermes 已安装：$HERMES_SRC"
echo "下一步：bash $PROJECT/setup_host.sh"
