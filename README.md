# 翱翔书库

**面向西北工业大学学生的二手教材交易平台** —— 按「院系 / 年级 / 课程号 / 课程名 / 教材名」精准找到学长学姐正在出售的同款教材，站内留言沟通，线下面交自取。

> 定位：信息发布与撮合平台，**不碰资金流**（无在线支付），交易在线下完成。第一期只面向本科生（数据模型已预留硕士/博士字段）。

## 功能特性

- **学生实名认证**：学号 + 校园邮箱（`@mail.nwpu.edu.cn`）验证码注册认证，管理员人工审核兜底；不代登录教务/翱翔门户，从不保管门户密码
- **三入口找书**：课程定向搜索（课程号/课程名模糊匹配 → 关联教材）、教材直搜（教材名/ISBN/别名，附在售数量）、列表筛选（院系/价格排序/分页）
- **出售信息发布**：教材库选择或内联新建、关联课程、成色/自取地点/描述、书籍照片上传；卖家可改价与标记「已预留/已售/已下架」
- **站内留言**：按商品归组的双方会话、未读角标、已读回执；游客可浏览搜索，联系方式仅登录后可见
- **权限分级**：游客（浏览/搜索）< 注册未认证（+留言）< 已认证学生（+发布）< 管理员（审核/封禁，接口就绪）

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python 3.11 + FastAPI（全异步）+ SQLAlchemy 2.0(async) + Alembic + Pydantic v2 |
| 数据库 | PostgreSQL 16（开发期 SQLite 兜底，搜索 SQL 双方言兼容）+ pg_trgm 模糊搜索 |
| 缓存 | Redis 7（验证码/限流计数，开发期内存实现兜底） |
| 认证 | JWT（access + refresh，前端自动续期重放）+ argon2 密码哈希，验证码只存哈希 |
| 前端 | Vue 3 + Vite + TypeScript(strict) + Element Plus + Pinia + Vue Router |
| 部署 | Docker Compose：nginx + uvicorn + postgres + redis（Phase 5） |

## 快速开始

### 后端（conda 环境 `aoxiang`）

```bash
# 1. 创建环境（conda 走中科大源，已写入 environment.yml）
conda env create -f backend/environment.yml

# 2. 建库（开发期 SQLite，无需装 PostgreSQL）
cd backend
conda run -n aoxiang alembic upgrade head

# 3. 院系种子（西北工业大学 21 个本科院系，名单需官方校对）
conda run -n aoxiang python -m app.cli seed-colleges

# 4. 启动 + API 文档
conda run -n aoxiang uvicorn app.main:app --reload --port 8000
#    http://127.0.0.1:8000/docs

# 5. 测试与冒烟
conda run -n aoxiang python -m pytest tests -q
conda run -n aoxiang python ../scripts/smoke_test.py   # 需服务已启动
```

> 开发环境无 SMTP/Redis 依赖：验证码经 dev_echo 通道回显在注册响应的 `dev_code` 字段（前端注册页会以黄条显示）；限流用内存后端。生产切换见 AGENTS.md §5/§9。

### 前端

```bash
cd frontend
npm install        # .npmrc 已指向 npmmirror 镜像
npm run dev        # http://localhost:5173（/api 与 /uploads 代理到本地 8000 后端）
```

需先启动后端。前后端联调：浏览器开 `http://localhost:5173`，注册页使用校园邮箱，验证码看页面黄条提示。构建：`npm run build`（含 vue-tsc 类型检查）。更多约定见 [frontend/README.md](frontend/README.md) 与 AGENTS.md §10.4。

## 目录结构

```
aoxiang-books/
├── AGENTS.md                 # 项目约定与规划（唯一事实来源，动手前必读）
├── HANDOFF.md                # 交接文档：现状、命令速查、已知坑
├── 联调变更台账.md            # 每轮开发落地记录（追加式 [NNN]）
├── backend/                  # FastAPI 后端（app/ 分层：core/db/models/schemas/services/api）
├── frontend/                 # Vue3 前端（src/：api/stores/views/components/router）
├── scripts/                  # 冒烟脚本 smoke_test.py、course-crawler/（Phase 4）
├── deploy/                   # Docker Compose 与 nginx 配置（Phase 5）
└── docs/                     # 设计文档（教务抓取笔记等）
```

## 开发路线图

| 阶段 | 内容 | 状态 |
|---|---|---|
| Phase 0 | 项目启动：约定文档、目录骨架、conda 环境 | 已完成 |
| Phase 1 | 后端骨架：配置/DB/模型/迁移 + 注册登录 + 邮箱验证码认证 | 已完成 |
| Phase 2 | 核心功能：出售信息、三入口搜索、站内留言 | 已完成 |
| Phase 3 | 前端：Vue3 脚手架 + 8 个页面 + 浏览器端到端联调 | 已完成 2026-08-29 |
| Phase 4 | 课程数据：教务系统抓取 + 批量导入（课程/教材/别名） | 未开始 |
| Phase 5 | 部署：Docker Compose 上云 + HTTPS + 备份 + 压测 | 未开始 |
| Phase 6 | 增强：收藏、举报、图片 OSS、硕士/博士支持 | 未开始 |

## 开发约定（摘要）

- 后端一切 Python 执行前 `conda activate aoxiang`；依赖变更只改 `environment.yml`，禁止装进 base。
- 收口标准：后端 `ruff check` + `pytest` 全绿 + 冒烟通过；前端 `npm run build` 通过；同步更新台账与 AGENTS.md。
- 密钥（JWT secret、SMTP 授权码）只放 `.env`，严禁入库；日志不打密码/验证码/token。
- 完整约定见 [AGENTS.md](AGENTS.md)。

## 环境镜像源（本机网络实测）

- conda：defaults 官方源易断连，`environment.yml` 使用中科大 conda-forge 镜像。
- pip：清华源不可用，改用阿里云 `https://mirrors.aliyun.com/pypi/simple`：
  ```bash
  conda run -n aoxiang pip install <包名> -i https://mirrors.aliyun.com/pypi/simple
  ```
- npm：`frontend/.npmrc` 已指向 npmmirror。
