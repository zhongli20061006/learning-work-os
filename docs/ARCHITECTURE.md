# Learning OS Technical Architecture v0.3

## v0.3.3 网关与交付恢复（2026-12-19）

模型网关统一计算输出上限，设置页消费后端返回的上限。任务只负责生成请求内容和解析结果。发生截断时按 request_id 读取该次 UsageRecord 中已脱敏的请求上限，重试有独立记录。

Work 应用成功后先提交 Run、Task 和成果，再完成文件日志。Worker 启动恢复与请求失败后的补偿共用同一核对逻辑，在数据库写锁内确认提交状态后才允许改动文件。详见 [成果应用补偿合同](API_CONTRACT.md#s4-执行终态与成果应用补偿合同2026-10-11)。

## B8 页面图片提问与脱敏审计责任（2026-11-28）

`materials/page_images.py` 唯一持有页面图片预检、受控上传校验（文件头、像素/字节上限、PDF 页界与图片区域边界）、受控磁盘落盘与受控读取。`agents/chat_context.py` 仅在触发轮组装 Responses API `input_image` 块，并附内部 `_audit` 元信息；后续轮次只延续已核验定位与文字上下文。`agents/dependencies.py` 与 `lifecycle/access.py` 在排队、Worker 与出站前复核来源生命周期及文件双哈希，材料删除后立即阻止未外发请求并隐藏历史展示。`model_gateway/service.py` 在 `chat_page_image` 专用通道中拆分 wire 负载与去 Base64 的审计负载，剥离 `_audit`、校验 `VISION_MODELS` 白名单与完整请求 `<= 2,000,000` 字节硬上限，并在 `page_image_budget` 中独立预留、结算及保留 `unknown_usage`；`security.redact_text` 同步脱敏 `data:image/...;base64,...`。前端由 `PageImageQuestion` 与现有 `PdfReader`/`ImageReader`/`MaterialLibraryPanel`/`ActivityDiscussion`/`Settings` 协作完成预览、幂等提交与预算管理。

## B7 学习交接责任（2026-11-27）

学习域解析并核验所选来源，沿现有 Run、Worker、Gateway 和用量记录生成一次带出处的小结。预览后的发起、Worker 输入、出站和采用均重新核验，确认后的模型上下文按原来源核验。派生消息、Run 正文与成果读取沿生命周期边界保护。确认采用复用活动新轮事务。同能力迁移由活动模块统一处理旧指针、绑定、目标指针、续学和请求回执，历史消费精确版本快照。

B6-C 的 `learning/resume.py` 唯一持有续学投影及 CAS/回执；显式业务 checkpoint 在原 Project 事务内调用。原 History owner 核可信来源、Space 范围和活动筛选。前端 URL 的 session 与 practiceSession 分别指向节点/通用讨论与练习讨论，position 只带有界定位元数据。Reader 负责准确原件和冻结解析恢复。Activity/current 和 Session 生命周期继续沿 B5 owner。

B6-B 的 `memory/retrieval.py` 持有派生 FTS5 文件、词法查询和范围内候选。绑定讨论及练习协作从 Store 批量复核后冻结正文和凭据，发送沿原 Gateway 出站锁再核。原 Worker 在空闲时构建独立临时索引，核对 Store 版本后原子发布。Store、派生索引和 Audit 分别持有当前事实、候选和事件元数据。

B6-A 由 Memory Store 持写入及 CAS，来源核验在来源自身的 Project/Space/Session 中执行。B5 旧凭据继续精确比对原字段，版本 2 额外绑定主题和来源摘要。原消费链在冻结、Worker 和 Gateway 核验，来源关停和 Store 变更沿出站锁排序。此阶段仅建立派生索引的 dirty/generation 边界，主题检索归 B6-B。

2026-11-03 有界响应修复：Gateway 普通响应采用流式读取，原始传输块及解码后字节各自累计不超过 2,000,000 字节；SSE 在组行前计量，再增量处理 UTF-8/CRLF。超限中止读取并关闭响应，保留已出站请求的 unknown_usage/额度预留，总时限、取消与原 OutboundBody 撤销锁保持；本地压缩解码器的瞬时内存峰值和真实供应商未由合成验证证明。

## 节点阅读整改责任（2026-11-01）

LearningWorkspace继续唯一持有布局/专注快照，NodeResourcePanel向原MaterialLibraryPanel传workspace呈现与管理抽屉状态；组件位置/key保持，布局不调用Session/Activity写端点。节点局部CSS解除壳宽/留白限制，实际容器尺寸和有效视口决定布局；PdfReader用ResizeObserver+串行取消渲染，DocxReader按冻结结构呈现并产生准确选区，OfficeReader仍持格式分派。历史预览的阅读位置隔离，原引文保存仍由MaterialLibraryPanel单次CAS处理。

DOCX元信息由原office_worker/office有界增量输出reader_structure_version=1；图片字节嵌入原私有不可变结果JSON，沿material_handler→write_parse_result原子发布，不增加数据库/独立资产目录。library.read_parse_result_file默认剥离data_base64，只有受控资产接口显式读私有字节；模型/引用消费者沿默认安全投影，Run仍只保存摘要。原包校验和4MiB/30秒/512MiB上限保留，不自动重解析旧资料；图像显示不新增模型外发权限。

## v0.3.3 B5 合并责任链（2026-11-01；已接入原持久验收环境，待用户验收）

`learning/activities.py` 唯一协调准确 Activity/current/回执/CAS；activity_router 仅接 DTO，Session 的恢复转换沿 `lifecycle/sessions.py` 抽成无 commit 函数供显式 continue 原子复用。新绑定发问/assist 核 current，Worker 完成不再要求仍为 current。`models/learning_activity.py`、Session nullable 绑定和冻结 0020 落存储约束，旧 NULL 和 Planning 责任保持。

`materials/reference_context.py` 只规划同 Session 引用/独立策略/预算选择，格式和片段真实性由 references owner 核验；0021 保存策略及回执。`sessions/router.py` 在项目事务里解析最终集合、冻结消息及独立草稿 CAS；`agents/chat_context.py` 统一入队预检与 Worker 输入。`model_gateway/service.py` 的 prepare_payload/preflight_budget/reserve 复用同一准备和预算定义；GET 只读、不建费用预留，最终出站继续 `memory/egress.py` 的有界撤销协调。当前旧数组先按实际输出剥离，历史派生来源仍严格核验，不将原始 Snapshot/Audit 变成记忆检索源。

`practices/interaction.py` 接准确活动、Session/workspace 双版本和一次 assist 事务；`runtime/practice_interaction_handler.py` 仅消费公开定义/工作区/本 Session 前文，完成时同事务写 Message/建议/Run。0022 扩既有 chat 索引覆盖 assist，冲突原样报告；Worker/Gateway/Usage 不另建状态机。`agents/dependencies.py` 仍唯一解析材料与历史来源闭包，删除预览、访问、Worker 和出站共用。

前端 `learning/ActivityDiscussion`/activityApi/useLearningActivity 只消费后端事实；Node/Material/Exploration/Practice 各接准确入口，旧 NULL Session 继续原组件，主导航和 Work 不重做。ReferenceContext/Chips/Preview 处理继承选择、安全消息展示及不可变版本回跳；Office 快捷沿 MaterialLibraryPanel 原草稿协调。LearningWorkspace 在露出原 Tutor 后聚焦；切历史/迟到 ACK 保护本地输入。原持久验收库经明确授权由0018升至0022，一致性备份/副本恢复及旧数据核验后才升级原库；核验候选已同步至web/dist，旧dist和关联数据受保护，原桌面入口重启API/Worker。同一18770提供生产前端/API，5183仅为可选开发绑定，本轮未启动。

## v0.3.3 B5-A 保护责任（2026-11-01；已纳入统一 B5，原验收库已0022）

`agents/context.py` 冻结记忆凭据和历史消息名单，`agents/dependencies.py` 唯一解析 Run/快照材料依赖并迭代复核历史闭包；材料专属删除预览、生命周期 graph/access 和模型输入复用该 owner。快照保存来源根及版本，组装内缓存不跨请求保留；旧不可证明 assistant 仅排除未来输入，历史展示不改写。

`memory/service.py` 负责版本/hash/scope校验和数据库级 `MemoryLease`，复用 `runtime/processes.ServiceLock` 的 OS 锁。API 的记忆修改/撤销从首次数据库读取之前持锁至提交；`memory/egress.py` 和 Gateway 普通/流式请求在同锁内最后复核并发送请求体，发完立即解锁，不持 SQLite 写事务或锁等待模型回答。等待锁 5 秒，网络连接/写入沿 Gateway 有界 timeout；取消/失败始终释放锁。`context_egress_started` 是传输尝试的先后证据，不证明供应商已收到；未发正文的取消释放预算，可能外发但无实际 usage 保留未知账务。请求体使用 [HTTPX 异步请求流](https://www.python-httpx.org/async/#streaming-requests)，无新依赖。

冻结迁移 0019 仅增加 MemoryEntry.revision，临时合成库验证升级/降级与备份恢复；统一 B5 后续迁移至 0022，见上节。正式0015未迁移；既有验收库已按授权由0018升级0022，原启动版本门保持fail-closed，仍禁止直接启动不匹配的其他旧库。B6 检索仍未实现。

快捷发问责任沿 2026-10-31 的原链：PdfReader/OfficeReader 产出准确选区定位，MaterialLibraryPanel 协调已有引用草稿 CAS，LearningNode 提供准确可写目标，LearningWorkspace 负责露出和聚焦原 Tutor；引用可信度、冻结与调用前复核仍由后端负责。B5-O 已复用到三种 Office，普通 Message 来源选段仍需独立判别合同，不能伪造材料字段或把授权放进 Markdown。B6 续学/作用域与检索尚未实现，原总计划第 8 节的历史审查缺口以本次实际实施记录更新，不将剩余拟议模块写成当前架构。

2026-10-31 PDF 样式边界：PdfReader 不导入全量 pdf_viewer.css，避免其全局 .sidebar、:root 和 color-scheme 改写应用。必要文字层样式由 materials/readers.css 的 .pdf-reader 前缀隔离，局部维护 PDF 缩放变量；应用导航继续由 styles.css 唯一负责，PDF 加载不改变主题或布局。

2026-10-31 旧浏览器缓存补充：PDF.js worker URL 增加稳定的 module=javascript-v1 缓存键，使曾缓存 text/plain 的旧标签加载新的正确表示；静态 .mjs 增加 Cache-Control: no-cache，后续每次按 HTTP 验证，未清除用户全局缓存／站点数据。测试开发服务器与新浏览器无法证明旧标签缓存已恢复，须另外核对原正常入口。

2026-10-31 静态模块边界修复：生产入口仍由 main.SPAFiles 提供；对已存在且成功返回的 .mjs 固定 JavaScript MIME，不依赖 Windows 注册表的文件关联，不改全局 MIME 设置。普通静态文件、HEAD／Range、认证和缺失模块的 404 保持原责任。PDF.js worker 的生产入口验证须覆盖 FastAPI 实际静态服务，Vite 开发入口通过不能代替此边界。

2026-10-31 修复责任：materials/references.py 统一核验原件字节与冻结引用，domain_handlers.model_input 在实际调用前复核；lifecycle/access 保留来源关闭拒绝与历史投影责任。readers/sandbox 资源控制设置或绑定失败即终止／拒绝，pdf／office 调用方再次验证 limits_verified。前端引用插入由资料面板显式回调交给目标 Session 的 composer，独立保留正文与引用版本；节点关联消费服务端 collection_revision，不从链接行推断。解析成功后重新读取同一资料文档与结果，沿用请求身份保护。

## v0.3.3 03-B 有界读取与引用核验（2026-10-30；技术完成，待统一验收）

格式读取在**独立子进程**里完成，父进程从不 import 解析库：`materials/readers/sandbox.py` 用基础解释器（绕过 Windows venv redirector）启动 `-B -E` 进程，把进程句柄装入 Job Object（`PROCESS_TERMINATE|PROCESS_SET_QUOTA|PROCESS_QUERY_INFORMATION`，关闭即杀），内存上限由 Job 的 ProcessMemoryLimit 强制，墙钟由父进程计时并在超时或输出超限时 TerminateJobObject。stdin/stdout 只走一份 JSON 请求／响应；父进程按字节上限读取 stdout，超限先杀子进程再排空管道，并用轮询退场码代替 `Process.wait()`，避免已终止子进程的管道使事件循环卡死。子进程退出码、峰值内存、耗时与 `limits_verified` 一并写入结果诊断；无法证明资源限制时该格式以 `unsupported` 结束，绝不无界读取。没有新增表、列或迁移，读取结果只是 `material_parse_result.body` 的版本化内容扩展（`reader`／`document`）。

PDF 用锁定 `pypdf==6.4.2` 逐页 `extract_text()`，页内字符、总字符、内容流字节和页数各自有界；`page` 是从 1 开始的原始 page_index，page label 只作显示。加密、损坏、超页／超字符或内容流超限都产出有界诊断；全部页有文字才 `ready`，任一无文字／失败／受限为 `partial`，其余为 `unsupported`。`parser_identity()` 在入队时冻结 parser 名与版本，与执行时的实际代码一致；新结构仍带 `schema_version=1`，由 `materials/readers/__init__.py` 统一组装，解析发布路径不分叉。

引用的可信来源在 `materials/references.py`：输入只接受 `material_id/source_sha256/parse_result_id/locator/quote`，服务端重新走 `access.require_uploaded_read`（active Project、生命周期、reading Space、成员关系），比对原件 hash 与结果归属／状态，PDF 页按冻结结果核验页数与选中文字，图片按原图头字节尺寸与 EXIF 方向核验展示尺寸和区域；核不上的定位明确降级或拒绝。`agents/context.freeze_context` 只在快照创建前调用一次并把结果写入 `resolved_context.source_references`；`lifecycle/access.public_snapshot` 在返回投影时按来源生命周期把受控原文置空。草稿引用复用既有 `session_draft` 行的保留 `target_id`，正文与引用各自 CAS，资料库只用只写引用的原子端点，不触碰正文。

前端 `materials/PdfReader.tsx` 用锁定 `pdfjs-dist@6.4.299`：worker 由本地依赖经 `?url` 打包为独立资源，字体走浏览器系统字体，不使用 CDN 或 query token；原件请求复用既有控制头与范围请求，PDF.js 与阅读器样式经 `React.lazy` 单独分块，首屏资料库不加载 PDF.js。`ImageReader.tsx` 解码原图、支持缩放与拖拽框选，区域按展示尺寸与 EXIF 方向提交，只发送位置不发送图片。两者都只在当前页／当前图渲染，切换资料或卸载时取消渲染并销毁文档。

### 03-C Office 责任边界（2026-10-30）

`materials/library.validate_ooxml` 是 Office 的唯一包校验入口，上传与解析前都用它：要求 `[Content_Types].xml`、格式主部件与主关系部件；流式读取各 XML 前 4 KiB 拒绝 DTD／实体，拒绝 `vbaProject`／`macroEnabled` 内容类型、单部件 >25 MiB、压缩比 >100、累计解压超限，并按 OPC 规则解析主关系（外部关系不获取，缺失目标即拒绝）。读取本身在 03-B 的同一有界子进程里执行（`readers/office_worker.py`），只 import 锁定的 python-docx／python-pptx／openpyxl，不 import 应用代码；父进程侧的预算、超时、内存上限与输出上限完全复用，不另起进程模型或第二套限额。XLSX 用同一原件的两次 `read_only` 视图（公式与缓存值）在同一预算内读取，公式文本与缓存值分别记录，缓存缺失不补算。前端 `materials/OfficeReader.tsx` 同样按需分块，用整块／整形状／单元格按钮产生确定性定位，不做块内文本偏移映射。

## v0.3.3 03-A1 共享基础责任边界（2026-10-30；技术完成，待用户验收）

上传请求体的 30 MiB 上限只有一个执行点：`materials/b2_router.py` 在上传路由的 ASGI receive 包装器内按实际字节计数，`Content-Length` 只作提前拒绝提示，因此 chunked／缺失／偏小的声明值同样受限，且拒绝发生在 multipart 解析完成前。逐件类型与大小限制、NFC 与大小写碰撞检查仍在 `materials/library.py`；Windows 路径别名（段尾点／空格、设备名、保留字符）在登记原件前逐段拒绝，不靠重命名规避。

`materials/access.py` 是读取门控唯一入口：显式与省略 `space_id` 共用 active Project、生命周期、reading Space 与成员关系判定，省略上下文不得更宽。`materials/parse_state.py` 是解析阶段唯一状态所有者，用 `ExecutionRun.input_data` 冻结的文档阶段版本做比较交换，取代原先分散在 `b2_router`／`material_handler`／`queue`／`worker` 中各写一次 `document.revision` 的做法；router 只编排入队，handler 只执行与发布，queue／worker 只通过该所有者收尾。没有新增表、列、迁移或第二队列。

`web/src/MaterialLibraryPanel.tsx` 用递增的列表、明细与解析请求身份丢弃迟到响应：资料库刷新、正文／原件、目录文件与解析轮询的结果只在仍属于当前选择时写入状态，迟到 blob 立即回收。多选文件按一文件一 Material 逐件上传，各自保留稳定 `request_id` 与上传状态；目录仍聚合成一件。上传成功不自动解析。

## v0.3.3 版本入口责任（2026-10-30）

`scripts/v033_environment.py` 只读核对本工作区既有 B2 验收记录、目录边界和数据库/当前迁移 head，输出无凭据绑定；它不承担迁移、服务状态机或第二套 Settings。`start-v033.ps1` 将该绑定传给原 `start.ps1`，只修改并恢复当前进程环境；桌面通过原 `start-desktop.ps1` 的白名单参数复用失败弹窗，默认旧行为保持。独立安装器只写新名字的桌面入口，碰撞时保留已有文件并拒绝覆盖。

当前 API/Worker 使用原B2验收数据集（经B5授权由0018升级0022）及 loopback 18770；可选 Vite 使用 5183 并明确代理到 18770。缺少显式 API 地址时，Vite serve 拒绝启动；build 不要求运行中的 API，Playwright 保持其自有隔离地址。旧正式 8000/0015 与本目录 0017 合成基线不参与此入口，不因新增入口自动迁移或复制。控制凭据、Run Bearer、预算、沙箱和原业务责任不变。


﻿## v0.3.3 B2 资料库实现边界（2026-10-25；技术完成，待统一验收）

`materials/library.py` 持有上传限额、内容分类、路径/类型/密文校验、原始文件与不可变结果路径、目录 hash 和 manifest 规则；`materials/access.py` 持有所有读取门控与安全 DTO；`materials/b2_router.py` 只编排 upload/library/document/original/parse/receipt/lifecycle/node-link。`runtime/material_handler.py` 在 Worker 内执行本机 `material_parse`，先用 manifest 复核原件哈希，再写不可变 JSON；不经过模型 Gateway。

原件和结果进入 lifecycle 文件图、依赖 digest 和备份合同。Material 删除/恢复复用 ContentLifecycle；删除只关闭正文读取，不删除原件、结果、节点链接和幂等回执。Work Coding/Apply 对 `source_path=upload:*` 明确拒绝，避免把 reading 扩大为 source-write。B2 不改变既有 Space/Project 所有权和 worker 调度，只新增非模型 Run kind 与四张 B2 表。

## v0.3.1 F2/F3 责任边界（2026-10-18）

practices/service.py负责Practice归属与原出题目标快照；runtime/practice_handlers.py复用Gateway/Worker生成问题和文本评阅。queue/handlers仅增加用途分派，不改变沙箱或执行授权。NodePractice.tsx及现有DomainWorkspace/LearningNode消费真实Run和持久化答案；导航新增稳定practice ID，深链接刷新只读恢复，不自动新建Session/调用模型。

lifecycle/sessions.py持有Session生命周期唯一转换和影响检查，原content_sharing与sessions/router委派。LifecycleManagement.tsx连接原Project/Space接口及Session管理；HistoryCenter展示元数据，后端决定可读/可继续。没有依赖升级、领域重构或新数据库结构；当前0015不因本批变化。最终本机同步和技术验证见VERIFICATION最新记录，产品验收仍由用户决定。


## v0.3.1 U2–U6 当前实现状态（2026-10-16）

U2设置/历史投影、U3侧栏折叠、U4聊天Run状态、U5-A节点资料面板与U5-B对话时间轴均已实现并按授权纳入一个统一产品验收门，尚待用户实际体验。U4只增加对既有持久化`RunEvent(type=text_delta)`的布尔存在投影；不返回事件payload、不伪称思考或工具阶段。U5-A新增节点资料表及节点级CRUD，U5-B在现有非虚拟消息列表旁加入基于稳定Message ID的定位控件；没有重构Gateway、消息存储或三栏Work布局。

当前仓库及正式`data/learning.db`迁移head均为`20261016_0015_node_resources`；U5-A经独立授权完成正式切换，F1也已受控同步。旧U2–U6开发阶段的0014及未同步记录仅适用于当时，不代表当前状态；F2/F3的同步以本轮验证记录为准。

## v0.3.1 U1 页面导航责任（2026-10-15；用户已验收 2026-10-16）

`web/src/navigation.ts` 是页面地址解析和 History API 的唯一责任：查询字段白名单、对象 ID 格式、上下文组合校验、push/replace/popstate 及离开拒绝后的历史协调。App 根据地址验证项目/Space/独立条目与来源，再传给原页面；同 Space 内 tab/node/session 改变不卸载整个 DomainWorkspace。Projects 选择、独立编辑器外部恢复和 DomainWorkspace 局部位置回调消费同一地址，不新增路由依赖或业务对象模型。`RecentLearning.tsx` 只读验证已有内容，有限本浏览器记录只含 route/openedAt，避免用有初始化副作用的 Space graph GET 校验最近入口。

普通地址恢复只读；显式“在来源继续”先校验原归属，再沿用 paused resume，许可不绑定为永久 Session ID 偏好。旧 `type:node` 焦点在 serialization 的纯解析责任转换为 `kind` 输出；freeze_context 复用解析后保留原验证和快照流程，GET 不调用冻结或写历史。无 Schema/迁移、网关重构、启动器或沙箱变更；正式同步与后端重启另获授权。

## v0.3.1 U2 历史与设置（2026-10-16；纳入统一验收）

`Settings.tsx`按“历史与运行记录、模型与API、执行环境、通用偏好”分区。历史由`HistoryCenter.tsx`消费新增只读`GET /history`；服务端`history/router.py`和`history/service.py`把现有LearningGraph、Session、Task、ExecutionRun与project可见Artifact投影成有界响应，不建历史模型、不改生命周期/归属合同。`get_default_workspace()`只读取得迁移已建立的默认Workspace，不因GET初始化身份。

API复用现有Workspace/生命周期过滤与列级`load_only`，避免加载Run结果等正文；游标绑定筛选上下文。历史搜索输入从App通用未保存业务表单守卫排除，以便导航来源页面而不弹错的草稿确认。History页面每次请求全量收集对象，再内存筛选/排序/分页；合成小样本约30ms，但不代表大数据性能。没有新增表、迁移、配置来源或模型网关状态机。历史Run在Settings上下文只读打开现有RunPanel，并隐藏取消/审批/Apply操作。

## v0.3.1 U3 侧栏与偏好（2026-10-16；纳入统一验收）

全局左栏折叠为图标rail，窄屏继续使用原抽屉；Work右侧讨论收起但保留组件身份、Session、编辑草稿和滚动读位。偏好使用版本化UI设置并兼容旧右栏key，不复用模型配置。短屏/窄屏响应式布局在CSS与Playwright中覆盖。

## v0.3.1 U4 聊天状态与停止（2026-10-16；纳入统一验收）

Learning Tutor、Work主聊天和辅助讨论复用`ChatRunStatus`与既有Run取消/观察。queued/running分别说明排队和等待；只有持久化真实`text_delta`存在时显示生成。chat Run没有可信工具事件，不显示工具执行状态；失败/取消/中断可读，明确重新发送创建新request_id，ACK不确定的同一提交则沿用原request_id。不称模型内部思考，不重构Gateway，不增加Run状态机或Schema。

## v0.3.1 U5-A/U5-B 学习资料与对话定位（2026-10-16；纳入统一验收）

节点资料表按稳定node_id关联；URL不由后端抓取，iframe使用不透明来源的严格sandbox和始终可见的外部打开。首次默认折叠；布局/比例/选中项偏好写入节点级localStorage，链接仍以数据库为真源。折叠不卸载Tutor。

时间轴从已有user Message生成轮次，依据data-message-id滚动定位；20轮逐条展示，超过40轮按连续组压缩并可从组内选择，提示词预览仅直接读已有消息文本。当前消息列表没有虚拟化/分页，定位更新不自动滚动到底部；全量长对话性能边界仍需在统一验收中体验。

## Work R1 前端草稿与运行观察（2026-10-14）

目标草稿由 useProposalRequestDraft 复用 sessions 的 message_composer/proposal_request CAS 接口；DomainWorkspace 负责用户选择保存会话及材料可选的 Proposal 输入，不改变后端授权。App 将提交登记和主动展开区分；RunStatus/useRunMonitor 在详情关闭时继续读取运行状态，RunPanel 复用同一观察结果。观察最多一个 SSE、两个短 Run/Artifact 读取，单请求 10 秒；事件缓存最多 256 条/256 KiB，截断提示可从持久化历史重读，终态摘要保留最近八个及当前打开详情。活动/待审批/待审阅状态保留，不让 UI 裁剪改变领域事实。

共享项目/Runtime/overview 刷新合并并发读取，10 秒取消停滞请求，核对当前项目 ID 后才展示目标编辑器或应用 overview；Project B 加载时不能保存到 A。写入 ACK 与读取失败分开，Run 一收到 ACK 即登记，失败读取不重放写入。退出仍沿用原生命周期协议。R1 仅前端和现有接口消费；R2 组合方式见下，不改服务进程、沙箱、模型预算、数据库或 Session 生命周期。

## Work R2 三栏组合（2026-10-15）

App 提供已有左栏的历史挂载点与固定高度外壳；DomainWorkspace 通过 React portal 将自己负责的 Work Space 历史放入左栏，保留主会话、领域动作与原页签。WorkDiscussion 独立管理辅助 Session 的读取、CAS 草稿、发送、轮询和离开保护；收起不卸载编辑状态，隐藏时暂停消息轮询。主辅共用既有接口，但 ID 不同且恢复时校验 Project/Space。辅助消息发送的不确定响应重试复用同一 request_id；新建会话响应完全丢失仍无幂等保证，不自动重放创建。

localStorage 仅记按 Project/Space 区分的主辅 Session ID 与展开偏好，不保存正文或凭据；刷新恢复只读，不隐式恢复暂停会话。主会话显式历史打开保留原恢复语义，辅助暂停历史单独恢复。异步加载可取消并限制 10 秒，序列守卫拒绝过期读取；主辅提交选择前读取对方同步 ID，避免并发选择同一 Session 后清空草稿。发送使此前主轮询失效，保存/发送期间跳过新轮询；保存响应保留之后输入，失败不覆盖文本。父工作区导航/退出调用主辅保护，运行观察复用 R1，辅助面板不承担进程或执行授权。未新增后端模型、Schema、Session 类型或 API。

## R1 模型调用总时限（2026-10-15）

R1 的 2026-10-15 补修获单独授权扩展到 `model_gateway/service.py`：非流式响应使用 asyncio 总超时，流式的响应头与每次读取共用绝对期限（180 秒）；超时上下文在 yield 前退出，避免生成器暂停时的定时取消传播给消费者。终态事件后关闭上游连接，不等 EOF。期限不改变预算或费用释放规则，取消与未知用量继续复用既有结算；不新增表、迁移或领域状态。DomainWorkspace 空材料入口复用已有 reading 页签，不增加材料模型或另建导入路径。

## 本机服务启动与退出（2026-10-14）

`scripts/start.ps1` 保留固定基础 CPython + 项目 venv 启动合同；桌面入口使用隐藏 PowerShell 调用 `start-desktop.ps1` 的 Detached 模式。`serve.py` 持有本数据目录的 OS 文件锁，在受保护 `control/launcher` 发布实例 UUID、API/Worker/启动器 PID 与创建时间；重复启动须同时验证注册身份、管理 API 的实例身份和 Worker 存活。占用端口或无有效实例时失败关闭，不按端口/进程名终止其他程序。

`runtime/processes.py` 持有真实进程句柄并核对创建时间，持续收集可确认的后代，排除快照后 PID 复用；已观察的短命父进程退出后，仍依据其退出时间识别子进程。退出先关闭新写入、提交既有 Run 取消，再由 Worker 完成清理，API 最后停止，启动器对持有的所属句柄限时清理并对账。`api_service.py` 使用原 uvicorn 生命周期；队列复用现有相关 Task/Practice/Approval 收尾，不新增数据库表、迁移或领域状态机。日志和信号仅位于私有控制目录。

不增加 Windows Job，不改变原生沙箱、浏览器管理认证、Run Bearer、预算或日常 Codex 配置。浏览器由系统打开并由用户关闭。完全脱离且未被观察到的祖先链、启动器被外力强杀和系统断电不属于已验证退出保证；正常原生执行、已观察短命父进程和重复启动/退出/重启有真实证据，详见验证记录。

2026-10-12 当前状态：S1–S6 技术实施与正式切换已有记录，源码和正式库 head 为 `20261012_0014_content_lifecycle`。本轮生命周期访问、错误脱敏、最终删除摘要缺陷已修复并自动验证，待最终用户产品验收；2026-10-13 用户授权重启正式 8000 的 API/Worker，当前已加载本轮补丁与新前端构建；实际启动证据见验证记录。模型事实见 [DOMAIN_MODEL.md](DOMAIN_MODEL.md)，接口见 [API_CONTRACT.md](API_CONTRACT.md)，运行证据见 [VERIFICATION.md](VERIFICATION.md)，授权/停止点见[活动计划](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。

## 当前访问与错误责任边界

`lifecycle/access.py` 在已有对象身份上集中判定 read/write/reference/share，Router 继续负责 Workspace/对象归属。原始接口、共享接口、聚合视图、Context 冻结、Run 入队和模型输入复用该规则。来源解析使用 Session、Proposal、source_run、ContextSnapshot 与冻结 Evidence；Proposal 没有 source_run 外键，仅使用同 Project、proposal 类型 Run 由服务端写入的 `result.proposal_id` 精确关系，不推断任意模型正文。归档 Origin 保留独立对象可用性；隐藏来源关闭派生正文，响应副本不会改写历史快照。

`lifecycle/graph.py` 核对内容的活动 Session、同 Workspace 来源依赖 Run 及审批；`state.py` 使用匹配的 archive/request_delete/finalize_delete 操作、revision 和依赖摘要。写操作与生命周期确认复用项目写锁，保护并发关闭边界。没有新增数据表、状态机或迁移。

Worker 在保存 Run.error 前使用现有 `security.py` 脱敏，保留异常类型和诊断；`serialization.py` 对旧 Run.error/RunEvent 的响应副本再保护。AppError 和校验错误响应也脱敏。历史数据库不会因读取而改写。

2026-10-13 C 批次已把验收后的 Windows 启动链和前端同步到正式 8000，原生离线/L0/联网探测通过、正式手工 Python 页面链已验证，execution_enabled=true；真实收费 Coding/Apply 未验证，C 产品验收待用户确认。本批没有 Schema/Gateway/预算规则变化或收费模型调用；历史行和关联文件对账保留。公开发布、永久 GC、完整跨关联 Project 掌握矩阵及 Memory 重设计仍属后续范围。

## S0 架构决策与历史调查边界（2026-10-10）

- 已确认：独立内容身份与组织上下文分开；Project/Space 通过关联组织内容，不是所有活动的必选归属。Learning / Work 独立使用；Space 同时支持多类内容并允许直接创建。
- 已确认并由 S2-LA 当前实现的产品合同：一个独立 Learning 条目可关联多个 Project/Space；所有入口指向同一身份和共享的当前版本流；Space 关联在所属 Project 汇总视图中去重。对应关联 Schema、Learning API 和只读组织视图已实现，当前只等待用户验收；这不包括旧组织 Graph 或其他内容类型关联。
- 已确认：Session 保持独立身份，Origin 是历史事实，Context 是当前继续原因，Association 可有多个；新上下文继续显式记录，消息与执行快照不可追写。删除 Project/Space 不静默删除内容、学习记录、证据或 Session；显式删除内容须展示关联影响并确认。
- 推荐方向：在现有领域责任模块中分开内容身份、来源、使用关联和状态作用域，复用既有版本/快照/许可机制，不建立重复内容、平行状态机或默认 Space 兼容绕过。此方向没有确定新的表、字段、接口、迁移链或框架，也没有取消对象和动作授权。
- 影响调查：现有 ProjectEntity 级联外键、项目材料/任务文件清理、Session/Task/Graph 强 Space 绑定、同项目引用验证、状态唯一键、写 Run 锁与 0005 默认分区回填。关联可用性须在后续批准合同中验证，不能直接删除当前权限和归属检查。
- Memory System 为 Deferred，不属于当前 v0.3 Stabilization；只在领域模型记录未来评估项，不设计 RAG、向量数据库、Embedding 或长期记忆架构。既有 Memory 实现与规则保留，本轮不扩展或重构。
- API_CONTRACT.md 已同步本批获准的独立 Learning 元信息接口；旧 Session/Task 等强项目/分区限制仍代表当前实现差距，不能作为完整目标关系已经实现的证据。后续接口调整、结构迁移、删除补偿及恢复仍须另提方案获批。

这些决策更新的是产品/架构边界。D1 的历史模型与副本验证不能自动通过新边界，正式源/库切换继续受门禁约束。

## S1 历史批次范围：基本入口，不扩展执行系统

S1-L 仅演进现有学习内容身份和元信息；S1-W 仅演进现有 Task 的手工创建/编辑/进度，与原执行事实分开；S1-P 复用 Project/Space 组织模型和接口完成结构导航。必要可空关联与 Workspace 访问边界只在具体领域处理，不全局放宽 ProjectEntity，不新增通用 Content 层或平行学习/任务表。

Learning/Work 基本路径不要求 Project Space、模型配置、Runtime readiness 或执行服务。新手工 Task 必须在进入旧运行链前被拒绝执行，不能以空项目、隐式 Space 或失败回退绕过权限；原执行路径与数据保留，S1 不恢复/重构 Worker、Gateway、沙箱、Run、预算或自动 Agent。Sessions 的 Origin/Context/Association 和历史快照继续按 S0 合同保护，不在 S1 新增 Session 生命周期实现。

其他内容类型的多项目关联、完整组织删除安全、旧数据映射、共享状态及 AI/执行能力继续按后续独立方案处理；不是三入口基本恢复或 S2-LA 的实现内容。详细模块、DB/API/前端影响及验证/回退只维护在活动计划，不在此复制提案。

S1-L 实现复用 LearningGraph，独立条目 Space 关联为空，Workspace 负责访问归属；组织图仍按旧 Space 路径访问，新增元信息 revision 与地图版本分开。前端 IndependentLearning 直接消费独立 API，不经过旧全局 Project/Runtime 刷新链；原 DomainWorkspace 保留项目内学习/历史访问。0007 当时仅在隔离夹具验证；正式库随后经 S6 受控切换。已有库普通启动仍拒绝隐式升级。

S1-W 复用 Task UUID，只在 Task 自身放宽组织/Proposal 关联；Workspace 是访问归属，creation_kind 区分 manual/proposal，元信息 revision 与旧运行事实分离。IndependentWork 直接消费 /work-items，自有加载/错误/刷新/离开保护；顶层 Work 进入独立列表，显式点击左侧工作 Space 进入保留的组织路径。旧 /tasks 读取对 manual 同样校验 Workspace，执行端点提前拒绝 manual，原 Proposal 执行语义不变。冻结 0008 接在 0007 后，只升级验收库的新隔离副本；原验收库、正式库、旧迁移、Worker/Run/Gateway 保持原状态。

S2-LA 为独立 LearningGraph 新增 `LearningGraphAssociation`，单条记录指向一个 Project 或 Space，并以 Workspace 校验阻止跨区关联。Project/Space overview 列出关联的独立 Learning 条目，Project 将 Space 关联去重。导航打开原 Learning ID，不复制 Graph、不迁移 Space 归属；关联移除不删除原内容。0009 的初次验证使用隔离库，后随 S6 正式切换；S2-LA 当时未修改掌握作用域、旧组织 Graph 或其他内容类型。

## 运行结构

React + TypeScript + Vite 前端 → 本机 FastAPI → SQLite。独立 Python Worker 领取持久化队列任务，通过 Model Gateway 调用 DeepSeek，通过 Codex App Server stdio 执行代码与处理审批。

Python 3.11、Pydantic 2、SQLAlchemy 2 async、aiosqlite、Alembic。前端构建后由 API 提供同源静态页面；开发时 Vite 转发 /api。API 只绑定 127.0.0.1。长任务不使用 FastAPI BackgroundTasks。

## 业务域

projects/spaces：组织与聚合；sessions：消息、草稿与上下文；learning：能力地图、节点与掌握状态；practices：练习与尝试；memory：候选、正式记忆；materials：快照、源码、静态分析、标注；work：方案、任务、成果验收；content_sharing/lifecycle：关联与生命周期；runtime：队列、事件、审批、Codex；model_gateway：Provider、Prompt、预算、用量。

数据模型在 D1 从 backend/src/models.py 拆至 backend/src/models/，保留 src.models 的导入位置。身份、项目、Session、学习、练习、资料成果、交付、Memory、AI 和 runtime 分域；Alembic 使用冻结 Schema，不导入后续可变模型。各业务域通过明确服务边界互相调用。项目阶段独立于分区，图版本和 Proposal 不可静默替换。数据库记录原始来源和日期。

新增 spaces/sessions/practices/artifacts/agents/navigator 服务复用现有 API、Worker 和 Gateway。后端在每次动作前校验归属、冻结 ContextSnapshot 和 Agent 策略；Session 不承担 Run 状态，页面和模型输出不拥有确认事务。业务结果由所属领域服务保存；最小成果版本写入及 Work 验收适配在 D2 完成，D4 只增加聚合浏览。

2026-10-09 历史迁移路线为副本执行 0004 基础、0005 回填、0006 约束及 legacy 归档；新 S0 合同要求重审该路线，不把默认 Space 绑定或当前 head 当成已批准目标。禁止长期双写的规则继续保留。正式切换前排除活动 Run/未审成果，停止所属 API/Worker 并使用 SQLite backup 及关联文件集备份；存在新业务或费用增量时拒绝自动覆盖。Spec 第 9 节和维护工具保留原操作记录，但不能绕过 S5 重审/演练、S6 单独批准及逐批用户验收。

## 外部接口

业务 API 前缀 /api/v1，JSON 对象使用 snake_case，时间使用 UTC ISO 8601，用户日期及每日预算按 Asia/Shanghai。详细交互契约见 API_CONTRACT.md。SSE 事件有递增 seq，支持 Last-Event-ID 补读。

DeepSeek Responses 为无状态接口，由系统组装完整历史。Gateway 对每次调用保留预算预留，按最终 usage 结算；中断而用量不明时不当作零费用。价格缺失显示未知。Codex 的用量事件只作交叉核查，不能与 Gateway 重复累计。

Codex 使用 Learning OS 独立配置和绑定 Run 的临时凭据连接本地 Gateway。真实 API Key 不进入任务工作目录、Prompt、浏览器响应或执行环境；本地保存使用系统级保护，不写入普通业务模型。开发者本身的 Codex 配置不修改。

本机管理 API 要求独立的高熵浏览器访问凭据，持久化于任务不可读取的 control 目录；启动器通过私有 HTML 的 URL fragment 引导浏览器建立连接，然后清除 fragment。公开 HTML/API 不分发凭据。管理请求（包括 SSE、资料导入、设置、验收）必须携带 `X-Learning-OS-Control`；仅健康检查公开，模型 Gateway 使用单独的 Run Bearer 认证。伪造本机 Origin 或持有有效模型凭据不能获取管理权限，避免联网任务通过宿主应用 API 绕过文件沙箱和用户验收。

## 执行与权限

练习通过 command/exec 在 scratch 目录执行固定 Python argv，默认禁止网络、限制输出与时长；HTTP/API 练习可显式授权网络。Work 在独立任务副本中执行，默认允许网络，可在启动前关闭；文件权限仍由 L0/L1 控制。网络选择作为严格布尔值保存到 Run，后续审批只允许已有授权范围，不追加宿主目录权限。禁止调用不带沙箱的 process/spawn。

Windows 默认显式使用 MXC。普通路径广泛只读，Learning OS 正式 data、backend/data、当前配置 data、项目与任务 .env、用户 .codex 及显式 CODEX_HOME 拒读；当前 scratch 任务是私有 data 中唯一的按 L0 读/L1 写例外，不能以控制目录、scratch 总目录或私有目录祖先作为任务根。数据库/WAL/SHM、DPAPI 密钥、浏览器控制凭据和备份均留在拒读范围。网络授权不扩展文件权限。启动环境保留 Windows 平台目录变量，排除模型密钥；Run Bearer 仅交给可信 App Server，不传给 task。PowerShell 使用只根植于任务副本的进程内 PSDrive。执行器关闭额外 Agent、Apps 和搜索工具，不自动设置系统用户、防火墙规则或退回无隔离执行。

原生探测验证离线、L0 只读和联网策略，包含 Python、PowerShell、普通文件读取、私有目录/单文件拒读、任务写入边界、环境过滤及目录外拒写；联网额外验证 localhost、HTTPS 与无管理凭据时 API 返回 401。哨兵均为合成文件，不读取真实私有正文。离线和 L0 通过后才启用离线，联网失败不关闭已通过的离线。指纹包含执行器、Python 基础路径/venv/版本/Windows token 状态、运行目录、文件策略及策略版本，有效期 24 小时。旧启动或策略探测不复用。

项目入口 start.ps1 根据现有 pyvenv.cfg 找到基础解释器，使用进程内 __PYVENV_LAUNCHER__ 保留现有 venv 依赖，避免 CPython venv redirector 的 Job 使 MXC 启动失败。该内部约定仅验证 CPython 3.11.4；runtime/python_launch.py 在业务启动前校验版本、路径、依赖来源与 Windows token，serve.py 对 API/Worker 子进程使用同一合同。它只启动可信服务；任务执行仍只有原生沙箱 command/exec。环境设置不写全局，版本或依赖变化失败关闭。serve.py 在 Ctrl+C/异常时清理所属服务进程树；不据此承诺宿主断电或强杀父进程时的同等行为。B-W 隔离接入获认可后，C 按另行授权同步正式启动与前端；不同部署上下文须重新验证指纹。

同一项目最多一个活动写 Run，SSE 事件持久化；Worker 崩溃后活动 Run 标为 interrupted，不自动重放副作用。执行成功 → awaiting_review，用户验收后 Task → done。验收应用文件前校验原始哈希，冲突拒绝覆盖；修改文件备份并可回滚。

导入只读取用户指定本地目录，跳过密钥文件、依赖、构建文件、二进制、符号链接与 Windows reparse points。代码解释引用快照的文件和行号。静态调用链与推断关系分开显示。

## 验证

使用真实临时 SQLite 测业务规则，仅在服务边界替换模型和 Codex。真实 DeepSeek 与 Windows 沙箱另外运行集成检查，未通过不得以模拟测试宣称通过。原生沙箱不提供容器级 CPU/内存隔离。

## v0.3.2 实施边界（2026-10-24；待统一人工验收）

现有 React/FastAPI/SQLite/Worker/Gateway 栈保持。LearningWorkspace 唯一负责节点分屏与界面偏好；NodeResourcePanel 只呈现安全外链，LearningMap 使用真实 GraphVersion 边，纯布局上限200节点/500边。LearningPlanner 消费 learning/planning.py 的工作区 CAS、不可变候选和历史会话绑定，讨论继续复用原 Session/Message/Draft；候选生成冻结最多40条已保存讨论、合计32000字符，截断显式记录，未发送草稿不入上下文。

practices/interaction.py 负责受限练习状态、确定性检查和建议决策，practice_interaction_handler 通过既有 Worker/Gateway 生成协作结果。CodeMirror 仅编辑练习内部文本，无文件系统或编译权限；建议按基线修订及文件hash显式接受，不触及正式项目文件。私有 grading 独立保存，公开 API、Run/SSE及协作模型上下文不返回答案。历史仍由 history/service.py 投影，不新建历史状态机。

冻结迁移0016规划、0017交互仅升级合成环境；正式0015与关联资产保持，正式切换另行授权。领域字段与API分别见 DOMAIN_MODEL、API_CONTRACT，验证与未覆盖边界见 VERIFICATION。没有引入新Provider、C++执行器或绕过沙箱。


## 2026-10-30 v0.3.3 工作区归并事实

固定主源码目录为 `E:\learning work`，分支 `codex/v033-learning-experience`。0018持久开发验收数据位于本目录 `data/control/b2-acceptance-8c8be864c0c44ccbbb50e1cf7dcad8e8`；18770后端与5183开发前端绑定同一环境。旧0015库原样保留在 `data/learning.db`，未合并其业务数据。旧worktree与历史保护/测试目录保留。证据和验收状态见VERIFICATION的E1记录。
