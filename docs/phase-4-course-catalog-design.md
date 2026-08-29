# Phase 4 课程数据采集与导入设计

> 状态：已完成，2026-08-29 通过本地与远端验收。
> 上位约束：AGENTS.md。本文与上位约束冲突时，必须先修订 AGENTS.md。

## 1. 交付目标

Phase 4 交付：

1. 代理操作项目所有者当前已登录的 Edge，自动安装或更新专用 Tampermonkey 采集器。
2. 采集器通过一次性 URL fragment nonce 启动，按本机日期推导当前主学期并确认其存在于页面下拉框，随后低频翻页读取当前及此前三个连续学期的课程目录。
3. 输出版本化 UTF-8 JSON，字段覆盖 Course、CourseOffering 和 TeachingUnit；不请求教学班详情或采集教材。
4. CLI 完成 convert、validate、workbook、dry-run 和显式 apply，单事务幂等写入。
5. 导入后支持课程号、课程名和课程别名搜索；教材由用户发布售书信息时收录，并明确区分教务关联与补充教材。

本阶段不做：

- 不接收、复制、导出或保存门户账号、密码、Cookie、localStorage、Token 和 Edge profile。
- 不抓成绩、GPA、排名、学号、姓名、教师、人数、教室、课表、评价等非必要信息。
- 不访问 /student/for-std-lessons/info/{id}，不从课程名生成或猜测教材。
- 不提供管理员网页上传；机器导入只接受 JSON。
- 不整份复用根目录综合油猴脚本。

## 2. 组件和数据流

### 2.1 组件

| 组件 | 职责 |
|---|---|
| 一次性控制器 | 操作当前 Edge、安装或更新专用采集器、注入 nonce、监视下载、恢复原标签页 |
| 专用 Tampermonkey 采集器 | 学期切换、课程表翻页、字段白名单、JSON 下载 |
| capture schema | 定义严格的 nwpu-capture-v1 原始采集协议和 aoxiang-catalog-v1 机器导入协议，二者显式转换 |
| course_import_service | 归一化、冲突分析、workbook、dry-run、事务 upsert、报告 |
| app.cli | 参数适配，只调用 service |
| 审查种子 | 学院映射、课程别名和教材别名等人工维护数据 |

### 2.2 数据流

~~~
所有者保持 Edge 已登录
  -> 代理安装或更新专用采集器
  -> 控制器以一次性 nonce 打开 lesson-search
  -> 自动采集当前学期及此前三个连续学期的课程列表
  -> 浏览器下载 schema_version=nwpu-capture-v1 JSON
  -> 控制器转换为 schema_version=aoxiang-catalog-v1 JSON
  -> 清除 nonce 并恢复原标签页
  -> course-import validate
  -> course-import workbook 人工查看冲突
  -> course-import dry-run
  -> course-import apply
  -> API 与浏览器抽样验收
~~~

采集器完全不连接项目数据库；CLI 完全不连接教务系统。

## 3. Edge 与 Tampermonkey 自动化

### 3.1 授权边界

- 项目所有者已授权代理操作当前已登录的 Edge，仅用于本阶段课程目录采集。
- 控制器不得关闭整个浏览器，不得复制或读取 profile，不得打开密码管理器。
- 登录失效时停止并请所有者自行重新登录；代理不填写门户凭据。
- 控制器记录原标签页和 URL，采集结束或失败后恢复；不得影响其他标签页。

### 3.2 专用采集器

- 使用独立最小 Tampermonkey 脚本，只匹配 jwxt.nwpu.edu.cn 的全校开课查询路径。
- 普通访问教务页面时采集器保持休眠。
- 只有 URL fragment 中携带控制器生成的一次性随机 nonce，且 nonce 与本次控制器会话一致时，采集器才运行。
- 采集器启动后立即从 URL 清除 nonce；同一 nonce 只能消费一次。
- 更新采集器时保留最小功能，不引入成绩、画像、人员检索、评教或选课操作。
- 采集器代码和文案遵守项目禁 emoji 规则。

### 3.3 目标学期

