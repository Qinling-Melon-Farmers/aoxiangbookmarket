# 翱翔书库 · 集成变更记录

记录项目每一轮实际开发、联调和验证结果。`CHANGELOG.md` 是根目录固定的追加式工程记录，每轮编程完成并通过验收后更新。

## 维护规则

- 采用追加式记录，不覆盖历史轮次编号。
- 编号格式固定为 `[NNN]`，按时间顺序递增。
- 每条记录至少包含：日期、范围、具体改动、验证结果、遗留问题、下一步。
- 只记录已经实际落地的改动，不记录纯计划项。
- git 提交信息遵循 `类型: 中文描述` 规范（feat / fix / docs / refactor / test / chore）。

## 记录模板

```markdown
## [NNN] YYYY-MM-DD 标题

- 范围：
- 具体改动：
- 验证结果：
- 遗留问题：
- 下一步：
```

---

## [001] 2026-08-28 后端 Phase 1/2：认证主链路 + 出售信息/搜索/留言

- 范围：后端全部（骨架、数据模型、迁移、认证、核心业务、测试、冒烟），架构约定落档 AGENTS.md §0。
- 具体改动：
  - 建立 `backend/app` 分层骨架（core/db/models/schemas/services/api），按 AGENTS.md §0 落实注册表机制：路由与模型自动发现、KV 后端注册表（memory/redis）、验证码投递通道注册表（smtp/dev_echo）；列表接口统一 `Page[T]` 信封与 `PageParamsDep` 分页复用件；业务错误统一 `AppError` → `{"error": {"code", "message"}}`。
  - 10 张表落地：colleges/users/courses/textbooks/course_textbooks/textbook_aliases/listings/listing_images/messages/auth_codes；手写初始迁移 `0001`，PostgreSQL 下自动追加 pg_trgm GIN 索引（SQLite 开发期跳过）。
  - 认证：注册（校验 @mail.nwpu.edu.cn 后缀）→ 验证码（哈希落库、60s/24h 限流、错 5 次作废）→ 激活 → JWT（access+refresh）；管理员人工审核/封禁接口；CLI 工具（seed-colleges 导入 21 个学院、create-admin）。
  - 业务：出售信息发布（教材内联创建去重、课程/学院关联、价格分存储）、详情浏览量、卖家改价/改状态；三入口搜索（课程号/课程名、教材名/ISBN/别名 LIKE 模糊+精确前缀优先、列表组合筛选）；站内留言（商品会话、未读数、已读回执、卖家回复需指定买家）；图片上传（jpg/png/webp ≤5MB，本地 uploads）。
  - 权限：游客可浏览搜索但不可见卖家联系方式；发布/留言需已认证（status=正常）。
  - 开发环境：SQLite（aiosqlite）兜底，验证码 dev_echo 回显，无需 SMTP/PostgreSQL/Redis 即可联调。
- 验证结果：
  - `ruff check app tests` 0 问题；`pytest tests` 19 passed（含迁移回环验证：downgrade base → upgrade head）。
  - autogenerate 校验无漂移（手写迁移与模型一致）。
  - uvicorn 冒烟 `scripts/smoke_test.py` 7 步全过：健康检查→注册验证→发布→模糊搜索（在售计数）→详情/权限→留言未读→卖家回复。
- 遗留问题：
  - SMTP 未配置（等校园邮箱客户端授权码），验证码目前仅 dev_echo 回显；生产发信通道未实测。
  - 模糊搜索基于 LIKE，"高数"→"高等数学"类别称匹配依赖 textbook_aliases 数据（表已建，导入待 Phase 4）；pg_trgm 仅在真实 PostgreSQL 上验证。
  - 院系名单（21 个）为手工整理，需以官方最新本科院系校对；campus 字段未填。
  - slowapi 限流、Alembic 自动迁移入部署流程、图片压缩未做。
  - 前端未开始；CORS 已预留 localhost:5173。
- 下一步：
  - Phase 3 前端脚手架与页面；配置 SMTP 后实测发信；Phase 4 教务课程抓取。

## [002] 2026-08-29 前端 Phase 3：Vue3 脚手架 + 全部核心页面 + 浏览器端到端联调

