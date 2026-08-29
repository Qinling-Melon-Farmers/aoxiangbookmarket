# 翱翔书库

[![CI](https://github.com/Qinling-Melon-Farmers/aoxiangbookmarket/actions/workflows/ci.yml/badge.svg)](https://github.com/Qinling-Melon-Farmers/aoxiangbookmarket/actions/workflows/ci.yml)

面向西北工业大学学生的校园二手教材信息撮合平台。用户可按课程、教材、学院、年级与价格查找在售教材，通过站内会话联系卖家，并在线下完成交接。

当前开发基线已完成 Phase 0 至 Phase 4，MVP 仅开放本科生。生产部署、HTTPS、备份恢复与压测属于 Phase 5，本仓库当前不代表已上线服务。

## 界面预览

以下截图来自隔离的本地脱敏演示环境，用于展示当前已实现的界面；不包含真实学号、邮箱、联系方式、审核材料或教务凭据。

[![首页与课程检索](docs/assets/readme-home.png)](docs/assets/readme-home.png)

| 商品详情 | 我的发布 |
|---|---|
| [![商品详情页](docs/assets/readme-listing-detail.png)](docs/assets/readme-listing-detail.png) | [![我的发布页面](docs/assets/readme-my-listings.png)](docs/assets/readme-my-listings.png) |

## 核心能力

- 校园成员认证：校园邮箱验证码或一卡通人工审核二选一，通过后的业务权限相同。
- 课程与教材搜索：支持课程号、课程名、课程别名、教材名、ISBN、教材别名及组合筛选。
- 售书信息：记录教材、关联课程、成色、价格、图片、交付方式和交接地点或送达范围。
- 站内会话：按商品归组，提供分页、未读计数与已读状态；建立对应商品会话后才解锁双方自愿填写的联系方式。
- 管理能力：审核一卡通申请、下架违规商品、维护课程和教材信息及别名，并记录敏感操作审计信息。
- 课程目录：以 `Course`、`CourseOffering` 和 `TeachingUnit` 区分稳定课程、分学期教学班与教务开课单位，支持严格校验和幂等导入。

## 隐私与业务边界

- 校园成员认证只确认使用者具备西工大学生资格，不构成实名、学号归属或邮箱归属认证；校园邮箱前缀不绑定学号。
- 平台不采集真实姓名。学号和校园邮箱保持私密，公开页面只展示昵称。
- 一卡通材料存入私有加密空间，不做 OCR；审核通过后立即删除，拒绝后 7 日删除，待审核满 30 日过期删除。
- 游客只能查看在售商品；待验证和封禁账号不能进入业务区或查看联系方式。
- 平台不接收教务系统或翱翔门户密码，不处理付款、不担保交易，也不提供快递或资金托管。
- 交付方式只有“买家自取”和“卖家送达”，均指线下当面交接。

## 技术架构

| 层 | 选型 |
|---|---|
| 后端 | Python 3.11、FastAPI、SQLAlchemy 2.0 async、Alembic、Pydantic v2 |
| 数据 | PostgreSQL 16、pg_trgm、Redis 7；开发环境可使用 SQLite 与进程内 KV |
| 认证 | JWT access/refresh、argon2、校园邮箱验证码、一卡通人工审核 |
| 前端 | Vue 3、Vite、TypeScript strict、Element Plus、Pinia、Vue Router |
| 课程采集 | 专用 Tampermonkey 采集器、Edge 一次性控制器、版本化 JSON、导入 CLI |
| 部署规划 | Docker Compose、nginx、PostgreSQL、Redis；尚待 Phase 5 落地 |

## 快速开始

准备 Conda 与 Node.js 22。所有 Python 依赖均由 [`backend/environment.yml`](backend/environment.yml) 管理，不要安装到 Conda `base` 环境。

### 1. 启动后端

```bash
conda env create -f backend/environment.yml
cd backend
conda run -n aoxiang alembic upgrade head
conda run -n aoxiang python -m app.cli seed-colleges
conda run -n aoxiang uvicorn app.main:app --reload --port 8000
```

开发环境不创建 `.env` 也可运行：默认使用 SQLite、进程内 KV 和仅在开发环境回显的验证码。若要测试一卡通材料上传，请在 `backend/.env` 中设置独立随机的 `VERIFICATION_ENCRYPTION_KEY`；其他可选配置见 [`backend/.env.example`](backend/.env.example)。生产环境会拒绝默认密钥、SQLite、进程内 KV、未配置 SMTP 或复用的材料加密密钥。

- API 文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/v1/health>

### 2. 启动前端

在另一个终端执行：

```bash
cd frontend
npm ci
npm run dev
```

访问 <http://localhost:5173>。Vite 会把 `/api` 与 `/uploads` 代理到本地 8000 端口，更多说明见 [`frontend/README.md`](frontend/README.md)。

### 3. 运行检查

```bash
cd backend
conda run -n aoxiang ruff check app tests alembic
conda run -n aoxiang ruff format --check app tests alembic
conda run -n aoxiang python -m pytest tests -q
```

后端已在 8000 端口运行时，可追加主链路冒烟：

```bash
conda run -n aoxiang python ../scripts/smoke_test.py
```

前端检查：

```bash
cd frontend
npm test
npm run typecheck
npm run build
```

## Phase 4 数据快照

2026-08-29 已完成一次经授权的真实四学期课程目录采集与首次本地导入：

| 项目 | 结果 |
|---|---:|
| 学期 | 4 |
| 教学班 | 15,462 |
| 规范课程 | 5,997 |
| 本批教材关系 | 0，按设计延后到用户发布与管理员审查流程 |
| 本批开课单位 | 0，源页面没有可确认的开课单位列 |

首次导入后的同文件 `validate` 与只读 `dry-run` 均通过，新增、更新、停用、冲突和错误均为 0。现行流程不会为了证明幂等性重复写入真实数据库；重复 `apply` 只在脱敏 fixture 与隔离测试库中验证。原始采集产物和本地数据库均由 Git 忽略，不进入仓库。

协议、采集边界与导入命令见 [Phase 4 课程数据采集与导入设计](docs/phase-4-course-catalog-design.md)。

## 验证状态

[GitHub Actions](https://github.com/Qinling-Melon-Farmers/aoxiangbookmarket/actions/workflows/ci.yml) 持续检查以下三条链路：

- SQLite：Ruff、Alembic、后端测试与 API 冒烟。
- PostgreSQL 16 与 Redis 7：迁移往返、pg_trgm 索引和查询计划、完整后端测试。
- 前端：Vitest、TypeScript 类型检查与生产构建。

Phase 4 收口快照为后端 `123 passed, 2 skipped`、前端 29 个 Vitest 通过；PostgreSQL、Redis、SQLite 与前端任务均已在 CI 验证。

## 文档导航

| 文档 | 用途 |
|---|---|
| [`AGENTS.md`](AGENTS.md) | 产品契约、权限、数据模型与工程硬约束；开发前必读 |
| [`HANDOFF.md`](HANDOFF.md) | 当前实现、操作入口、验证结果与已知边界 |
| [`CHANGELOG.md`](CHANGELOG.md) | 只追加已经落地的开发轮次 |
| [Phase 4 课程数据采集与导入设计](docs/phase-4-course-catalog-design.md) | 采集、JSON 协议、校验与导入规范 |
| [教务系统抓取笔记](docs/course-crawler-notes.md) | 页面协议、参考脚本与安全边界调研 |
| [`frontend/README.md`](frontend/README.md) | 前端启动方式和目录约定 |

## 路线图

| 阶段 | 内容 | 状态 |
|---|---|---|
| Phase 0 | 项目骨架、环境与 Git | 已完成 |
| Phase 1 | 认证与基础模型 | 已完成 |
| Phase 2 | 商品、搜索与留言 | 已完成 |
| Phase 3 | Vue 3 前端与联调 | 已完成 |
| Phase 4 | 课程模型、自动采集、校验与幂等导入 | 已完成 2026-08-29 |
| Phase 5 | Docker Compose、HTTPS、备份、生产配置与压测 | 未开始 |
| Phase 6 | 收藏、举报、对象存储、硕士与博士支持 | 未开始 |

## 开发与许可

修改项目前请先完整阅读 [`AGENTS.md`](AGENTS.md)。数据库变化必须通过 Alembic；接口变化须同步后端 schema、前端类型与调用层。密钥、Cookie、浏览器 profile、用户图片、审核材料、数据库和原始采集数据不得提交，代码与文档不得包含 emoji。

项目采用 [Apache License 2.0](LICENSE)。
