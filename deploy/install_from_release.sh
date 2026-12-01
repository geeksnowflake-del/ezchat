#!/usr/bin/env bash
# 从 GitHub Releases (latest) 一键安装或升级 EzChat 服务端（已内置云端预编译 Safari 网页端）
# 升级时自动保留你原有的 .env 配置文件与 data/ezchat.db 聊天数据库，绝不丢数据！

set -euo pipefail

REPO="${EZCHAT_REPO:-geeksnowflake-del/ezchat}"
INSTALL_DIR="${EZCHAT_DIR:-$HOME/ezchat}"
BUNDLE_URL="https://github.com/${REPO}/releases/download/latest/ezchat-server-bundle.tar.gz"
TMP_TAR="/tmp/ezchat-server-bundle.tar.gz"

echo "================================================================"
echo "  EzChat 发行版一键安装 / 升级工具"
echo "  下载源   : ${BUNDLE_URL}"
echo "  安装目录 : ${INSTALL_DIR}"
echo "================================================================"

mkdir -p "$INSTALL_DIR"

echo "[1/3] 正在从 GitHub Release 下载最新服务端成品包（含 Safari 网页端）..."
curl -fL --progress-bar "$BUNDLE_URL" -o "$TMP_TAR"

echo "[2/3] 正在解压更新代码（保留原有 .env 与 data/ 聊天记录）..."
# 先清理旧的静态网页目录防止残留过期文件，但不触碰 .env 和 data/
rm -rf "$INSTALL_DIR/server/app/static/app"
tar -xzf "$TMP_TAR" -C "$INSTALL_DIR"
rm -f "$TMP_TAR"
chmod +x "$INSTALL_DIR"/deploy/*.sh

echo "[3/3] 完成！"
if [ ! -f "$INSTALL_DIR/.env" ]; then
  cp "$INSTALL_DIR/.env.example" "$INSTALL_DIR/.env"
  echo ""
  echo "🎉 首次安装完成！接下来只需两步："
  echo "   1) 编辑配置（改管理员密码、按需填你现有的 SSL 证书路径）："
  echo "      nano ${INSTALL_DIR}/.env"
  echo "   2) 一键自动探测空闲端口并启动："
  echo "      cd ${INSTALL_DIR} && ./deploy/setup.sh"
else
  echo ""
  echo "🎉 检测到已有 .env，正在自动重建并重启容器..."
  cd "$INSTALL_DIR"
  ./deploy/setup.sh
fi
