# 翱翔书库 · 项目约定与规划（AGENTS.md）

> 本文件是全项目的唯一事实来源：任何 AI 助手或新加入的开发者，动手写代码前必须先读完本文件。
> 文档与代码不一致时，以"先改本文件、再改代码"的顺序处理。

---

## 0. 架构原则（硬约束）

**模块化、集成、复用、注册表机制**——所有代码必须遵守以下约定：

### 0.1 模块化与分层

- 依赖方向固定：`api → services → models/db`，`schemas` 只做数据契约，`core` 只放横切关注点（配置/安全/错误/注册表）。禁止反向依赖、禁止跨层直连（api 不直接写 SQL）。
- 每个业务域（认证/商品/搜索/留言/…）一个 `services/xxx_service.py` + `api/xxx.py` + `schemas/xxx.py`，文件即模块边界；新业务域按此三件套落位，不得把业务逻辑塞进路由或模型。

### 0.2 注册表机制（可插拔点）

凡"多实现可插拔"的点一律走 `core/registry.py` 的 `Registry`，禁止散落 if/else：

| 注册表 | 位置 | 已注册实现 |
|---|---|---|
| 路由 | `api/__init__.py` 自动发现 | 暴露模块级 `router` 的 api 模块自动挂载，无需登记 |
| 模型 | `models/__init__.py` 自动发现 | Alembic 自动纳入新模型文件 |
| KV 后端 | `services/kv.py` `kv_backends` | memory / redis |
| 验证码投递通道 | `services/code_channels.py` `code_channels` | smtp / dev_echo（扩展：短信、校园通知） |

新增实现三步走：写实现类 → `@注册表.register("键")` → 配置里引用键名。重复注册立即报错。

### 0.3 复用约定

- **分页**：一律用 `api/deps.py` 的 `PageParamsDep` + `schemas/common.py` 的 `Page[T]` 信封，字段语义全局一致，禁止自造分页结构。
- **错误**：业务错误一律抛 `core/errors.py` 的 `AppError` 子类，由 main.py 统一转 `{"error": {"code", "message"}}`；路由里禁止直接 `raise HTTPException`。
- **配置**：一切配置经 `core/config.py` 的 `Settings` 注入，模块内禁止直接 `os.getenv`。
- **搜索**：LIKE/pg_trgm 兼容写法集中在 `services/search_service.py`，禁止在路由里拼查询。
- **上传/存储**：文件落盘逻辑集中在 `listing_service`，后续迁 OSS 时在此抽象，不动路由。

### 0.4 集成纪律

- 接口变更 = 同步改 schemas + 更新《联调变更台账.md》对应轮次，前端据此联调。
- 每轮开发收口标准：`ruff check` + `pytest` 全绿 + uvicorn 冒烟主链路通过，三者缺一不可提交。
- 数据库结构变更必须走 Alembic 迁移，禁止手改生产库。

---

## 1. 项目概述

**翱翔书库**：面向西北工业大学学生的二手教材/书籍交易平台。

- **目标用户**：西工大学生，**第一期只做本科生**，数据模型预留本科/硕士/博士类型字段，硕士功能后续叠加。
- **核心价值**：按"院系 / 年级 / 课程号 / 课程名 / 教材名"精准找到学长学姐正在出售的同款教材，站内留言后线下面交自取。
- **定位**：信息发布与撮合平台，**不碰资金流**（无在线支付），交易在线下完成。

### 1.1 核心用户链路

```
注册（学号+姓名+学院+年级+校园邮箱）
  → 学生认证（校园邮箱验证码 / 管理员人工审核兜底）
  → 卖家：发布出售信息（学院、课程、教材名称、价格、自取地点、成色、描述、图片）
  → 买家：搜索（课程号/课程名→教材→在售列表；或教材名直接模糊搜索；或按学院/年级筛选）
  → 站内留言沟通
  → 线下面交自取
  → 卖家标记已售
```

### 1.2 权限规则

