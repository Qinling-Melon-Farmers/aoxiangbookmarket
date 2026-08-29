# 翱翔书库 · 项目约定与规划（AGENTS.md）

> 本文件是全项目的唯一事实来源。任何 AI 助手或新加入的开发者，动手前必须完整阅读。
> 产品决策或接口契约变化时，顺序固定为：先修订本文件，再改设计文档与代码，最后追加 `CHANGELOG.md`。

---

## 0. 架构原则（硬约束）

所有代码遵守模块化、分层、复用与注册表机制。

### 0.1 分层与模块边界

- 依赖方向固定为 api -> services -> models/db；schemas 只定义数据契约；core 只放配置、安全、错误、注册表等横切关注点。
- api 不直接写 SQL、文件或业务规则；CLI 也只解析参数并调用 service。
- schemas 不导入 ORM 模型。ORM 到响应模型的转换在 service 或专用 mapper 中完成。
- 每个业务域采用 services/xxx_service.py + api/xxx.py + schemas/xxx.py；小型只读模块可共用 common schema，但不得绕过 service。
- 数据库查询集中在 services；db 目录只负责引擎、会话、Base 与种子基础设施。

### 0.2 注册表机制

凡有多个可替换实现的能力，一律使用 core/registry.py 的 Registry，禁止在业务代码中散落后端选择 if/else。

| 可插拔点 | 位置 | 实现 |
|---|---|---|
| 路由 | api/__init__.py 自动发现 | 暴露模块级 router 的模块自动挂载 |
| 模型 | models/__init__.py 自动发现 | Alembic 自动纳入模型 |
| KV 后端 | services/kv.py | memory / redis |
| 验证码投递 | services/code_channels.py | smtp / dev_echo |
| 后续文件存储 | 独立 storage service | local / OSS 等，出现第二个实现时接入 Registry |

新增实现的固定步骤：实现接口、注册唯一键、通过 Settings 引用键名。重复注册必须立即报错。

### 0.3 全局复用约定

- 分页：一律使用 api/deps.py 的 PageParamsDep 和 schemas/common.py 的 Page[T]，响应为 {items, total, limit, offset}。
- 错误：业务错误抛 core/errors.py 的 AppError 子类，由 main.py 统一转为 {error: {code, message}}；请求校验错误也必须转成同一信封。
- 配置：一切配置经 core/config.py 的 Settings 注入，业务模块禁止直接读取环境变量。
- 搜索：SQLite LIKE 与 PostgreSQL pg_trgm 的兼容、转义和排序集中在 search_service。
- 上传：先校验真实文件内容、类型和大小，再写私有或公开存储；路由不直接落盘。
- 时间：数据库存 UTC，API 输出带时区的 ISO 8601；前端按本地时区展示。

### 0.4 集成纪律

- 接口变更必须同步后端 schema、frontend/src/types/api.ts、调用层和 `CHANGELOG.md`。
- 数据库结构变化必须有 Alembic 迁移，禁止手改数据库。
- 每轮收口至少通过：ruff check、pytest、uvicorn 主链路冒烟、前端 npm run build。
- 涉及 PostgreSQL 特性的改动必须在真实 PostgreSQL 上补验；SQLite 通过不等于上线可用。
- 大改动先修订本文件。台账只追加已落地事实，不回写历史轮次。

---

## 1. 产品边界与用户链路

翱翔书库面向西北工业大学学生，第一期开放本科生，提供二手教材信息发布、搜索、站内沟通和线下交接。

- 平台不处理付款、不担保交易、不代收配送费。
- 交付方式只有“买家自取”和“卖家送达”，两者都在线下当面完成。
- handoff_location 统一表示交接地点或卖家可送达范围。
- 不提供快递、在线支付、托管、校园门户代登录。

### 1.1 核心链路

~~~
注册账号
  -> 选择校园邮箱验证码或一卡通人工审核完成校园成员认证
  -> 卖家发布教材与交接信息
  -> 买家按课程、教材、学院、年级和价格搜索
  -> 买家发起站内会话
  -> 会话建立后双方可见对方自愿填写的联系方式
  -> 线下自取或送达
  -> 卖家标记已售
~~~

### 1.2 身份字段与隐私

