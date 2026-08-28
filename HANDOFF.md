# HANDOFF · 交接文档

> 给下一个接手的人（或下一轮 AI 会话）：读完本文 + `AGENTS.md` 即可继续开发。
> 本文档描述 2026-08-28 交付时的状态，之后以《联调变更台账.md》最新轮次为准。

## 1. 一句话现状

后端 Phase 1/2 已完成并验证：FastAPI + SQLAlchemy(async) + Alembic + SQLite(开发期)，注册认证（校园邮箱验证码）、出售信息、三入口模糊搜索、站内留言、图片上传全部可用，19 个 pytest 用例与端到端冒烟全绿。前端未开始。

## 2. 必读文档（按顺序）

1. `AGENTS.md` —— 唯一事实来源。**§0 架构原则是硬约束**（分层、注册表机制、复用件、集成纪律），改代码前必读。
2. `联调变更台账.md` —— 每轮实际落地记录（追加式 [NNN]），当前到 [001]。
3. `docs/教务系统抓取笔记.md` —— Phase 4 教务抓取的接口调研。

## 3. 环境与常用命令

- conda 环境 `aoxiang`（Python 3.11.15），依赖定义在 `backend/environment.yml`，**禁止装进 base**。
- 镜像源（本机网络实测）：conda 走**中科大** conda-forge（`environment.yml` 内置）；pip 走**阿里云**（清华源已不可用）：
  ```bash
  conda run -n aoxiang pip install <包名> -i https://mirrors.aliyun.com/pypi/simple
  ```
- 所有命令在 `F:\aoxiang-books\backend` 下执行：

| 用途 | 命令 |
|---|---|
| 启动后端 | `conda run -n aoxiang uvicorn app.main:app --reload --port 8000` |
| API 文档 | 浏览器开 `http://127.0.0.1:8000/docs` |
| 数据库迁移 | `conda run -n aoxiang alembic upgrade head` |
| 院系种子（21 个） | `conda run -n aoxiang python -m app.cli seed-colleges` |
| 建管理员 | `conda run -n aoxiang python -m app.cli create-admin --student-id <学号> --real-name <姓名> --email <校园邮箱> --password <≥8位>` |
| 测试 | `conda run -n aoxiang python -m pytest tests -q` |
| Lint | `conda run -n aoxiang ruff check app tests` |
| 端到端冒烟 | 先起服务，再 `conda run -n aoxiang python ../scripts/smoke_test.py` |

- 注意：`conda run` 不支持多行 `python -c`（Windows 限制）；`backend/alembic.ini` 必须保持纯 ASCII（Windows 下 configparser 用 GBK 读它）。

## 4. 已实现的 API（/api/v1 前缀）

| 模块 | 端点 | 说明 |
|---|---|---|
| 认证 | `POST /auth/register` | 注册+发验证码；dev 环境响应带 `dev_code`（生产恒 null） |
| | `POST /auth/send-code` / `POST /auth/verify-email` | 重发 / 验证激活并返回 JWT |
| | `POST /auth/login`（学号或邮箱）/ `POST /auth/refresh` | 登录 / 刷新令牌 |
| | `GET/PATCH /auth/me` | 个人信息 / 改联系方式 |
| 院系 | `GET /colleges` | 公开列表 |
| 课程 | `GET /courses?q=` | 课程号/课程名模糊，含关联教材 |
| 搜索 | `GET /search/textbooks?q=` | 教材名/ISBN/别名模糊，附 on_sale_count |
| 商品 | `POST /listings`（需认证）/ `GET /listings?textbook_id=&course_id=&college_id=&sort=` | 发布（教材可内联创建）；列表默认只看在售 |
| | `GET /listings/{id}`（游客可看）/ `PATCH /listings/{id}`（仅卖家） | 详情自动计浏览量；改价/状态 |
| | `POST /listings/{id}/images` | jpg/png/webp ≤5MB |
| | `GET /listings/mine` | 我发布的（任意状态） |
| 留言 | `POST /messages`（需认证） | 买家发给卖家；卖家回复须带 `to_user_id` |
| | `GET /messages/conversations` / `GET /messages/thread?listing_id=&peer_id=` | 会话列表(含未读) / 会话详情(自动已读) |
| 管理 | `GET /admin/users?status=` / `POST /admin/users/{id}/activate` / `POST /admin/users/{id}/ban` | 人工审核兜底 / 封禁 |

