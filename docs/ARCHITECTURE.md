# EzChat 系统架构与技术设计图纸（ARCHITECTURE）

> **设计目标**：结构清晰、模块解耦、对 2C2G 小服务器极度友好、便于新手理解与 AI（Vibe Coding）长期迭代维护。

---

## 1. 系统整体架构图

```mermaid
flowchart LR
    subgraph Client["客户端层 (统一 Flutter 代码 + 平台适配层)"]
        AndroidApp["安卓 App (APK)\n低功耗长连接 + 全屏强提醒"]
        SafariPWA["苹果 Safari (Flutter Web PWA)\n零保活 + 免费 Web Push 锁屏通知"]
        AdminBrowser["管理员浏览器\n访问 /admin 网页后台"]
    end

    subgraph Server["2C2G 服务器 (单 Docker 容器 / FastAPI)"]
        API["REST API 层\n注册/登录/好友/历史消息/后台管理"]
        WS["WebSocket 实时网关\n秒级聊天 + 安卓强提醒下发"]
        AdminUI["静态托管\n/admin 管理后台 + /app Flutter Web"]
        AIEngine["异步 AI 评估引擎\n防抖合并 + 上下文 + 自动回复"]
        Notifier["可插拔通知分发器\n通道1: 安卓低功耗长连接\n通道2: Safari Web Push (VAPID)"]
        DB[("SQLite 数据库\nWAL 模式 / 单文件持久化")]
    end

    subgraph External["外部服务"]
        LLM["OpenAI 兼容 API\n/models 与 /chat/completions"]
        ApplePush["苹果 Web Push 通道\n免费 VAPID 直达 iPhone 锁屏"]
    end

    AndroidApp <-->|"HTTPS"| API
    AndroidApp <-->|"WSS 长连接 (实时/强提醒)"| WS
    SafariPWA <-->|"HTTPS / WSS"| API
    SafariPWA <-->|"HTTPS"| AdminUI
    AdminBrowser <-->|"HTTPS"| AdminUI
    AdminBrowser <-->|"HTTPS"| API

    API --> DB
    WS --> DB
    WS -->|"用户离线/后台时异步触发"| AIEngine
    AIEngine -->|"读取配置与上下文"| DB
    AIEngine <-->|"HTTPS (超时兜底)"| LLM
    AIEngine -->|"important / urgent"| Notifier
    Notifier --> WS
    Notifier -->|"VAPID Web Push"| ApplePush
    ApplePush --> SafariPWA
```

### 通俗理解整个运转方式
1. **一台 2C2G 服务器只跑 1 个轻量服务**：FastAPI 同时负责手机 App 接口、WebSocket 聊天电话线、管理员后台网页，内存占用控制在 **80~150MB** 左右。
2. **数据只存 1 个文件**：SQLite 开启 WAL（预写日志）模式，支持读写并发不卡顿，备份整个聊天系统只需复制数据库文件。
3. **聊天与 AI 彻底解耦**：发消息永远先落库、先送达，AI 在后台慢慢评估，哪怕 AI 接口断网了也绝对不会让聊天卡死。

---

## 2. 技术栈选型与版本约定

| 层级 | 选型 | 说明（为什么这样选） |
| :--- | :--- | :--- |
| **后端语言与框架** | Python 3.11+ / FastAPI / Uvicorn | 异步性能高、代码简洁易读、自动生成接口文档（`/docs`），AI 编写准确率极高 |
| **数据库与 ORM** | SQLite + SQLAlchemy 2.0 (async) + `aiosqlite` | 无需额外数据库进程，省内存；通过 ORM 防止 SQL 注入，未来若真要迁 MySQL/PostgreSQL 改一行连接串即可 |
| **认证与加密** | JWT (`PyJWT`) + 密码哈希 (`pwdlib` / Argon2 或 bcrypt) | 无状态登录凭证 + 行业标准密码加密；API Key 使用对称加密（`cryptography` Fernet）落库 |
| **AI 接口调用** | 官方 `openai` Python 异步客户端 (`AsyncOpenAI`) | 原生支持自定义 `base_url` 和 `api_key`，一键兼容 OpenAI、DeepSeek、中转站、本地 Ollama 等 |
| **管理员 WebUI** | 零构建轻量单页（HTML + CSS + 模块化 JS / 本地内置静态资源，托管于 `server/app/static/admin`） | **刻意不引入重型 Node 构建链**：避免在 2C2G 上编译卡死、避免新手多装一套前端环境、避免国内 CDN 被墙；所有数据全走标准 REST API，未来随时可换 React/Vue |
| **用户客户端（统一技术栈）** | Flutter (Dart 3.x) + Riverpod / Provider + Dio + `web_socket_channel` | 一套代码统一维护：现阶段专注构建 Android APK（低功耗长连接 + 全屏强提醒）；未来如需兼容苹果 Safari 网页推送或 iOS 原生，直接基于同一套 Flutter 代码扩展 |
| **部署方式** | Docker + Docker Compose | 屏蔽环境差异，2C2G 服务器拉取/构建后一行命令启动 |