- student_id：必填、全局唯一、私密。仅本人和管理员可见，不出现在商品、搜索、留言或公开用户响应中。
- nickname：公开昵称，不要求唯一。注册时可省略；省略后服务端生成“用户”加 8 位随机数字。
- 不采集 real_name，不把昵称描述成实名认证。
- campus_email：仅校园邮箱认证路径需要，私密且唯一；不向其他用户返回。
- contact：微信、QQ 等可选信息。本人和管理员始终可见；其他正常用户只有在与该卖家就对应商品至少成功交换一条站内消息后才可见。
- grade、student_type、college 属于校园交易筛选资料；公开响应只暴露业务需要的最小字段。

### 1.3 权限矩阵

| 身份 | 权限 |
|---|---|
| 游客 | 浏览、搜索在售信息；看公开昵称；不能看联系方式 |
| 待验证账号 | 继续邮箱验证或查看本人一卡通审核状态；不能登录业务区、留言、发布或看联系方式 |
| 正常学生 | 发布和管理自己的信息、留言；会话建立后查看对应交易对象联系方式 |
| 封禁账号 | 不得登录业务区、刷新令牌、发布、留言或读取私密信息 |
| 正常管理员 | 审核一卡通申请、管理基础数据、下架违规信息；敏感操作留审计信息 |

公开列表与游客详情只展示“在售”商品。“已预留/已售”仅卖家本人、已有会话参与者和管理员可查看；“已下架”仅卖家本人和管理员可查看。不能通过 status 参数绕过。

---

## 2. 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python 3.11 + FastAPI |
| ORM 与迁移 | SQLAlchemy 2.0 async + Alembic |
| 数据契约 | Pydantic v2 + pydantic-settings |
| 数据库 | PostgreSQL 16；开发期允许 SQLite + aiosqlite |
| 搜索 | PostgreSQL pg_trgm + GIN；SQLite 退化为安全转义的 LIKE |
| 缓存 | Redis 7；开发期 memory 后端 |
| 认证 | JWT access + refresh，argon2 密码哈希 |
| 前端 | Vue 3 + Vite + TypeScript strict + Element Plus + Pinia + Vue Router |
| 部署 | Docker Compose：nginx + app + postgres + redis |
| Python 环境 | conda 环境 aoxiang，定义在 backend/environment.yml |

执行 Python 前必须激活 aoxiang 或使用 conda run -n aoxiang。依赖变更只改 environment.yml，再执行 conda env update -f environment.yml --prune；禁止把依赖装进 base。

---

## 3. 目录结构

~~~
aoxiang-books/
├── AGENTS.md
├── HANDOFF.md
├── README.md
├── CHANGELOG.md
├── docs/
│   ├── course-crawler-notes.md
│   └── phase-4-course-catalog-design.md
├── backend/
│   ├── environment.yml
│   ├── alembic/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── api/
│   └── tests/
├── frontend/
├── scripts/
│   ├── course-crawler/
│   └── smoke_test.py
└── deploy/
~~~

---

## 4. 数据模型与身份规则

以下是本轮批准后的目标模型。现有数据库与该契约的差异必须通过新 Alembic 迁移收敛。

### 4.1 账号与认证

| 表 | 关键字段与约束 |
|---|---|
| users | id；student_id 唯一且私密；nickname；student_type；grade；college_id；campus_email 可空且唯一；password_hash；contact；verification_method；role；status；时间戳 |
| auth_codes | campus_email；code_hash；purpose；expires_at；used；error_count；ip；时间戳 |
| verification_requests | user_id；method=campus_card；status；reviewer_id；review_reason；reviewed_at；expires_at；时间戳 |
| verification_materials | request_id；私有加密 storage_key；media_type；size；sha256；时间戳 |

账号规则：

- 邮箱路径验证成功或一卡通人工审核通过后，users.status 才变为“正常”。
- student_id 不用于公开展示，但可供本人登录；邮箱路径的用户也可用 campus_email 登录。
- JWT 只存用户 id、令牌类型和过期信息。每次鉴权、刷新均重新检查用户状态。
- 待验证和封禁用户不能取得新的业务令牌。

### 4.2 学院、开课单位与课程

| 表 | 关键字段与约束 |
|---|---|
| colleges | id；稳定内部 code；官方 name；用于学生所属学院，不承载所有开课单位 |
| catalog_import_runs | id；batch_id；source；schema_version；exported_at；terms；input_sha256；status；stats；记录一次幂等目录导入 |
| teaching_units | id；source；source_code；name；normalized_name；(source, source_code) 唯一 |
| courses | id；course_code 唯一；name；normalized_name；时间戳 |
| course_aliases | id；course_id；alias；source；(course_id, alias) 唯一 |
| course_offerings | id；course_id；teaching_unit_id 可空；source；external_id；lesson_code；term；credit 可空；active；采集批次；时间戳；(source, term, external_id) 唯一 |