| 角色 | 权限 |
|---|---|
| 游客（未登录） | 浏览、搜索在售信息；不显示卖家联系方式 |
| 注册未认证 | 浏览、搜索、留言；**不能发布** |
| 已认证学生 | 发布、管理自己的出售信息、留言 |
| 管理员 | 人工审核认证、管理院系/课程/教材数据、下架违规信息 |

---

## 2. 技术栈（已定，不要更换）

| 层 | 选型 | 说明 |
|---|---|---|
| 后端 | Python 3.11 + FastAPI | 异步框架，自动 API 文档（/docs），高并发友好 |
| ORM | SQLAlchemy 2.0（async）+ Alembic | 全异步；Alembic 管数据库迁移 |
| 数据校验 | Pydantic v2 + pydantic-settings | 配置也走 Pydantic Settings |
| 数据库 | PostgreSQL 16 | 模糊搜索用 pg_trgm 扩展 + GIN 索引 |
| 缓存 | Redis 7 | 验证码、限流计数、低频变更数据缓存；开发期可用进程内内存实现兜底（接口先抽象） |
| 认证 | JWT（access + refresh）+ 密码 argon2 哈希 | 短 access、长 refresh，HTTPS 下 cookie 或 Bearer 均可，先 Bearer |
| 前端 | Vue 3 + Vite + TypeScript + Element Plus + Pinia + Vue Router | 校园项目主流组合，组件生态成熟 |
| 部署 | Docker Compose：nginx + app(uvicorn) + postgres + redis | 见 §9 |
| Python 环境 | **conda 虚拟环境 `aoxiang`** | 定义在 `backend/environment.yml`；**严禁把依赖装进 base**；执行任何 Python 前先 `conda activate aoxiang` |

开发期数据库降级方案：如暂不想装 PostgreSQL，可用 `aiosqlite` 起步（模糊搜索退化为 LIKE），但**上线部署前必须迁回 PostgreSQL 并验证 pg_trgm 相关查询**，相关 SQL 写在服务层集中管理以便切换。

---

## 3. 目录结构

```
aoxiang-books/
├── AGENTS.md                 # 本文件
├── README.md
├── docs/                     # 详细设计文档（按阶段补充）
├── backend/
│   ├── environment.yml       # conda 环境定义
│   ├── alembic/              # 数据库迁移
│   ├── app/
│   │   ├── main.py           # FastAPI 入口
│   │   ├── core/             # 配置(.env)、安全(JWT/密码哈希)、依赖注入
│   │   ├── models/           # SQLAlchemy ORM 模型
│   │   ├── schemas/          # Pydantic 请求/响应模型
│   │   ├── api/              # 路由（按模块分文件，统一挂 /api/v1）
│   │   ├── services/         # 业务逻辑（搜索、认证码、留言等）
│   │   └── db/               # 引擎、会话、基础模型
│   └── tests/                # pytest
├── frontend/                 # Vue3 + Vite 脚手架
├── scripts/course-crawler/   # 教务系统课程抓取脚本（见 §7）
└── deploy/                   # docker-compose.yml、nginx 配置、备份脚本
```

---

## 4. 数据模型（初版设计）

约 11 张表。价格一律以**分**为单位的整数存储，前端负责格式化。

