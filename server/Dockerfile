# EzChat 轻量级 2C2G 生产镜像（固定 Python 3.12 + uv 锁文件，内存占用约 80~150MB）
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app/server

# 先拷贝依赖定义以充分利用 Docker 构建缓存
COPY server/pyproject.toml server/uv.lock server/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project

# 拷贝服务端源码与零构建静态页面（/admin 与可选预编译 /app）
COPY server/app ./app
COPY server/run.py ./run.py

ENV DATABASE_PATH=/app/data/ezchat.db
ENV APP_HOST=0.0.0.0

CMD ["uv", "run", "--no-sync", "python", "run.py"]
