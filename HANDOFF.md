# HANDOFF · 交接文档

> 给下一个接手的人（或下一轮 AI 会话）：读完本文 + `AGENTS.md` 即可继续开发。
> 本文档描述 2026-08-29 交付时的状态，之后以《联调变更台账.md》最新轮次为准。

## 1. 一句话现状

后端 Phase 1/2 + 前端 Phase 3 已完成并验证：FastAPI 全套接口 19 个 pytest 与冒烟全绿；Vue3 + Vite + TS + Element Plus 前端 8 个页面全部落地，注册→验证→发布→搜索→留言→我的发布主链路已在浏览器端到端走通。剩 Phase 4（课程数据抓取导入）、Phase 5（部署）、SMTP 实测。

## 2. 必读文档（按顺序）

1. `AGENTS.md` —— 唯一事实来源。**§0 架构原则是硬约束**；§10.4 是前端约定。
2. `联调变更台账.md` —— 每轮实际落地记录（追加式 [NNN]），当前到 [002]。
3. `frontend/README.md` —— 前端启动方式与结构约定。
4. `docs/教务系统抓取笔记.md` —— Phase 4 教务抓取的接口调研。

## 3. 环境与常用命令

- conda 环境 `aoxiang`（Python 3.11.15），依赖定义在 `backend/environment.yml`，**禁止装进 base**。
- 镜像源（本机网络实测）：conda 中科大、pip 阿里云（见 `backend/.npmrc` 同级的 `frontend/.npmrc` 用 npmmirror）：
  ```bash
  conda run -n aoxiang pip install <包名> -i https://mirrors.aliyun.com/pypi/simple
  ```
- 后端命令（在 `F:\aoxiang-books\backend` 下）：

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

- 前端命令（在 `F:\aoxiang-books\frontend` 下）：

| 用途 | 命令 |
|---|---|
| 安装依赖 | `npm install`（.npmrc 已指 npmmirror） |
| 启动前端 | `npm run dev` → `http://localhost:5173`（/api、/uploads 自动代理到 8000） |
| 类型检查 | `npm run typecheck` |
| 构建 | `npm run build` |

- 联调方式：同时起前后端，浏览器开 `http://localhost:5173`。无 SMTP 时注册/重发验证码响应带 `dev_code`，页面会黄条显示验证码。
- 注意：`conda run` 不支持多行 `python -c`（Windows 限制）；`backend/alembic.ini` 必须保持纯 ASCII（Windows 下 configparser 用 GBK 读它）；Git Bash 里 curl 直接发中文 JSON 会编码报错，需写脚本发。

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

## 5. 前端现状（Phase 3）

- 页面：注册+邮箱验证（两步，dev 回显验证码）、登录（redirect 回跳）、首页三入口搜索+最新发布、在售列表（院系/排序/分页）、商品详情（图片、卖家信息、留言弹窗、卖家照片管理）、发布表单（教材库搜索/内联新建、课程关联、元↔分换算）、我的发布（编辑弹窗+照片上传弹窗）、留言板（会话+15s 轮询+未读角标）、个人资料。
- 前端架构约定见 `AGENTS.md` §10.4：api/stores/views 分层、`types/api.ts` 与后端 schemas 同步、价格只在 `utils/format.ts` 换算。
- 已在浏览器端到端验证的链路：注册→dev_code 激活→发布→搜索→列表→详情→买家留言→卖家未读角标→回复→已读回执→我的发布改价/改状态。
- 未做：管理端页面（接口已就绪）、收藏/举报（Phase 6）。

## 6. 关键设计决策（勿推翻，有异议先改 AGENTS.md）