语义：

- Course 是跨学期稳定的课程目录项，course_code 使用父课程号，例如把 U14M11003.01 规范为 U14M11003。
- CourseOffering 是某学期的具体教学班或开课记录，保留教务 external_id 和完整 lesson_code，不覆盖历史学期。
- College 是学生归属；TeachingUnit 是教务开课单位。二者不得因名称相似而合并成一个概念。
- 教务开课单位可通过受审查映射关联到学院，但未知单位不得自动创建为学生注册学院。
- “高数、线代、大物”等属于 course_aliases；教材别名只描述具体教材。

### 4.3 教材、商品与沟通

| 表 | 关键字段与约束 |
|---|---|
| textbooks | id；title；normalized_title；isbn 可空；author；publisher；edition；时间戳 |
| textbook_aliases | id；textbook_id；alias；source；(textbook_id, alias) 唯一 |
| offering_textbooks | offering_id；textbook_id；source；联合主键 |
| listings | id；seller_id；textbook_id；course_id 可空；college_id；price_fen；condition；delivery；handoff_location；description；status；views；时间戳 |
| listing_images | id；listing_id；path；sort |
| messages | id；listing_id；from_user_id；to_user_id；content；is_read；时间戳 |

教材去重规则：

- 有合法 ISBN 时优先按规范化 ISBN 去重。
- 无 ISBN 时按规范化 title + edition + author + publisher 的组合判断；不得只按标题合并。
- 同书不同版次分别建行；导入冲突不静默覆盖人工数据。
- Phase 4 教务采集只接入课程目录，不访问教学班详情或自动建立教材关系。教材由用户发布售书信息时通过统一解析服务收录；未经管理员审查的课程与教材组合只标记为补充教材，不写成教务指定关系。

商品枚举：

- condition：全新、九成新、八成新及以下。
- delivery：买家自取、卖家送达。
- status：在售、已预留、已售、已下架。
- handoff_location：买家自取时是交接地点，卖家送达时是可送达范围；不设配送费。

favorites、reports 属于后续阶段，未迁移落地前不得在现状文档中写成已存在。

### 4.4 关键索引

- users：student_id 唯一、campus_email 唯一。
- courses：course_code 唯一；name/normalized_name 的 pg_trgm GIN。
- course_aliases：alias 的 pg_trgm GIN。
- course_offerings：(source, term, external_id) 唯一；(course_id, term)。
- teaching_units：(source, source_code) 唯一。
- textbooks：规范化 ISBN 条件唯一；title/normalized_title 的 pg_trgm GIN。
- listings：(status, created_at)、(textbook_id, status)、(college_id, status)、price_fen。
- messages：(listing_id, from_user_id, to_user_id, created_at)。

---

## 5. 校园成员认证

认证只证明当前使用者具备西工大学生资格，不确认其真实姓名，也不证明填写的学号、昵称与校园邮箱属于同一自然人。校园邮箱账号可按学校规则自行选择，因此邮箱本地部分不得绑定或推断学号；邮箱验证码与一卡通人工审核通过后的业务权限完全相同。学校邮箱注册规则见 https://it.nwpu.edu.cn/npumailhelp/yxzc.htm 。平台不接入教务或翱翔门户密码。

### 5.1 共同注册字段

- student_id：必填，6 至 15 位数字，全局唯一，仅本人和管理员可见。
- nickname：可选；省略时由服务端生成。
- student_type：MVP 固定本科。
- grade、college_id、password：必填。
- verification_method：email 或 campus_card；campus_email 仅是邮箱字段名，不是枚举值。

重复 student_id 的待验证账号也受唯一约束；需要提供安全的重新验证或管理员处理路径，禁止泄露该学号是否属于具体个人。

### 5.2 校园邮箱验证码

- 仅该路径要求 campus_email，后缀白名单默认 @mail.nwpu.edu.cn。
- 验证码 6 位，10 分钟有效；同邮箱 60 秒内最多 1 次，24 小时最多 10 次；连续错误 5 次使该码失效。
- 验证码只存带服务端密钥的哈希，成功后立即作废。
- 开发环境可启用 dev_echo；生产环境绝不回显验证码。

SMTP 配置名固定如下：

~~~
SMTP_HOST=smtp.qq.com
SMTP_PORT=465
SMTP_USER=sender@qq.com
SMTP_PASS=邮箱授权码
SMTP_FROM=翱翔书库 <sender@qq.com>
~~~