- 范围：frontend/ 全部（脚手架、API 层、状态管理、8 个页面、2 个复用组件）；顺带修复无，后端零改动。
- 具体改动：
  - 脚手架：Vite 6 + Vue 3.5 + TypeScript(strict) + Element Plus 2.x（全量引入 + zh-cn locale）+ Pinia 3 + Vue Router 4；`.npmrc` 指向 npmmirror 镜像；`npm run dev` 将 `/api` 与 `/uploads` 代理到本地 8000 后端（同源免 CORS，生产由 nginx 承担同样角色）。
  - API 层（`src/api/`）：axios 实例统一注入 Bearer；401 时用 refresh_token 自动续期并重放原请求（并发 401 合并为一次刷新）；后端错误信封统一转 `ApiError{code,message,status}`；`types/api.ts` 与后端 Pydantic Schema 一一对应。
  - 状态：auth store（token 持久化 localStorage、bootstrap 恢复登录态、onAuthLost 联动清 UI）；messages store（头部未读角标）。
  - 页面：注册+邮箱验证两步流程（dev 环境回显 dev_code 便于无 SMTP 联调、60s 重发倒计时）、登录（redirect 回跳）、首页三入口搜索（课程→教材标签→在售列表；教材直搜附在售计数）+最新发布、在售列表（院系筛选/排序/分页）、商品详情（图片画廊、卖家联系方式登录可见、留言弹窗、卖家照片管理块）、发布表单（教材库远程搜索/内联新建二选一、课程关联、价格元↔分转换、自取地点预设+自由输入）、我的发布（表格+编辑弹窗改价/改状态+照片上传弹窗）、留言板（会话列表+会话详情+15s 轮询+未读角标）、个人资料（改联系方式）。
  - 路由守卫：requiresAuth 未登录跳登录并回跳；requiresActive 未认证提示后回首页。
- 验证结果：
  - `vue-tsc --noEmit` 0 错误；`npm run build` 通过（主 chunk ~1.1MB 为 Element Plus 全量引入，校园规模可接受，见遗留）。
  - 浏览器端到端（IAB 实测）：注册（选学院/年级）→ dev_code 激活自动登录 → 发布新教材（内联建教材）→ 详情卖家视角（照片管理入口/联系方式）→ 退出 → 买家登录 → 首页搜"高等数学"（在售计数正确）→ 教材进在售列表 → 详情 → 留言 → 卖家登录（头部未读角标=1）→ 回复（to_user_id 正确）→ 已读回执（API 确认 unread=0）→ 我的发布改价/改状态保存并刷新。后端回归：`ruff check` 0 问题、pytest 19 passed、smoke_test 7 步全过。
  - 端到端中发现并修复两个前端 bug：① auth store bootstrap 用布尔标志导致守卫与 App 同时调用时竞态，整页刷新后已登录用户被踢到登录页（改为缓存进行中的 Promise）；② 未读角标并发刷新旧响应晚到覆盖新结果（加序号只采纳最后一次）。
- 遗留问题：
  - 图片上传未在浏览器端到端（IAB 不支持文件选择器）；接口与类型/大小校验由后端 pytest 覆盖，UI 已就位。
  - Element Plus 全量引入致主 chunk 偏大；后续可换 unplugin-vue-components 按需引入。
  - 课程定向搜索入口 UI 已就绪，但课程/教材关联数据待 Phase 4 教务导入，当前课程搜索为空属预期。
  - 慢轮询（留言 15s、角标 60s）为最简实现，上线前可评估 WebSocket/SSE 必要性（校园规模大概率不需要）。
- 下一步：
  - SMTP 实测（校园邮箱授权码）；Phase 4 教务抓取与课程/教材/别名批量导入；Phase 5 部署（nginx 反代替代 Vite 代理）。

## [003] 2026-08-29 禁 emoji 规范入档与全库清理；项目开源到 GitHub