- 采集器按浏览器本机日期推导当前主学期：8 至 12 月为当学年秋季，1 月仍归上一学年秋季，2 至 7 月为上一学年春季。推导结果必须存在于教务下拉框，再按下拉顺序取当前及此前三个连续学期；不足四个、存在断档或任一学期无记录时停止。
- 运行前展示四个学期的界面原文和规范化值；缺少任一学期时阻断。
- 学期规范化为 YYYY-YYYY-N；原始显示值同时保留在导出元数据中。
- 每个学期必须从第一页开始并到达最后一页，才能算该学期完整。

### 3.4 已确认页面协议

| 内容 | 选择器或路径 |
|---|---|
| 全校开课查询 | /student/for-std/lesson-search |
| 表格 | #table |
| 数据行 | #table tbody tr |
| 教学班 id | input[name="model_id"] |
| 教学班代码 | .lesson-code |
| 课程名 | .course-name |
| 每页设置 | .page-config .dropdown-toggle |
| 1000 条选项 | .page-config .dropdown-menu a[value="1000"] |
| 下一页 | .semi-auto-table-paginator .fa-angle-right 的最近 button |
| 加载占位 | td.dataTables_empty |
| 学期控件 | .selectize-control.semester |

学分和开课单位按表头文字建立列映射，禁止依赖 row.children 固定序号。表头缺失、重复或含义变化时停止该学期并报告协议变化。

### 3.5 课程号

- lesson_code 保留页面完整代码，例如 U14M11003.01。
- course_code 只去掉末尾单个“点号加纯数字”的教学班后缀，例如 U14M11003.01 -> U14M11003。
- 不使用无条件 split(".")[0]。
- 不满足已知后缀格式时保留规范化后的完整值并产生 warning。

### 3.6 教材边界

- Phase 4 采集器固定输出 textbooks=[]，不为这一有意缺省逐条生成 warning。
- 教材在用户发布售书信息时选择或内联创建，统一走教材规范化服务。
- 用户选择的课程与教材组合默认为补充教材，不能自动写入 OfferingTextbook 或冒充教务指定教材。
- OfferingTextbook 只接受管理员审查后的显式维护；不得依据课程名、教师或历史记录推测。

### 3.7 频率与停止

- 单标签页、单并发。
- 每次学期切换、页容量切换或翻页的起始间隔不少于 2 秒；实现使用 2.0 至 3.0 秒随机抖动。
- 页面加载失败采用有上限等待；不对单条教学班发起额外请求。
- 遇登录/SSO 页面、验证码、风控提示或课程表 DOM 解析失败，立即停止，不绕过。
- 控制器和采集器不得调用选课、退课、评教或任何写接口。
- 单文件最多 100,000 条记录；达到上限或任一学期未到末页时停止，且不生成可导入的正式 JSON。

### 3.8 字段白名单

课程列表允许导出：

- external_id
- lesson_code
- course_code
- course_name
- credit
- term
- teaching_unit_code
- teaching_unit_name
- textbooks 固定为空数组

教师、人数、容量、时间地点、校区、学生、成绩、排名和评价即使在 DOM 中存在也不得写入 JSON、workbook 或日志。

## 4. JSON 契约

### 4.1 顶层

唯一机器导入格式：

~~~json
{
  "schema_version": "aoxiang-catalog-v1",
  "source": "nwpu_jwxt",
  "exported_at": "2026-08-29T12:00:00Z",
  "terms": ["2026-2027-1"],
  "records": [
    {
      "external_id": "123456",
      "lesson_code": "U14M11003.01",
      "course_code": "U14M11003",
      "course_name": "高等数学 A（上）",
      "credit": 5.0,
      "term": "2026-2027-1",
      "teaching_unit_code": "MATH",
      "teaching_unit_name": "数学与统计学院",
      "warnings": [],
      "textbooks": []
    }
  ]
}
~~~

### 4.2 顶层校验

