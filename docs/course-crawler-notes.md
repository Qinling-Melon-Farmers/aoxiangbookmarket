# 教务系统抓取笔记

> 本文只记录参考脚本和页面协议来源，不是实施规格。
> 正式契约见 [Phase 4 课程数据采集与导入设计](phase-4-course-catalog-design.md)，上位约束见 [AGENTS.md](../AGENTS.md)。

## 1. 参考来源

- 根目录未跟踪文件《翱翔教务功能加强.user.js》，版本 1.6.4，Greasy Fork 524099。
- 该脚本只作本地协议参考，不修改、不提交、不整份复用。
- 脚本包含成绩、GPA、排名、人员检索和评教等本项目禁止采集的能力，新采集器只能提取课程目录相关的最小选择器和页面路径。
- 学校选课通知对第三方工具有限制，本项目只做低频只读目录翻页，不调用任何选课接口：https://jiaowu.nwpu.edu.cn/info/1164/29458.htm 。

## 2. 系统入口

- 教务系统：https://jwxt.nwpu.edu.cn/
- 全校开课查询：/student/for-std/lesson-search

课程查询页面需要项目所有者当前登录态。Phase 4 代理只操作已登录 Edge，不接收密码，不复制 profile，不读取或导出 Cookie。

## 3. 已确认的页面协议

| 内容 | 选择器或路径 |
|---|---|
| 课程表格 | #table |
| 表格行 | #table tbody tr |
| 教学班 id | input[name="model_id"] |
| 教学班代码 | .lesson-code |
| 课程名 | .course-name |
| 每页数量按钮 | .page-config .dropdown-toggle |
| 1000 条选项 | .page-config .dropdown-menu a[value="1000"] |
| 下一页 | .semi-auto-table-paginator .fa-angle-right 的最近 button |
| 加载占位 | td.dataTables_empty |
| 学期控件 | .selectize-control.semester |

参考脚本还显示：

- 教学班代码可能形如 U14M11003.01，父课程号是 U14M11003。
- 旧脚本按 DOM 行保存教学班 id、代码、名称、学分、教师、人数和时间地点。
- Phase 4 新采集器只保留批准白名单；教师、人数和时间地点不得进入产物。
- 旧脚本有一条翻页路径只等待约 500ms，不能复用；项目统一要求主动动作间隔至少 2 秒。

## 4. 教材处理决定

- Phase 4 不访问教学班详情，也不自动解析教材；采集记录固定使用空 textbooks。
- 教材由用户发布售书信息时选择或内联创建，统一走教材规范化服务。
- 用户选择的课程与教材默认属于补充教材，不能自动写成教务指定 OfferingTextbook。
- 只有管理员审查后的显式维护才可建立 OfferingTextbook；禁止根据课程名猜教材。

## 5. 开课单位

- College 表示学生所属学院。
- TeachingUnit 表示教务开课单位。
- 教务代码和名称按原值采集，再通过版本化人工映射关联到 College。
- 体育部等非学生学院单位保留为 TeachingUnit，不能自动出现在注册学院选项中。
- 名称相似不自动合并，未知单位进入 workbook 和导入报告。

## 6. 自动化方式

- 项目所有者已显式授权代理操作当前已登录的 Edge。
- 一次性控制器安装或更新独立最小 Tampermonkey 采集器。
- 采集器只有收到一次性 URL fragment nonce 才运行；启动后清除 nonce，普通访问页面保持休眠。
- 采集器按本机日期推导当前主学期，确认其存在于页面下拉框后选择当前及此前三个连续学期，低频翻页并下载 JSON。
- 完成或失败后恢复原标签页，不关闭浏览器。
- 遇登录失效、验证码、风控或课程表协议变化立即停止，不自动绕过。

## 7. 数据最小化

允许字段：

- 教学班 external_id
- 完整 lesson_code
- 规范化 course_code
- course_name
- credit
- term
- TeachingUnit 代码与名称
- textbooks 固定为空数组

禁止字段：

- 学号、姓名和其他个人标识
- 教师
- 选课人数和容量
- 时间地点和个人课表
- 成绩、GPA、排名和画像
- 评价任务与人员检索结果
- Cookie、Token、localStorage、profile 和截图

## 8. 文件边界

- 原始 JSON、workbook、HTML、HAR、报告和浏览器资料不提交。
- 仓库只保存脱敏 fixture、schema、人工学院映射和人工别名。
- 机器导入只接受版本化 UTF-8 JSON；workbook 仅供人工查看与修订。
- 详细字段、幂等键、缺失记录保持原状态的语义和测试要求均以正式 Phase 4 设计为准。