- 范围：AGENTS.md §10、README、frontend 4 个文件；仓库远端化。
- 具体改动：
  - AGENTS.md §10 新增硬约束：代码与文档内禁止出现 emoji（注释/字符串/页面文案/favicon/状态标记），UI 图标用 Element Plus 图标或 CSS，文档状态用文字。
  - 全库清理既有 emoji：AGENTS/README 路线图状态标记改「已完成/未开始」；README 标题去 emoji；favicon 改为内联 SVG（蓝底「书」字）；头部 logo 与两处图片占位符改文字样式。
  - 仓库推送 GitHub（Qinling-Melon-Farmers/aoxiangbookmarket）：合并远程初始 LICENSE 提交（unrelated histories 保留双方记录），git 全局配置仅对 github.com 走本机 7890 代理，后续 push/pull 直用。
  - README 重写为完整项目说明（西工大定位、功能、技术栈、快速开始、路线图）。
- 验证结果：emoji 扫描脚本全库 0 残留；`npm run build`（含 vue-tsc）通过；推送成功，main 与 origin/main 同步。
- 遗留问题：无（后续提交由 AGENTS.md §10 约束兜底）。
- 下一步：同 [002]。

## [004] 2026-08-29 前端品牌化美化（工大蓝白 + 原创矢量标识）；SMTP 方案修正

- 范围：frontend 视觉层 9 个文件；AGENTS.md §5.2、HANDOFF.md 文档修正。
- 具体改动：
  - 品牌体系：主题色切换为工大蓝白（主色 #005bac、深蓝 #013a6b，覆盖 Element Plus 主色变量）；新增 BrandLogo 组件（原创矢量：摊开的书 + 向右上翱翔的纸飞机 + 虚线航迹，颜色跟随背景；刻意不用校徽，规避商标使用问题）。
  - 首页 hero 重做：全宽蓝渐变（负外边距撑出容器）、楷体「翱翔书库」题字、三架纸飞机水印、白色悬浮搜索卡片。
  - 登录/注册页改为品牌分栏卡片：左侧渐变品牌栏（logo、题字、卖点、西北工业大学落款、水印），右侧表单；窄屏自动隐藏品牌栏。
  - 商品卡片与详情页的图片占位符改为品牌水印；favicon 更新为蓝底矢量标识；页脚改深蓝品牌栏并预留 ICP 备案号位置（HTML 注释占位）。
  - 文档修正：学生邮箱 @mail.nwpu.edu.cn 实测不能开客户端授权码/SMTP 客户端协议（收验证码不受影响），AGENTS §5.2 校园邮箱发件方案标记否决，发件路径改为 QQ 邮箱授权码（开发期）→ 云厂商邮件推送（生产）；HANDOFF 同步。
- 验证结果：`npm run build`（含 vue-tsc）通过；浏览器实测截图检查首页/登录/注册三页视觉效果，品牌元素与配色符合预期，布局无错位。
- 遗留问题：消息页、详情页信息区暂未做深度品牌化（结构为主，观感已统一）；真实校徽如需使用须取得学校授权后放入 assets 替换。
- 下一步：同 [002]（Phase 4 课程数据、QQ 邮箱 SMTP 实测、Phase 5 部署）。

## [005] 2026-08-29 Phase 4 课程目录接入与 Phase 1 至 3 安全加固

- 范围：设计契约、后端模型/迁移/服务/API/CLI、前端认证与管理页面、Edge/Tampermonkey 课程采集器、Windows 一次性控制器、SQLite/PostgreSQL/Redis/前端 CI；在 `feature/phase4-hardening` 完成，未直接修改 `main`。
- 产品与隐私契约：
  - 认证统一为“校园成员认证”，只确认西工大学生资格，不构成实名、姓名、学号或邮箱归属认证；邮箱本地部分不绑定学号，校园邮箱验证码与一卡通人工审核通过后权限相同。
  - 删除 real_name，student_id 保持私密唯一；公开身份使用允许重复的 nickname，省略时由 `secrets` 生成“用户+8 位数字”。待验证账号只进入资料和认证区，封禁账号不能刷新、重验或使用管理员能力；待验证满 30 日安全过期并释放身份标识。
  - 一卡通页固定提示只上传正面照片或电子一卡通截图，材料不长期留存；真实图片校验后重编码去元数据，使用私有目录和独立密钥加密，不做 OCR。通过立即删除全部历史材料，拒绝 7 日、待审 30 日后清理，并保留最小审核审计。
  - 商品交付统一为“买家自取/卖家送达”和 `handoff_location`；公开列表只返回在售商品，联系方式只对卖家、正常管理员或对应商品已有消息的正常参与者解锁。