- 原始采集文件 schema_version 必须精确为 nwpu-capture-v1；每条记录同时保存规范 term 和教务下拉框原文 raw_term。机器导入文件必须经显式转换并精确为 aoxiang-catalog-v1，转换时明确移除仅用于溯源的 raw_term。
- source 是非空、最长 64 字符的来源键；本采集器固定写 nwpu_jwxt。
- exported_at 必须是带时区的 ISO 8601。
- terms 是 1 至 12 个不重复的规范化学期字符串；nwpu-capture-v1 固定按时间顺序输出按本机日期推导的当前主学期及此前三个连续学期，且每个学期至少一条记录。
- 正式 JSON 只在其列出的每个学期均到达最后一页后生成。部分结果只保存在 nonce 隔离断点中，不得伪装成 CatalogPayload。
- Pydantic 使用 extra="forbid"，未知字段立即阻断，防止个人数据混入。
- records 最多 100,000 条；空 payload 必须二次人工确认后才可 apply。

### 4.3 记录校验

- external_id、lesson_code、course_code、course_name、term 必填，清理后不得为空。
- external_id 保持字符串，不转整数。
- term 必须属于顶层 terms。
- credit 可空；非空时在 0 至 30 之间。
- teaching_unit_code 和 teaching_unit_name 必须同时提供或同时为空。
- nwpu-capture-v1 的 textbooks 固定为空数组。通用 aoxiang-catalog-v1 可接受管理员审查后的教材项，存在时 title 必填、最多 20 项，其余字段可空。
- warnings 默认为空数组、最多 20 项，只能包含不带个人信息的采集提示。
- 同一 (source, term, external_id) 在文件内唯一。
- 同一学期的 external_id 与数据库已有 Course 不一致时阻断。
- 同一 course_code 在本批出现不同 course_name 时阻断；不同 Offering 的 credit 可不同，保留在 Offering。

### 4.4 文本归一化

- 外部文本执行 Unicode NFKC。
- 去控制字符，折叠连续空白，保留清理后的官方展示写法。
- course_code 转大写；lesson_code 只做 NFKC 和空白清理。
- 名称另存 normalized 字段用于去重和搜索。
- 超过数据库长度时阻断，不静默截断。
- ISBN 去连字符和空白并校验 ISBN-10/13；无效 ISBN 是校验错误，必须回到 capture 或 workbook 修正，不能静默置空。

### 4.5 采集批次

- CLI 对原始 aoxiang-catalog-v1 文件字节计算 input_sha256（包括空白差异）；服务内直接调用在未提供文件哈希时退化为规范化语义哈希。首次实际提交时另生成 UUID batch_id。
- CourseOffering 关联 CatalogImportRun，便于追踪本次观测。
- 同一 input_sha256 重复导入复用既有批次结果，幂等性仍以各表业务键保证。
- 报告可显示批次 id，不显示本地绝对路径、浏览器信息或凭据。

## 5. 目标模型和 upsert

### 5.1 CatalogImportRun

- 每个实际提交的规范化 capture 建立一条导入批次记录。
- batch_id、input_sha256 全局唯一，保存 source、schema_version、exported_at、本次 terms、最终状态和无敏感信息的统计。
- 相同 input_sha256 再次执行 course-import apply 时不重复建立批次，但仍完成幂等核对并报告 unchanged。
- dry-run 不留下完成状态的批次记录。

### 5.2 Course

- 稳定键：course_code。
- 只保存跨学期稳定字段：course_code、name、normalized_name 和时间戳。
- 不保存 term、credit、TeachingUnit 或采集批次。
- 已有抓取来源名称可由经验证的新数据更新；人工维护值与抓取值冲突时报告，不覆盖。

### 5.3 CourseOffering

- 稳定键：(source, term, external_id)。
- 保存 course_id、teaching_unit_id、lesson_code、term、credit、active、采集批次和时间戳。
- 同一 Course 每学期可有多个 Offering，不覆盖历史。
- 导入器新增或更新本批明确出现的 Offering；对本批有至少一条记录且明确覆盖的学期，未再次出现的同来源 Offering 标记 active=false，dry-run 必须先报告数量。完全空的学期快照不得触发批量停用。
- Offering 不因快照缺失物理删除；后续完整快照重新出现时恢复 active=true。
- 历史 Offering 不物理删除。