---

## 3. 规范项目目录结构

```text
ezchat/
├── docs/                           # 项目核心文档（先图纸、后施工）
│   ├── PRD.md                      # 产品需求文档
│   ├── ARCHITECTURE.md             # 本文档：架构与数据库图纸
│   └── CODING_RULES.md             # 开发与 Vibe Coding 代码规范
├── server/                         # Python + FastAPI 后端（含管理员 WebUI）
│   ├── app/
│   │   ├── main.py                 # 应用入口（挂载路由、静态页面、生命周期）
│   │   ├── core/                   # 核心基础件
│   │   │   ├── config.py           # 环境变量与基础配置读取
│   │   │   ├── database.py         # SQLite 异步引擎与 WAL 模式初始化
│   │   │   └── security.py         # 密码哈希、JWT 签发校验、API Key 加解密
│   │   ├── models/                 # SQLAlchemy 数据库表模型（一类一文件）
│   │   │   ├── user.py             # 用户、邀请码
│   │   │   ├── friend.py           # 好友请求、好友关系
│   │   │   ├── message.py          # 聊天消息（含文件扩展字段）、待补发提醒
│   │   │   └── ai.py               # AI 权限、系统配置、AI 评估日志
│   │   ├── schemas/                # Pydantic 请求/响应数据结构校验
│   │   ├── routers/                # API 路由层（只管收发参数，不写复杂业务）
│   │   │   ├── auth.py             # 注册、登录、个人信息
│   │   │   ├── friends.py          # 搜索用户、好友申请、好友列表
│   │   │   ├── messages.py         # 历史消息拉取、未读清理
│   │   │   ├── ai_user.py          # 客户端申请 AI 权限、开关控制
│   │   │   ├── admin.py            # 管理员后台全套接口
│   │   │   └── ws.py               # WebSocket 实时通道入口
│   │   ├── services/               # 核心业务逻辑层（干净可测试）
│   │   │   ├── ws_manager.py       # 在线连接管理、前后台状态追踪
│   │   │   ├── chat_service.py     # 消息落库与实时投递
│   │   │   ├── ai_evaluator.py     # OpenAI 兼容调用、防抖合并、推理强度降级
│   │   │   └── notifier/           # 可插拔通知分发器目录
│   │   │       ├── base.py         # 统一通知通道接口定义
│   │   │       ├── ws_provider.py  # 当前实现：通过低功耗长连接推送指令
│   │   │       └── dispatcher.py   # 通知调度中心（含离线暂存与重连补发）
│   │   └── static/
│   │       └── admin/              # 管理员 WebUI 静态网页文件
│   ├── tests/                      # pytest 自动化接口测试
│   ├── pyproject.toml              # uv 依赖管理与 Python 3.12 版本锁定
│   ├── uv.lock                     # 精确依赖锁文件（免疫系统滚动更新）
│   ├── run.py                      # 便捷启动脚本（支持自定义端口与可选 SSL）
│   └── Dockerfile                  # 后端镜像打包文件
├── client/                         # Flutter 跨平台客户端（先主攻 Android）
│   ├── lib/
│   │   ├── main.dart               # App 入口
│   │   ├── core/                   # 网络配置、本地存储、统一常量
│   │   ├── models/                 # 前端数据模型（与后端 Schema 对齐）
│   │   ├── services/               # API 请求、WebSocket 低功耗长连接、本地通知服务
│   │   ├── providers/              # 状态管理
│   │   └── pages/                  # 页面（登录注册/会话列表/好友/聊天窗/设置/权限体检/全屏强提醒）
│   └── android/                    # 安卓原生权限声明与全屏强提醒 Activity 配置
├── deploy/                         # 部署配置文件
│   ├── docker-compose.yml          # 服务器一键编排文件
│   └── .env.example                # 环境变量模板（真实 .env 不提交到 Git）
└── .gitignore                      # 忽略密钥、数据库文件、缓存与构建产物
```