- 数据与后端：
  - 新增 CourseOffering、TeachingUnit、OfferingTextbook、CourseAlias、CatalogImportRun 和认证审核/材料/管理员审计模型；旧课程迁为 legacy 教学班并保留关系，时间戳统一 UTC，SQLite 强制外键，Alembic 支持 PostgreSQL 异步迁移和安全往返。
  - Course 只保留规范课程号和标准名称；课程别名与教材别名分离。用户发布时选择或内联创建教材，普通课程/教材组合返回 `catalog_relation=false` 和“补充教材”，只有管理员审查关系才显示“教务关联教材”。
  - 搜索补齐学期、年级、价格范围和分页教学班，SQLite 安全转义 LIKE，PostgreSQL 使用 pg_trgm；修复 ISBN/别名、旧 legacy 暴露、首页 course_id 丢失和教材关联聚合问题。
  - 修复封禁绕过、并发唯一冲突、匿名登录时序泄露、可信代理 IP、验证码随机数、生产配置强校验、SMTP 465/587 失败关闭、SQL 参数隐藏和管理员密码命令历史问题。
  - Redis/内存双后端完成注册、登录、发码、审核上传、留言和搜索限流；商品图片流式限额、真实解码重编码、最多 9 张、稳定排序并在事务失败时清理孤儿文件。
- 前端与管理端：
  - 注册页完成邮箱/一卡通分支和校园成员资格说明；新增一卡通上传/状态、管理员审核、课程/教材修订及别名维护页面。
  - 待验证账号可访问资料页但被隔离于业务区；联系方式解锁、非在售可见性、两种交付方式、统一 422 错误和真实未读总数已同步。
  - 消息列表/线程统一分页并支持继续加载；请求序号、latest-wins 和取消/清理机制修复消息轮询与私有材料切换竞态及对象 URL 泄漏。
- Phase 4 实机结果：
  - 专用采集器只翻页读取“全校开课查询”，不访问教学班详情，不解析教材，不采教师、人数、地点、成绩、学号、Cookie 或其他个人数据；一次性 nonce 结束后清除，控制器恢复原标签页且不关闭现有 Edge。
  - 四学期为 2025-2026-1、2025-2026-2、2025-2026-3、2026-2027-1，教学班数依次 5,223、4,729、208、5,302，合计 15,462；规范 Course 5,997，TeachingUnit 0，本批教材新增与 OfferingTextbook 均为 0，`textbook_capture_mode=deferred_to_listing`；库内原有 2 条用户教材和 4 条商品记录保持不变。
  - catalog SHA-256 为 `f610478caa5cda2e1369e70fb6c2cd923d5e7498e2099f815185bd8efb87fab5`；首次 apply 新增 21,459 项。旧验收口径下曾做一次零变更 apply；流程修订后不再重复真实写入，最终同文件 validate 通过，只读 dry-run 为 added/updated/deactivated/conflicts/errors 全 0、unchanged 30,924。
  - 导入前备份 `aoxiang-pre-phase4-20260829-180944.db` 的 SHA-256 为 `2233D6EAB05CB6CD5543C7F233ED24A5D458DFA290C0641D864B2FBB493E2B22`。真实数据库、备份、capture、catalog、workbook、样本和报告全部受忽略规则保护，未进入 Git。