### 5.4 TeachingUnit

- 首选键：(source, source_code)。
- source_code 和名称同时存在时按 (source, source_code) upsert；仅有名称时生成 name:<normalized> 稳定来源键并记录 warning；名称缺失时 Offering.teaching_unit_id 为空并记录 warning。
- TeachingUnit 与学生所属 College 是不同概念。
- 版本化人工映射可以把 TeachingUnit 关联到现有 College；未知单位不得自动加入学生注册学院。
- 体育部等非学生学院单位保留为 TeachingUnit，学院映射为空。

### 5.5 Textbook 与 OfferingTextbook

- 教务课程目录采集不会创建 Textbook 或 OfferingTextbook；以下规则只用于管理员审查后的目录数据与发布页统一教材解析。
- OfferingTextbook 以 (offering_id, textbook_id) 为联合主键并保存 source。
- 有合法 ISBN 时先按规范化 ISBN 匹配。
- 无 ISBN 时按 normalized_title、edition、author、publisher 组合匹配。
- 不得只按标题合并；同名不同版次分别建行。
- 信息不足且存在多个候选时，不创建关系，写入冲突并进入 workbook。
- 同一 Offering 重复出现相同教材只保留一条关系。
- 课程搜索返回教务教材时，经 active OfferingTextbook 聚合去重；用户发布的课程教材组合通过商品返回 catalog_relation=false，不得恢复旧的 course_textbooks 目录级关系。

### 5.6 CourseAlias 与 TextbookAlias

- “高数、线代、大物”等进入 course_aliases。
- 教材简称和旧称进入 textbook_aliases。
- 别名由正常管理员人工维护并写 AdminAudit，可导出为版本化人工审查种子；不从课程或教材名自动推导。
- (目标 id, normalized_alias) 唯一，重复导入不新增。

### 5.7 开课单位到学院映射

映射文件示例：

~~~json
{
  "schema_version": "aoxiang-teaching-unit-map-v1",
  "items": [
    {
      "source": "nwpu_jwxt",
      "source_code": "MATH",
      "source_name": "数学与统计学院",
      "college_code": "SXTJ"
    }
  ]
}
~~~

- college_code 必须已存在。
- 同一 source + source_code 只能映射一个 College；应用时还必须与 source_name 精确一致。
- 不按相似名称自动合并，也不按名称反查学院。
- 未映射项进入 warning，TeachingUnit.college_id 保持为空，不阻断课程和 Offering 导入。
- 名称不一致、重复键或引用不存在的 college_code 属于阻断冲突。

## 6. CLI、workbook 和事务

### 6.1 命令

在 backend/ 下执行：

~~~
conda run -n aoxiang python -m app.cli course-import convert <capture.json> <catalog.json>
conda run -n aoxiang python -m app.cli course-import validate <catalog.json>
conda run -n aoxiang python -m app.cli course-import workbook <catalog.json> --output <review.xlsx>
conda run -n aoxiang python -m app.cli course-import dry-run <catalog.json> [--teaching-unit-map <map.json>]
conda run -n aoxiang python -m app.cli course-import apply <catalog.json> [--teaching-unit-map <map.json>]
~~~

- convert：把严格 nwpu-capture-v1 显式转换为 aoxiang-catalog-v1，不猜测字段。
- validate：校验机器导入契约和批内一致性，零写入。
- workbook：把目录字段和采集 warning 计数导出供人工查看，并在“问题报告”工作表逐条列出 warning。
- dry-run：读取数据库并报告预计变化，零写入。
- apply：无 blocking conflict 时显式提交；存在阻断冲突时返回非零退出码。

workbook 不是机器导入格式。人工修订必须回到受审查 JSON 或种子文件，再重新 validate；导入器不读取 xlsx。

### 6.2 workbook

