# 翱翔书库

面向西北工业大学学生的二手教材信息平台。用户可以按课程、教材、学院、年级和价格查找在售教材，通过站内会话沟通，再在线下完成交接。

平台不处理付款、不担保交易、不提供快递。交付方式只有“买家自取”和“卖家送达”，均为线下当面交接。

## 产品能力

- 校园成员认证：校园邮箱验证码或一卡通人工审核二选一且通过后权限相同，只确认学生资格，不构成实名或学号归属认证；邮箱前缀不绑定学号，也不接收教务或翱翔门户密码。
- 隐私身份：学号私密且全局唯一；公开页面只显示用户自选昵称，省略昵称时由服务端随机生成。
- 人工审核材料：一卡通图片存私有空间，不做 OCR；通过后立即删除，拒绝后 7 日删除，待审核 30 日过期删除。
- 三入口找书：课程号、课程名和课程别名；教材名、ISBN 和教材别名；商品组合筛选与分页。
- 课程目录：Course 保存稳定课程，CourseOffering 保存分学期教学班，TeachingUnit 保存教务开课单位。
- 教材收录：Phase 4 只导入课程目录；教材在用户发布售书信息时选择或内联创建，未经管理员审查的组合明确显示为补充教材。
- 出售信息：教材、关联课程、成色、价格、交付方式、交接地点或送达范围、描述与图片。
- 站内会话：按商品归组、未读计数和已读回执；对应商品会话建立后才向双方显示自愿填写的联系方式。
- 权限隔离：游客只看在售商品；待验证和封禁账号不能进入业务区；卖家和管理员按权限管理非公开信息。

第一期只开放本科生，数据模型为后续硕士和博士支持预留扩展空间。

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python 3.11、FastAPI、SQLAlchemy 2.0 async、Alembic、Pydantic v2 |
| 数据库 | PostgreSQL 16、pg_trgm；开发期允许 SQLite |
| 缓存 | Redis 7；开发期 memory 后端 |
| 认证 | JWT access + refresh、argon2、邮箱验证码或一卡通人工审核 |
| 前端 | Vue 3、Vite、TypeScript strict、Element Plus、Pinia、Vue Router |
| 课程采集 | 当前已登录 Edge、专用 Tampermonkey 采集器、版本化 JSON、幂等 CLI 导入 |
| 部署 | Docker Compose：nginx、app、postgres、redis |

## 快速开始

### 后端

Python 依赖只维护在 backend/environment.yml，禁止安装进 conda base。

~~~bash
conda env create -f backend/environment.yml
cd backend
conda run -n aoxiang alembic upgrade head
conda run -n aoxiang python -m app.cli seed-colleges
conda run -n aoxiang uvicorn app.main:app --reload --port 8000
~~~

API 文档：http://127.0.0.1:8000/docs

测试与检查：

~~~bash
cd backend
conda run -n aoxiang ruff check app tests alembic
conda run -n aoxiang ruff format --check app tests alembic
conda run -n aoxiang python -m pytest tests -q
conda run -n aoxiang python ../scripts/smoke_test.py
~~~

冒烟脚本要求后端已在 8000 端口运行。

### 前端

~~~bash
cd frontend
npm install
npm run dev
~~~

浏览器访问 http://localhost:5173。Vite 将 /api 与 /uploads 代理到本地 8000 后端。

构建：

~~~bash
npm test -- --run
npm run typecheck
npm run build
~~~

### 开发环境验证码

开发环境可在没有 SMTP 和 Redis 的情况下联调：

- 验证码由 dev_echo 回显给注册页面。
- 限流使用进程内 memory 后端。
- 生产环境必须禁用 dev_echo，并配置 Redis 和真实邮件通道。

SMTP 发件配置使用 SMTP_FROM：

~~~dotenv
SMTP_HOST=smtp.qq.com
SMTP_PORT=465
SMTP_USER=sender@qq.com
SMTP_PASS=邮箱授权码
SMTP_FROM=翱翔书库 <sender@qq.com>
~~~

学生校园邮箱只作为收件邮箱，不作为项目发件通道。

## Phase 4 课程数据

正式设计见 docs/Phase4课程数据采集与导入设计.md。

- 项目所有者保持 Edge 已登录，由已授权代理安装或更新专用采集器。
- 一次性控制器按本机日期确定当前主学期，选择当前及此前三个连续学期，低频翻页读取课程目录，结束后恢复原标签页。
- 采集器不读取或导出 Cookie，不抓教师、人数、地点、成绩或个人信息。
- 机器契约只有版本化 UTF-8 JSON；workbook 仅供人工查看冲突。
- CLI 的 validate、workbook 和 dry-run 均不写库，只有显式执行 course-import apply 才提交数据库。
- Course、Offering 和 TeachingUnit 按稳定业务键幂等写入；教材由发布售书信息时的统一教材服务收录，教务采集不自动建立 OfferingTextbook。

2026-08-29 已完成真实四学期目录采集与首次本地导入：15,462 个教学班、5,997 门规范课程，catalog SHA-256 为 f610478caa5cda2e1369e70fb6c2cd923d5e7498e2099f815185bd8efb87fab5。旧验收口径下曾执行过一次零变更复跑；现行流程不再重复真实写入，只执行同文件 validate 和只读 dry-run，最终结果为新增、更新、停用、冲突和错误均为 0。原始产物仅保存在 Git 已忽略的本地 inbox。

## 目录

~~~
aoxiang-books/
├── AGENTS.md
├── HANDOFF.md
├── 联调变更台账.md
├── docs/
├── backend/
├── frontend/
├── scripts/course-crawler/
└── deploy/
~~~

- AGENTS.md：唯一事实来源，任何开发前必读。
- HANDOFF.md：当前实现、命令和已知事项。
- 联调变更台账.md：只追加已经落地的开发轮次。
- docs/教务系统抓取笔记.md：参考脚本和页面协议调研。
- docs/Phase4课程数据采集与导入设计.md：正式采集、JSON 与导入契约。

## 路线图

| 阶段 | 内容 | 状态 |
|---|---|---|
| Phase 0 | 项目骨架、环境与 Git | 已完成 |
| Phase 1 | 认证与基础模型 | 已完成；双路径校园成员认证和隐私安全修订已落地 |
| Phase 2 | 商品、搜索与留言 | 已完成；权限、筛选、联系方式和上传加固已落地 |
| Phase 3 | Vue3 前端与联调 | 已完成；本轮接口同步和竞态修复已验证 |
| Phase 4 | Course、Offering、TeachingUnit、Edge 自动采集与幂等导入 | 已完成 2026-08-29 |
| Phase 5 | Docker Compose、HTTPS、备份与压测 | 未开始 |
| Phase 6 | 收藏、举报、对象存储、硕士与博士支持 | 未开始 |

## 工程约定

- 唯一事实来源是 AGENTS.md；接口变化同步后端 schema、前端类型和调用层。
- 后端收口要求 ruff、pytest 和 uvicorn 冒烟；前端要求类型检查与构建。
- 数据库变化必须有 Alembic 迁移。
- 密钥、Cookie、浏览器 profile、用户图片、审核材料和原始采集数据不得提交。
- 代码和文档禁止 emoji。
- Git 远端为 https://github.com/Qinling-Melon-Farmers/aoxiangbookmarket.git，提交格式为“类型: 中文描述”。