---

## 4. SQLite 数据库表结构设计

> 所有时间统一使用 UTC 时间戳（ISO8601 或 Unix 毫秒），展示时由客户端按手机本地时区转换，避免时区错乱。

### 4.1 `users`（用户表）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | INTEGER PK | 自增主键 |
| `username` | TEXT UNIQUE | 登录账号（唯一，3~32 位字母/数字/下划线） |
| `nickname` | TEXT | 显示昵称 |
| `password_hash` | TEXT | 安全哈希后的密码 |
| `role` | TEXT | 角色：`user` / `admin` |
| `invite_code_used` | TEXT | 注册时使用的邀请码 |
| `is_active` | BOOLEAN | 账号是否启用（默认 `true`） |
| `token_version` | INTEGER | 会话版本号（管理员重置密码或用户点击“退出所有其他设备”时递增，使旧 Token 立即失效） |
| `created_at` | DATETIME | 注册时间 |

### 4.1b `user_devices`（多设备登录记录表）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | INTEGER PK | 自增主键 |
| `user_id` | INTEGER FK | 关联用户 ID |
| `device_id` | TEXT | 客户端生成的设备唯一标识（UUID） |
| `device_name` | TEXT | 设备名称（如 `Xiaomi 14` / `Android Phone`） |
| `platform` | TEXT | 平台：`android` / `web_pwa` / `desktop` |
| `last_active_at` | DATETIME | 最后活跃时间（超出最大设备数如 5 台时，可淘汰最久未活跃设备或提示用户） |
| `created_at` | DATETIME | 首次登录时间 |

*约束*：`(user_id, device_id)` 建唯一索引。

### 4.2 `invite_codes`（可复用邀请码表）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | INTEGER PK | 自增主键 |
| `code` | TEXT UNIQUE | 邀请码内容（如 `FAMILY2026`） |
| `note` | TEXT | 管理员备注（如“家人专用”） |
| `is_enabled` | BOOLEAN | 是否可用（可随时停用） |
| `use_count` | INTEGER | 已累计使用次数（可重复使用，不限次数） |
| `created_at` | DATETIME | 创建时间 |

### 4.3 `friend_requests`（好友请求表）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | INTEGER PK | 自增主键 |
| `from_user_id` | INTEGER FK | 发起方用户 ID |
| `to_user_id` | INTEGER FK | 接收方用户 ID |
| `note` | TEXT | 验证附言（选填，最多 100 字） |
| `status` | TEXT | `pending`（待处理）/ `accepted`（已同意）/ `rejected`（已拒绝） |
| `created_at` | DATETIME | 发起时间 |
| `updated_at` | DATETIME | 处理时间 |

### 4.4 `friendships`（好友关系表）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | INTEGER PK | 自增主键 |
| `user_id` | INTEGER FK | 用户 ID |
| `friend_id` | INTEGER FK | 好友用户 ID（双向各存一条，或按小到大存唯一键，推荐双向存以简化查询与单独备注扩展） |
| `created_at` | DATETIME | 成为好友时间 |

*约束*：`(user_id, friend_id)` 建唯一索引。

### 4.5 `messages`（聊天消息表 —— 重点预留未来文件扩展能力！）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | INTEGER PK | 消息唯一自增 ID |
| `client_msg_id` | TEXT | 客户端生成的临时 UUID（用于防重复发送与发送状态对齐） |
| `conversation_key` | TEXT INDEX | 会话标识，固定格式 `min(u1,u2):max(u1,u2)`，方便快速查单聊历史 |
| `sender_id` | INTEGER FK | 发送方 ID |
| `receiver_id` | INTEGER FK | 接收方 ID |
| `msg_type` | TEXT | **消息类型**：当前实现 `text`；未来无缝支持 `image` / `file` / `audio` / `video` |
| `text_content` | TEXT | 文本内容（`text` 类型存正文；未来文件类型可存摘要如 `[文件] 体检报告.pdf`） |
| `payload_json` | TEXT (JSON) | **未来扩展荷载**：当前为空 `{}`；未来存文件元数据，例如 `{"attachment_id": 12, "file_name": "a.pdf", "file_size": 102400, "mime_type": "application/pdf"}` |
| `is_ai_reply` | BOOLEAN | **是否为 AI 自动回复**（默认 `false`；为 `true` 时前端显示角标，且服务端严禁再对其触发 AI 判断/自动回复，杜绝死循环） |
| `is_read` | BOOLEAN | 接收方是否已读 |
| `created_at` | DATETIME | 发送时间 |

