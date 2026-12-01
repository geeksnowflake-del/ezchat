#!/usr/bin/env bash
# 在开发机上预编译 Flutter Web（用于 iPhone Safari PWA），输出直接拷贝到服务端托管目录
# 这样 2C2G 服务器部署时无需编译前端，0 额外内存消耗！

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FLUTTER_BIN="${FLUTTER_BIN:-$(command -v flutter || echo "$HOME/.local/bin/flutter")}"

cd "$ROOT_DIR/client"
"$FLUTTER_BIN" build web --release --base-href /app/

rm -rf "$ROOT_DIR/server/app/static/app"
mkdir -p "$ROOT_DIR/server/app/static/app"
cp -r "$ROOT_DIR/client/build/web/"* "$ROOT_DIR/server/app/static/app/"

echo "[完成] Flutter Web 已预编译并同步至 server/app/static/app/（访问路径：/app/）"