- 学生邮箱只作为收件邮箱，不作为项目发件通道。
- 开发期可使用 QQ 邮箱授权码；生产使用已验证域名的合规邮件服务，并配置 SPF/DKIM。
- 不在本文固定第三方免费额度。
- 发送失败记录不含验证码的日志；用户可按限流规则重发。

### 5.3 一卡通人工审核

- 该路径不要求任何邮箱，也不要求 real_name。
- 当前不提供密码找回；一卡通路径除非后续绑定并验证校园邮箱，不得提供邮件找回能力。
- 用户上传一卡通图片后生成待审核 verification_request；图片存私有目录，不挂到 /uploads，不使用原文件名。
- 只做文件类型、真实图片内容、大小和安全校验；不做 OCR，不提取或另存证件号。
- 只有正常管理员和申请人本人可按最小字段查看申请状态；原图仅正常管理员在审核页按需访问。
- 审核通过：立即删除原图，只长期保留审核状态、审核时间、审核管理员和理由。
- 审核拒绝：原图保留 7 日用于申诉，随后删除；长期只保留审核元数据。
- 待审核满 30 日：申请过期并删除原图。
- 清理逻辑必须可重复执行，文件不存在时也能安全收口；测试覆盖数据库状态与文件删除。
- 日志、错误响应和台账不得出现 student_id、证件图片路径或证件内容。

### 5.4 认证安全红线

- 密码使用 argon2；密钥只放 .env；生产环境拒绝默认 SECRET_KEY。
- 日志严禁打印密码、验证码、JWT、SMTP 授权码、student_id、一卡通内容。
- 生产强制 HTTPS。
- 不保存门户 Cookie、统一身份认证凭据或浏览器密码。

---

## 6. 搜索与联系方式

### 6.1 搜索入口

1. 课程定向：GET /api/v1/courses?q=，匹配课程号、课程名和 course_aliases，返回课程及关联教材，并可展示最近开课学期。
2. 教材直搜：GET /api/v1/search/textbooks?q=，匹配标题、ISBN、textbook_aliases，附在售数量。
3. 商品筛选：GET /api/v1/listings，支持 textbook_id、course_id、college_id、grade、min_price_fen、max_price_fen、sort。

规则：

- 所有列表使用 limit/offset 与 Page[T]。
- PostgreSQL 使用 pg_trgm 相似度结合精确、前缀、包含命中排序；SQLite 使用确定性的 LIKE 退化方案。
- “高数”通过课程别名命中课程，再展示该课程关联教材；不得把课程俗称批量复制到每一本教材。
- 查询参数中的 %、_、反斜杠必须安全转义。
- 排序增加稳定的 id 次序，避免翻页重复或漏项。
- 搜索、登录、发码接口接入可测试的限流。

### 6.2 联系方式解锁

- 商品列表和首次详情响应不向其他用户返回 contact。
- 正常用户成功发送或收到该 listing 下的一条消息后，双方就该商品形成会话关系；此后详情和会话接口可返回对方 contact。
- 卖家本人和管理员按权限可查看；游客、待验证用户、封禁用户不能查看。
- 不能仅凭登录状态、任意 peer_id 或其他商品的会话解锁联系方式。

---

## 7. Phase 4 课程数据采集与导入

正式契约见 `docs/phase-4-course-catalog-design.md`；本节是不可违背的上位约束。

### 7.1 数据来源与范围

- 数据来自项目所有者本人登录后的教务系统“全校开课查询”。
- 项目所有者已显式授权代理操作当前已登录的 Edge；一次性控制器自动安装或更新专用 Tampermonkey 采集器、选择四个学期、低频翻页、下载结果并恢复原标签页。
- 控制器不关闭浏览器、不复制 profile、不读取或导出 Cookie；采集器通过一次性 URL fragment nonce 触发，完成后清除，普通打开教务页面不会自动运行。
- 网络请求或翻页间隔不少于 2 秒；失败采用有上限退避，禁止并发扫接口。
- 只采集课程目录所需字段：教务教学班 id、完整教学班代码、父课程号、课程名、学分、学期、开课单位代码与名称。
- 不采集成绩、GPA、排名、学号、姓名、教师名单、选课人数、课表地点、评价或任何个人信息。
- 不登录代办，不把 Cookie、localStorage、会话文件、截图或凭据提交入库。