当前工作簿使用“课程目录”工作表逐行展示课程、教学班、学分、单位和采集 warning 数；通用目录协议中的可选教材列仍会展示，但本次教务采集固定为空。“问题报告”工作表逐条列出采集 warning。控制器另外保存 dry-run JSON 报告和每学期最多 5 条的随机样本。阻断冲突以 dry-run JSON 报告为准，工作簿不形成第二套导入契约。

所有外部字符串按文本写入；以 =、+、-、@ 开头的值做公式注入防护。课程号和 ISBN 强制文本格式。

### 6.3 执行顺序

1. 验证文件大小、JSON、schema_version 和字段白名单。
2. 完成归一化、批内重复、四学期完整性和 ISBN 校验。
3. 加载数据库、开课单位映射和经审查的管理数据。
4. 计算 Course、Offering、TeachingUnit、Textbook 和 OfferingTextbook 变更。
5. 有 blocking conflict 时返回非零退出码，零写入。
6. dry-run 零写入并输出统计。
7. apply 在单一事务提交，任一数据库异常整批回滚。
8. 提交后重新查询关键数量并输出最终报告。

### 6.4 幂等和缺失记录

- Course 按 course_code upsert。
- Offering 按 (source, term, external_id) upsert。
- TeachingUnit 按 (source, source_code) upsert。
- OfferingTextbook 按联合主键 upsert。
- 同一文件再次执行 apply 时必须保持 added 和 updated 为 0；该写入路径只在脱敏 fixture 和隔离测试库中验证，真实目录不为此重复写入。
- CatalogPayload 明确覆盖且非空的学期中，未出现的同来源既有 Offering 标记 active=false；空 payload 不触发停用。
- CatalogPayload 中未再次观察到的既有 OfferingTextbook 关系同样保留；采集导入只做幂等新增，不凭缺失自动删除，删除或修订必须由管理员显式执行。
- 无法可靠消歧的教材关系形成 blocking conflict，dry-run 报告后阻断整批 apply，不能静默选第一项。
- 现存稳定课程名或人工教材元数据与旧批次不同属于 nonblocking warning，保留现值。

### 6.5 固定统计

- 汇总：added、updated、unchanged、deactivated、skipped、conflicts、errors。
- details：按实体记录 courses_added、offerings_updated、textbook_links_added 等实际细项键；缺失关系不产生自动删除统计。
- 其他字段：mode、batch_id、input_sha256、warnings 和结构化 conflicts。
- deactivated 只统计本批明确覆盖且非空学期内缺失并由 active=true 变为 false 的 Offering；fixture 重复导入必须回到 0，真实目录以首次 apply 后的只读 dry-run 核对。

### 6.6 锁和失败

- 同一数据库同一时刻只允许一个目录导入任务。
- 无法取得导入锁时立即失败，不排队等待。
- 唯一约束或数据库异常不输出原始 SQL、凭据或本地敏感路径。
- 报告文件写入失败与数据库提交结果分开报告，不能把已提交伪装成未提交。

## 7. 文件和 Git 边界

- 原始下载移动到 scripts/course-crawler/data/inbox/，每次新建文件，不覆盖旧文件。
- raw、data、profiles、reports、workbook 及 json/xlsx/har/html/zip 原始产物默认全部忽略。
- 禁止提交 Cookie、profile、storage state、截图、HAR 和浏览器日志。
- 仓库只保留脱敏 fixture、采集 schema、人工学院映射和可选的版本化人工别名。
- 根目录综合油猴脚本保持为项目所有者本地未跟踪参考文件，不修改、不提交。
- 专用采集器本身可提交，但不得含 nonce、凭据、原始数据或个人信息。

## 8. 测试

### 8.1 采集器离线测试

- 单页、多页、空页和四学期切换。
- 表头换序、目标表头缺失、重复表头。
- 末页不渲染下一页按钮、分页范围变化、登录页和验证码页。
- nonce 缺失、错误、重复使用和清除。
- course_code 后缀规范化。
- 任一目标学期失败时不生成可导入的正式 CatalogPayload。
- 输出不含教师、人数、地点和个人字段。

测试使用脱敏 HTML，不访问真实教务系统。

### 8.2 契约测试

