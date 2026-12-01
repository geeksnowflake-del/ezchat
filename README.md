# EzChat

一款面向亲友自用的私有化聊天应用，核心特色是 **AI 智能降噪与分级强提醒**：
- 普通闲聊静默处理（并支持结合上下文的 AI 礼貌自动回复）；
- 重要/紧急消息通过安卓原生系统通知或全屏强提醒把你叫醒；
- 支持未来以统一 Flutter 代码编译苹果 Safari 网页版（免费 Web Push 通知，无需苹果开发者账号）。

## 项目文档（开工必读）

- [产品需求文档（PRD.md）](docs/PRD.md)
- [系统架构与数据库图纸（ARCHITECTURE.md）](docs/ARCHITECTURE.md)
- [代码规范与 Vibe Coding 纪律（CODING_RULES.md）](docs/CODING_RULES.md)

## 当前开发进度

- [x] 规范文档定稿（PRD / 架构图纸 / 代码规范）
- [x] **阶段一（M1）**：服务端骨架 + 邀请码注册/多设备登录 + 好友系统 + 管理员基础接口（6 项自动化测试全通）
- [x] **阶段二（M2）**：实时文字单聊 + 云端全量同步 + WebSocket 多设备网关（9 项自动化测试全通）
- [x] **阶段三（M3）**：管理员 WebUI（`/admin`）+ OpenAI 兼容接口（拉取模型/推理强度/Prompt 编辑与模拟测试）+ AI 权限审批 + 碎消息防抖上下文与自动回复（15 项自动化测试全通）
- [x] **阶段四（M4-客户端）**：Flutter 统一客户端（登录注册、好友请求、实时文字聊天、分层隐藏/显示 AI 自动回复、安卓低功耗守护与全屏强提醒，`flutter analyze` 0 问题 + 4 项界面测试全通）
- [ ] **阶段四（M4-部署）**：2C2G 单容器 Docker 与自动探测高位空端口脚本（`deploy/setup.sh` / `status.sh`）
- [ ] **阶段五（M5）**：苹果 Safari 端适配（Flutter Web + PWA 两步引导 + 免费 Web Push）