错误响应统一 `{"error": {"code", "message"}}`；分页统一 `{items, total, limit, offset}`。

## 5. 关键设计决策（勿推翻，有异议先改 AGENTS.md）

1. **身份认证**：校园邮箱验证码（仅 `@mail.nwpu.edu.cn`）为主，管理员人工审核兜底；**不做**教务/翱翔门户代登录（密码保管风险）。
2. **验证码投递**：`services/code_channels.py` 注册表（smtp → dev_echo 按序选第一个可用）；SMTP 三档方案见 AGENTS.md §5.2，配置全在 `.env`。
3. **不碰资金流**：信息发布+留言+线下自取。
4. **价格以分（int）存储**；枚举值直接存中文；`textbook_aliases` 表为"高数"类别称搜索预留（数据待导入）。
5. **开发期 SQLite / 上线 PostgreSQL**：搜索 SQL 兼容两种方言（`services/search_service.py` 集中管理）；pg_trgm 索引在迁移里按方言条件创建。
6. **可插拔点一律注册表**（AGENTS.md §0.2）：KV 后端、投递通道、路由/模型自动发现；新增实现禁止散落 if/else。

## 6. 已知问题与坑（接手前看一眼）

- **SMTP 未配置**：`register`/`send-code` 只有 dev_echo（响应里回 `dev_code`）；配置 `.env` 的 SMTP_* 后自动切 smtp 通道，无需改代码。发件邮箱建议先试校园邮箱的"客户端授权码"。
- **跨测试限流污染**：KV 实例是进程级缓存，conftest 已有 autouse 清理夹具；新增测试若复用相同邮箱需注意。
- **绕过限流**：`code:intvl:{email}` 计数在 MemoryKV 中重启即失效——上线必须配 Redis（`.env` 填 `REDIS_URL`）。
- **学院 campus 字段**：全空，待校对官方名单后补。
- **冒烟脚本**：`scripts/smoke_test.py` 每次运行用时间戳生成唯一账号，可直接重复执行；dev 库会积累测试数据，清理直接删 `backend/aoxiang.db` 后 `alembic upgrade head` + `seed-colleges`。
- **Windows**：`.lnk` 快捷方式已在桌面；路径全程用英文避免编码问题。

## 7. 下一步（按优先级）

1. **Phase 3 前端**：Vue3 + Vite + TS + Element Plus 脚手架（CORS 已放行 localhost:5173），页面：注册/验证、首页搜索（三入口）、发布表单、详情、我的发布、留言。
2. **SMTP 实测**：拿到校园邮箱授权码 → 填 `backend/.env` → 真机发信验证 → 关掉 dev_echo（设 `APP_ENV=prod` 或删通道）。
3. **Phase 4 课程数据**：按 `docs/教务系统抓取笔记.md`，本机浏览器登录教务系统抓 lesson-search 课程目录（低频、仅公开数据），产出 JSON → 批量导入（课程号 upsert + 课程-教材关联 + 别名）。
4. **Phase 5 部署**：PostgreSQL + Redis 上 Docker Compose；`.env` 换 PG 连接串跑迁移，验证 pg_trgm。
5. 收集"高数/线代/大物"等常见别称进 `textbook_aliases`。

## 8. 工程约束速查

- git 提交：`类型: 中文描述`（feat/fix/docs/refactor/test/chore），本地 main 分支。
- 每轮收口三件事：`ruff check` + `pytest` 全绿 + 冒烟通过；落地后**追加台账**并同步 AGENTS.md 路线图。
- Python 一律 `conda activate aoxiang`（或 `conda run -n aoxiang`）；依赖变更只改 `environment.yml`。