| 表 | 关键字段 | 说明 |
|---|---|---|
| `users` | id, student_id(唯一), real_name, student_type(本科/硕士/博士，MVP 只开放本科), grade(入学年份 int), college_id→colleges, email(唯一，校园邮箱), password_hash, contact(微信/QQ，自愿填，仅交易对象可见), role(student/admin), status(待验证/正常/封禁), created_at | 年级=入学年份，如 2026 级 |
| `colleges` | id, code, name, campus(长安/友谊) | 学院表，内置名单以官方最新本科院系为准，导入时校对 |
| `courses` | id, course_code(唯一), name, college_id, term(开课学期，如 2025-2026-2), credit | 数据来自教务系统抓取（§7），一门课可能多学期开课 → course_code 唯一 + term 字段，同名课程不同学期不重复建行 |
| `textbooks` | id, title, isbn(可空), author, publisher, edition | 教材本体；同书不同版次各建一行 |
| `course_textbooks` | course_id, textbook_id | 课程↔教材多对多（同一门课不同教学班可能用不同书） |
| `listings` | id, seller_id→users, textbook_id→textbooks, course_id→courses(可空), college_id(冗余，便于筛选), price(int, 分), condition(全新/九成新/八成新及以下), delivery(自取面交/可快递，MVP 只有自取), pickup_location(枚举校区内预设地点+自由补充), description, status(在售/已预留/已售/已下架), views, created_at, updated_at | 出售信息核心表 |
| `listing_images` | id, listing_id, path/url, sort | 图片本地磁盘存储起步 |
| `messages` | id, listing_id, from_user_id, to_user_id, content, is_read, created_at | 站内留言；会话按 (listing_id, 买卖双方) 归组，后端提供"我的会话列表+未读数" |
| `auth_codes` | id, email, code_hash, purpose, expires_at, used, ip, created_at | 验证码只存哈希 |
| `favorites` | user_id, listing_id | 预留 |
| `reports` | id, reporter_id, listing_id, reason, status | 预留（违规举报） |

**关键索引**：
- `listings`: `(status, created_at DESC)`、`(textbook_id, status)`、`(college_id, status)`；
- `courses`: `course_code` 唯一索引、`name` 上建 pg_trgm GIN 索引；
- `textbooks`: `title` 上建 pg_trgm GIN 索引；
- `users`: `student_id`、`email` 唯一索引。

---

## 5. 学生身份认证方案

**结论：校园邮箱验证码为主路径，管理员人工审核兜底；不做教务系统/翱翔门户代登录验证**（需要用户上交门户密码，密码保管责任大、无官方 API、有封号风险）。

### 5.1 注册 + 验证码流程

1. 用户提交：学号、姓名、学院、年级、校园邮箱（后缀白名单：`@mail.nwpu.edu.cn`，如学校为教师开通 `@nwpu.edu.cn` 可后续加入白名单）。
2. 后端校验邮箱后缀 + 学号格式，发送 6 位验证码（10 分钟有效，同一邮箱 60 秒内限 1 条、24 小时内限 10 条，计数存 Redis）。
3. 验证通过 → `users.status = 正常`（未认证→已认证学生），可发布。

### 5.2 SMTP 配置（发件邮箱三档，代码只读 `.env`，切换不改代码）

```
# backend/.env（不入 git）
SMTP_HOST=smtp.qq.com        # 或 mail.nwpu.edu.cn
SMTP_PORT=465                # SSL
SMTP_USER=xxx@qq.com
SMTP_PASS=授权码              # 注意不是邮箱登录密码
FROM_ADDR=翱翔书库 <xxx@qq.com>
```

- ~~校园邮箱发件~~（**已否决**，2026-08-29 实测）：学生邮箱 `@mail.nwpu.edu.cn` 不提供客户端授权码/SMTP 客户端协议，不能作为发件通道；用户用学生邮箱「收」验证码不受影响。教师邮箱 `@nwpu.edu.cn` 如有账号可再试，未测。
- **开发期（保底可用）**：QQ 邮箱 → 设置 → 账户 → 开启 SMTP 服务 → 生成授权码；smtp.qq.com:465。缺点：易进垃圾箱，量大受限。
- **生产（上云后）**：阿里云邮件推送 / 腾讯云邮件推送，绑定域名并配 SPF/DKIM，每日免费额度约 200 封，到达率高。
- 实现：`aiosmtplib`（SSL）+ FastAPI `BackgroundTasks` 异步发送，不阻塞请求；发送失败记录日志并允许重发。

### 5.3 人工审核兜底

邮件服务不可用/用户收不到时：用户在注册页选择"人工审核"，提交学号+姓名（可传校园卡/学生证截图），管理员后台核对后手动放行。**审核材料图片仅管理员可见，审核通过后定期清理。**

### 5.4 安全红线