> **为什么这样设计就能轻松升级发文件？**  
> 未来加文件功能时，只需新增一张 `attachments`（文件存储记录表）和两个上传/下载接口，聊天消息表、历史记录接口、WebSocket 推送格式**全部不用改结构**！

### 4.6 `ai_permissions`（用户 AI 通知判断与自动回复权限表）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `user_id` | INTEGER PK/FK | 关联用户 ID（一人一条） |
| `ai_judge_enabled` | BOOLEAN | **仅管理员在 WebUI 开关**：是否启用 AI 通知重要度判断与强提醒（客户端本地不显示该开关） |
| `auto_reply_granted` | BOOLEAN | **仅管理员在 WebUI 开关**：是否授权 AI 自动回复（为 `false` 时客户端彻底隐藏 AI 的存在） |
| `auto_reply_enabled` | BOOLEAN | **客户端本地开关**：仅 `auto_reply_granted=true` 时客户端才显示并允许用户开关 |
| `auto_reply_persona` | TEXT | 用户自定义的简短回复说明/当前状态（仅获批用户可见可编辑） |
| `fullscreen_enabled` | BOOLEAN | 普通提醒设置：是否允许紧急消息弹出全屏强提醒（默认 `true`，不向普通用户暴露 AI 概念） |
| `updated_at` | DATETIME | 最后更新时间 |

### 4.7 `system_settings`（服务端配置表，键值对形式）
存储管理员在 WebUI 中修改的所有动态配置（改完即时生效，无需重启服务器）：
* `openai_base_url`：OpenAI 兼容接口地址（如 `https://api.openai.com/v1`）
* `openai_api_key_encrypted`：加密后的 API Key
* `openai_model`：当前选中的模型名
* `openai_reasoning_effort`：推理强度（`none` / `low` / `medium` / `high`）
* `ai_system_prompt`：AI 重要度判断标准提示词（可随时修改）
* `ai_auto_reply_prompt`：AI 针对不重要消息自动回复的系统提示词（可随时修改）
* `ai_timeout_seconds`：单次调用超时秒数（默认 `10`）
* `ai_fallback_level`：AI 出错/超时时的兜底等级（默认 `important`）
* `ai_debounce_seconds`：连续碎消息滑动防抖等待秒数（默认 `6`）
* `ai_debounce_max_seconds`：碎消息防抖最长等待上限秒数（默认 `20`，防对方连续打字永不触发）
* `ai_context_count`：附带最近历史聊天上下文条数（默认 `12`）

### 4.8 `ai_eval_logs`（AI 评估记录表）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | INTEGER PK | 主键 |
| `receiver_id` | INTEGER | 被评估的接收用户 ID |
| `sender_id` | INTEGER | 消息发送方 ID |
| `message_ids` | TEXT | 本次打包评估的消息 ID 列表（如 `"101,102"`） |
| `level` | TEXT | 判定结果：`normal` / `important` / `urgent` / `error_fallback` |
| `reason` | TEXT | AI 给出的简短判定理由（或报错摘要） |
| `model_used` | TEXT | 当时使用的模型名 |
| `latency_ms` | INTEGER | 耗时（毫秒） |
| `created_at` | DATETIME | 评估时间 |

### 4.9 `pending_notifications`（待补发高优提醒表）
当 AI 判定为 `important` 或 `urgent`，但接收方安卓手机恰好断网（如进电梯）时暂存于此；客户端重连后立即补发并标记已送达（默认超过 60 分钟自动过期，防止过时响铃打扰）。