根目录《翱翔教务功能加强》脚本仅作接口与 DOM 选择器参考，不作为项目运行代码，不整份提交或改造成采集器。

### 7.2 交换格式

- 机器导入只接受 UTF-8 JSON；Excel 仅可作为人工查看导出，不能成为第二套导入契约。
- 顶层必须含 schema_version、source、exported_at、terms、records。
- 每条 record 至少含 external_id、lesson_code、course_code、course_name、term；credit、teaching_unit_code、teaching_unit_name 可空。教务采集器固定输出空 textbooks，且不会为这一有意缺省逐条制造 warning。
- aoxiang-catalog-v1 仍保留可选 textbooks，供后续管理员审查数据使用；不得把用户发布的补充教材自动提升为教务指定教材。
- course_code 是规范化父课程号；lesson_code 保留完整教学班代码。
- 原始采集产物放 scripts/course-crawler/data/ 并被 gitignore；仓库只保留脱敏测试 fixture 和人工审查后的映射/别名种子。
- schema_version 不支持时导入器立即失败，不做猜测兼容。

### 7.3 导入行为

- CLI 提供 validate、workbook、dry-run 和 apply；CLI 只调用独立 course_import_service。workbook 只用于人工查看和修订，不形成第二套机器导入契约。
- 整批输入先完成 schema、重复项、学期和字段校验，再开启数据库事务。
- Course 按 course_code 幂等 upsert；Offering 按 (source, term, external_id) 幂等 upsert；TeachingUnit 按 (source, source_code) upsert。
- 同一文件重复导入不增加行；中途失败整批回滚。
- 未知开课单位可进入 teaching_units，但不得自动进入 colleges。
- 快照中缺失的历史 Offering 不删除；只对本批覆盖学期中已存在但本次缺失的记录标记 active=false，且 dry-run 必须显示数量。
- 人工数据优先于抓取数据；字段冲突进入报告，不静默覆盖人工教材或别名。
- 输出新增、更新、未变、停用、跳过、冲突和错误统计；不得在报告中包含凭据或个人信息。
- 写入幂等性由脱敏 fixture 在 SQLite 和 PostgreSQL 中覆盖重复 apply；真实目录完成首次 apply 后，只用同一文件执行 validate 和 dry-run 核对零差异，不得为了证明幂等性再次执行真实 apply。

### 7.4 教材与别名

- Phase 4 采集器不请求 /student/for-std-lessons/info/{id}，不解析教材，汇总固定标记 textbook_capture_mode=deferred_to_listing。
- 用户发布商品时可以选择已有教材或内联创建教材；内联创建与管理员修订共用统一规范化服务，同名不同版次不合并。
- 用户选择课程与教材只形成商品的补充教材语义，响应 catalog_relation=false；只有管理员审查的数据才可写入 OfferingTextbook 并返回教务关联语义。
- 课程别名和教材别名由正常管理员人工维护并写入 AdminAudit；可额外以仓库内版本化种子复用，但不得从课程名自动生成。
- 教材导入使用统一规范化与歧义报告；无法可靠消歧时不得静默选择或覆盖人工数据。

### 7.5 Phase 4 验收

- 脱敏 DOM/JSON fixture 覆盖课程表解析、分页、异常页面、重复项和字段缺失；不再维护教材详情解析 fixture。
- SQLite 测试覆盖 validate、dry-run、首次导入、重复导入、更新、停用、冲突和整批回滚。
- PostgreSQL 覆盖迁移、约束、pg_trgm、重复导入和查询计划冒烟。
- 实机由代理操作所有者当前已登录的 Edge 完成一次低频四学期采集；自动核对数量、随机样本、学院映射和无个人字段，登录失效或风控出现时停止并报告。
- 导入后浏览器验证课程号和课程名搜索、发布页内联教材创建、补充教材标识及商品筛选主链路。

---

## 8. 性能与安全基线

- FastAPI 和 SQLAlchemy 全异步；生产 uvicorn worker 数按 CPU 与连接池容量设置。
- PostgreSQL 连接池从单机约 10 起步，以压测调整。
- Redis 保存验证码窗口、登录/搜索限流和低频数据缓存；生产不能使用进程内限流。
- 图片限制真实格式与大小，重新编码压缩后公开；一卡通证据始终私有且不做公开静态挂载。
- Nginx 负责 gzip、静态资源、/api 与 /uploads 反代；敏感审核文件不经 Nginx 静态目录。
- 上线前用 locust 覆盖搜索、列表和详情，基线写入 docs。
- 应用日志输出结构化 JSON 到 stdout，严禁敏感字段。