- 未知版本、额外字段、非法 exported_at 和非法学期。
- terms 为空、超过 12 个、重复、格式错误或与记录学期不一致。
- external_id 保持字符串。
- 同一 (source, term, external_id) 重复。
- Course 名称冲突，Offering 学分差异合法。
- ISBN-10/13、无效 ISBN、Unicode、控制字符和超长文本。
- 教材数组重复和信息不足歧义。

### 8.3 导入测试

- 首次四学期导入。
- 同文件第二次零变更。
- 新学期增加 Offering，不覆盖历史。
- 非空覆盖学期中缺失的同来源既有 Offering 停用但不删除；空快照不得停用，后续重新出现可恢复。
- TeachingUnit 映射和未知单位。
- 教材 ISBN 去重、同名不同版次不合并。
- OfferingTextbook 幂等且不产生 course_textbooks。
- 人工数据不被抓取字段覆盖。
- workbook 内容和公式注入防护。
- blocking conflict 整批回滚。
- dry-run 零写入。
- 并发导入锁。

SQLite 测试必须开启外键；上线前在 PostgreSQL 验证迁移、约束和 pg_trgm。

### 8.4 API 与端到端

- 课程号、正式名和课程别名命中正确 Course。
- 课程响应只聚合管理员审查后的 OfferingTextbook，不把普通用户补充教材冒充教务关联。
- 教材名、ISBN 和教材别名搜索正确。
- 前端从课程进入教材和商品列表时保留 course_id。
- 脱敏 fixture -> capture JSON -> validate -> workbook -> dry-run -> apply -> 再次 apply -> 课程搜索 API 的结果固定；这条重复写入链只运行于隔离测试库。发布页另验内联教材与补充教材标识。

## 9. 实机验收与收口

- 代理操作所有者当前 Edge 完成四学期采集；结束后原标签页恢复，浏览器不关闭，URL 不残留 nonce。
- 自动核对四学期完整标记、记录数、textbook_capture_mode=deferred_to_listing 和字段白名单。
- 控制器为每学期随机保存最多 5 条脱敏课程样本供核对，不重复访问教学班详情。
- 真实目录只执行一次显式 apply；随后以同一文件 validate 和 dry-run 验证 added、updated、deactivated、conflicts 和 errors 均为 0。重复 apply 只在隔离测试库执行。
- ruff、全部 pytest、后端冒烟和前端 build 通过。
- 真实 PostgreSQL 完成迁移、重复导入和 pg_trgm 搜索验证。
- 导入前创建数据库备份；错误数据通过恢复备份或修正后的幂等导入处理，禁止手改生产表。

实际落地后同步 [AGENTS.md](../AGENTS.md)、[README.md](../README.md)、[HANDOFF.md](../HANDOFF.md)，并由主代理向 [CHANGELOG.md](../CHANGELOG.md) 追加新轮次。

### 9.1 2026-08-29 实机结果

- 按本机日期确定当前学期 2026-2027-1，最终范围为 2025-2026-1、2025-2026-2、2025-2026-3、2026-2027-1。
- 四学期教学班分别为 5,223、4,729、208、5,302，合计 15,462；规范 Course 为 5,997。
- 课程表未提供可确认的开课单位列，因此 TeachingUnit 为 0；抽样课程的学分完整，字段白名单未发现个人字段。
- textbook_capture_mode 为 deferred_to_listing，本批教材新增及 OfferingTextbook 均为 0，未请求教学班详情；迁移前已有的 2 条用户教材和 4 条商品记录保持不变。
- catalog SHA-256 为 f610478caa5cda2e1369e70fb6c2cd923d5e7498e2099f815185bd8efb87fab5。
- 首次 apply 新增 21,459 项。旧验收口径下曾执行过一次零变更 apply；流程修订后未再次写入，最终同文件 validate 通过，只读 dry-run 显示 added、updated、deactivated、conflicts、errors 均为 0，unchanged 为 30,924。
- JSON、catalog、workbook、随机样本和 dry-run 报告均位于已忽略的本地 inbox，不进入 Git。