### 4.10 `web_push_subscriptions`（Safari / 浏览器 Web Push 订阅表）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | INTEGER PK | 自增主键 |
| `user_id` | INTEGER FK | 关联用户 ID |
| `device_id` | TEXT | 对应浏览器设备 ID |
| `endpoint` | TEXT UNIQUE | 浏览器生成的推送终点 URL（iPhone Safari 指向苹果官方推送地址） |
| `p256dh` | TEXT | 端到端加密公钥 |
| `auth` | TEXT | 推送鉴权密钥 |
| `created_at` | DATETIME | 订阅时间 |

*(服务端首次启动时自动生成一对免费 VAPID 公私钥存入 `system_settings`，浏览器推送失败返回 `410 Gone` 时自动清理失效订阅。)*

---

## 5. 核心通信协议设计

### 5.1 REST API 概览（统一前缀 `/api/v1`）
* **认证与多设备模块**：
  * `POST /auth/register`（账号 + 密码 + 邀请码注册）
  * `POST /auth/login`（账号 + 密码 + `device_id` + `device_name` 登录获取 JWT，支持多设备同时登录）
  * `GET /auth/me` / `PATCH /auth/me`（获取/修改个人昵称、密码）
  * `GET /auth/devices` / `POST /auth/logout-others`（查看已登录设备 / 一键退出其他所有设备）
* **好友模块**：
  * `GET /friends/search?username=xxx`（搜索用户）
  * `POST /friends/requests`（发起好友申请）
  * `GET /friends/requests`（查看收到和发出的申请）
  * `POST /friends/requests/{id}/accept` / `reject`（同意/拒绝）
  * `GET /friends`（好友列表 + 最新消息摘要 + 未读数）
  * `DELETE /friends/{friend_id}`（删除好友）
* **聊天与云端同步模块**：
  * `GET /messages/{friend_id}?before_id=xxx&limit=30`（分页拉取历史记录）
  * `GET /messages/sync?after_id=xxx&limit=200`（**断线重连/多端全量增量同步**，补齐本地最后一条消息 ID 之后的所有新消息）
  * `POST /messages/{friend_id}/read`（标记已读）
* **用户通知与 AI 自动回复模块**：
  * `GET /ai/status`（查询自身权限状态：`show_ai_auto_reply_ui`、`auto_reply_enabled`、`auto_reply_persona`、`fullscreen_enabled`、`background_guard_needed`；无自动回复权限时客户端彻底隐藏 AI 入口，且不暴露 AI 判断开关）
  * `PATCH /ai/preferences`（更新普通提醒开关 `fullscreen_enabled`；仅当 `auto_reply_granted=true` 时允许更新 `auto_reply_enabled` / `auto_reply_persona`）
* **管理员模块（需管理员 JWT，前缀 `/api/v1/admin`）**：
  * `POST /admin/login`
  * `GET/POST/PATCH /admin/invite-codes`（邀请码增删改启停）
  * `GET /admin/users`（用户列表与 AI 判断/自动回复两项权限状态）
  * `POST /admin/users/{user_id}/reset-password`（为忘记密码的用户一键重置临时密码并使旧会话失效）
  * `PATCH /admin/users/{user_id}/ai-permissions`（一键手动开关该用户的 `ai_judge_enabled` 通知判断与 `auto_reply_granted` 自动回复权限）
  * `GET/PUT /admin/ai-config`（读取脱敏配置 / 保存 API、模型、推理强度、判断 Prompt、自动回复 Prompt 与防抖上下文参数）
  * `POST /admin/ai-config/models`（向 OpenAI 兼容接口实时拉取可用模型列表）
  * `POST /admin/ai-config/test`（输入一段多条测试消息，实时预览 AI 分级、理由、模拟自动回复与耗时）
  * `GET /admin/ai-logs`（查看最近评估日志）

### 5.2 WebSocket 协议（`/ws?token=<JWT>&device_id=<UUID>`）

服务端 `ws_manager` 按 `user_id -> dict[device_id, Connection]` 维护多设备连接：
* 收到新消息时，广播给**接收方的所有在线设备**，同时也广播给**发送方的其他在线设备**（保证多端聊天记录实时一致）。
* 触发 `alert.trigger` 时，向接收方**所有开启了提醒的在线设备各自独立下发**，不做跨设备联动消响，逻辑简单稳健。

所有帧均为标准 JSON：`{"type": "...", "data": {...}}`

