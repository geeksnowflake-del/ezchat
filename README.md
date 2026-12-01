# EzChat

一款面向亲友自用的私有化聊天应用，核心特色是 **AI 智能降噪、分级强提醒与不重要消息上下文自动回复**：
- **分层权限（对无权限用户隐形）**：通知重要度判断开关仅管理员在 WebUI 控制；AI 自动回复权限仅管理员手动开启，未授权用户界面完全隐藏 AI 存在；
- **安卓端（Flutter APK）**：低功耗长心跳守护 + 原生重要通知栏 + 紧急全屏亮屏强提醒；
- **苹果端（Safari Flutter Web PWA）**：复用同一套 Flutter 代码，引导添加到主屏幕后走免费 VAPID Web Push 锁屏通知，**无需 \$99 苹果开发者账号，0 后台耗电**；
- **未来文件扩展预留**：消息表内置 `msg_type` 与 `payload_json`，后续升级发图片/文件无需重构。

## 项目文档

- [产品需求文档（PRD.md）](docs/PRD.md)
- [系统架构与数据库图纸（ARCHITECTURE.md）](docs/ARCHITECTURE.md)
- [代码规范与 Vibe Coding 纪律（CODING_RULES.md）](docs/CODING_RULES.md)

## 开发进度（全部 5 个阶段已完成）

- [x] 规范文档定稿（PRD / 架构图纸 / 代码规范）
- [x] **阶段一（M1）**：服务端骨架 + 邀请码注册/多设备登录 + 好友系统 + 管理员基础接口
- [x] **阶段二（M2）**：实时文字单聊 + 云端全量同步 + WebSocket 多设备网关
- [x] **阶段三（M3）**：管理员 WebUI（`/admin/`）+ OpenAI 兼容接口（拉取模型/推理强度降级/Prompt 编辑测试）+ 碎消息防抖上下文与防死循环自动回复
- [x] **阶段四（M4）**：Flutter 统一客户端（安卓低功耗守护与紧急全屏强提醒）+ 2C2G 单容器 Docker 自动探测空端口部署 + GitHub Actions 云端自动打 APK
- [x] **阶段五（M5）**：苹果 Safari 端适配（Flutter Web 托管 `/app/` + PWA 两步引导 + 免费 VAPID Web Push 锁屏推送）

---

## 快速上手指南

### 1. 本机立刻试玩（服务端 + 管理后台 + 网页聊天端）

```bash
cd server
~/.local/bin/uv run python run.py
```
启动后在浏览器直接打开：
- **管理员后台**：`http://127.0.0.1:8000/admin/`（默认账号 `admin`，密码 `admin123456`，默认可复用邀请码 `EZCHAT2026`）
- **网页版聊天端**：`http://127.0.0.1:8000/app/`（如修改过客户端代码，运行 `./deploy/build_web.sh` 即可重新同步）

### 2. 部署到 2C2G 服务器（从 GitHub 一键克隆，绝不占用 80 / 443 / 8443）

> 仓库内已经内置了预编译好的 Safari 网页端成品（`server/app/static/app/`），**服务器无需编译前端，也不依赖海外 CDN**。

1. 先把本仓库推送到你自己的 GitHub 仓库（公开或私有均可）。
2. 登录你的 2C2G 服务器，直接从 GitHub 克隆代码：
   ```bash
   git clone https://github.com/<你的用户名>/<你的仓库名>.git ezchat
   cd ezchat
   ```
   *(如果是私有仓库，可配置 SSH 密钥或使用 GitHub Personal Access Token 克隆。)*
3. 复制并修改配置文件 `.env`：
   ```bash
   cp .env.example .env
   nano .env
   ```
   > **复用你服务器现有的 SSL 证书**（例如 `sslip.io` / `nip.io` 域名证书，无需 Nginx/Caddy，绝不碰 443）：  
   > 在 `.env` 中填入：
   > - `ADMIN_PASSWORD=你的强密码`
   > - `HOST_CERT_DIR=/你的证书所在目录`（如 `/etc/letsencrypt/live/你的域名`）
   > - `SSL_CERTFILE=/app/certs/fullchain.pem`
   > - `SSL_KEYFILE=/app/certs/privkey.pem`
4. 一键自动探测空闲高位端口并启动：
   ```bash
   ./deploy/setup.sh
   ```
   脚本会自动避开 `80 / 443 / 8080 / 8443`，从 `18443` 起寻找第一个空闲 TCP 端口、**锁死写进 `.env`**，并在终端打印需要去云防火墙放行的 TCP 端口号。
5. 平时随时查看当前监听端口与内存占用：
   ```bash
   ./deploy/status.sh
   ```
6. 以后更新版本（超级省心）：
   ```bash
   git pull && ./deploy/setup.sh
   ```
   *(若你在本机修改了 `client/` 前端代码，推送 GitHub 前先运行一次 `./deploy/build_web.sh` 刷新预编译网页成品即可。)*

### 3. 获取安卓安装包（APK）—— 无需本机装 Android Studio

将本仓库推送到你的 GitHub（私有仓库也可），打开 GitHub 页面的 **Actions → Build Android APK & Safari Web Bundle**，点击 **Run workflow**（或每次推送 `client/` 修改时自动触发），几分钟后在页面底部 **Artifacts** 直接下载 `ezchat-android-apk`（即成品 `app-release.apk`），发给亲友安装即可！

### 4. iPhone 亲友使用步骤（免开发者账号，免费锁屏通知）

1. 用 iPhone 的 **Safari 浏览器**打开 `https://你的域名:端口/app/` 并登录/注册；
2. 点击底部「分享」→「添加到主屏幕」；
3. 从手机桌面点开 **EzChat** 图标 → 进入「设置」页 → 点击 **「点击允许锁屏消息通知」** 即可（0 后台耗电）。