- 密码 argon2 哈希；验证码只存哈希、用后即焚；错误 5 次作废。
- JWT secret、SMTP 授权码等一切密钥放 `.env`，**严禁提交入库**；日志严禁打印密码、验证码、token。
- 全站 HTTPS（部署后强制）。

---

## 6. 搜索设计（核心功能）

三个入口，统一返回分页结果：

1. **课程定向**：`GET /api/v1/courses?q=xxx` —— 对课程号、课程名做模糊匹配（ILIKE + pg_trgm 相似度，支持"高数""计算机"这类不完整输入），返回课程及其关联教材 → 用户点进教材 → 该教材在售列表。
2. **教材直搜**：`GET /api/v1/search/textbooks?q=xxx` —— 教材名模糊搜索 + 相似度排序（`similarity()` + GIN 索引，前缀/包含匹配兜底），附带在售数量。
3. **列表筛选**：`GET /api/v1/listings?textbook_id=&course_id=&college_id=&grade=&min_price=&max_price=&sort=newest|price_asc|price_desc` —— 全部走索引，游标或 offset 分页（数据量小用 offset 即可）。

搜索全部走数据库（pg_trgm 足够），**不引入 Elasticsearch**；若后续教材量大、搜索体验不够再评估 Meilisearch。

---

## 7. 课程/教材数据来源

- **来源**：教务系统按开课学期抓取课程（课程号、课程名、开课学院、教材信息）。
- **方式**：本机浏览器自动化抓取，参考已有油猴脚本**《翱翔教务功能加强》**（开发该模块时先向项目所有者索取此脚本作参考）。
- **流程**：抓取脚本输出 JSON/Excel → `scripts/course-crawler/` 产物 → 管理端/命令行批量导入（upsert：按 course_code 去重）。
- **合规约定**：仅用项目所有者本人账号、仅抓课程目录等公开数据、控制频率（请求间隔 ≥2s）、绝不抓取成绩/个人信息等隐私数据；抓取凭证不入 git。

---

## 8. 性能与高并发考量

场景特点：校园规模（预估注册数千人），日常 QPS 很低，**开学季/选教材高峰突发集中**。设计原则：单机足够，把该做的常规优化做扎实，不做过度设计。

- **应用层**：FastAPI 全异步；uvicorn 多 worker（CPU 核数）；Nginx 反代 + gzip + 静态资源直出。
- **数据库**：连接池（pool_size≈10）；§4 所列索引；列表查询只 select 需要的列；分页必须。
- **缓存（Redis）**：院系列表、热门课程/教材、验证码、限流计数；缓存 TTL 5~30 分钟，写操作失效。
- **限流**：slowapi（按 IP）保护发码、登录、搜索接口。
- **图片**：本地磁盘 + Nginx 静态服务起步，上传时压缩、限制大小；量大后迁对象存储 + CDN（代码层用存储抽象接口预留）。
- **压测**：上线前用 locust 对搜索/列表/详情三个热路径压一轮，记录基线到 docs/。
- **扩容路线**：2C4G 单机 → 瓶颈出现先升配 → 再考虑读写分离/对象存储。

---

## 9. 部署方案（云服务器）

- **目标环境**：租用轻量云服务器（2C4G 起步），域名 + 备案 + HTTPS（Let's Encrypt / certbot）。
- **形态**：`deploy/docker-compose.yml` 四容器：nginx(80/443) → app(uvicorn) → postgres 16 → redis 7。
- **配置**：生产 `.env` 只存服务器上；数据库密码、JWT secret 用强随机值。
- **备份**：每日 crontab `pg_dump` → 本地目录 → 定期上传对象存储；恢复流程写入 docs/。
- **日志**：app 输出 JSON 日志到 stdout，由 Docker 收集；logrotate 控制 nginx 日志。
- **零停机要求不高**，发布 = 拉代码 + `docker compose up -d --build`，迁移由 Alembic 在启动前执行。

---

## 10. 开发规范

- **禁止 emoji（硬约束）**：代码与文档内一律不出现 emoji，包括注释、字符串字面量、页面文案、favicon 与文档状态标记；UI 图标用 Element Plus 图标（@element-plus/icons-vue）或 CSS 实现，文档状态用文字（如「已完成 / 未开始」）。

