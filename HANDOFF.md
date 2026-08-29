# HANDOFF · 交接文档

> 快照日期：2026-08-29。
> AGENTS.md 是唯一事实来源；本文件只记录当前基线、正在实施的批准改造和操作入口。

## 1. 当前状态

最后一个完整验证基线为：

- 后端 Phase 1/2 已有认证、商品、搜索、留言和管理基础接口。
- 后端基线为 19 个 pytest、ruff 和冒烟通过。
- 前端 Phase 3 已有 8 个页面，注册、邮箱验证、发布、搜索、留言和我的发布主链路曾完成浏览器联调。
- 联调变更台账当前历史记录到 [004]；本轮完成后由主代理追加新轮次。

当前工作区正在实施一轮跨 Phase 1 至 Phase 4 的兼容修订，不能把上述基线测试数等同于本轮完成状态。主要目标：

- 校园邮箱验证码和一卡通人工审核二选一。
- student_id 私密唯一，公开字段改为 nickname。
- 审核材料独立私有存储和定时清理。
- Course、CourseOffering、TeachingUnit、OfferingTextbook。
- 两种线下交付：买家自取、卖家送达。
- 联系方式只在对应商品会话建立后解锁。
- 账号封禁、刷新令牌、非在售商品、上传和统一错误等前期漏洞修复。
- Edge 自动化四学期采集、workbook 审查、JSON 幂等导入。

工作区可能处于迁移和接口尚未全部同步的中间状态。接手者先查看 git status 和主代理最新验证结果，不要根据旧接口表继续开发。

## 2. 必读顺序

1. AGENTS.md：产品、权限、数据模型和工程硬约束。
2. docs/Phase4课程数据采集与导入设计.md：正式采集、JSON、workbook 和导入规格。
3. docs/教务系统抓取笔记.md：参考脚本及页面协议来源。
4. 联调变更台账.md：已经落地的历史轮次，只追加不回改。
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

只有 apply 写库；dry-run 为零写入预演。同一文件第二次 apply 必须零新增、零更新、零停用。

2026-08-29 已由代理完成真实四学期目录采集和本地 SQLite 导入：

- 学期与教学班数：2025-2026-1 为 5,223，2025-2026-2 为 4,729，2025-2026-3 为 208，2026-2027-1 为 5,302，合计 15,462。
- 规范 Course 5,997 条，CourseOffering 15,462 条，CatalogImportRun 1 条。
- 页面课程表没有可确认的开课单位列，TeachingUnit 为 0；学分字段完整，字段白名单抽样未发现个人字段。
- 教材采集模式为 deferred_to_listing，教材与 OfferingTextbook 均为 0，不访问详情页。
- catalog SHA-256：f610478caa5cda2e1369e70fb6c2cd923d5e7498e2099f815185bd8efb87fab5。
- 首次 apply 新增 21,459 项；第二次 apply 的 added、updated、deactivated、conflicts、errors 均为 0。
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
| Lint | conda run -n aoxiang ruff check app tests alembic/versions |
| 格式检查 | conda run -n aoxiang ruff format --check app tests alembic/versions |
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

## 6. 本轮验证清单

本轮不能沿用旧的“19 passed”直接收口。完成前逐项验证：

### 6.1 后端

- 新 Alembic 迁移从现有 head 升级并与 metadata 无漂移。
- SQLite 开启外键；真实 PostgreSQL 完成迁移和 pg_trgm 验证。
- 邮箱和一卡通两条注册路径。
- 昵称生成、学号私密、待验证和封禁状态。
- 一卡通通过、拒绝 7 日和待审 30 日材料清理。
- 联系方式对应商品会话解锁，列表始终隐藏。
- 非在售商品可见性与禁止新会话规则。
- 两种线下 delivery 与 handoff_location。
- 图片真实内容、大小、数量、排序和失败清理。
- 422 与业务错误统一信封。
- 课程别名、Offering 教材关联和组合筛选。
- Phase 4 validate、workbook、dry-run、apply、重复导入和整批回滚。

### 6.2 前端

- 注册页支持邮箱和一卡通路径。
- 不显示 real_name；student_id 只在本人资料和管理员最小必要响应中展示，不进入公开或交易页面。
- 商品表单使用买家自取/卖家送达，字段文案随方式变化。
- 首次详情隐藏 contact，消息建立后刷新显示。
- 课程搜索保留 course_id 上下文。
- 管理员审核状态和材料访问符合权限。
- npm run typecheck 和 npm run build。

### 6.3 实机

- QQ 或生产邮件通道真实投递。
- 普通商品图片上传。
- Edge 四学期采集完成、nonce 清除、原标签恢复、产物无个人字段。
- 同一 capture JSON 应用两次，第二次零变更。
- 浏览器走通注册、审核或验证、发布、搜索、留言、联系方式解锁和状态修改。

## 7. 已知边界

- PostgreSQL、Redis、SMTP 和部署仍需真实环境集成测试。
- 学院种子需按当前官方组织名称持续校对；TeachingUnit 未映射时不自动成为注册学院。
- Element Plus 当前全量引入，主 chunk 较大，暂不阻断校园规模 MVP。
- 收藏、举报、对象存储、硕士和博士支持属于 Phase 6。
- 管理端网页能力以本轮最终代码和 OpenAPI 为准，不再沿用旧“接口已全部就绪”的说法。

## 8. Git 与文件边界

- 当前开发分支 feature/phase4-hardening，远端 origin：
  https://github.com/Qinling-Melon-Farmers/aoxiangbookmarket.git
- 提交格式：“类型: 中文描述”。
- 禁止提交 .env、数据库、Cookie、Edge profile、审核材料、用户图片、原始 capture、workbook、HAR、HTML 和个人信息。
- 根目录《翱翔教务功能加强》是项目所有者未跟踪参考文件，不修改、不删除、不提交。
- 每轮完成后先验证，再同步 AGENTS/README/HANDOFF，最后由主代理向台账追加一条新记录。