---

## 9. 部署方案

- 目标为 2C4G 起步的云服务器、备案域名和 HTTPS。
- deploy/docker-compose.yml 包含 nginx、app、postgres 16、redis 7。
- 生产 .env 只存在服务器，SECRET_KEY、数据库密码和 SMTP_PASS 使用强随机值或授权码。
- 启动顺序为迁移成功后再启动应用；迁移失败不得继续提供旧 schema 服务。
- 每日 pg_dump，备份加密并定期做恢复演练。
- 发布采用拉取已审核提交后 docker compose up -d --build；不追求复杂零停机。

---

## 10. 开发规范

### 10.1 禁止 emoji

代码与文档内一律不出现 emoji，包括注释、字符串、页面文案、favicon 和状态标记。UI 图标使用 @element-plus/icons-vue、项目 SVG 或 CSS；文档状态写“已完成、进行中、未开始”。

### 10.2 Python 与前端

- Python 注释和项目文档用中文，标识符用英文，类型标注尽量完整。
- 提交前运行 ruff check 与 ruff format --check；格式化不得覆盖用户无关改动。
- 路由统一挂 /api/v1，响应模型显式声明。
- 前端依赖方向为 src/api -> src/stores -> src/views/components。
- frontend/src/types/api.ts 与后端 schema 同步。
- 价格只以 price_fen 传输和存储，前端只在 utils/format.ts 做分与元转换。
- API 错误统一经过 api/client.ts 的 ApiError；视图禁止自行创建 axios 实例。
- 开发期由 Vite 代理 /api 与 /uploads，生产由 Nginx 代理。

### 10.3 Git

- 仓库默认分支 main，远端 origin 为 https://github.com/Qinling-Melon-Farmers/aoxiangbookmarket.git。
- 功能开发使用 feature/xxx 分支；提交格式为“类型: 中文描述”，类型限 feat、fix、docs、refactor、test、chore。
- 禁止提交 .env、凭据、Cookie、浏览器 profile、数据库、上传用户图片、审核图片、原始采集数据、个人信息、node_modules、dist、缓存目录。
- 工作区可能含项目所有者未跟踪的参考文件，不得擅自删除、改写或提交。
- Git 跟踪路径统一使用 ASCII：根级工程元文档使用约定大写名（如 `README.md`、`CHANGELOG.md`），`docs`、脚本和 Schema 使用小写 kebab-case，Python 使用 snake_case，Vue SFC 使用 PascalCase，TypeScript 模块沿用项目既有 camelCase。
- 文件名禁止空格、平台保留名、尾随点或空格、临时后缀以及仅大小写不同的路径；工具约定的双扩展名（如 `.user.js`、`.d.ts`、`.py.mako`）保留。未跟踪且已忽略的所有者参考文件不受远端路径规范影响。

### 10.4 常用命令

后端在 backend/ 下执行：

~~~
conda run -n aoxiang alembic upgrade head
conda run -n aoxiang uvicorn app.main:app --reload --port 8000
conda run -n aoxiang ruff check app tests alembic
conda run -n aoxiang ruff format --check app tests alembic
conda run -n aoxiang python -m pytest tests -q
conda run -n aoxiang python ../scripts/smoke_test.py
~~~

前端在 frontend/ 下执行：

~~~
npm install
npm run dev
npm run typecheck
npm test -- --run
npm run build
~~~

---

## 11. 路线图与当前状态

| 阶段 | 内容 | 状态 |
|---|---|---|
| Phase 0 | 项目骨架、环境、Git | 已完成 2026-08-28 |
| Phase 1 | 认证与基础模型 | 已完成；2026-08-29 完成校园邮箱/一卡通双路径与隐私安全修订 |
| Phase 2 | 商品、搜索、留言 | 已完成；2026-08-29 完成权限、筛选、联系方式与上传加固 |
| Phase 3 | Vue3 前端与联调 | 已完成；2026-08-29 完成本轮接口同步与竞态修复 |
| Phase 4 | Course + Offering + TeachingUnit、自动化采集、校验与幂等导入 | 已完成 2026-08-29 |
| Phase 5 | Docker Compose、HTTPS、备份、生产配置与压测 | 未开始 |
| Phase 6 | 收藏、举报、对象存储、硕士/博士支持 | 未开始 |

交接现状见 `HANDOFF.md`；已经实际落地的每轮变更见 `CHANGELOG.md`。
