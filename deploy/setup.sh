#!/usr/bin/env bash
# EzChat 2C2G 一键初始化与部署脚本：
# 1. 自动生成 .env 与随机安全密钥；
# 2. 自动避开 80/443/8080/8443，从 18443 起探测第一个空闲 TCP 端口并锁定写入 .env；
# 3. 启动单容器并在终端清晰打印“需在云防火墙放行的端口号”与完整访问地址。

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env"
COMPOSE_FILE="$ROOT_DIR/deploy/docker-compose.yml"

cd "$ROOT_DIR"

# 1. 初始化 .env
if [ ! -f "$ENV_FILE" ]; then
  cp "$ROOT_DIR/.env.example" "$ENV_FILE"
  echo "[初始化] 已从 .env.example 生成 .env 配置文件"
fi

# 2. 自动替换默认的 JWT_SECRET 为随机强密钥
if grep -q "^JWT_SECRET=change-me" "$ENV_FILE"; then
  RAND_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(36))' 2>/dev/null || openssl rand -hex 32)"
  sed -i "s|^JWT_SECRET=.*|JWT_SECRET=${RAND_SECRET}|" "$ENV_FILE"
  echo "[安全] 已自动生成随机 JWT_SECRET"
fi

# 3. 检测端口是否空闲（优先用 Python 实测 bind，备选 ss）
is_port_free() {
  local port="$1"
  if command -v python3 >/dev/null 2>&1; then
    python3 -c "
import socket, sys
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
try:
    s.bind(('0.0.0.0', int(sys.argv[1])))
except OSError:
    sys.exit(1)
finally:
    s.close()
" "$port"
    return $?
  elif command -v ss >/dev/null 2>&1; then
    ! ss -tuln | awk '{print $5}' | grep -qE "[:.]${port}$"
    return $?
  fi
  return 0
}

CURRENT_PORT="$(grep -E '^APP_PORT=' "$ENV_FILE" | tail -n 1 | cut -d'=' -f2 | tr -d '[:space:]' || true)"

# 若仍是本地默认 8000、空值或常用冲突端口（80/443/8080/8443），则自动从 18443 起探测空闲端口并锁定
if [ -z "$CURRENT_PORT" ] || [[ "$CURRENT_PORT" =~ ^(80|443|8000|8080|8443)$ ]]; then
  CHOSEN_PORT=""
  for p in $(seq 18443 18543); do
    if is_port_free "$p"; then
      CHOSEN_PORT="$p"
      break
    fi
  done
  if [ -z "$CHOSEN_PORT" ]; then
    echo "[错误] 18443~18543 范围内未找到空闲端口，请在 .env 中手动指定 APP_PORT" >&2
    exit 1
  fi
  if grep -q "^APP_PORT=" "$ENV_FILE"; then
    sed -i "s|^APP_PORT=.*|APP_PORT=${CHOSEN_PORT}|" "$ENV_FILE"
  else
    echo "APP_PORT=${CHOSEN_PORT}" >> "$ENV_FILE"
  fi
  CURRENT_PORT="$CHOSEN_PORT"
  echo "[端口] 已自动探测到空闲高位端口 TCP ${CURRENT_PORT} 并锁定写入 .env（绝不占用 80/443/8443）"
else
  echo "[端口] 使用 .env 中已锁定的端口：TCP ${CURRENT_PORT}"
fi

# 4. 启动 Docker 容器
if ! command -v docker >/dev/null 2>&1; then
  echo "[提示] 未检测到 docker，请先安装 Docker 后重新运行 ./deploy/setup.sh"
  echo "       当前已为你锁定的端口是：TCP ${CURRENT_PORT}"
  exit 1
fi

mkdir -p "$ROOT_DIR/data"
docker compose -f "$COMPOSE_FILE" up -d --build

# 5. 终端醒目打印端口、防火墙放行提示与访问地址
SSL_CERT="$(grep -E '^SSL_CERTFILE=' "$ENV_FILE" | tail -n 1 | cut -d'=' -f2 | tr -d '[:space:]' || true)"
SCHEME="http"
if [ -n "$SSL_CERT" ]; then
  SCHEME="https"
fi

echo ""
echo "================================================================"
echo "  EzChat 已成功启动！"
echo "  当前锁定端口     : TCP ${CURRENT_PORT} (${SCHEME^^})"
echo "  云防火墙放行规则 : 请手动放行入站 TCP ${CURRENT_PORT}"
echo "  管理员 WebUI     : ${SCHEME}://<你的域名>:${CURRENT_PORT}/admin/"
echo "  Safari 网页端    : ${SCHEME}://<你的域名>:${CURRENT_PORT}/app/"
echo "  随时查看端口命令 : ./deploy/status.sh"
echo "================================================================"
echo "  安全提醒：如未修改 .env 中的 ADMIN_PASSWORD，请尽快修改并重启！"
