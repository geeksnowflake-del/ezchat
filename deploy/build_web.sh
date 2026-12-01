#!/usr/bin/env bash
# 在开发机上预编译 Flutter Web（用于 iPhone Safari PWA），同步至服务端静态目录并提交到 Git
# 这样 2C2G 服务器直接 git clone 即可开箱运行，无需在服务器上编译前端，也不依赖海外 CDN！

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FLUTTER_BIN="${FLUTTER_BIN:-$(command -v flutter || echo "$HOME/.local/bin/flutter")}"

cd "$ROOT_DIR/client"
"$FLUTTER_BIN" build web --release --base-href /app/

rm -rf "$ROOT_DIR/server/app/static/app"
mkdir -p "$ROOT_DIR/server/app/static/app"
cp -r "$ROOT_DIR/client/build/web/"* "$ROOT_DIR/server/app/static/app/"

# 清理运行时不需要的调试符号与 source map，减小 Git 仓库体积
find "$ROOT_DIR/server/app/static/app" -type f \( -name "*.symbols" -o -name "*.map" \) -delete

echo "[完成] Flutter Web 已预编译、瘦身并同步至 server/app/static/app/（访问路径：/app/）"
du -sh "$ROOT_DIR/server/app/static/app"