| 方向 | `type` | 作用与核心字段 |
| :--- | :--- | :--- |
| 客户端 → 服务端 | `presence.update` | 上报 App 当前状态：`{"state": "foreground" \| "background", "active_chat_user_id": 2 \| null}`（用于判断用户是不是正盯着窗口看） |
| 客户端 → 服务端 | `chat.send` | 发文字消息：`{"client_msg_id": "uuid", "to_user_id": 2, "msg_type": "text", "text_content": "你好", "payload": {}}` |
| 客户端 → 服务端 | `ping` | 低功耗心跳包（每 3~5 分钟一次） |
| 服务端 → 客户端 | `pong` | 心跳回应 |
| 服务端 → 客户端 | `chat.ack` | 确认消息已存库：`{"client_msg_id": "uuid", "message_id": 105, "created_at": "..."}` |
| 服务端 → 客户端 | `chat.message` | 推送新聊天消息给接收方（完整消息对象） |
| 服务端 → 客户端 | `alert.trigger` | **AI 分级提醒指令**：`{"alert_id": 9, "level": "important" \| "urgent", "from_user_id": 3, "from_nickname": "妈妈", "preview": "钥匙忘带了快开门", "reason": "家人紧急求助"}` |
| 客户端 → 服务端 | `alert.ack` | 确认收到提醒指令，服务端删除待补发记录 |

---

## 6. 关键难点技术实现策略

### 6.1 OpenAI 兼容接口、碎消息合并上下文与 AI 自动回复策略
1. **模型拉取**：服务端用传入的 `base_url` + `api_key`（不保存也能先试拉）请求 `GET /models`，按名称排序后返回给 WebUI 下拉框。
2. **多条碎消息滑动防抖合并**：
   * 针对 `(sender_id, receiver_id)` 维护一个内存缓冲队列：收到第一条待评估消息时启动倒计时（默认 `6 秒`），同时记录首次入队时间；若倒计时内同一发送者又发来新消息，追加进队列并重置倒计时，直到静默满 `6 秒` 或总等待达到上限（默认 `20 秒`）时，一次性打包触发 AI。
   * 触发前再次检查接收方是否已经上线看窗，若已经看了则直接取消本次 AI 调用。
3. **上下文拼接与防死循环**：
   * 凡是 `is_ai_reply == true` 的消息**直接跳过队列**，绝不触发 AI 评估或自动回复。
   * 拼接发给大模型的上下文时，拉取该会话最近 `ai_context_count`（默认 12 条）历史记录（标注 `[对方]`、`[我]`、`[我(AI代回)]` 与时间），并清晰标出“以下是对方刚刚新发的待判断消息”。
4. **推理强度自适应降级**：
   * 当管理员选择 `low` / `medium` / `high` 时，请求携带 `reasoning_effort` 参数。
   * 如果部分第三方兼容模型或非推理模型返回 `400 Bad Request`（提示不支持 `reasoning_effort`），`ai_evaluator.py` 自动捕获该错误，**去掉该参数立刻重试一次**，并在日志中提示管理员，保证系统不崩溃。
5. **一次判断 + 按需自动回复**：
   * 要求模型输出标准 JSON：`{"level": "normal|important|urgent", "reason": "简短理由", "auto_reply": "仅当 level 为 normal 且允许自动回复时填写，否则为空字符串"}`。
   * 解析器支持提取 Markdown 代码块中的 JSON；若解析失败或超时，按 `ai_fallback_level` 兜底提醒，且**绝不发送自动回复**，避免异常乱说话。
   * 若判定为 `normal`、用户开启了 `auto_reply_enabled` 且 `auto_reply` 非空，服务端将其写入 `messages` 表（`is_ai_reply = true`）并实时推送给双方所有在线设备。

### 6.2 Flutter 一套代码双平台提醒隔离策略（Android vs iOS Safari）
在 `client/lib/services/notification/` 下通过 Dart 条件导入（`if (dart.library.html)`）与 `kIsWeb` 严格隔离平台代码：
1. **安卓端实现（`notifier_android.dart`）**：
   * **按需保活**：仅当 `approval_status == 'approved' && client_enabled == true` 时启动安卓前台服务，否则彻底停止（0 耗电）。
   * **省电参数**：心跳默认 **240 秒（4 分钟）**；断网监听系统网络事件，有网时采用指数退避重连（`3s → 10s → 30s → 60s`）。
   * **两级原生提醒**：`important` 触发高优先级 Notification Channel；`urgent`（且全屏开关打开）触发 Android `Full-Screen Intent` 息屏亮屏全屏强提醒。