### 10.1 Python / 后端
- 一切 Python 执行前 `conda activate aoxiang`；依赖变更**只改 `environment.yml`** 并 `conda env update -f environment.yml --prune`，不得 `pip install` 裸装到 base。
- 代码风格：ruff（lint + format），提交前 `ruff check app tests`；类型标注尽量完整。
- 路由统一挂 `/api/v1`；响应模型必须显式声明（禁止直接回 ORM 对象）。
- 业务逻辑写 `services/`，路由层薄；数据库 SQL 集中在 services/db 层，便于 SQLite↔PG 切换。
- 注释与文档语言：中文；标识符：英文。

### 10.2 Git 约定
- 本地 git 管理（暂无远端）；默认 `main` 分支，后续功能开发用 `feature/xxx` 分支。
- 提交信息：`类型: 中文描述`，类型用 feat / fix / docs / refactor / test / chore。
- **禁止入库**：`.env`、`__pycache__/`、`node_modules/`、`dist/`、`.venv/`、数据库文件、抓取凭证与抓取的个人信息、上传的图片用户数据。
- 本仓库由 AI 助手协作维护：**每次让 AI 动手前，确认其已读本文件**；改动较大时先更新本文件再写代码。

### 10.3 常用命令（约定速查）

```bash
conda activate aoxiang
cd backend && uvicorn app.main:app --reload --port 8000    # 后端开发（8000）
alembic upgrade head                                        # 数据库迁移
cd frontend && npm run dev                                  # 前端开发（5173，/api 与 /uploads 代理到 8000）
ruff check app tests                                        # 后端 lint
pytest                                                      # 后端测试
npm run build                                               # 前端类型检查 + 构建（在 frontend/ 下）
```

### 10.4 前端约定（Vue3）
- 技术栈锁定 §2；目录：`src/api`（接口层）→ `src/stores`（Pinia）→ `src/views`（页面）+ `src/components`（复用件）；`src/types/api.ts` 与后端 schemas 同步维护，接口变更两边一起改。
- 价格一律 `price_fen` 分存储，只在 `utils/format.ts` 做分↔元转换；枚举值直接用中文字符串与后端对齐。
- 接口错误统一走 `api/client.ts` 的 `ApiError`（自动 401 续期重放），视图层 `ElMessage.error(errMsg(e))` 展示，禁止各自拼 axios 调用。
- 开发期无需 CORS：Vite dev server 代理 `/api`、`/uploads`；生产由 nginx 承担同样反代（§9）。

---

## 11. 路线图

| 阶段 | 内容 | 状态 |
|---|---|---|
| Phase 0 | 项目启动：本文件、目录骨架、conda 环境、git、桌面快捷方式 | 已完成 2026-08-28 |
| Phase 1 | 后端骨架：配置/DB/模型/迁移 + 注册登录 + 邮箱验证码认证 | 已完成 2026-08-28（验证码走通道注册表，dev_echo 支持无 SMTP 联调） |
| Phase 2 | 核心功能：出售信息发布、三入口搜索、站内留言 | 已完成后端 2026-08-28（搜索别名匹配待别名数据；限流待接 slowapi） |
| Phase 3 | 前端：Vue3 脚手架 + 各页面 + 联调 | 已完成 2026-08-29（8 页面 + 浏览器端到端走通主链路；图片上传待真机验证、课程数据待 Phase 4 导入） |
| Phase 4 | 课程数据：教务抓取脚本（参考《翱翔教务功能加强》，见 docs/教务系统抓取笔记.md）+ 批量导入 | 未开始 |
| Phase 5 | 部署：Docker Compose 上云 + HTTPS + 备份 + 压测 | 未开始 |
| Phase 6 | 增强：收藏、举报、图片 OSS、硕士/博士支持 | 未开始 |

交接与现状速览见根目录 `HANDOFF.md`；每轮落地记录见 `联调变更台账.md`。