1. **身份认证**：校园邮箱验证码（仅 `@mail.nwpu.edu.cn`）为主，管理员人工审核兜底；**不做**教务/翱翔门户代登录（密码保管风险）。
2. **验证码投递**：`services/code_channels.py` 注册表（smtp → dev_echo 按序选第一个可用）；SMTP 三档方案见 AGENTS.md §5.2，配置全在 `.env`。
3. **不碰资金流**：信息发布+留言+线下自取。
4. **价格以分（int）存储**；枚举值直接存中文；`textbook_aliases` 表为"高数"类别称搜索预留（数据待导入）。
5. **开发期 SQLite / 上线 PostgreSQL**：搜索 SQL 兼容两种方言（`services/search_service.py` 集中管理）；pg_trgm 索引在迁移里按方言条件创建。
6. **可插拔点一律注册表**（AGENTS.md §0.2）：KV 后端、投递通道、路由/模型自动发现；新增实现禁止散落 if/else。
7. **前后端联调走同源反代**：开发期 Vite 代理、生产 nginx 代理，前端代码不含后端地址。

## 7. 已知问题与坑（接手前看一眼）

- **SMTP 未配置**：`register`/`send-code` 只有 dev_echo（响应里回 `dev_code`，前端黄条展示）；配置 `.env` 的 SMTP_* 后自动切 smtp 通道，无需改代码。校园邮箱实测结论（2026-08-29）：SMTP 服务正常（25 STARTTLS / 465 SSL 均可达，支持 AUTH），但**学生邮箱统一密码认证被拒（535）**，需在网页邮箱「安全设置」找客户端授权码/专用密码入口，或由网管开通；发件通道可用 QQ 邮箱授权码（开发期）或云厂商邮件推送（生产）。自测工具：`scripts/test_smtp_send.py`（读 `.env`，发信到 SMTP_USER 自身或指定收件人）。
- **跨测试限流污染**：KV 实例是进程级缓存，conftest 已有 autouse 清理夹具；新增测试若复用相同邮箱需注意。
- **绕过限流**：`code:intvl:{email}` 计数在 MemoryKV 中重启即失效——上线必须配 Redis（`.env` 填 `REDIS_URL`）。
- **学院 campus 字段**：全空，待校对官方名单后补。
- **冒烟脚本**：`scripts/smoke_test.py` 每次运行用时间戳生成唯一账号，可直接重复执行；dev 库会积累测试数据，清理直接删 `backend/aoxiang.db` 后 `alembic upgrade head` + `seed-colleges`。
- **前端主 chunk 偏大**（~1.1MB）：Element Plus 全量引入，校园规模可接受；要优化换 unplugin-vue-components 按需引入。
- **图片上传**：UI 与接口均已就位，但浏览器自动化环境不支持文件选择器，尚未真机点过上传按钮——手工联调时顺带验一下。
- **Windows**：`.lnk` 快捷方式已在桌面；路径全程用英文避免编码问题。

## 8. 下一步（按优先级）

1. **SMTP 实测**：QQ 邮箱开启 SMTP 拿授权码 → 填 `backend/.env`（smtp.qq.com:465）→ 真机发信验证 → 关掉 dev_echo（设 `APP_ENV=prod` 或删通道）。学生邮箱不能作为发件通道（见 §7）。
2. **Phase 4 课程数据**：按 `docs/教务系统抓取笔记.md`，本机浏览器登录教务系统抓 lesson-search 课程目录（低频、仅公开数据），产出 JSON → 批量导入（课程号 upsert + 课程-教材关联 + 别名）。导入后首页"课程定向搜索"入口即生效。
3. **手工补验**：真机上传图片、改联系方式；院系名单按官方校对（campus 字段）。
4. **Phase 5 部署**：PostgreSQL + Redis 上 Docker Compose；nginx 反代前端静态资源与 /api；`.env` 换 PG 连接串跑迁移，验证 pg_trgm。
5. 收集"高数/线代/大物"等常见别称进 `textbook_aliases`。
6. 管理端页面（用户审核/封禁 UI）——接口已就绪，页面未做。

## 9. 工程约束速查

- git 提交：`类型: 中文描述`（feat/fix/docs/refactor/test/chore），本地 main 分支。
- 每轮收口三件事：后端 `ruff check` + `pytest` 全绿 + 冒烟通过；前端 `npm run build`（含 vue-tsc 类型检查）通过；落地后**追加台账**并同步 AGENTS.md 路线图。
- Python 一律 `conda activate aoxiang`（或 `conda run -n aoxiang`）；依赖变更只改 `environment.yml`。