2. **苹果 Safari 网页端实现（`notifier_web.dart`，M5 落地）**：
   * **零保活、零安卓依赖**：绝不调用任何安卓后台保活代码。
   * **两步智能引导**：
     1. 通过 `window.matchMedia('(display-mode: standalone)').matches` 与 `navigator.standalone` 判断是否已从主屏幕打开；若否，弹出“分享 → 添加到主屏幕”图文引导；
     2. 已在主屏幕打开但未授权时，展示手动按钮触发 `Notification.requestPermission()` 并调用 `PushManager.subscribe(applicationServerKey: vapidPublicKey)`，将订阅凭证提交到服务端 `POST /api/v1/push/web/subscribe`。
   * **HTTPS 硬前提**：正式部署直接复用服务器现有域名与合法 SSL 证书（自动探测高位空闲端口如 `https://你的域名:18443`，**不使用 443 / 8443 端口**），保障 Safari PWA 与 Web Push 正常工作且不与服务器现有服务冲突。

### 6.3 可插拔通知扩展接口（双通道并行分发）
`server/app/services/notifier/base.py` 定义抽象基类 `NotificationProvider`：
* `async def send_alert(self, user_id: int, alert: AlertPayload) -> bool`
* 内置两个官方通道并在 `dispatcher.py` 中各自独立触发：
  1. `WebSocketAlertProvider`（M4）：推送给安卓低功耗长连接设备（支持标准通知 + 全屏强提醒）；
  2. `WebPushProvider`（M5）：通过 `pywebpush` + 免费 VAPID 推送给用户的 Safari PWA 设备（离线锁屏直达，0 后台耗电）。
* 未来如需再加企业微信/Bark/ntfy Webhook、华为 HMS 或 FCM，只需新增一个文件实现 `send_alert` 并注册，**零侵入现有业务代码**。

---

## 7. 2C2G 服务器部署设计（自动探测空端口，绝不占用 443 / 80 / 8443）

* **自动探测空闲端口 + 持久化锁定（`deploy/setup.sh`）**：
  * **绝对不占用服务器 443 / 80 / 8443 等常见已用端口**（避免与宿主机现有服务冲突）。
  * 首次运行 `deploy/setup.sh` 时，若 `.env` 未指定 `APP_PORT`，脚本自动从高位端口（默认 **`18443`** 起步，逐个检查宿主机占用情况）探测第一个完全空闲的 TCP 端口，并**自动写入 `.env` 锁定**，保证后续重启端口不变、云防火墙只需放行一次。
  * 启动完成时在终端醒目打印：**实际监听端口号、云防火墙需放行的规则（如 `TCP 18443`）、管理后台访问地址**；并提供 `./deploy/status.sh` 方便随时在终端一键查看当前端口与运行状态。
* **直接复用宿主机现有证书（无需额外装 Nginx/Caddy）**：
  * Uvicorn 原生支持配置 `SSL_CERTFILE` 与 `SSL_KEYFILE`，在 `docker-compose.yml` 中把服务器已有的证书目录只读挂载进容器即可直接提供 `HTTPS + WSS`（如 `https://x-x-x-x.xxx:18443`）。
  * **本地开发免证书**：`.env` 中证书路径留空时自动以普通 HTTP 监听本地空闲端口（默认 `8000`），开箱即调。
  * **客户端全端口兼容**：Flutter 登录页支持直接填写带端口的完整地址（如 `https://你的域名:18443`），WebSocket 自动对应连接 `wss://你的域名:18443/ws`。
* **单容器部署**：`deploy/docker-compose.yml` 只启动 1 个 `ezchat-server` 容器，映射 `${APP_PORT}` 单端口。
* **数据持久化**：将容器内 `/app/data` 映射到宿主机 `./data`，SQLite 文件保存在 `./data/ezchat.db`，升级镜像绝不丢数据。
* **极简备份**：只需定时执行一条 SQLite 在线备份命令（`sqlite3 ezchat.db ".backup backup.db"`）即可完成全量热备份。
* **资源上限保护**：`docker-compose.yml` 中配置 `mem_limit: 512m`，确保哪怕极端情况下也不会拖垮整台 2C2G 服务器。