- 验证结果：
  - 本地 `ruff check app tests alembic`、`ruff format --check app tests alembic` 通过；完整 pytest 为 `123 passed, 2 skipped`；全新 SQLite 迁移 `upgrade -> downgrade base -> upgrade head`、外键和 metadata 漂移检查通过。
  - 前端 29 个 Vitest 与 `npm run build` 通过；Element Plus 主 chunk 约 1.1 MB 警告不阻断本轮。
  - API 七步冒烟通过；独立无痕 Edge 实际渲染注册双路径、校园成员资格说明、商品课程/教材/昵称和“补充教材”标识，所有临时 profile、DOM 和测试数据库已清理。
  - 采集器 Node fixture、控制器 PowerShell AST、nonce/DOM 变化/登录失效、协议、事务回滚、别名、图片、限流、权限矩阵和竞态回归通过。
  - [GitHub Actions 33256157760](https://github.com/Qinling-Melon-Farmers/aoxiangbookmarket/actions/runs/33256157760) 中 SQLite、PostgreSQL 16 + Redis 7、前端测试与构建全部成功；PostgreSQL 另验迁移往返、四个 pg_trgm GIN 索引和查询计划。
- 遗留问题：真实 SMTP 投递、Docker Compose 上云、HTTPS、备份恢复演练和压测留到 Phase 5；本次教务页面无可确认开课单位列，因此 TeachingUnit 暂为 0；收藏、举报、对象存储和硕博支持仍属 Phase 6。
- 下一步：进入 Phase 5，先配置真实邮件通道和生产密钥，再完成容器部署、HTTPS、备份恢复与压测；不得重复真实课程 apply，仅在新目录数据到来时执行 validate、dry-run 和一次显式 apply。

## [006] 2026-08-29 GitHub 首页优化与公开路径规范化

- 范围：README、公开工程文档、Git 路径规范、GitHub About 元数据；不修改业务代码、真实数据库、抓取原始数据或项目所有者参考脚本。
- 具体改动：
  - README 重构为 GitHub 项目首页，补齐开发状态、核心能力、隐私与业务边界、可复现快速开始、Phase 4 数据快照、CI 验证范围、路线图、文档导航与许可证入口。
  - 使用隔离临时 SQLite 和虚构演示账号实际渲染首页、游客商品详情及登录后的“我的发布”，逐张确认不含真实学号、邮箱、联系方式、审核材料或教务凭据后，将三张 PNG 纳入 `docs/assets`；临时数据库、上传目录、登录引导页和独立 Edge profile 已全部删除。
  - 将根目录集成记录统一为 `CHANGELOG.md`，将两份 Phase 4 文档改为 `docs/course-crawler-notes.md` 与 `docs/phase-4-course-catalog-design.md`，同步全部引用；删除五个非空目录中的冗余 `.gitkeep`，保留空 `deploy` 目录的占位文件。
  - 在 AGENTS.md 固化公开路径命名规则：跟踪路径使用 ASCII，按文件类型采用约定大写、kebab-case、snake_case、PascalCase 或既有 camelCase，并禁止空格、平台保留名、尾随点/空格、临时后缀和大小写冲突；被忽略的所有者参考脚本保持原名且未修改、未提交。
  - 将管理员 CLI 文档字符串中的旧学号与邮箱示例替换为明显的全零占位学号和演示邮箱，避免公开源码中的示例被误认成个人信息；命令行为不变。
  - GitHub 仓库名保持 `aoxiangbookmarket`，Homepage 在 Phase 5 上线前保持为空；About 描述更新为校园二手教材信息撮合定位，并配置 fastapi、vue3、typescript、postgresql、redis、sqlalchemy、nwpu、campus-marketplace、second-hand-books、textbook-marketplace 共 10 个 Topics。
- 验证结果：
  - README 三张截图分别为 1440×1100、1440×960、1440×900，总计约 339 KiB；Markdown 本地相对链接全部可解析，旧中文路径与截图临时凭据引用均为 0，代码和文档 emoji 扫描为 0。
  - 文件审计确认待提交路径均为 ASCII 且不含空格、Windows 保留名、尾随点/空格、大小写冲突或非 NFC 名；最终只保留 `deploy/.gitkeep`，数据库与原始采集产物继续被忽略。
  - 后端 `ruff check` 与 `ruff format --check` 通过，pytest 为 `123 passed, 2 skipped`；前端 29 个 Vitest、TypeScript 类型检查和生产构建通过。
  - GitHub 元数据通过认证 API 写后回读：仓库描述精确一致、10 个 Topics 精确一致、Homepage 为空，更新过程未改变本地工作树。
- 遗留问题：Element Plus 主 JS chunk 仍约 1.1 MB，按需拆包留到后续；生产站点与 Homepage 等 Phase 5 部署完成后再配置。默认分支 README 需在功能分支评审合并后才会更新，本轮不直接修改 main。
- 下一步：推送 `feature/phase4-hardening` 并等待 GitHub Actions 全绿；评审合并后进入 Phase 5。
