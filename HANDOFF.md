# HANDOFF · 交接文档

> 快照日期：2026-08-29。
> AGENTS.md 是唯一事实来源；本文件记录 Phase 4 收口后的当前基线和操作入口。

## 1. 当前状态

`feature/phase4-hardening` 已完成跨 Phase 1 至 Phase 4 的兼容修订；未直接修改 `main`。当前基线：

- 校园邮箱验证码和一卡通人工审核二选一，只认证校园成员资格；student_id 私密，公开身份使用 nickname。
- 一卡通材料经过真实图片校验、重编码、私有加密和留存清理；审核通过立即删除材料。
- Course、CourseOffering、TeachingUnit、OfferingTextbook、课程/教材别名和 CatalogImportRun 已落地并完成迁移往返验证。
- 商品权限、联系方式解锁、两种线下交付、消息分页与竞态、上传安全、统一错误和六类限流已完成加固。
- Edge 自动化已采集四学期课程目录并完成首次导入；教材按批准范围延后到用户发布售书时收录。
- 本地后端为 `123 passed, 2 skipped`，Ruff 检查和格式检查通过；前端 29 个 Vitest 与生产构建通过。
- SQLite API 七步冒烟和独立 Edge 渲染冒烟通过；[GitHub Actions 33256157760](https://github.com/Qinling-Melon-Farmers/aoxiangbookmarket/actions/runs/33256157760) 的 SQLite、PostgreSQL 16 + Redis 7、前端三项任务全部通过。
- `CHANGELOG.md` 已追加 [006]；真实 SMTP 投递和 Phase 5 部署仍未执行。

## 2. 必读顺序

1. AGENTS.md：产品、权限、数据模型和工程硬约束。
2. `docs/phase-4-course-catalog-design.md`：正式采集、JSON、workbook 和导入规格。
3. `docs/course-crawler-notes.md`：参考脚本及页面协议来源。
4. `CHANGELOG.md`：已经落地的历史轮次，只追加不回改。
5. frontend/README.md：前端启动和目录约定。

## 3. 已批准的产品契约

### 3.1 账号与认证

- student_id 必填、唯一、私密，只对本人和管理员返回。
- nickname 可选且公开；省略时服务端生成“用户”加 8 位随机数字。
- 不采集 real_name，不使用“实名认证”表述。
- 校园成员认证只确认学生资格，不确认姓名、学号或邮箱之间的归属；校园邮箱本地部分不得绑定学号，邮箱和一卡通路径通过后权限相同。
- 校园邮箱路径要求 @mail.nwpu.edu.cn 邮箱和验证码。
- 一卡通路径不要求邮箱或 real_name，上传后由管理员审核。
- 当前不提供密码找回；一卡通路径只有后续绑定并验证校园邮箱后，才可增加邮件找回能力。
- 待验证和封禁账号不能进入业务区或刷新令牌。

一卡通材料：

- verification_requests 保存审核状态和元数据。
- verification_materials 保存私有加密 storage_key、类型、大小和摘要。
- 不挂到 /uploads，不做 OCR，不保留证件号。
- 审核通过立即删除原图。
- 审核拒绝后保留 7 日删除。
- 待审核满 30 日过期并删除。
- 长期只保留状态、时间、管理员和理由。

### 3.2 商品与联系方式

- delivery 只有“买家自取”和“卖家送达”。
- handoff_location 表示交接地点或卖家可送达范围。
- 不提供快递、配送费、在线支付或资金托管。
- 公开列表只展示在售商品。
- 商品列表不返回卖家 contact。
- 正常用户在对应商品下成功发送或收到至少一条消息后，双方才可查看对方 contact。
- 其他商品的会话、任意 peer_id 或仅登录状态不能解锁联系方式。

### 3.3 课程目录

- Course 只保存跨学期稳定的课程号和名称。
- CourseOffering 保存 source、term、external_id、完整教学班代码、学分、开课单位、active 和采集批次。
- TeachingUnit 是开课单位，与学生所属 College 分开。
- OfferingTextbook 保存教学班级教材关系，不恢复旧 course_textbooks 目录级关系。
- “高数、线代、大物”属于 CourseAlias；TextbookAlias 只描述具体教材。

## 4. Phase 4 操作边界

项目所有者已授权代理操作当前已登录的 Edge：

- 一次性控制器自动安装或更新专用 Tampermonkey 采集器。
- 通过一次性 URL fragment nonce 启动，普通打开教务页不自动采集。
- 按本机日期推导当前主学期，验证其存在于下拉框后选择当前及此前三个连续学期，只翻页读取课程目录。
- 每次学期切换、页容量切换或翻页间隔 2 至 3 秒，单标签页执行。
- 下载完成后清除 nonce 并恢复原标签页，不关闭浏览器。
- 不读取或导出 Cookie、profile、localStorage 或门户凭据。

允许采集课程号、教学班 id、学期、课程名、学分和开课单位。采集器不访问教学班详情，教材由用户发布售书信息时收录；教师、人数、地点、成绩、排名、学号和姓名禁止进入产物。

机器导入只有版本化 JSON。workbook 仅供人工查看与修订，不是第二套导入格式。

当前已实现的 CLI（先把采集协议显式转换为机器导入协议）：

~~~
conda run -n aoxiang python -m app.cli course-import convert <capture.json> <catalog.json>
conda run -n aoxiang python -m app.cli course-import validate <catalog.json>
conda run -n aoxiang python -m app.cli course-import workbook <catalog.json> --output <review.xlsx>
conda run -n aoxiang python -m app.cli course-import dry-run <catalog.json> [--teaching-unit-map <map.json>]
conda run -n aoxiang python -m app.cli course-import apply <catalog.json> [--teaching-unit-map <map.json>]
~~~

只有 apply 写库；dry-run 为零写入预演。真实目录完成首次 apply 后只再执行 validate 和 dry-run 核对零差异；重复 apply 只在脱敏 fixture 和隔离测试库中验证，不再为证明幂等性重复真实写入。

2026-08-29 已由代理完成真实四学期目录采集和本地 SQLite 导入：

- 学期与教学班数：2025-2026-1 为 5,223，2025-2026-2 为 4,729，2025-2026-3 为 208，2026-2027-1 为 5,302，合计 15,462。
- 规范 Course 5,997 条，CourseOffering 15,462 条，CatalogImportRun 1 条。
- 页面课程表没有可确认的开课单位列，TeachingUnit 为 0；学分字段完整，字段白名单抽样未发现个人字段。
- 教材采集模式为 deferred_to_listing，本批新增教材和 OfferingTextbook 均为 0，不访问详情页；库内原有 2 条用户教材和 4 条商品记录保持不变。
- catalog SHA-256：f610478caa5cda2e1369e70fb6c2cd923d5e7498e2099f815185bd8efb87fab5。
- 首次 apply 新增 21,459 项；旧验收口径下曾执行过一次零变更 apply。流程修订后未再次写入，最终同文件 validate 通过，只读 dry-run 的 added、updated、deactivated、conflicts、errors 均为 0，unchanged 为 30,924。
- 当前本地库为 backend/aoxiang.db；导入前备份为 backend/aoxiang-pre-phase4-20260829-180944.db，备份 SHA-256 为 2233D6EAB05CB6CD5543C7F233ED24A5D458DFA290C0641D864B2FBB493E2B22。两者均被 Git 忽略，不得提交。
- 原始 JSON、catalog、workbook、样本和报告只在已忽略的 scripts/course-crawler/data/inbox/，不得提交。

## 5. 环境与命令

### 5.1 后端

工作目录：F:\aoxiang-books\backend

| 用途 | 命令 |
|---|---|
| 创建环境 | conda env create -f environment.yml |
| 同步环境 | conda env update -f environment.yml --prune |
| 数据库迁移 | conda run -n aoxiang alembic upgrade head |
| 院系种子 | conda run -n aoxiang python -m app.cli seed-colleges |
| 启动 | conda run -n aoxiang uvicorn app.main:app --reload --port 8000 |
| 测试 | conda run -n aoxiang python -m pytest tests -q |
| Lint | conda run -n aoxiang ruff check app tests alembic |
| 格式检查 | conda run -n aoxiang ruff format --check app tests alembic |
| 冒烟 | 服务启动后运行 conda run -n aoxiang python ../scripts/smoke_test.py |

依赖只改 environment.yml，不直接用 pip 修改环境。

### 5.2 前端

工作目录：F:\aoxiang-books\frontend

| 用途 | 命令 |
|---|---|
| 安装依赖 | npm install |
| 启动 | npm run dev |
| 类型检查 | npm run typecheck |
| 测试 | npm test -- --run |
| 构建 | npm run build |

开发入口：http://localhost:5173。Vite 代理 /api 和 /uploads 到本地 8000。

### 5.3 SMTP

学生校园邮箱只用于接收验证码，不作为发件通道。开发期可使用 QQ 邮箱授权码，生产使用已验证域名的邮件服务。

配置名固定为：

~~~dotenv
SMTP_HOST=smtp.qq.com
SMTP_PORT=465
SMTP_USER=sender@qq.com
SMTP_PASS=邮箱授权码
SMTP_FROM=翱翔书库 <sender@qq.com>
~~~

开发环境允许 dev_echo；生产必须禁用回显。

## 6. 本轮验证结果

### 6.1 后端与迁移

- `ruff check app tests alembic` 与 `ruff format --check app tests alembic` 通过。
- 本地完整 pytest：`123 passed, 2 skipped`；跳过项为本机缺少外部服务时的 PostgreSQL/Redis 专项，已在 CI 真服务中执行。
- 全新 SQLite 完成 `upgrade -> downgrade base -> upgrade head`，外键和 `alembic check` 通过。
- API 七步冒烟通过：健康检查、邮箱注册验证、发布、模糊搜索、详情权限、留言未读和卖家回复。
- PostgreSQL 16 完成迁移往返、四个 pg_trgm GIN 索引和查询计划检查；Redis 7 完成验证码及六类限流测试。

### 6.2 前端与浏览器

- 前端 29 个 Vitest 通过，`npm run build` 通过。
- 独立无痕 Edge 实际渲染注册页，确认校园邮箱、一卡通路径和校园成员资格说明。
- 商品详情实际渲染课程号、教材、卖家昵称及“补充教材”标识；冒烟使用的临时数据库、DOM 输出和独立 profile 已删除。
- 采集控制器完成现有 Edge 窗口识别、一次性 nonce、下载完成识别和原标签恢复；未读取 Cookie、未关闭浏览器。

### 6.3 Phase 4 与交付边界

- 真实 capture 与 catalog 均通过严格契约校验；四学期合计 15,462 条，未含教材或个人字段。
- 首次导入后最终仅执行只读 validate/dry-run：零新增、零更新、零停用、零冲突、零错误；没有重新采集或再次执行真实 apply。
- 采集器 Node 离线 fixture、控制器 PowerShell AST、忽略规则、emoji、密钥/原始数据和提交边界扫描均通过。
- 代码基线的远端 CI 见 [GitHub Actions 33256157760](https://github.com/Qinling-Melon-Farmers/aoxiangbookmarket/actions/runs/33256157760)，三项任务全部成功。

## 7. 已知边界

- SMTP 真实投递、Docker Compose 上云、HTTPS、备份恢复演练和 locust 压测属于 Phase 5，仍需真实环境执行。
- 学院种子需按当前官方组织名称持续校对；TeachingUnit 未映射时不自动成为注册学院。
- Element Plus 当前全量引入，主 chunk 较大，暂不阻断校园规模 MVP。
- 普通商品图片的格式、数量、排序和失败清理已有后端回归；本轮未再用浏览器文件选择器做人工上传。
- 收藏、举报、对象存储、硕士和博士支持属于 Phase 6。
- 本次真实课程表没有可确认的开课单位列，因此 TeachingUnit 为 0；后续只有在页面出现可信字段或提供显式映射时才补录。

## 8. Git 与文件边界

- 当前开发分支 feature/phase4-hardening，远端 origin：
  https://github.com/Qinling-Melon-Farmers/aoxiangbookmarket.git
- 提交格式：“类型: 中文描述”。
- 禁止提交 .env、数据库、Cookie、Edge profile、审核材料、用户图片、原始 capture、workbook、HAR、HTML 和个人信息。
- 根目录《翱翔教务功能加强》是项目所有者未跟踪参考文件，不修改、不删除、不提交。
- 每轮完成后先验证，再同步 AGENTS/README/HANDOFF，最后由主代理向台账追加新记录；本轮记录为 [005]。
