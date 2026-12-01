#!/usr/bin/env bash
# 随时在服务器终端查看 EzChat 当前锁定端口、云防火墙放行提示与容器运行状态

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env"
COMPOSE_FILE="$ROOT_DIR/deploy/docker-compose.yml"

if [ ! -f "$ENV_FILE" ]; then
  echo "尚未初始化 .env，请先运行：./deploy/setup.sh"
  exit 1
fi

PORT="$(grep -E '^APP_PORT=' "$ENV_FILE" | tail -n 1 | cut -d'=' -f2 | tr -d '[:space:]' || echo '未配置')"
SSL_CERT="$(grep -E '^SSL_CERTFILE=' "$ENV_FILE" | tail -n 1 | cut -d'=' -f2 | tr -d '[:space:]' || true)"
SCHEME="http"
if [ -n "$SSL_CERT" ]; then
  SCHEME="https"
fi

echo "================================================================"
echo "  EzChat 运行信息"
echo "  当前监听端口     : TCP ${PORT} (${SCHEME^^})"
echo "  云防火墙需放行   : 入站 TCP ${PORT}"
echo "  管理员后台       : ${SCHEME}://<你的域名>:${PORT}/admin/"
echo "  Safari 网页端    : ${SCHEME}://<你的域名>:${PORT}/app/"
echo "================================================================"

if command -v docker >/dev/null 2>&1; then
  docker compose -f "$COMPOSE_FILE" ps
  docker stats --no-stream ezchat-server 2>/dev/null || true
fi
