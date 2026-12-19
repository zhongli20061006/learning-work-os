# Learning OS 验证与验收记录

## v0.3.3 整版验收与稳定检查点（2026-12-19，USER_ACCEPTED）

用户针对 18770 上包含两轮修复的整版明确确认“整版验收通过，合并到本地 main 并标记 v0.3.3”。本结论覆盖 B9、后续整改、界面改版和两轮修复，下方历次待验收状态按当时事实保留。应用代码为 `6075c1d9`，同步记录为 `3ebb12fc`，本轮仅更新 README、本地 SVG 和验收文档。

本地 `main` 基线 `df1fc720` 是开发分支祖先，无独有提交。采用快进合并，稳定检查点为附注标签 `v0.3.3`。补验启动绑定、解释器、旧库拒绝路径和合成副本升级恢复共 22 项通过。README 的 Python 样例输出 5，3 项单元测试通过。离线 Chromium 核对桌面和 390 像素宽布局、本地链接、三张主题快照及动效页头。未在外部托管平台渲染或全新机器重装。未更改服务、正式库或持久验收库，未对外推送。既有真实模型、沙箱和超长输出验证限制仍按下文记录。

## v0.3.3 两轮审查修复与 18770 同步（2026-12-19，验收前记录）

用户要求一起修复两轮发现，按 DeepSeek 规格设置 Token 上限，去除各任务写死的输出上限，同步至原 18770 统一验收。开发分支 `codex/v033-learning-experience`，包含 `9bfb7713` 和 `6075c1d9`。下方历史复查中的未修复项和 32,768 限制已由本节更新。

- **Work**　合成项目复现成功应用后重启、交付插入失败、归档交付和无来源排队 4 项失败，修复后通过。已提交日志在重复恢复时保留文件，确认未提交才按哈希补偿。用户修改、损坏的备份、未知运行或其他应用目录均不强制恢复。新交付关联原运行的差异与测试版本，不复制私有正文。归档交付空间拒绝新确认和排队，旧任务可读。
- **学习与设置**　浏览器延迟消息 2.45 秒，学习讨论仍显示回复，Work 主会话收到其他客户端暂停。首轮草稿 GET 503 后自动重取并以正确版本保存。路线、练习生成与点评、练习辅助及交接统一使用网关设置，截断诊断读取该请求实际额度。按 [DeepSeek 模型规格](https://api-docs.deepseek.com/api/list-models/)，上下文合计 1,048,576，输出最多 393,216，含推理。单次总预算需另留输入与请求开销，2,000,000 字节和时限保护保留。未调高已保存的 4,096 输出和 100,000 单次预算。
- **技术回归**　隔离后端非集成测试按组 180、145、136 项通过，范围交叠，末组复核文件恢复与生命周期。Ruff、TypeScript 无增量检查、Vite 独立构建和相对 main 的空白检查通过。主脚本由 1,053.72 kB 降至 426.02 kB，最大 JS 分块 445.31 kB。Playwright 分组去重 56 项通过。首轮 31 项通过后在修改 Vite 配置期间测试服务中断，后续 16 项受影响。补跑含扩展练习和共创，共 23 项通过，另 2 项更新旧练习入口选择器、暂停测试时钟保持未保存条件后通过。共创用例通过时，测试服务有一次取消请求后关闭 SQLite 连接报错（`no active connection`），未确认影响线上，保留诊断。未验证真实模型、实际费用、超长响应、原生沙箱或真实项目写回。
- **原入口同步**　核实原受控实例，待运行、审批和待验收执行均为 0，无应用日志。在线备份通过 SQLite 完整性、外键和逐表核对。受控退出后沿用 0026 启动，API 17128、Worker 71316，实例记录匹配且心跳正常。全部 78 个候选资源经 HTTP 核对哈希，保留旧分块。18770 无头浏览器只允许本机 GET，设置页验证 1000 清空再输入 10000、393216 合法、393217 越界，无提交。复核除 runtime_state 外全部 78 张表、24 个资料文件、私有入口和控制凭据指纹一致，含 5 个项目、23 个会话、30 条运行及 11 条用量。正式库 0015 文件哈希不变。
- **验收与回退**　通过原私有入口刷新，核对“设置与用量 → 模型与 API”、学习讨论与草稿、旧 Work 会话及任务。应用文件只用可丢弃样例。日志与回退资料位于忽略目录 `data/control/task-temp/v033-unified-9bfb7713-1219/`，其中 `rollback/` 保存旧前端、验收库一致性副本和核对信息。若需回退，先保全新增记录和费用，停稳后恢复原静态资源与本轮前的后端代码。无需迁移或用旧库覆盖新数据。未合并、打标签或推送，未启动科研 Work 升级。

## 模型预算输入与学习板块复查（2026-12-19，历史基线）

基线 `codex/v033-learning-experience` 的 `337e2ef0`。仅修改设置页、对应浏览器用例和责任文档。未改后端限额、密钥、持久数据或在线资源。原 18770 仍需同步修复后才能体验。

**输入框修复。** [原设置页用例](../web/tests/v033-b8-page-image.spec.ts)增加键盘清空和逐字输入。修复前选中 1000 后退格，实测返回 0。修复后五项预算均可清空重填，最大输出可直接改成 10000，空值与 32769 无法提交，32768 通过范围校验，最大输出高于单次预算时禁止保存。模拟保存核对五项均提交数值。验收可在“设置与用量 → 模型与 API”复核，查看提示和输入无需发起模型调用。

**技术结果。** Playwright 隔离环境中预算编辑、已保存表单离开、执行状态故障下的设置访问和密钥遮蔽共 4 项通过。修复后首次启动测试进程异常退出，核对并清理本轮遗留的两个测试服务后重新完整通过。TypeScript 无增量检查与隔离 Vite 构建通过，仍有主分块体积警告。直接验证 SettingsUpdate 接受 1、10000、32600、32768，拒绝 0 和 32769。未做真实模型调用、真实计费或原生沙箱验证。

**学习板块审查，以下三项未修复。** 另用现有活动讨论测试页及模拟接口注入两种异常，两个探针均复现故障，单独于上述 4 项回归计数。复现限于浏览器组件和本地网关函数，未推断真实数据丢失。

| 风险 | 本轮证据 | 建议 |
| --- | --- | --- |
| 高 · [讨论消息延迟](../web/src/learning/ActivityDiscussion.tsx#L136) | 消息读取固定耗时 2.45 秒，页面每 1.8 秒启动新读取且只接收最新编号。8.4 秒内请求 5 次、4 次返回，显示消息数为 0，输入框不可用。恢复正常延迟后内容出现。 | 上轮未结束时跳过定时读取，保留切换会话和迟到响应保护，给无响应的读取设置超时。 |
| 高 · [首轮草稿读取失败](../web/src/learning/ActivityDiscussion.tsx#L140) | 首次草稿 GET 返回 503，后续轮询只拉取会话与消息。观察期草稿读取共 1 次，输入后发送按钮可用，点击后草稿保存及消息发送均为 0 次。[发送函数](../web/src/learning/ActivityDiscussion.tsx#L227)缺少草稿时直接退出。 | 明示草稿加载状态与重试入口。草稿版本就绪后再允许发送，恢复读取时保留用户输入。 |
| 中 · [截断提示](../backend/src/runtime/practice_handlers.py#L77)与[实际网关限制](../backend/src/model_gateway/service.py#L354)有偏差 | 用合成请求与缺少用量的截断响应核验。用户上限 4096 时节点出题实际采用 4096，提示可显示预设的 8192。用户上限 1000 时路线请求实际采用 1000，[错误信息](../backend/src/runtime/domain_handlers.py#L655)仍可显示 4096。 | 将请求实际采用的上限传给诊断逻辑，并区分输出用量、任务上限和用户上限。 |

用本地准备函数核对将用户上限设为 10000 的合成请求。普通对话取 10000，节点出题取 8192，路线生成和练习点评取 4096。单次总预算还需覆盖输入估算及请求开销。未更改用户实际配置，未将本次检查记为整版验收。

## 界面改版 Batch 4（2026-12-13，WAITING_FOR_USER_ACCEPTANCE）

分支 `codex/v033-learning-experience`，起点 `8daa50b8`。本地前端和测试变更，未修改后端、数据库结构或正式数据。尚未推送，未部署到 18770。

### 实施与复核入口

| 提交 | 复核方法与结果 |
| --- | --- |
| `c46d0956` Work 首页 | 测试 1366×768、1024×768、390×844 的 30 项目长标题列表，手机另测 0 和 1 项。新建任务在首屏，末项可选，收起历史仍能聚焦原表单。测试取消离开、深链重开、409 保稿和关联返回。 |
| `29d518cd` Explore 与项目 | 从 Explore 首页进入。读取失败可重试，空列表可创建项目。已有项目可以选择项目、前往项目结构管理空间或选择可读空间。筛选不触发表单离开提示，切回上页保留选择。Explore 工作空间深链仍需同时指定项目和空间。 |
| `21ba7e8c` 记录、记忆、设置 | 记录提示说明当前空间及暂停边界。验证本主题、项目、个人记忆及其他主题隔离，来源失效禁改，取消删除零写，确认时带修订号和请求标识。模拟执行环境 503 后可搜索历史、查看遮蔽的密钥输入框和切换主题。 |
| `265793c9` 字号和截图 | 首页、项目、记忆、记录和设置使用现有字号变量。核对空间状态中文标签、长标题换行、页面无水平溢出。费用表可聚焦，在 1024 和 390 宽度验证局部横向滚动，切换主题后定位表格再截图。 |

### 隔离验证

从 `web` 目录执行[计划第 5.1 节](PLAN_UI_UX_REVAMP_AND_THEMES.md)列出的用例，使用 `npm run test:e2e -- --workers=1`。最终各组通过 `--output=../data/control/test-temp/batch4-final-mxls8ppn/<组名>` 独立保存结果。按最终执行计数，不重复计算定向测试或中断前的结果。

| 组名 | 用例 | 通过 | 退出码 |
| --- | --- | ---: | ---: |
| work | work-layout | 25 | 0 |
| theme | ui-themes | 12 | 0 |
| rest | u1-home、u1-navigation、f1-project-navigation、history-center、v033-b6-memory | 39 | 0 |
| ws | workspace 独立任务与设置预算 | 2 | 0 |
| extra | workspace 冲突保稿、学习与任务关联、项目创建和独立学习 | 6 | 0 |
| support | f3-lifecycle、v033-b2-material-library | 5 | 0 |

合计 89 项通过。`npm run typecheck` 与 `npm run build -- --outDir ../data/control/test-temp/batch4-build-e703c488` 均退出 0。构建使用独立临时目录，保留现有 `web/dist`。Vite 提示主 JS 分块压缩后为 1,052.64 kB，超过 500 kB 的警告阈值。本批未调整打包策略。

主题矩阵通过侧栏快捷入口切换 paper、tech-light 和 tech-dark。每个视口覆盖概览、共创、地图、节点、Work、学习首页、项目、Explore、记忆、记录、用量、偏好，共 108 张组合图。保留原有三张 1366×768 像素基准，其他组合检查样式、对比度与关键几何边界。Work 另有 5 张不同项目数的首屏图。仅抽查了部分截图。

首次七文件串行回归通过前 67 项后，辅助讨论读取遭遇连接重置，后续 8 项无法连接 5174。断连根因未定。9 份失败跟踪留在本机 `data/control/test-temp/batch4-final-mxls8ppn/interrupted`。改用独立测试服务分组运行原 76 项，未跳过用例或降低断言。

人工验收请使用包含本批提交的前端，重点复核 Windows 真实字体与缩放、触屏滚动、长项目列表和设置表格。测试使用本地隔离项目与模拟响应，未验证真实模型、实际账单或全仓全部用例。回退可按表格逆序撤回对应代码与测试，保留已有用户数据。

## 界面改版 Batch 3（2026-12-13，WAITING_FOR_USER_ACCEPTANCE）

分支 `codex/v033-learning-experience`，起点 `8d792369`。本地实现及回退单元见[改版计划第 3 节](PLAN_UI_UX_REVAMP_AND_THEMES.md)。未修改后端、数据库结构、正式资料或持久验收实例，未推送，未部署到 18770。以下为隔离验证，不能代替用户验收。

### 实施与复核

| 范围 | 复核入口与验证结果 |
| --- | --- |
| 共创、地图 | 在 Learning → 学习地图打开路线共创。验证空白与长输入、发送、取消、已有候选、失败恢复和窄屏跳预览。新版本三节点夹具在 1366×768、1024×768 均有三个完整可点的节点，在 390×844 至少有一个。另测手动缩放恢复、键盘、列表和 40 个长标题节点。 |
| 概览 | 合法位置、目标失效、有路线无位置、无路线无位置仅有一个主操作。读取失败可重试，每次尝试只读一次，初始读取没有业务写入。 |
| 工作台 | 验证无题时的单一练习按钮、选题后的切换与更换、弹层互斥、Esc、运行详情焦点及手机可见按钮最小 32×32。实测节点导师与步骤辅导草稿在切布局与主题后保持独立，未增加业务写入。代码编辑器验证换文件、换肤、撤销和重做。 |
| 外观 | 侧栏色板和设置 → 通用偏好双向同步。覆盖三种有效主题、未知值、损坏 JSON、旧偏好、偏好键读写受限、刷新、折叠栏键盘选择。验证启动内联属性和挂载后颜色。三套主题下检查代表控件、禁用与悬停发送按钮的计算色及对比度。 |
| PDF | 深色下柔和反色与原稿白底往返，再切浅色和深色。校验文字原生选区、位置、页码、缩放、画布像素、原件请求与写请求，预览缩略图保留原色并取消发送。另测 Word 选文、图片发送确认及讨论草稿。 |

### 自动验证

工作目录为 `web`。执行 `npm run typecheck`，按[计划第 5.1 节](PLAN_UI_UX_REVAMP_AND_THEMES.md)运行两组 `npm run test:e2e -- --workers=1`。统计按每组最终回归计，不重复计入定向复现或基准生成。

| 组别 | 用例数 | 退出码 |
| --- | ---: | ---: |
| 共创、地图、节点工作台和学习导航 | 43 | 0 |
| 主题矩阵、PDF、Office、讨论、页面图片 | 27 | 0 |
| 追加 `v032-planner-boundaries.spec.ts`、`v033-b6-memory.spec.ts`、`v033-b7-handoff.spec.ts`、`v033-b6-resume.spec.ts`、`v032-practice-workspace.spec.ts` | 16 | 0 |
| 追加 `u1-navigation.spec.ts`、`work-layout.spec.ts`、`history-center.spec.ts` | 42 | 0 |

类型检查退出 0。计划两组 70 项，追加 58 项，共 128 项通过。追加回归沿用同一单 worker 命令前缀，文件名如表。

- 主题矩阵在 1366×768、1024×768、390×844 以三套主题打开概览、共创、地图、含 PDF 的节点、Work、记录详情、设置预览。每次通过 `testInfo.outputPath` 输出 63 张页面图，另有 PDF 白底、抽屉、练习弹层、运行详情等 10 张图。编辑器局部图由 `v032-practice-workspace.spec.ts` 生成。抽看代表页面，未逐像素人工检查所有组合。仓库只跟踪 `web/tests/ui-themes.spec.ts-snapshots/` 下三张 1366×768 基准，差异比例上限 0.002。首次缺图时 Playwright 写入基准并报告缺失，目检后以不更新快照的命令回跑。
- 最终构建使用进程专用 TEMP/TMP 与 `npm run build -- --outDir ../data/control/test-temp/batch3-build-20261213-1505`，退出 0。检查产物中同步主题脚本先于主模块与样式引用。主 JS 块约 1050 kB（gzip 约 321 kB），Vite 提示超过 500 kB，本批未调整打包策略。原 `web/dist` 未覆盖。
- 开发中遇到隔离服务残留、一次主题矩阵超时和连接拒绝。一次组合回归在 Word 用例清理项目时连接重置，后续 10 项无法连接 5174，失败跟踪单独保留在本地 `data/control/test-temp/batch3-5174-20261213-1500`。断连根因未确定。新隔离环境完整重跑通过，未放宽断言。默认系统临时目录一度拒绝 esbuild 清理临时文件，改用上述独立目录。另复现浅色悬停发送按钮白字浅底，修复后对比度大于 4.5。
- 待人工复核 Windows 实机字体、刷新瞬间观感、触屏和软键盘、长内容、扫描件及彩图。浏览器尺寸模拟与合成资料无法覆盖这些真实体验。未验证真实模型推理，未进行全仓或后端全量回归。手工复核需使用包含本批提交的前端，既有 18770 构建未同步。按计划逆序撤回相应本地提交即可回退，保留业务数据、历史和原始资料。

## 界面改版 Batch 2（2026-12-13，WAITING_FOR_USER_ACCEPTANCE）

分支 `codex/v033-learning-experience`，起点 `e5acd7ec`。按[改版计划第 5.1 节](PLAN_UI_UX_REVAMP_AND_THEMES.md)在 `web` 目录运行 `npm run typecheck`，再用 `npm run test:e2e -- --workers=1` 串行验证。最终类型检查退出 0，导航与 Work 四文件 51 项、资料与阅读三文件 11 项均全部通过，两组退出码均为 0。共 62 项，命令见计划第 5.1 节。

中途一次导航回归在进入 Work 空间时超时，随后 8 项访问本地测试端口 5174 时收到连接拒绝。首次超时原因未确定。重启隔离测试服务后完整重跑，保留原断言和超时设置。

| 子项 | 旧行为复现 | 自动验证与人工复核路径 |
| --- | --- | --- |
| 2.1 | Learning 侧栏夹具列出 5 个空间，符合条件的仅 2 个。Work 创建后进入 Learning，列表为空时缺少出口 | 对照侧栏与直达，检查纯阅读、只学习、混合能力与归档筛选。Work、Learning 各自进入对应空间，Projects 留在项目结构。无匹配或查询失败时可查看已创建的项目，避免重复提交。 |
| 2.2 | 错误修订无法返回地图，Explore 地图、记录、阅读讨论、记忆切页失败 | 用不匹配的合法修订 ID 进入错误页，返回后地址只含四个主参数且可刷新。混合空间从 Explore 打开地图或记录切到同项目同空间 Learning。阅读讨论及纯阅读记忆保留 Explore。检查刷新、后退、前进及无效附属参数。 |
| 2.3 | 概览中上传 PDF 按钮禁用，旧快照的续学路径未恢复 | 两份未解析 PDF 中明确打开非首份，核对标题、原件请求及画布，首次只写一次续学，刷新不写。检查空库、删除、缺文档、找不到目标、错误摘要与路径、越界行号。旧快照定位到第二行。 |
| 2.4 | 抽屉缺少展开状态，历史加载失败后按钮失焦，项目创建成功但空间查询失败时备用入口被遮挡 | 390×844 下检查首焦点、正反向 Tab、Esc、遮罩、嵌套新建弹窗、草稿拒绝离开、后退、空间切换、Work 历史失败再重试及创建后空间查询失败时只提交一次。640→641px 解除隔离并恢复滚动。 |

使用隔离 Playwright 服务。能力组合、旧快照和部分失败响应使用受控夹具，PDF 用测试生成的原件。未操作持久环境或正式库，未验证真实模型、真机及读屏器。用户可在本地新版按表逐项复核。若需回退，按 2.4 至 2.1 逆序撤回对应提交，保留 Batch 1 和用户数据。

## 界面改版 Batch 1（2026-12-12，WAITING_FOR_USER_ACCEPTANCE）

基线 `codex/v033-learning-experience` 的 `82c0968c`。在 `web` 下按[计划第 5.1 节](PLAN_UI_UX_REVAMP_AND_THEMES.md)运行 Batch 1 指定命令。最终 `npm run typecheck` 退出 0，随后六文件 Playwright 单 worker 55 项全部通过，退出 0。

| 子项 | 修改前定向复现 | 修改后自动验证及人工复核重点 |
| --- | --- | --- |
| 1.1 | 学习记录三状态出现写操作，设置来源离开后从托盘重开可写 | 学习记录与设置各查排队、待审批、待验收，关闭再从托盘打开仍只读。保留原工作区可操作对照。 |
| 1.2 | 点乙显示甲，地址被拒后仍切页 | 点乙后标题、选中项、地址与唯一的续学 PUT 指向乙，刷新一致。取消换题保留代码和续学版本，无参数入口及无效地址不写续学。 |
| 1.3 | 地图、资料、讨论、Work 主列表打开暂停历史均会 POST resume | 四个入口打开后依然暂停，编辑器禁用。点击恢复后仅一次 POST，编辑器可用。保留节点会话及 Work 辅助讨论对照。 |

首次重跑 Work 前将两处截图改用 `testInfo.outputPath`。F1 旧记忆用例在造数时返回 422，按现有接口补齐请求 ID 和确认版本号，保留原断言。空测试库首次并发加载设置时曾遇到配置唯一键冲突，新增设置用例先读取一次配置。此处只处理测试准备，未修复后端初始化并发问题。

仅隔离浏览器测试，历史运行三状态使用受控响应。未对真实模型、持久库或 18770 做验收，未单独模拟通知点击和所有延迟排列。待用户在本地新版复核上表。回退按 1.3、1.2、1.1 逆序逐项撤回对应提交，避免影响其他改动。

## 节点练习生成失败透传／LaTeX 容错与浮层层级修复（2026-12-06，WAITING_FOR_USER_ACCEPTANCE）

基线为 `codex/v033-learning-experience` 的 `f042ada`。针对「线性代数 -> 向量与线性组合」生成节点练习失败且仅显示笼统 `Practice generation or review did not complete.`、以及「在练习中应用」浮层与右侧「运行详情」抽屉重叠的问题，完成后端诊断透传、LaTeX JSON 容错与前端浮层互斥／层级修复。

- **根因对账**：只读查询 `e8` 验收库失败 Run `963a1f42-b853-44e9-9e6b-74caebb92de6` 确认底层为 `deepseek-flash` 输出触及 `max_output_tokens=4096` 导致 `status="incomplete"`，但原处理器将异常包装为笼统 `Practice generation or review did not complete.` 且未写入诊断 `run_event`；同时网关 HTTP 超时本即为 180s。前端 `LearningNode.tsx` 未在点击「查看运行详情」时关闭「在练习中应用」浮层，且 `.learning-workspace-entry-popover`（`z-index: 35`）高于 `.run-backdrop`（`z-index: 30`）。
- **后端修复与验证**：`runtime/domain_handlers.py` 的 `parse_json_output` 增加双阶段 LaTeX 反斜杠修复回退并保留 `JSONDecodeError` 根因；`model_gateway/service.py` 精简 `node_practice_generate` 提示词并要求 JSON 双转义 LaTeX；`runtime/practice_handlers.py` 启用 `json_object` 模式、按配置上限请求 `8192` tokens、写入 `model_incomplete`／`model_output_invalid`／`model_retry`／`model_call_failed` 事件与具体中文错误，并为 `node_practice_generate` 提供 1 次自动压缩重试（`practice_review` 保持单次调用）。后端 `test_node_practice.py`、`test_runtime_handlers.py`、`test_practice_interaction.py`、`test_gateway.py` 合计 **99 项通过**（更新 1 项旧断言以匹配 JSON 模式，新增 LaTeX 反斜杠修复、`max_output_tokens` 重试成功、三类失败透传与超时透传回归），涉及 5 个 Python 文件 `ruff check --no-cache` 全通过。
- **前端修复与验证**：`LearningWorkspace.tsx` 与 `LearningNode.tsx` 同步关闭「在练习中应用」浮层并支持 `Escape` 与顶栏浮层互斥；`styles.css` 将 `.modal-backdrop, .run-backdrop` 提升至 `z-index: 1200`，`learningWorkspace.css` 将工作区浮层降至 `25`–`28`；`ui.tsx` 的 `useDialog` 关闭抽屉后避免把焦点退回隐藏节点；`RunPanel.tsx` 增加节点练习状态提示并在失败 Run 自动展开 `事件记录`；`PracticeStep.tsx` 与 `practiceWorkspace.css` 接入既有 KaTeX `<Markdown>` 渲染练习题干与选项公式。`npm run typecheck` 通过；Playwright `v032-learning-workspace.spec.ts` 与 `v032-practice-workspace.spec.ts` **15 项通过**（含新增浮层关闭／层级／焦点恢复／事件展开与 KaTeX 公式渲染用例）。测试均使用隔离合成数据与模拟供应商。
- **受控重建与重启**：备份旧 `web/dist` 至 `data/control/task-temp/f042ada-dist-before`，确认零活动 Run 后优雅停机旧实例 `6fe182acfd984594a4a57399b43e415d`（HTTP `202`，释放 18770），执行 `npm run build`，经 `scripts/start-v033.ps1 -NoBrowser -Detached` 启动新实例 `385411bf7be34ec5a81591c4bb646993`（Worker PID `58512` 在线，`pending_runs=0`）。验证 `/api/v1/health` `200`、匿名 `/api/v1/projects` `401`、受控 `/api/v1/projects` `200`，首页与 `index-DP8plouX.js`／`index-DiI5V4hL.css` 响应哈希与新 `web/dist` 一致。`e8` 库保持 `20261128_0026_page_images`（`quick_check=ok`、外键违规 `0`），正式库 `0015` SHA-256（`6FFBCF614090B58008DB55639632509CE6C0ABD706155244EBDA3796CB2F1850`）保持不变。本轮临时目录已清理，两项既有 PNG 删除保持未暂存。

当前状态为 `WAITING_FOR_USER_ACCEPTANCE`；真实 DeepSeek 供应商生成「线性代数 -> 向量与线性组合」节点练习的效果与费用体验待用户人工复测确认。

## 路线共创 AI 优先双栏与生成纠错（2026-12-06，WAITING_FOR_USER_ACCEPTANCE）

基线为 `codex/v033-learning-experience` 的 `4c7adf4`。空白路线可从左侧输入或快捷方向启动，手工微调可先保存再交给 AI 修订。右侧显示候选、前置关系与变更统计，确认启用沿原路线指针操作。运行中的任务可以取消或同步状态，草稿在生成期间继续可编辑。跨图请求保持正文读取门禁，通过显式操作返回当前讨论。

- 后端 **115 项通过**，覆盖规划 API、运行处理、历史、节点练习及模型网关。Ruff 检查后端改动和浏览器 Python 夹具通过。先复现说明文字与围栏导致解析失败、空白项目入队失败、坏输出缺少纠错；修复后核验 JSON 模式、格式和结构纠错、两次失败稳定落盘、截断恢复、取消、内容过滤与预算边界、同轮并发拦截。纠错最多一次，向模型附带的是仅保留格式标记的片段。候选指针与助手摘要在同一事务发布，草稿仅在修订匹配时清除。
- `npm run typecheck` 和 **24 项 Playwright** 通过。包括规定的规划、跨图边界、工作区、历史、导航和 R1 排队用例，以及空白只读打开／刷新、中文输入法与胶囊增高、首次发出时继续输入、快速完成的候选刷新、手工调整后修订与启用、格式失败与取消恢复。测试使用隔离数据，模型通过模拟供应商的 SSE 响应驱动。
- 清理本轮测试子目录后，确认活动 Run 为零，原实例 `8af1cacdf32f4c928e9971b87817ee40` 经 `202` 优雅退出并释放 18770，再执行 `npm run build`。构建成功，Vite 仍提示混合导入和大文件分块。沿原 `scripts/start-v033.ps1` 启动实例 `6fe182acfd984594a4a57399b43e415d`。API 健康返回 `200`，受控与匿名项目读取分别返回 `200` 和 `401`，Worker 在线且待处理 Run 为零。首页、主 JS、CSS 和 PDF Worker 的 HTTP 响应与新构建哈希一致。
- 验收库仍为 `20261128_0026_page_images`。完整性和外键检查通过，78 张非运行时表、29 个业务关联文件及控制文件指纹一致。正式库仍为 `20261016_0015_node_resources`，数据库文件指纹一致。两项既有 PNG 删除仍为未暂存改动。

原静态资源备份位于 `D:\pip_tmp\learning-os-4c7adf4-planner\old-web-dist`，对应源码前态 `4c7adf4`。本轮在原 18770 停待人工验收，真实供应商生成效果和费用体验待确认。

## 练习 AI 点评验收反馈（2026-12-06）

只读对账确认 17:27 的本地步骤检查未满足规则。随后同一练习的 AI 点评 Run 已收到供应商的完整响应，但输出无法解析为 JSON，点评因而失败。17:35 的成功 Run 来自「解释这一步」。两次模型 Run 的用途不同。

点评请求已启用 DeepSeek Responses API 的 JSON 模式，继续核验点评字段和内容范围。遇到格式错误、空白响应或缺失字段时，提示本次未生成点评，用户可手动提交。隔离回归先复现未声明 JSON 模式及英文错误，再验证失败留档、有效重试生成一条点评、失败时只有一次模型调用。练习与网关合计 **75 项通过**，Ruff 通过。本轮使用模拟供应商验证新请求与响应处理。

确认零活动 Run 后，原 18770 经 `202` 优雅停机并由原脚本重启。新实例 `8af1cacdf32f4c928e9971b87817ee40` 的 API 与 Worker 在线，现有前端四个关键资源哈希匹配。验收库 `0026` 的 78 张非运行时表、29 个业务文件及正式库 `0015` 文件指纹一致。本轮继续等待人工复测真实点评。

## v0.3.3 节点导师与动手练习验收整改（2026-12-06，WAITING_FOR_USER_ACCEPTANCE）

基线为 `codex/v033-learning-experience` 的 `d7fb8e4`。节点内上传自动关联当前节点。「部分可读」在上传进度和已关联列表同步显示，Word 正文与解析详情均可读取。划词「询问导师」保留原输入并聚焦，带尾部空白的问题可以一次提交，引用冻结进消息快照。引用变化时提供同步重发，需确认的计划仍须显式确认。

- 后端指定 B2、B4、B5 引用及练习套件 **58 项通过**，相关 Python 文件 Ruff 通过。带预览 token 的尾空白用例在修复前复现 `409 REFERENCE_SET_CHANGED`，修复后带与不带 token 均返回 `201` 并冻结完整引用。超引用限制且未经确认仍返回 `409`。Windows XLSX 测试复验仅对隔离测试进程设置 `OPENBLAS_NUM_THREADS=1`，读器仍使用原内存上限。
- `npm run typecheck` 和指定 **40 项 Playwright** 全部通过，涵盖 A1、B2、B4、B5、B6、B7 和 v0.3.2 工作区。新增覆盖节点 Word 上传后关联和部分可读、划词后的真实 `201`、顶栏和菜单、输入框增缩和 Enter／Shift+Enter／IME、引用冲突恢复，以及动手练习的双 Tab、步骤栏可见、编辑器宽度、快捷提问提交与回复回流、已发送问题切轮后保持清空。交接确认、原请求重放与跨版冲突通过回归。浏览器验收使用隔离合成数据，练习模型回复使用模拟供应商。
- 旧实例 `b0c50a0ad6ac4d7c8e30edfe6defc0dc` 无活动 Run，经 `202` 优雅停机，确认进程退出及 18770 端口释放。生产构建首次受 D 盘系统临时目录权限影响，改用 `.task-temp/d7fb8e4-vite-build` 后通过。新实例 `1471e6a7aa5d4fa69dfb66796344df02` 经原 `scripts/start-v033.ps1` 启动，API PID `6404`，Worker PID `57312` 在线，活动 Run 为零。健康和受控项目读取返回 `200`，无凭据的项目读取返回 `401`。首页、主 JS、CSS 和 PDF Worker 四个响应与新构建字节一致。
- `e8` 验收库仍为 `20261128_0026_page_images`，完整性和外键检查通过，78 张非运行时表与 26 个业务文件指纹一致。验收绑定与浏览器控制凭据指纹一致。正式库仍为 `20261016_0015_node_resources`，数据库文件指纹一致。

本轮自动化临时目录已清理。原前端静态资源备份在 `D:\pip_tmp\learning-os-d7fb8e4-layout\old-web-dist`，对应前态源码为 `d7fb8e4`。本次运行实例沿用启动时的专用临时目录。可从原 18770 入口体验，产品人工验收与真实模型体验待用户确认。

## v0.3.3 合并前后端一致性补丁接入原 18770（2026-12-04，WAITING_FOR_USER_ACCEPTANCE）

用户审阅 `a160a10` 后明确授权“接回吧”。接入前核对原 `18770` 受控实例 `e5580446ff304f8cb6ae7fa4032b9bb0`（`supervisor=38380`、`api=36180`、`worker=1564`）、长期验收库 `e8`（`20261128_0026_page_images`，`quick_check=ok`、`foreign_key_check=0`、待处理 Run=0、待评审 Run=0、用量记录=0）与正式库 `0015`（`quick_check=ok`、`foreign_key_check=0`）。经 `POST /api/v1/runtime/shutdown`（HTTP 202）优雅停机并确认端口与进程全部退出。

**一致性备份与保护。** 在 `E:\learning-os-protection\v033-consistency-20261204-a160a10`（ACL 仅限当前用户与 `SYSTEM`）建立 SQLite Online Backup API 一致性快照（`SHA-256: 87f7c3336133a1df2206f0385922c852ac40da6a5ed74f84fd84be14e9c951c9`），核对 78 张非心跳业务表逐表逐行哈希与完整性/外键一致，并完整复制 82 个关联文件（含全部 17 个业务文件及控制凭据）与校验清单 `manifest.json`。

**受控重启与只读冒烟对账。** 沿用 `20261128_0026_page_images` 与既有 `web/dist`，经原 `scripts/start-v033.ps1 -Check` 预检通过后启动实例 `5de3ef3f630b4e958365b702dfddad07`（`supervisor=36592`、`api=47624`、`worker=43968`）。实测 `/api/v1/health` 200（`version=0.3.0`）、匿名 `/api/v1/projects` 401、受控 `/api/v1/runtime/lifecycle` `managed=true` 且 `pending_runs=0`、`/api/v1/runtime/status` Worker 在线且 PID 匹配 `43968`（新 UPSERT 短超时心跳生效）、`/api/v1/projects` 返回 4 个项目、`/api/v1/settings` 返回 `deepseek-flash` / `vision_supported=true`、`/api/v1/usage` 200、首页与 `/assets/pdf.worker.min-CjEcRF4W.mjs`（`text/javascript; charset=utf-8`）哈希匹配。重启后复核 `e8` 全部 78 张非心跳表、17 个业务文件、2 份控制凭据/配置哈希，以及正式库 `0015` SHA-256（`6ffbcf614090b58008db55639632509ce6c0abd706155244ebda3796cb2f1850`）全部保持一致，零业务写入。

**回退与验收边界。** 如需回退，使用同 schema 后端基线 `6ca84c8`；若切换后产生了新的业务或费用记录，应先对账保全新增记录再决定恢复方式，不得直接用旧备份覆盖增量。真实供应商、原生沙箱与浏览器交互体验不在本轮只读冒烟证据内；当前可从原 `http://127.0.0.1:18770` 入口继续体验验收，B9 与本批一致性补丁保持 `WAITING_FOR_USER_ACCEPTANCE`。

## v0.3.3 合并前后端一致性补丁（2026-12-04，源码检查点待审阅 / WAITING_FOR_USER_ACCEPTANCE）

按用户确认的范围与三项口径实施纯后端一致性补丁，沿用既有迁移 `20261128_0026_page_images` 与 `web/dist`，本轮未接触 `18770` 长期验收实例、验收库 `e8` 或正式库 `0015`，停在源码检查点等待审阅与后续切回 `18770` 的单独授权。

**源码变更。**
- **显式 SQLite 写事务与统一锁序**：在 `backend/src/database.py` 新增 `begin_immediate()` 与 `write_transaction()`（要求新鲜 `AsyncSession`，将 `BEGIN IMMEDIATE` 作为首条物理 SQL，异常或正常退出时均在释放外层 `MemoryLease` 前完成回滚或提交）。已接入 `materials/b2_router.py`（上传提交期/解析/节点关联与取消关联）、`materials/page_images.py`（发图提交）、`content_sharing.py`（生命周期与关联留存）、`projects/router.py`（硬删除/生命周期/状态变更）、`spaces/router.py`、`memory/router.py`、`memory/egress.py`（出站审计写事务内复核 Run 活动状态）、`learning/router.py`（证据与掌握度决策）、`sessions/router.py`（发消息入队）、`work/router.py`（任务启动）及 `runtime/router.py`（Run 取消与审批决策），保持 `lock_project()` 时间戳更新，锁序固定为 `MemoryLease → BEGIN IMMEDIATE → commit/rollback → release MemoryLease`。
- **Worker 终态归属与心跳韧性**：在 `backend/src/runtime/queue.py` 新增 `require_publishable_run()` 并收紧 `cancel_run()` / `decide_approval()` 的写事务重读；在 `backend/src/runtime/worker.py` 合并停止收尾逻辑 `_settle_stopped_run()`，仅在短写事务内结算仍由当前 Worker 持有且处于 `running` / `awaiting_approval` 的 Run（以事务内最新 `cancel_requested` 为准），保护 `handlers.py`（`handle_coding`、`handle_exercise`、`wait_approval`）、`domain_handlers.py`、`material_handler.py`、`learning_handoff_handler.py`、`practice_handlers.py` 与 `practice_interaction_handler.py` 的最终提交不被关闭阶段取消或异常覆盖，保留显式取消 `awaiting_review` 的既有合同。心跳改为单语句 SQLite UPSERT 与 `2000ms` 短等待预算（`< 15s` 在线窗口，并在 `finally` 还原连接池 `busy_timeout=30000`）；对可识别瞬时 `SQLITE_BUSY`/`SQLITE_LOCKED` 限频记录后继续下周期，不可重试错误立即终止主循环并上抛，且 `WorkerLock.release()` 置于独立 `finally` 确保释放。
- **项目硬删除、安全清理与迟到结算**：`projects/router.py` 的 `DELETE /projects/{project_id}` 纳入 `MemoryLease` 与 `write_transaction()`，在数据库提交并释放租约后调用 `projects/service.py::remove_project_files()`。`remove_project_files()` 收紧严格 UUID 校验，逐层检查 `data_dir` 至受管目录及子树内重解析点并拒绝穿透；按确认口径在 DB 删除提交后返回 `204`，清理失败或发现重解析点时记录脱敏待处理 ID 诊断供人工补清理。`model_gateway/service.py` 的 `settle()` 与 `release()` 在既有 `BEGIN IMMEDIATE` 事务内复核项目是否存在：项目已删时仍正常结算/释放预算与费用，保持 `request_payload` 与 `response_payload` 为 `{}`。

**隔离 RED → GREEN 与回归验证。**
- 新增隔离回归套件 `backend/tests/test_v033_backend_consistency.py`（全合成数据、隔离 SQLite、屏障控制先后顺序）：
  - **RED 基线**：在 `6ca84c8` 上复现关键入口缺少首条物理 `BEGIN IMMEDIATE`、Worker 关闭取消/异常覆盖已提交 `awaiting_review`/`succeeded`、反向取消竞态、心跳遇 `SQLITE_BUSY` 退出与缺短等待预算、不可重试及退出心跳异常泄露 `WorkerLock`、删除后迟到 `settle()` 写回响应正文、以及中间目录/子树重解析点缺少脱敏诊断。
  - **GREEN 结果**：修复后 **17 passed / 11.52s**（0 warning），覆盖物理 `SQLITE_BUSY_SNAPSHOT (517)` 复现、真实 `create_app` 路由 SQL trace、`parse` 与材料删除双序决策、双进程（真实子进程 + 实际 `MemoryLease`）锁序无死锁、真实 `handle_coding` 关闭异常保护、心跳短预算且不污染连接池 `busy_timeout=30000`、删除阻断未出站请求体与迟到 `settle()`/`release()`、B2/B8 目录与受控联接点及 `PermissionError` 脱敏诊断，以及慢出站租约争用、取消释放和等响应头期间释放租约。
- **关联后端回归（18 个测试文件）**：执行 `test_v033_backend_consistency.py`、`test_runtime.py`、`test_runtime_handlers.py`、`test_gateway.py`、`test_b2_materials.py`、`test_b5_memory.py`、`test_b6_memory_store.py`、`test_b6_memory_scope.py`、`test_memory_retrieval.py`、`test_lifecycle.py`、`test_f3_session_lifecycle.py`、`test_learning_page_images.py`、`test_learning_handoff.py`、`test_b9_boundaries.py`、`test_business_api.py`、`test_domain_api.py`、`test_practice_interaction.py`、`test_node_practice.py`：**303 passed**；另 2 项因本机 `D:\pip_tmp` 临时目录 ACL 及 `.venv\Scripts\python.exe` 子进程重定向器受环境影响，改用忽略目录 `.task-temp/backend-consistency-20261204` 与基线 CPython 3.11.4 + `PYTHONPATH` 复测后 **2 passed**（合计 **305/305 passed**）。
- **静态检查与清理后复核**：Ruff `0.16.10` 对全部 23 个新增/修改 Python 文件执行 `--no-cache` 检查 **All checks passed**；清理 unused imports 后复跑 `test_v033_backend_consistency.py`、`test_learning_handoff.py`、`test_practice_interaction.py`、`test_node_practice.py`、`test_runtime_handlers.py`、`test_runtime.py` 共 **92 passed / 62.48s**。临时目录 `.task-temp/backend-consistency-20261204` 已清理。

**未覆盖边界与延后项。** 本轮全部使用隔离合成 SQLite 与模拟传输，未运行前端/Playwright，未操作或切换 `18770` 长期验收环境（其仍运行 `7edbeea` / `0026`），未调用真实供应商或原生 Codex 沙箱。Worker 队列解耦（审批等待与执行槽分离）、`MemoryLease` 出站机制重构、`DomainWorkspace.tsx`/`App.tsx` 拆分与旧 `conftest.py` 夹具统一继续登记在下一版本。B9 仍为 `WAITING_FOR_USER_ACCEPTANCE`。

## B9 原长期验收环境接入（2026-12-01，WAITING_FOR_USER_ACCEPTANCE）

已验证候选来自源码 `7edbeea8a3377c212a18df74644aad6f2feee8d3`，包含 B8 整改 `9b92b40`。接入前确认 `18770` 无监听、验收库属于原 `e8` 且待处理 Run 为 0。使用 SQLite 在线备份核对一致性，保护旧前端与关联文件，备份位于 `E:\learning-os-protection\v033-b9-20261201-7edbeea`。同步 74 个构建文件，最后原子替换首页，通过原 `start-v033.ps1` 启动实例 `e5580446ff304f8cb6ae7fa4032b9bb0`，继续使用 `20261128_0026_page_images`。

API 健康、OpenAPI 版本 `0.3.0`、管理凭据隔离、Worker 在线、待处理 Run 为 0、首页与 PDF Worker 哈希和 B8 图片预检均通过。Chromium 只读打开节点资料及交接来源、同能力跨版继续、原 Work、历史记录与图片预算入口。浏览器写请求、页面错误和 HTTP 500 均为 0。接入后复核 78 张表（运行心跳表除外）、22 个关联文件与浏览器凭据哈希，正式库 `0015` 哈希一致。可重建 FTS 索引因 Worker 刷新更换代号，完整性与逻辑内容对账通过。只读回执保存在 `.task-temp/b9-m2-7edbeea-api.json` 与 `.task-temp/b9-m2-7edbeea-browser.json`。

用户可从原桌面入口体验快速翻页续学、只读打开暂停历史、B7 交接和 B8 图片确认，也可核对独立 Work。真实供应商和原生执行效果不在本轮只读接入的证据内。必要时恢复配套的源码检查点与旧前端前，先对账并保全新增业务和费用。B9 等待用户验收。

## B9 隔离技术验证（2026-12-01，M1 通过）

续学保留请求进行期间的最新翻页位置，未知回执用原请求确认。普通历史打开保留暂停状态，继续讨论使用显式动作。材料关闭后同一正文门禁覆盖专属解释、解析及生成练习的 Run，保留安全历史索引、导师历史与用量。受控导入拒绝应用数据根目录，初始化身份并发时稳定收敛，网关拒绝重定向。补齐生产应用启动链、Host 和凭据隔离、合成密钥 DPAPI、事件并发与现有学习和 Work 回归。

基线 CPython 3.11.4 加项目 venv 环境执行 `pytest -m 'not integration'`，**587 passed**。B9 所选 89 项 Playwright 中 87 项通过，另外两项修正并行测试库干扰和断言范围后串行 **2 passed**，生产代码在两轮之间相同。Ruff 0.16.10、TypeScript 无增量检查和隔离 Vite 构建通过。合成 `0015→0026` 核对 55 张旧表，`0025→0026` 核对 76 张旧表。两条演练各核对一笔历史用量及关联文件，并完成第二副本恢复。`0026` 的 `upgrade()` 与 `9b92b40` 一致。合并及实际正式库切换仍等待单独授权。

后端和浏览器完整日志保存在 `.task-temp/b9-backend-final-*`、`.task-temp/b9-browser-final-*`、`.task-temp/b9-browser-final-pair-*`。测试使用合成数据、不可达的本机默认供应商端点与模拟响应。窄屏练习选择菜单打开期间的布局问题留待后续处理。历史首笔模型试调账务仍待对账。

## B7/B8 用户验收（2026-12-01，USER_ACCEPTED）

用户明确确认 B7、B8 产品验收通过，并批准开始 B9。确认时源码检查点为 `9b92b40`，原长期验收库 `e8` 为 `20261128_0026_page_images`，`18770` 无监听，静态资源仍为整改接入前的历史构建。B9 的候选接入与只读验证单独记录。历史合成试调文档记载三次请求，留档两笔的峰值估算为 `USD 0.000432`，首笔费用和预留去向待对账。

## B8 审查整改（2026-11-28，WAITING_FOR_USER_ACCEPTANCE）

本轮修复确认卡在读取讨论版本时仍可能在取消后提交、旧资料异步导出覆盖当前预览、排队或失败消息误报已发送、回执投影失败后附件记录与文件不一致、隐藏讨论仍可读取图片，以及扫描 PDF 缺少原页定位。模型变化要求重新确认，待发送任务仍核对提交时的模型。附件存储拒绝经过链接或重解析点的路径。低清选项说明为模型端缩放。原件未解析时只继承可核对的页码，后续文字追问仍不发像素。

隔离后端的首轮定向用例在缺少发送状态和回执故障留下附件记录处失败。最终 B7/B8、迁移、原文引用和网关定向共 **64 passed**。使用真实前端、模拟 API 的 B7/B8 Playwright 共 **7 passed**，包含延迟读取讨论期间取消后无图片 POST。TypeScript 和隔离 Vite 构建通过，Vite 保留已有分块提示。本机 Ruff 启动文件缺失，本轮无 Ruff 结果。切换资料时的异步生效条件另外经源码复核。

历史合成试调的文档记载三次真实请求，当前保存的回执及账本只有两条已结算记录。`USD 0.000432` 为这两笔的峰值估算，第一笔的费用和预留去向尚未对账。本轮用合成数据与模拟供应商完成验证。

整改仅在源码和隔离候选构建中交付。沿用 `0026`，原 18770 仍运行整改前的版本。同步候选后可从原入口验证取消、跨资料切换、状态提示、扫描 PDF 回查及两条 B7 交接路径。真实模型效果依赖该环境的本地凭据。B7/B8 等待用户统一验收，B9 尚未开始。

## B8 原长期验收库接入（2026-11-28，WAITING_FOR_USER_ACCEPTANCE）

用户明确授权“直接改吧我一起看”，要求将原 18770 长期验收环境升级接入 B8，与 B7 一并体验验收。开发分支 `63f8bef` 保存 B8 源码、测试与相关合同文档。接入前核对原 18770 验收库待处理 Run 为 0，经受控接口 `POST /api/v1/runtime/shutdown`（202）优雅停机，正式库 `0015` 与长期验收库 `0025` 完整性及外键均正常。

受保护备份位于 `E:\learning-os-protection\v033-b8-20261128-104739`，ACL 限定当前用户和 `SYSTEM`。内含 SQLite Backup API 一致性快照、79 个关联验收文件、旧 `web/dist` 及校验清单。先从备份恢复至隔离演练目录，核对 76 张旧表全部列与行及关联文件一致后，演练升至 `20261128_0026_page_images`；全部旧表数据一致、`provider_config` 写入默认 `1,000,000` / `300`、新增 `material_page_image` 与 `page_image_budget` 为空。随后原长期验收库通过同样校验并升级至 `0026`，同步 74 个已验证候选前端文件至 `web/dist`（资产先行，最后原子替换 `index.html`）。

沿原 `scripts/start-v033.ps1` 入口核对 `-Check` 通过并启动 `18770` API/Worker（实例 `8f60dd5e63294405a737784f2acd776f`）。实测 `/api/v1/health` 200、匿名 `/api/v1/projects` 401、Worker 在线、`/api/v1/settings` 与 `/api/v1/usage` 正确返回 `deepseek-flash`、`vision_supported=true` 及 `1,000,000` tokens / `300` 次独立页面图片预算、既有 PDF 资料 `/page-image/preflight` 200、首页与 PDF worker `.mjs` 字节及 `text/javascript` MIME 均匹配。启动后核对 75 张非心跳旧业务表逐列逐行不变、21 个业务关联文件与浏览器控制凭据哈希不变、派生 FTS 索引 `quick_check=ok`、正式库 `0015` SHA-256 保持不变。Chromium 只读检查 `18770` 设置页「模型与 API」及首页通过（`1000000` / `300` 及「今日页面图片独立预算」可见，写请求尝试、页面异常与服务端 500 均为 0）。

当前沿原 v0.3.3 桌面入口（`http://127.0.0.1:18770`）可一并体验 B7 与 B8；两者均保持 `WAITING_FOR_USER_ACCEPTANCE`。恢复旧版前须先保全接入后新增业务与费用，再按备份与源码匹配边界演练恢复。接入证据位于 `.task-temp/b8-20261128/` 的 `cutover-*.json`。

## B8 源码技术交付与有界合成试调（2026-11-28，WAITING_FOR_USER_ACCEPTANCE）

用户确认 B8 产品与预算方案（独立页面图片每日上限 `1,000,000` tokens / `300` 次、阅读器一步式预览确认卡、支持 PDF 当前整页与图片整图/框选切换、仅本轮外发像素、允许纯合成图最多 3 次 / `<= $0.02` 有界试调），明确“迁入吧然后可以开始开工了”。本轮同步将 12 个 Codex Skill 迁入 `C:\Users\g\.gemini\config\plugins\codex-skills`（12/12 `SKILL.md` 及 `plugin.json` 校验通过，原 `~/.codex` 未改）。

**源码与架构增量。** 冻结迁移 `20261128_0026_page_images` 新增 `material_page_image` 与独立 `page_image_budget` 表（原 `budget` 表结构保持不变），并在 `provider_config` 增加 `daily_page_image_token_limit`（默认 `1,000,000`）与 `daily_page_image_call_limit`（默认 `300`），含数据存在时拒绝有损降级守卫 `PAGE_IMAGE_DOWNGRADE_LOSS`。后端新增 `materials/page_images.py`（预检、受控上传与受控读取）、扩展 `model_gateway/service.py`（`VISION_MODELS` 白名单、`chat_page_image` 专用通道、出站/审计负载分离、完整请求 `2,000,000` 字节上限、独立预算预留/结算/保留 `unknown_usage`）、`security.py`（`data:image/...;base64,...` 脱敏）、`agents/chat_context.py` 与 `agents/dependencies.py`（仅触发轮外发像素、出站前复核来源生命周期与文件双哈希）。前端新增 `PageImageQuestion.tsx`、更新 `PdfReader` / `ImageReader` / `MaterialLibraryPanel` / `NodeResourcePanel` / `LearningNode` / `ActivityDiscussion` / `SourceReferencePreview` / `Settings`。

**隔离自动化验证。**
- 迁移套件（`test_b8_page_image_migration.py`、`test_domain_migrations.py`、`test_b7_handoff_migration.py`、`test_b6_resume_migration.py`）：**39 passed**，覆盖 0025→0026 升级、旧表行与 `budget` 列保留、空库可降级及含图片事实时拒绝降级。
- B8 专项后端套件（`test_b8_page_image_migration.py`、`test_learning_page_images.py`）：**4 passed / 4.75s**，覆盖 PDF 整页/未解析扫描 PDF/图片整图与框选校验、幂等重放与冲突、不支持模型 `409 MODEL_VISION_UNSUPPORTED`、伪造 PNG 与越界裁切拒绝、~720 KiB 大图按图像 token 计量且不扣普通文本 `Budget`、完整 JSON `> 2,000,000` 字节 `413` 拒绝、普通聊天夹带 Base64 不绕过文本预算、`unknown_usage` 保留独立图片配额、材料关闭后出站前 `410 CONTENT_LIFECYCLE_CLOSED` 阻断与消息隐藏、以及 `UsageRecord`/`ContextSnapshot`/`RunEvent`/`ArtifactVersion`/日志零 Base64。
- 关联后端回归（15 个测试文件）：总计 **215 passed** + 修正后 B8 大图用例 **1 passed**（相关 B8/迁移/网关/资料/引用/活动/交接/转移全部通过）；另观察到 3 项既有非 B8 历史失败（未改动源码或断言）：`test_lifecycle.py::test_session_detail_cannot_reveal_run_from_deleted_material`（既知 B5/历史读取合同冲突，200 vs 410）及 `test_runtime_handlers.py` 中 2 项 2026-10-15 旧用例（早于 B5 `context_egress_started` 事件与冻结历史上下文合同）。
- TypeScript 与构建：`tsc --noEmit --incremental false` 退出 0；隔离生产构建输出至 `.task-temp/b8-20261128/web-candidate` 退出 0（402 modules，2.58s），未改写 `web/dist`。
- 隔离浏览器回归（Playwright + 独立临时后端/Vite，`v033-b8-page-image.spec.ts` + `v033-b7-handoff.spec.ts`）：**6 passed / 13.2s**。覆盖图片预览与模型/额度展示、框选/整图切换、网络中止后同 `request_id` 幂等重试并显示「已发送页面图片」标识、不支持模型禁用发送且取消不中断本地阅读、以及设置页默认 `1,000,000` / `300` 独立预算展示与保存。初轮捕获 `PageImageQuestion` 预检字段与 `SettingsView` 汇总 mock 差异，修正后全绿。
- Ruff：本机 `.venv` 仍缺失 `ruff` 可执行文件（`RuffNotFound`），本轮未获得 Ruff 结果。

**有界真实模型合成试调（`.task-temp/b8-20261128/poc-result.json`）。** 使用程序生成的 400×240 纯合成几何 PNG（左红正方形、右蓝圆形，1,945 字节，零用户资料）与隔离临时库调用真实 `https://api.deepseek.com/responses`（`deepseek-flash`）：
- 全程共发出 3 次真实请求（均在批准的 ≤ 3 次上限内）：第 1 次试调因脚本解析 SSE 块方式缺陷中断，顺带实证 `Gateway` 在异常中断时正确保留 `PageImageBudget` 预留且不泄露 Base64；修正解析后完成 2 次完整结算调用：
  - `detail="low"`：`settled`，`input_tokens=408`（`cached=256`），`output_tokens=49`，按峰值单价保守估算 `$0.000181`。
  - `detail="high"`：`settled`，`input_tokens=408`（`cached=256`），`output_tokens=107`，按峰值单价保守估算 `$0.000251`，模型准确回答“图片左侧是红色的正方形，右侧是蓝色的圆形。”
- 两笔已结算请求的峰值估算合计约 `$0.000432`。首笔中断请求的费用和预留去向待对账。临时 SQLite 已留档部分的字节扫描结果为 `zero_base64_in_db=true`，`page_image_budget` 独立计数 `used_calls=2, used_tokens=972`。

**未触碰与停止边界。** 原长期验收库 `0025`、正式库 `0015`、运行中的 `18770` 入口、`web/dist` 及工作树既有两张设计图未暂存删除均保持原状；未回写 B7 验收状态。B8 源码与文档保存为开发分支本地检查点，当前状态 `WAITING_FOR_USER_ACCEPTANCE`；持久化验收库 `0025→0026` 升级同步、真实个人文档体验、合并 `main` 或进入 B9 均待对应明确授权。

## B7 原长期验收库接入（2026-11-27，WAITING_FOR_USER_ACCEPTANCE）

用户明确要求“提交，更新验收库库”。开发分支 `42c67c7` 保存 B7 源码、测试与相关文档。接入前核对原18770实例已停止、正式0015与长期验收0024的完整性及外键均正常，原验收库待处理 Run 为0。

备份位于 `E:\learning-os-protection\v033-b7-20261127-203427`，权限限定当前用户和 SYSTEM。保护 SQLite 一致性备份、78 个验收文件、旧前端及校验清单。从该备份恢复独立副本，核对75张原表的全部列和行及关联文件，再演练升级至0025，旧表数据一致。原库通过相同检查后按 `20261127_0025_learning_handoff` 升级，交接采用表为空。同步74个已验证前端文件，最后替换首页。

用原 `start-v033.ps1` 入口启动 18770 API/Worker。API 健康、匿名管理请求401、Worker心跳、首页与PDF worker字节和两个B7查询接口均通过。接入后75张旧表只观察到 `runtime_state` 正常心跳变化，21个业务关联文件、正式0015主文件及浏览器控制凭据哈希相符。Chromium 打开在用节点的「带着已有进度继续」「继续旧路线讨论」及既有 Work Space，通过三项只读检查。写请求尝试、页面异常和服务端500均为0。未在验收库生成交接小结或调用供应商，真实摘要和费用体验待验证。

当前使用原 v0.3.3 桌面入口，在已启用路线的节点导师体验来源预览、纠正与采用，或显式从旧路线延续同一讨论。B7 待用户验收。恢复旧版前需先保全接入后新增业务和费用，再按备份与源码匹配边界演练恢复。证据位于 `.task-temp/b7-20261127/` 的 `cutover-*.json`。

## B7 源码技术交付（2026-11-27）

F03 回归先复现候选路线导致已启用能力身份丢失，修正后 A→草案 B/C→回到 A 保留原掌握记录。B7 接入来源预览、显式生成、纠正与采用、同能力跨版继续和原版本历史。来源权限、采用回执及派生正文的关闭路径已由隔离 ASGI/SQLite 与模拟供应商验证。0025 合成库迁移验证旧行及列保留、备份恢复、空表可降级和有交接事实时拒绝降级。

最终后端相关回归 136 项通过，B5/B6/B7 隔离浏览器回归 9 项通过，后者使用真实前端和合成 HTTP 夹具。复测修正了启动预检拒绝旧库时未关闭只读 SQLite 连接的问题。旧记忆迁移测试现在同时验证 0023 已有的撤销标记及历史内容保留。TypeScript 和隔离 Vite 候选构建通过，保留既有打包尺寸提示。本机 venv 的 Ruff 启动文件缺失，未获得本轮 Ruff 结果。长期入口接入证据单独记录，产品验收以用户明确反馈为准。续学快速翻页漏存及既有资料 Run 读取合同偏差仍在后续清单。

## B5/B6 用户验收及后续顺序（2026-11-09；USER_ACCEPTED）

**验收依据与范围。** 用户在本聊天明确“B5B6验收通过”，据此记录当前交付的 B5-A/B/C/D/O 及审查修复、B6-A/B/C 用户验收通过。对应源码为 `codex/v033-learning-experience` 的既有检查点 `5a97e13`。这不补记 B0—B4、整个 v0.3.3、真实供应商效果或原生执行验收。用户随后明确“B7B8做完后再B9”：B7、B8 均完成后再进入 B9，具体实施与费用方案仍待讨论，不以顺序确认补授持久迁移、外发、推送、main 合并或发布权限。

**本聊天现状审查证据。** 实际核对原18770受控实例、API/Worker准确进程身份与只读GET：在线、pending_runs=0，匿名管理请求401，首页与本地dist一致。正式0015和长期验收0024的quick_check为ok、外键检查无违规；74个前端候选文件均匹配，FTS完整性通过。验收库记忆及续学应用表仍空；这组检查不证明真实记忆使用效果。相关Ruff与TypeScript检查通过，当前原生执行及沙箱仍未启用。本次验收回写不重跑这些业务或运行检查。

**继续保留的遗留。** ①实际 `resumeApi.ts` hook逻辑用受控延迟请求复现：首个位置PUT未返回时，第二个不同位置更新被丢弃，首请求成功又清提示；两次更新只发一个PUT。尚未修复，未做该问题的真实浏览器/持久API写入验证。②隔离运行 `tests/test_lifecycle.py::test_session_detail_cannot_reveal_run_from_deleted_material`，最终1 failed：读取Run实际200、测试预期410；现行B5又要求来源关闭后历史答案可见，需明确Run历史读取边界并对齐实现与测试，当前不直接定性为泄露或修改断言。初次沙箱测试停滞已终止，D盘临时目录另遇ACL拒绝；最终有效复测在本项目忽略的 `.task-temp/project-audit-20261109/` 合成数据中完成，失败现场保留。③部分旧段落仍以“当前”描述0022/未实施等历史状态，本次仅更新验收入口和阶段表，其余不视作最新状态。

**本次回写边界。** 仅更新开发入口、B5/B6活动计划、总计划、决策及本记录；已核对恰好6份文档变更、11个新增本地链接有效、最新验收/顺序一致，Git差异空白检查通过，未新增密钥形状内容。在当前开发分支形成验收回写的本地检查点。未改业务代码、构建dist、操作服务或持久数据、调用模型、推进后续阶段；Git不能恢复数据库。历史技术交付的待验收状态保留为当时事实，最新用户结论以本节为准。

## Git 检查点整理（2026-11-09）

用户明确“嗯清理一下git”，本次允许在 `codex/v033-learning-experience` 建立本地开发检查点，替代此前阶段沿用的不提交限制；未授权推送、合并主分支、清除文件或改写历史。整理前 HEAD 为 `944e813`，暂存区为空。B5/B6、阅读整改和审查修复共享多个责任文件，保留当前完整源码、迁移、测试和既有责任文档，忽略规则单独归档；没有为拆分提交重构业务或制造未经验证的中间态。

本轮重新核对147个源码/测试/文档文本文件，相关 Python 文件 Ruff 无缓存检查、前端 TypeScript noEmit 检查通过。密钥形状命中仅为测试夹具，数据库、凭据、个人输出、嵌套仓库、临时证据和 `web/dist` 不纳入提交。根 `.gitignore` 增加 `/output/`、`/learning work/` 精确规则，文件留在原处；README 的接入记录由0022同步为已记录的0024。本轮不重跑既有业务/浏览器/迁移套件，不操作服务或数据库，不调用真实供应商。差异、暂存内容及提交后状态检查保存在 `.task-temp/git-tidy-20261109/`。

本地提交 `5630f6c` 保存忽略规则，`0a95d64` 保存147个源码/测试/文档文件，提交内容与审核后的暂存对象一致。两张原已删除且仍被设计文档引用的 `learning-node-workspace.png`、`learning-overview.png` 起初保留待确认，用户随后明确“恢复吧”，据此仅恢复这两个缺失文件。恢复内容与 Git HEAD 原版、先前提取副本的字节数、SHA256及Git对象一致，恢复后工作树与暂存区均无差异；回执保留于 `.task-temp/git-tidy-20261109/restore-receipt.json`。本次文档补记仅检查差异，无需重跑业务测试。旧失效 Worktree 元数据未清除。B6 仍为 `WAITING_FOR_USER_ACCEPTANCE`；Git 归档和图片恢复不等于用户产品验收或下一阶段授权，Git 不能恢复数据库。

## B6-A/B/C 原长期验收入口接入（2026-11-05，WAITING_FOR_USER_ACCEPTANCE）

**授权与对象。** 用户选中“核对原实例，并按备份恢复方案接入长期验收环境”后明确“开始吧”。本轮沿主目录及原18770长期入口执行同一验收数据集0022→0024、前端同步/受控重启。原实例创建身份、API/Worker父子关系、实际数据目录、控制凭据和生命周期匹配；正式0015/验收0022完整性与FK通过，验收四状态待处理Run=0，实际Session10/Run13/Usage0。原托管关停为clean/requested，没有取消用户业务。

**备份和恢复。** `E:\learning-os-protection\b6-unified-sync-20261105-202148` 的访问限定当前用户/SYSTEM，并核验凭据备份继承相同边界。停机文件集75项/33,483,894字节完整复制逐项hash一致，SQLite backup API一致性备份SHA256为 `29c0cf38ec72990601091d9f0f57f534510da54ff4cf88decb0187e33524801f`，110个旧dist文件完整保护。恢复副本核71张旧业务表全部原列/行及74个关联文件一致，升至0024后同样一致，完整性/FK通过，原库此时仍0022。

**一次保护停止。** 原库升级前文件集核验发现只读SQLite检查生成SHM与零字节WAL，原库尚未改变。诊断确认主数据库hash、业务行及全部关联文件完全相同，仅将明确的空WAL和SHM运行标记区别记录。原检查继续严格拒绝主库、非空WAL和其他文件差异。首次前端同步调用因缺升级成功收据而拒绝，无产物变更。失败和诊断记录均保留。

**实际接入。** 原验收库升至 `20261105_0024_learning_resume`，71张旧业务表全部旧列/行及关联文件对账通过。叠加74个候选文件，index SHA256为 `c62a3e0973baff400cec280d24be7c7599eef3bbcd8e1347445552010d37a15e`，旧hash资源保留。沿原 `start-v033.ps1 -NoBrowser -Detached` 启动同一数据集，实例 `1f105878e83e4deab654ffe15c110973`，supervisor45392/API27400/Worker31372。源码库版本匹配、受控身份、Worker心跳、旧Session/消息、管理凭据与Run Bearer隔离、生产首页/模块hash及PDF worker MIME均通过。

**原入口浏览器。** 临时无持久profile Chromium访问18770生产页面，七条检查通过，包括独立Learning、独立Work、已有Learning Space、服务端续学入口、资料活动、已有Work Space、旧Session深链。请求限GET/HEAD/OPTIONS且拦外站，写请求尝试0、页面异常0、500为0。没有保存真实正文、截图、trace、storage-state或凭据。浏览器后重核旧业务/消息/Run/Usage不变，只有runtime_state正常心跳，26个原件/解析等非control文件hash保持、74候选文件仍匹配。正式0015和控制凭据hash保持。

**验收与限制。** 原Worker已建立独立FTS文件且完整性通过，Store当前为空，索引0条；四张B6新增应用表仍空。真实供应商回答、真实费用、原生执行未调用，当前sandbox_ready/execution_enabled仍false。此轮复用了已完成的75项后端和21项浏览器相关隔离验证，未重跑全套测试；新证据是恢复/迁移/原实例/数据对账及生产只读页面。HEAD944e813和空暂存区保持，原混合工作树保留，不作Git集成。

现在使用原桌面 `Learning OS v0.3.3 启动.cmd` 进入同一完整产品，按下节A/B/C统一验收重点体验。当前为 `WAITING_FOR_USER_ACCEPTANCE`，尚无用户产品验收结论。恢复先保护接入后新增业务、费用与关联文件，再核一致性备份和旧前端；Git不能恢复数据库，含续学事实的0024库不自动降级。证据集中在 `.task-temp/b6-unified-sync-20261105/`。

## B6-C 交付与 A/B/C 统一待验收（2026-11-05，WAITING_FOR_USER_ACCEPTANCE）

用户明确“OK，继续做C，做完我一起验收”。C 已实现服务端续学位置、CAS/有界签名回执、准确原文 locator、节点导师与 Practice 分角色恢复、原草稿读取和 F05 可信历史范围。原 Activity/current 和 Session 生命周期继续由原 owner 协调。源码 head 为新增 0024；持久接入仍需核对原实例及 0022→0024 的具体备份恢复方案。

**本轮验证。** 续学接口首次有效 RED 为缺接口404；实现后核 GET 无业务写入、CAS/签名冲突、隔次成功重放不倒退、原讨论/练习角色和消息事务。独立审查使用真实生命周期 API 复现“次要导师关闭导致有效练习保存也无法续学”，由 RED 转 GREEN。最终相关后端集合 **75 passed / 47.69s**，覆盖续学、来源关闭、0024/旧0023迁移、F05/原历史、B5活动与练习讨论及 B 检索。最终补充来源集合 **5 passed / 4.88s**，与75项有重叠，另含有效资料讨论发送后仍保留准确原件定位的新用例。上传目录聚合摘要/文件路径与错误locator组合另由独立真实 API 探针核验200/422。

**迁移证据。** 0023→0024 在合成库验证全部旧表旧列/行、Session及费用保留、两张空新增表、SQLite一致性备份及恢复。空0024可降回0023，含续学状态或回执即拒绝有损降级并保留dump。旧库普通启动保持 fail-closed，文件hash及逻辑数据不变。迁移专项5项已包含于上述75项。

**浏览器和构建。** C 阅读/双讨论与 B5组件回归 **16 passed / 23.1s**；PDF/Office原入口实际上传、解析、引用和导师发送回归 **5 passed / 54.5s**。前一组为真实组件+合成HTTP fixture，后一组使用测试API/独立临时库与受控reader Worker；均使用临时18765/5174。覆盖旧解析结果、无解析身份、缺失原资料、哈希失配、双旧轮草稿、失效练习讨论、零恢复写请求和未知响应原请求确认。首次组件轮12过1失败是断言把 readonly 误写成 disabled，修正为不可编辑后通过，原禁止换轮和零写断言保留。真实Reader轮通过期间日志记录请求取消相关 SQLAlchemy 连接清理的 CancelledError/no active connection；原因与长期运行影响未验证，保留原日志，未扩展修改数据库生命周期。最终 TypeScript noEmit、相关 Ruff、隔离生产构建通过，保留已有大包/混合导入提示。

**交付与验收。** `.task-temp/b6-c-20261105/` 保留 before、RED/失败日志、最终后端、browser-final、reader-regression、build及candidate；独立证据在 `.task-temp/b6-c-history-20261105/` 和 `.task-temp/b6-c-migration-20261105/`。HEAD仍944e813、暂存区为空，当前混合工作树保留。原正式0015/验收0022的版本在本批未现场重新连接确认，引用接入前交付记录。人工体验、原长期实例及真实供应商仍待验证。到本阶段统一验收点停止，不以隔离通过补记产品验收。

接入后的验收重点为在同一 Space 主动阅读到页/块或保存练习、分别打开节点导师和练习讨论并保存问题草稿，退出重开后从概览“打开上次学习位置”核原件、原解析、准确步骤/文件和两条原讨论；仅看历史应保持续学位置，暂停/旧轮只有显式继续后才可发送。记忆确认/检索/撤销按 A/B 既有标准一起体验。真实模型体验及持久迁移按对应具体授权执行。回退仅处理 C 的精确owner增量，保留此前混合改动及新增业务/费用；有续学事实的库拒绝盲降级。

## B6-B FTS5 隔离交付（2026-11-05，WAITING_FOR_USER_ACCEPTANCE）

用户授权先做 B。使用 12 条人工合成记忆和 16 条预标注查询，SQLite 3.42.0 的 unicode61、trigram、二元切分加标识符归一化分别通过 4、10、16 项。最终适配器重跑相同语料和两条常见问法，18 项通过，核对期望 ID、零命中和重复排序。纯同义改写没有语义召回。

真实 ASGI/SQLite 缺索引测试先复现绑定讨论拼入旧记忆，修正后返回空检索覆盖。最终 `test_memory_retrieval.py test_b6_memory_store.py test_b6_memory_scope.py test_practice_conversation.py test_learning_activities.py` **38 passed / 33.42s**。覆盖 24 条跨主题匹配不会占当前候选、进入 Worker 模型输入的准确条目、出站前复核及审计、Store 改版/撤销、发布失败保留旧索引、重建后命中新版、练习协作排除个人记忆和私有答案。出站测试消费本地 HTTPX body stream，未向供应商发送。早期失败包括测试夹具假定聊天自动增长 Session 修订及未结束上一 Run，已按真实会话合同修正夹具。首轮沙箱内 pytest 未产出结果，已结束该任务进程。相关 Ruff、前端类型检查及隔离生产构建通过，浏览器本轮未跑。

证据位于 `.task-temp/b6-b-20261105/`，包括 `quality.json`、`quality-adapter.json`、`red-local.log`、`final-pytest.log`、`build.log` 与 `candidate/`。本批复用 0023，没有新增应用库迁移。长期入口仍待 A/B 持久接入授权及原实例核验，真实语料效果、长期 Worker 运行和用户体验待验收。接入后在同一已绑定讨论确认测试主题记忆，待空闲重建后用明确术语发问，检查消息覆盖及审计。另一主题及撤销后的新问题应无该条纳入记录。涉及真实模型的体验按另行批准范围执行。

## B6-A Store 技术交付（2026-11-04，WAITING_FOR_USER_ACCEPTANCE）

用户以「开始吧」授权先定型并实施 A，随后要求继续。已完成主题范围、轻确认、版本/CAS、撤销、审计和原请求重放，接入原记忆管理、消息容器及冻结/出站。迁移 0023 由 0022 接续，在合成库核对旧四层、撤销数据、会话和费用、空库启动、旧库拒绝自动升级、备份恢复及有损降级拒绝。前态及证据统一保存在 `.task-temp/b6-a-20261103/`。

- 新 Store 初始失败覆盖无版本写入、主题范围与轻确认。凭据和关停竞争用例分别因缺格式版本、出站锁内仍能关闭来源失败。迁移先观察旧删除状态未映射，随后出现 Alembic CHECK 名重复，修正后合成迁移及关联模块 **12 passed**。
- 实际 ASGI/SQLite 的关联后端回归 **163 passed，1 failed**。`test_session_detail_cannot_reveal_run_from_deleted_material` 的 `/runs/{id}` 预期 410、实际 200，已在 `before` 源码副本以同一测试和独立临时库复现，保留失败证据。最后调整记忆事务及项目概览后，Store/范围/业务 API 集合 **25 passed**。两轮有重叠。
- 浏览器首次启动被迁移约束名阻断。临时迁移修正后，三项界面用例分别捕获缺轻确认入口与缺 CAS。最终新增三项和原 B5 讨论保护四项 **7 passed**。用例使用真实组件、合成 HTTP 响应和临时服务。类型检查、相关 Ruff、隔离生产构建通过，构建保留既有大包提示。候选位于 `candidate/`。

本轮的持久环境接入与真实供应商均待单独验证。正式 0015、长期验收 0022 保持原数据路径和 schema。源代码要求 0023，原入口不能用当前源码自动升级。用户验收范围为记忆预览、范围、原请求重放、冲突输入保留、来源关闭后隔离及审计。回退仅撤本批相对于 `before` 的差异，保留旧脏树和业务增量。B6-A 到此待验收，检索与续学各归 B/C。

## B6 开工前业务/架构/数据库复核（2026-11-03；READINESS_REVIEW_GAPS）

用户允许准备B6并要求复核，实际只读核对现有计划、B5六项修复、memory selector/ref/egress、history/导航/Practice与模型/迁移；审查建议回写B6计划第0节，开发入口与总计划只索引，不另建报告真源。当前 `codex/v033-learning-experience` / HEAD `944e813`，B5源码及修复仍未提交，候选尚未同步长期入口；没有把此次准备认可扩成整版产品验收或持久操作授权。

**本轮新证据。** SQLite mode=ro、query_only、只读事务分别查正式0015/56表、验收0022/72表，quick_check均ok、外键违规均0；验收Candidate/Entry/Activity各0、Session9、Run13、queued/running/awaiting_approval/awaiting_review合计0，无B6表。未读取/导出正文或凭据。当前Python SQLite3.42.0；独立`:memory:`合成FTS测试：连续中文“蛋白质结合亲和力”中unicode61对“亲和力/结合”均0命中，trigram为1/0，标识符memory_entry/context_space_id两者均命中。已核官方FTS5文档：trigram短于3字符不命中，external-content引用同一数据库对象，一致性由调用方负责，contentless_delete从3.43起提供。该探针只证明支持与分词边界，不证明B6语料质量；内存库未接持久数据。

**审查结果与边界。** 没有发现本轮完整性检查覆盖范围内的数据库损坏；B6设计存在需定型的业务/存储/兼容合同，详见B6计划0节，不把“尚未实现”列为现有Bug。未跑业务套件、迁移/恢复演练、在线浏览器、服务或模型，没有新依赖/索引文件/表或业务代码改动。旧89项后端/9项浏览器及补充回归仍为对应B5批次证据。324个源码/测试/迁移/脚本前态哈希在 `.task-temp/b6-readiness-20261103-yz4csug3/protected.json`；交付时对比其不变并检查文档链接/差异。未执行Git提交/合并/推送。下一步先细化B6-A必需的scope/凭据/来源/CAS合同，B/C各自问题在对应批次前关闭；持久迁移、旧Work改RAG、向量/费用仍保留独立边界。

## B5 审查问题修复（2026-11-02—03；WAITING_FOR_USER_ACCEPTANCE）

**授权与保护。** 用户在六项只读发现交付后明确“修吧”。沿 `E:\learning work` / `codex/v033-learning-experience` / HEAD `944e813` 修复本批直接问题，351 个原责任文件前态与哈希保存在 `.task-temp/b5-audit-fixes-20261102/before` 和 `baseline.json`。保留原脏树、嵌套仓库、输出与数据，未创建分支或 Worktree；沿既有不 commit/merge/push 限制。技术验证与用户统一验收分开。

**实际修复。** ActivityDiscussion 接入原 Node/Domain 离开保护，保护当前与暂存历史的未保存草稿；保存、发送及未知结果期间锁定切轮，确认原消息使用完整冻结参数。指定历史初始化不抢选当前；动作按钮消费服务端事实，继续操作取所选 Session 自身 legal_actions。活动 GET 对隐藏 current 仅省略 Session 正文，保留指针/版本与可读历史，显式选择、旧回执仍拒绝；用户可显式新开或继续其他可读历史，不自动重绑。Practice 保留原重试 binding，并将文件身份纳入请求签名；已确认消息的后续详情刷新错误独立显示，不转为未知提交。Gateway 普通/流式响应按原始与解码字节有界读取，在 SSE 组行前检查，超限停止拉取/关闭响应，保留 unknown_usage/额度预留。最后补核 Practice 重放返回草稿修订，防止下一问题继续保存冲突。

**失败与新验证。** 新增四项浏览器用例先 **4 failed**：草稿离开丢失、发送切轮未锁、初开旧轮回调 current、Practice 重试由 session revision 4/plan-1 漂移至 5/plan-2。活动完整生命周期回归先 `410 != 200`；Gateway 两种超限先消费全部 12 块而失败，边界正向两例通过。修复后相关七模块后端 **89 passed, 1 deselected / 55.28s**（迁移用例明确排除），B5 现有与新增浏览器 **9 passed / 26.7s**。追加“已成功提交但详情 GET 503”再次有效 RED（历史仍 disabled），修复后该场景 **1 passed / 10.1s**。TypeScript `--noEmit --incremental false`、相关 Ruff 无缓存检查通过，最终 Vite 生产构建隔离至 `candidate-final`，未改写 `web/dist`；保留大 chunk、混合静态/动态导入及 outDir 提示，未扩展做打包优化。Practice 真实重放补充验证结果在完成后记于本节末尾。

**Practice 补充回归。** 真实 ASGI/SQLite 先观察同 body 重放缺 draft_state 的有效 RED（KeyError）；最小修复后整个 `test_practice_conversation.py` **6 passed / 5.04s**，相关 Ruff 通过。返回原 Run/Message 和当前草稿/Session/Activity 修订，draft_cleared=false；不再清稿，旧无 Session Run 保留旧响应。验证用回执修订保存下一问题成功、重放返回后来新草稿且 Message/ContextSnapshot/Run 数不变。证据为 `practice-replay-red-avvd8081/results.xml`、`practice-replay-green-o2yh0avm/results.xml`；这六项与上方89项有重叠，不相加作为独立总数。

**证据边界。** 浏览器是实际组件＋受控 HTTP fixture，不冒充真实模型/持久数据；后端使用独立 SQLite/ASGI 和 MockTransport，Gateway 证明及时停止读取与费用语义，不证明真实供应商或解压缩内部瞬时内存峰值。测试仅启动一次性 18765/5174，不操作长期 18770，不启动 Worker/模型/原生探针，不迁移/写入正式 0015 或验收 0022。此前审查中沙箱 socketpair 阻塞及 D: 临时目录权限失败是环境证据，非业务断言失败；本批有效验证使用 Python 自建项目临时目录与沙箱外测试。

**位置、验收与回退。** `.task-temp/b5-audit-fixes-20261102/` 保留 `browser-red.log`、`browser-green.log`、`ack-red.log`、`ack-green.log`、`integrated-backend.log`、`gateway-*.log`、活动 XML、失败 trace 和 `build-final.log`。本批仅源码与隔离候选产物，尚未同步长期验收入口或启动其服务；真实入口及用户产品验收未验证。验收关注未保存离开取消、请求结果不确定后的原请求确认、历史定位、隐藏当前轮后新开/继续、Practice 连续新问题；超限拒绝由自动化负责。回退只撤本批相对 `before` 的精确差异，保留此前 B5/阅读整改、用户新增数据与费用，不用旧数据库或整仓覆盖恢复。完成后停在 `WAITING_FOR_USER_ACCEPTANCE`，不推进 B6/R0、迁移、发布或 Git 集成。

## 节点工作台与文档阅读专项用户验收（2026-11-01；USER_ACCEPTED）

**用户依据与范围。** 用户在PDF选区修复交付后明确：“嗯，没什么大问题了，回写更新文档”。据此确认本次节点工作台与文档阅读体验专项（含PDF选区反馈修复）产品验收通过；专项计划、开发入口、总计划与下方两项交付状态同步为`USER_ACCEPTED`。本结论不追认B5整体或其他历史阶段验收，不代表真实模型、原生沙箱或未验证格式已通过。

**本次回写边界。** 只修改上述4份既有文档，保留此前39项后端、12项专项浏览器、6项PDF反馈回归及构建/原入口验证的原证据和限制；它们均为先前实施阶段结果，本次未重跑。文档差异、状态/引用与Git检查见`.task-temp/node-reading-acceptance-20261101/`。没有修改业务源码、构建产物、服务或数据库，沿用不commit/merge/push限制；验收与下一阶段授权分开，B6/R0未启动。

## PDF松开鼠标后选区丢失修正（2026-11-01；USER_ACCEPTED）

**根因与范围。** 用户实际反馈后补真实鼠标拖选复现：节点资料引用面板出现使阅读视口高度778→649，宽度1135保持，文字层重建导致原DOM选区丢失；首次引用成功提示消失也会破坏同页下一次选择。`materialLibrary.css`将这两类反馈设为阅读详情内有界浮层，父详情设定位上下文，避免反馈改变正文尺寸。最终`PdfReader.tsx`与本次反馈前字节一致，未改解析、引用身份/核验或Session/草稿业务。B3补原生鼠标拖选、松开后12帧选区/尺寸稳定、同页再次选择，保留原引用内容/来源及用户主动发送断言；B4用例等待真实草稿PUT回执和下一帧后发送，不修改自动保存业务。

**本轮验证。** 隔离合成环境运行 `v033-b3-pdf-reader.spec.ts node-reading-remediation.spec.ts v033-b4-office-reader.spec.ts --workers=1`，最终 **6 passed / 1.1m**，报告`.last-run.json=passed`；隔离生产构建含tsc-b通过，既有大chunk提示保留。早期独立阅读测试曾误用屏外鼠标坐标，不作为业务RED；改用可见真实拖选后，节点文字层丢失及同页再次选择分别有真实失败证据（`node-diagnostic.log`、`repeat-probe.log`）。早期忽略高度的JS猜测补丁已撤回；一轮Word立即发送撞上草稿自动保存冲突，仅修正用例同步，不宣称修复该业务竞态。中间Vite连接失败及PowerShell Error流XML提示保留，最终测试报告通过；未重复后端/全仓或真实模型测试。

**同步与原入口。** 已哈希核对备份104个旧dist文件至 `E:\learning-os-protection\pdf-selection-fix-20261101-210213`（当前用户/SYSTEM），74个候选文件先补资产、最后原子替换index，保留旧hash资源。线上首页与候选一致，实例记录、正式库主文件和控制凭据保持，无服务重启、迁移或业务API写入。只读生产Chromium显式选择既有PDF，在适宽和适页模式各做真实鼠标拖选，12帧均保留56字选区/原文字节点，视口726×678保持，引用面板可见；零写请求/页面异常，不保存真实选文、截图、trace或凭据。初次生产检查沿默认资料进入了Word，未据此修改产品；改为显式选PDF后通过。真实引用保存/消息发送在隔离链路验证，生产未写草稿。没有恢复/重新解析资料或调用模型。既有页面需刷新加载新CSS，用户产品验收已按上方明确反馈确认。

**交付。** 证据 `.task-temp/pdf-selection-fix-20261101/`：`before/`、`release.log`及报告、`build.log`、`candidate/`、`sync-result.json`、`production-native.json`和交付差异校验；中间失败均保留。HEAD/开发分支及空暂存区保持，未commit/merge/push，未推进B6/R0。回退仅本轮CSS增量和已保护旧静态入口，不覆盖其他未提交成果或用户数据。用户已确认本专项验收通过，停止于本阶段。

## 节点工作台与文档阅读整改交付（2026-11-01；USER_ACCEPTED）

**授权与保护。** 专项方案经用户“没问题开始吧”批准，随后明确“继续”，本轮按方案连续实现/联调/精准验证，源码候选通过后沿原验收入口受控同步。固定主目录/开发分支/HEAD不变，原B5脏代码及328文件前态保护在`.task-temp/node-reading-implementation-20261101/before/`，未stash/reset/clean、提交/推送/合并。仅本专项owner增量，未新增依赖、DB表/迁移、模型调用或原生执行权限，不自动恢复/重新解析已删除DOCX，不推进B6/R0。

**实现。** LearningWorkspace保持唯一布局owner和Reader/Tutor/Practice挂载身份，空练习紧凑入口，激活原练习后才占主区；内部对照不更改Tutor，容器响应、拖动键盘、专注快照恢复、菜单收起和笔记Esc/焦点保留。NodeResourcePanel/MaterialLibraryPanel管理抽屉与正文分离，不再compact封顶节点Reader。PDF适宽/适页/手动缩放/页码和串行取消渲染；DOCX连续标题/目录/段落/表格/受限图文，单一选区工具栏与键盘途径，多块/cell拆准确旧locator，批量一次引用CAS，来源变更ticket保护。历史预览独立位置缓存并优先原页/块。原Practice生成/协作/Proposal确认、Node Tutor、Session/Activity生命周期、正文及引用草稿版本未改。

DOCX仍沿原OOXML校验/有界worker/dispatcher/不可变结果；新增reader_structure_version=1、heading_level、inlines/cells/assets，bytes只存原私有结果JSON，原material_handler→write_parse_result单次原子发布。普通API/引用/模型消费默认剥data_base64，指定资产接口重新核来源/Space/生命周期、原件/结果/图片hash/尺寸/MIME；只包内PNG/JPEG，no-store/nosniff，无任意path/外链/OCR/看图或自动重解析。每图512KiB、累计1MiB、20图/20MP及原4MiB/30秒/512MiB约束保留；复杂浮动图、表格内绘图/嵌套表等部分支持对象产partial诊断，不承诺完整Word版式。真实产品合同已同步PRODUCT/UX/ARCHITECTURE/DOMAIN_MODEL/API_CONTRACT，进度同步开发入口、总计划及专项计划。

**新鲜验证。** 后端在本任务专属TEMP/TMP/合成库执行 `test_docx_reader_assets.py test_b4_office.py test_b3_references.py test_b5_reference_context.py test_b3_readers.py::test_reader_sandbox_enforces_wall_clock_output_and_memory test_b3_readers.py::test_reader_sandbox_rejects_failed_resource_control`，**39 passed in 38.76s**，相关Ruff通过。11个新资产/结构用例含真实Windows受限worker、图文顺序/标题/合并cell、各图片预算/输出partial、版本共存/块号、外链和篡改/跨来源/关闭来源拒绝；原测试补足实际超时/输出/内存及资源控制失败。不是全仓或真实模型验证。

最终串行web用例 `node-reading-remediation.spec.ts docx-selection-remediation.spec.ts v033-learning-workspace-layout.spec.ts v033-b3-pdf-reader.spec.ts v033-b4-office-reader.spec.ts v033-b5-activities.spec.ts`，**12 passed (1.2m)**、.last-run=passed。覆盖真实API上传/解析/冻结引用/PNG资产显示naturalWidth=8、跨段/表格准确选文、PDF真实几何/专注/页码与草稿保留、布局空练习/窄屏及B5活动/历史/Practice旧合同。新Word多片段/部分B5面板使用明确的组件fixture，不冒充真实后端；真实Word有界解析/资产/消息冻结另外由B4实际链路覆盖。测试用18765/5174及专用合成数据，Worker只在解析场景受控使用，无真实供应商key；原测试teardown清理自己的库，日志/失败trace保留。生产构建（含tsc-b）隔离到candidate成功，未直接构建正在用的dist。保留既有大chunk提示，未扩大范围做打包优化。

**失败和审查事实。** 真实PDF高度/适宽测试先在旧实现失败后通过；不补造其他用例RED。首轮回归发现PDF浮层pointerup冒泡清空选区导致click未提交，修复事件边界；之后真实链路验证恢复，另定位布局菜单覆盖“下一页”和笔记加载中disabled控件无法聚焦/Esc，修复菜单选择后关闭及有效焦点/Esc处理。独立规格/质量审查还发现并修复异步保存来源核验、历史预览与主阅读位置缓存污染、DOCX锚点/浮层等问题。旧测试对常驻段落按钮、全局chips、空练习双列、窄屏Tutor常驻的假定改为新交互，原引用身份、冻结集合、正文不覆盖/主动发送及零布局写请求断言保留。一个测试轮次Vite退出导致连接拒绝，未据此改业务或声称根因已修复；保留日志，停止并行命令后DEBUG=pw:webserver独立串行12项通过，具体退出原因未证实。PowerShell子进程Error流XML提示仍有记录，测试进程exit0/报告通过。

**原入口同步与数据。** 原验收库仍0022，零四状态活动Run时沿应用内协议正常停旧API/Worker，未取消业务。`E:\learning-os-protection\node-reading-sync-20261101-200939`（当前用户/SYSTEM DACL）保护69个数据文件、SQLite一致性备份、旧dist，源码前态单独保留；核对副本文件hash后叠加74个候选文件，保留旧hash资源不广删。通过原start-v033重启同一数据集，实例 `d59cf71808e74bcab672b335a872912b`、supervisor41288/API44908/Worker45440；实际路径/版本/受控身份/Worker心跳、首页和全部候选hash匹配。业务/消息/Run/费用逐行hash保持，只有runtime_state正常心跳改变；正式0015主文件及控制凭据hash保持，无迁移或资料恢复/重解析。

**实际生产页面。** 只读Chromium在18770生产入口测1440×900默认PDF **741×578**（旧684×300）、1920×1080专注 **1878×894**（旧仅主区1298×300）、390×844 **348×366**；画布分别714/1851/321宽，均适宽，无整页横溢出。专注退出Tutor恢复、空练习不占栏；全部请求限定GET/HEAD/OPTIONS，无写请求或页面异常，不存真实正文/截图/trace/storage-state/凭据。当前持久库DOCX仍deleted，本轮不恢复；Word运行证据是隔离真实链路，不声称持久库旧Word已补图片。原生执行仍sandbox_ready/execution_enabled=false，未调用真实模型或探针。

**交付与停止。** 交付时为`WAITING_FOR_USER_ACCEPTANCE`，现按上方用户明确反馈更新为`USER_ACCEPTED`，停止本阶段。用原桌面“Learning OS v0.3.3 启动.cmd”统一体验，重点见[专项计划执行记录](superpowers/plans/2026-11-01-v0.3.3-node-workspace-reading-remediation.md)。旧Word如需增量图文结构由用户显式重新解析，新旧结果及旧引用共存。技术验证不代表用户验收；回退仅本专项差异，保护B5未提交改动和升级后新增业务/Usage，不以Git或旧DB备份覆盖增量，不自动执行下一阶段。

证据 `.task-temp/node-reading-implementation-20261101/`：`backend/final-pytest.txt`、`final-ruff.txt`、`serial-browser.log`及报告、`build.log`、`candidate/`、`sync-result.json`、`postflight.json`、`production-smoke.json`和最终交付校验；各中间失败、审查/子任务patch、前态均保留，私有备份不入Git。

最终交付校验：21个原责任文件和6个新增源码/测试文件属于本专项；其余307个原代码/测试/scripts/约束文件哈希保持，HEAD/分支/空暂存区保持。9份责任文档本轮核查的16个本地链接有效，差异空白检查通过；交付文件hash保存delivery-check.json。生产浏览器之后再次核验原库业务行、正式0015及控制凭据保持、实例/Worker和74候选文件一致。本专项现已用户验收通过，原技术证据及限制保留。

## 节点工作台与文档阅读只读审查（2026-11-01；AUDIT_COMPLETE_PLAN_REVIEW_PENDING）

**授权与保护。** 用户要求只读审查当前节点工作台的整体布局、动态练习、PDF/Word阅读和引用合同，形成完整整改方案，暂不实施代码。本轮沿 `E:\learning work` / `codex/v033-learning-experience` / HEAD `944e8137a1fe81e19c71f71f93cb4f6622a51124`，保护既有B5未提交代码/迁移/计划、嵌套仓库、输出、旧目录和数据；328个源码/测试/脚本/约束文件建立SHA256基线，审查前后业务表做只读行哈希核对，正文不写入证据。仅新增一份独立专项审查/整改方案并在DEVELOPMENT_PLAN及总计划写索引、本记录写实际证据，不将建议写入PRODUCT/UX/API现行合同。不commit/merge/push，不构建/写dist、迁移、恢复资料、重新解析、服务启动/重启、模型或原生沙箱调用。

**源码结论。** 责任链为App外壳→DomainWorkspace节点/练习路由→LearningNode接线→LearningWorkspace布局owner→NodeResourcePanel→MaterialLibraryPanel compact→格式Reader，另保留独立Node Tutor和Practice自己的协作Session。外层已有左右/上下分屏、拖动/键盘比例、主区/Tutor单看、默认恢复和窄屏切换，并非完全缺少布局控制。问题由compact正文300px上限、主区内再1fr/1fr平分练习、管理表单/列表/解析JSON串排、多层滚动及PDF固定scale叠加造成；默认compare=false，空大栏不能一概描述为默认存在。实测关闭compare把Tutor连带隐藏，和源码mode联动一致。DOCX分块按钮、heading仍用p渲染、缺完整目录/图片/显式层级元信息由实际源码确认；block_id是冻结结果内顺序号，不是Word原生Paragraph ID。表格装饰分隔符和后端引文核验文本不一致为源码推导风险，本轮未请求验证或修复。

**原入口测量。** 只读使用既有验收数据集0022及生产前端/API18770，无API mock或新产品实例。8个PDF状态、4视口：1440×900默认阅读684×300，对照321×300/画布654，练习列353宽且随资料列拉到1336高；1920×1080仅主区仍1298×300/画布654；1024×768对照206×300/画布654；390×844阅读320×300/画布654，对照练习堆到资料之后。两组桌面对照关闭均mode-main且Tutor隐藏。记录完整矩形、滚动祖先、是否横溢出和开关结果，无正文/截图/trace/storage-state或控制头。浏览器限定GET/HEAD/OPTIONS并拦外站，成功测量无写请求尝试或未处理页面异常；页面尺寸测量不表示整改通过。

**未验证与诊断过程。** 两份现有DOCX的生命周期为deleted；未恢复、重新上传/解析或绕开关闭来源取正文，Word真实视觉/选区/图片未测，仅源码结论。首轮诊断选择器遇同名PDF三份导致strict locator歧义，改以已有库顺序对应准确material ID；次轮确认DOCX关闭后终止该测量，未用假数据伪装运行证据。Ctrl+C结束首个自有诊断进程，后续脚本关闭自有浏览器；原API/Worker未操作。只读脚本、失败事实和最终geometry.json保留在 `.task-temp/node-reading-audit-20261101/`，不把脚本诊断失败记为业务失败。原布局测试定义仅有宽度>0等断言，未覆盖本次阅读空间问题；本轮未跑任何业务测试、构建或迁移。核对MDN ResizeObserver及python-docx1.2官方文档，仅支持设计机制/限制，不替代实施证据。

**方案与停止点。** 新 [专项整改方案](superpowers/plans/2026-11-01-v0.3.3-node-workspace-reading-remediation.md)集中保存发现优先级、当前组件树、三路线比较、推荐任务布局/专注恢复、PDF与DOCX不同呈现、原Office增量元信息/图片安全边界、十项既有合同保护、实施依赖顺序和精准验证/回退。建议作为一个整体完成后统一验收，不按技术子任务加门；该建议尚未获实施授权，不因用户审查请求开始修改。当前 `AUDIT_COMPLETE_PLAN_REVIEW_PENDING`，等待用户审阅方案，不重写旧B5验收状态或开始B6/R0。最终源码/Git/数据库/产物/文档链接检查结果保存audit-verification.json；当前产品仍是整改前实现。

**最终核对。** 328个源码/测试/scripts/约束文件哈希保持，73个已部署候选文件与B5交付哈希一致，原API受控实例/数据路径/生产首页匹配；业务表逐行哈希保持，仅runtime_state心跳变化，正式0015主文件哈希保持。HEAD/开发分支/空暂存区未变，本轮新文档与三份索引/记录增量的19处本地链接有效，差异空白检查通过。审查校验脚本首轮关闭SQLite连接的时机错误已在任务临时脚本修正；链接检查初版误扫旧VERIFICATION历史链接，已改为对本轮增量检查，未修无关旧链接。方案中的练习生成责任路径经实核为NodePractice.tsx内的NodePracticeGeneration，已修正方案链接；均属审查工具/文档修正，没有业务代码变更或虚构测试通过。

## v0.3.3 B5 授权持久接入（2026-11-01；WAITING_FOR_USER_ACCEPTANCE）

**授权及对象。** 源码与隔离验证交付后，针对“先备份并验证恢复，再将现有验收库0018→0022、同步前端并重启原入口，正式0015保持不动”的具体提案，用户回复“嗯，可以”。本轮仅实施该接入，不改业务代码、不增加长期库/并行实例、不使用正式库作夹具、不调用真实模型/Embedding/原生沙箱，不commit/merge/push。原工作区/分支/HEAD及未提交修改连续保留。下节待授权状态是此前源码交付快照，现已由本次针对性授权更新，不据此追认产品验收或B6/R0权限。

**原实例与退出。** 只读核对既有acceptance-runtime记录、实际0018、67张表（含Alembic）、完整性/FK和四状态活动Run=0；受控旧实例supervisor37612/API35360/Worker40548的创建身份、父子关系、源码启动路径和18770监听匹配。核生命周期managed/非closing/零活动后沿原 `POST /runtime/shutdown {}` 正常退出，旧进程均结束，last-exit为clean/requested，无取消活动业务。未发现5183 Vite，使用已有生产前端/API同源18770，不额外建立长期人工验收入口。

**备份与恢复演练。** 保护目录 `E:\learning-os-protection\v033-b5-upgrade-20261101-134908`，DACL仅当前用户/SYSTEM且对子目录/凭据文件继承核验；不把控制凭据或正文副本放到普通成果/Git。本轮停机文件集62项/29,848,244字节，完整复制逐文件SHA256一致，另以SQLite backup API建立一致性DB（SHA256 `4927863a46651d94d038cfc0992db2e36c60509302f1e9f07b0b2fd20c8b0221`），保护93个原前端文件。独立rehearsal目录从一致性DB恢复，66张旧业务表全部列/行哈希与备份一致，59个非数据库关联文件逐项一致；副本0018→0022后再核全部旧列/行/费用、Session全NULL、Memory revision=1、新表为空、FK/完整性通过，原库此时仍0018。

**过程中的两个检查失败。** 首次备份写入前，venv重定向器进程因低完整性令牌（S-1-16-4096）无法写保护目录，未复制数据或迁移。按既有 `runtime/python_launch.py`/`start.ps1` 固定CPython3.11.4基础解释器+原venv上下文运行可信维护脚本，service_python/runtime_identity核非sandboxed，保护DACL未放宽，也未改原生任务沙箱或全局配置。副本检查后的原文件集比较曾仅发现learning.db-shm的只读reader read-mark变化，未开始原库迁移；定位确认主DB/WAL/其他文件完全一致、旧schema和全部旧行一致后，检查明确排除SHM运行期标记，继续严格核主库/WAL/关联文件与逻辑数据，未用大小或SHM差异替代数据核验。维护脚本只允许此一个固定验收对象及固定保护目录，已有备份不覆盖，异常先停再查。

**原库升级及同步。** 副本通过后，原验收库升至 `20261101_0022_conversation_lock`；66张旧业务表所有旧列/行仍完全一致、旧Session未绑定、旧记忆revision=1、FK/完整性通过，所有原件/不可变解析/其他关联文件哈希不变；正式 `data/learning.db` SHA256与接入前一致。原dist已保护后叠加同步73个核验候选文件，首页hash `0b6329a2c095ad046f358c891ae521739ac45fa4f6fe45bf135cf205809e210f`，保留旧哈希资源不做广泛删除；候选来自已验证的candidate-release-review，业务源码/迁移文件与其源码交付哈希一致。本轮没有重新构建或重跑无关测试，之前220项/9浏览器/Ruff/类型/构建仅引用下节的真实执行，不作本轮新测试。

**真实运行核验。** 通过原 `scripts/start-v033.ps1 -NoBrowser -Detached` 成功启动同一数据集。新实例 `d9c7e5c5809d489f9afc8745b8ca2845`，supervisor48232/API19428/Worker44140；进程创建身份/父子关系/模块、18770监听PID、数据目录和0022匹配，Worker心跳有效、无活动Run、生命周期非closing。管理接口无控制凭据或仅合成Bearer头均401；仅实际浏览器凭据调用Gateway也401，未触发供应商请求，控制凭据hash保持。首页和实际模块hash匹配，PDF worker通过FastAPI静态服务返回text/javascript。实际API可读独立Learning/Work所属Space、资料库、原NULL Session/消息，Activity GET返回空指针/revision0；新增活动/策略五表仍空。

**真实原入口浏览器。** 临时无持久profile Chromium直接访问18770生产页面，不使用API mock、Vite或新数据库，限定所有请求GET/HEAD/OPTIONS并拒绝外站；六条路径通过：独立Learning首页、独立Work首页、已有Learning Space、资料讨论面板显示可点击“开始讨论”且仅GET、已有Work Space、旧Session深链。无写请求尝试、无500、无未处理页面异常，不创建新讨论/草稿/Run，不输出真实正文/控制头、不保存截图/trace/storage-state。浏览器后再核旧数据、消息/Run/Usage未增改，仅runtime_state正常心跳变化；最终证据见runtime-and-delivery.json。桌面两份既有启动cmd均核指向主目录v0.3.3入口。原验收记录acceptance-runtime.json作为历史验收收据保持，不伪造旧checked_at或验收事实；当前schema/运行证据以本节为准。

**边界与交付。** `sandbox_ready/execution_enabled/network_execution_enabled` 当前均false，未运行探针或启用原生执行；API/Worker就绪不代表原生沙箱可用。未测试真实供应商回答质量/实际费用，未发真实模型请求。原库与同一产品入口接入已完成，当前 `WAITING_FOR_USER_ACCEPTANCE` 并停止本阶段，不自行再建讨论、修复无关项或进入B6/R0。用户用原桌面“Learning OS v0.3.3 启动.cmd”进入统一验收，操作重点见 [B5 活动计划](superpowers/plans/2026-10-31-v0.3.3-phase-05-learning-activities.md#持久接入执行2026-11-01)。若回退，先保护接入后新增业务/Usage与关联文件，再在受控停机下核一致性备份恢复和原dist；不自动拿旧备份覆盖增量或执行有数据的盲降级，Git不能恢复数据库。

证据：`.task-temp/v033-b5-upgrade-20261101/` 中preflight/stopped/backup/rehearsal/pre-upgrade-file-check/original-upgrade/frontend-sync/postflight-api/browser-smoke/runtime-and-delivery各JSON及受限维护脚本；全备份、行哈希/文件哈希清单和恢复副本只在上述受保护目录。未清理前次失败现场、旧worktree、用户输出或历史数据。

**最终收尾核对。** 浏览器后66张旧业务表仅runtime_state心跳变化，消息/Run/Usage及旧业务记录完全相同；32个运行中可稳定读取的关联文件hash保持，Worker正常独占control/worker.lock，未强读/解锁（该文件已在停机备份和原库升级前核验）。69个backend/web交付文件仍与源码验证时hash相同，73个候选文件与部署dist逐项匹配。12份相关文档差异/未跟踪计划的39处本地链接、10个锚点有效，差异空白检查通过；HEAD/开发分支/空暂存区、B6字节及scripts/依赖/AGENTS/.gitignore保持，正式库和控制凭据hash保持。`runtime-and-delivery.json`记录当前待验收状态；没有为维护脚本/文档额外运行无关测试。

## 源码交付时：v0.3.3 B5 统一开发（2026-11-01；SOURCE_VERIFIED_PERSISTENT_UPGRADE_PENDING）

**授权/基线。** 用户在前次 A 交付后明确“做完我统一验收”，随后“继续吧”；本轮连续完成 A/B/C/D/O，不再逐技术子任务验收。当前固定 `E:\learning work` / `codex/v033-learning-experience` / HEAD `944e8137a1fe81e19c71f71f93cb4f6622a51124`，沿计划不 commit/merge/push。A 前态、统一开发前差异分别保存在 `.task-temp/v033-b5-a-20261101/`、`.task-temp/v033-b5-unified-20261101/before-A.patch` 和 `before/`；旧 worktree、原未提交文档、未跟踪 `learning work/`、`output/` 与用户数据保留。既有正式 0015、持久验收 0018 未执行迁移/恢复/写入 API，未同步或启动长期服务，未调用真实模型/Embedding/Codex/原生沙箱，不开始 B6/R0。

**实际结果。** A 的记忆撤销/版本/OS 出站协调、completed 草稿保护和材料派生闭包纳入整体。B 实现四类准确 Activity、current/历史/双版本/签名回执，GET 纯读、paused 显式原子继续、completed 只读，旧 NULL Session 不认领；绑定 focus 不能跨活动。C 将 Practice assist 绑定正式 Session/公开 Message/快照/唯一 Run，入队和完成各为单事务，同 Session chat/assist 后端与 SQLite 双重互斥；公开连续前文不含私有答案、grading 或记忆，旧请求只重放原结果，迟到完成不抢 current。D 实现 Session 已发引用继承、独立策略版本、完整预算/遗漏/失效预览与明确选择，实际完整 Gateway payload 入队前预检，冻结最终引用且逐项复核多片段；消息安全来源投影/准确原件定位/未来不可消费提示。O 复用 Office 三格式原草稿快捷路径，不隐式建讨论、恢复或调用模型。Node/Material/Exploration/Practice 界面已接入；历史切换和迟到 ACK 保留后来输入，Practice 问题可刷新恢复。PRODUCT、UX、ARCHITECTURE、DOMAIN_MODEL、API_CONTRACT、开发入口、总计划/决策和 B5 详细计划已同步。

**最终技术验证（当前源码）。** backend 在本任务专属 TEMP/TMP 运行 `python -B -m pytest -q -p no:cacheprovider --basetemp <本任务新目录>`，相关集合 **220 passed in 225.59s**。集合为 `test_learning_activities.py test_practice_conversation.py test_practice_interaction.py test_b5_reference_api.py test_b5_reference_context.py test_b5_unified_migration.py test_b5_memory.py test_b5_sources.py test_b5_migration.py test_gateway.py test_contextual_learning.py test_f3_session_lifecycle.py test_b2_materials.py test_b3_references.py test_b4_office.py test_learning_planning.py test_domain_api.py test_domain_migrations.py::test_fresh_upgrade_has_domain_tables_and_retires_legacy`。不是全仓测试。46 个本批新增/修改 Python 文件 `ruff check --no-cache` 通过；web `npm run typecheck`（`tsc -b`）通过，Vite 构建到本任务独立目录成功，没有改写正在使用的 `web/dist`。构建仍有大 chunk 和同模块静态/动态导入提示，未为此扩展无关打包优化。

**浏览器及真实本地边界。** web 最终串行执行 `npm run test:e2e -- tests/v033-b5-activities.spec.ts tests/v033-b4-office-reader.spec.ts tests/v033-b3-pdf-reader.spec.ts --workers=1 --output=<本任务目录>`，**9 passed (1.2m)**；Playwright `.last-run.json` 为 passed/无失败。四个 B5 用例覆盖准确目标挂载只读、历史/继续/只读状态与未保存输入、Office 三格式定位、Practice 刷新/单 assist/迟到 ACK；五个既有 PDF/Office 用例使用真实隔离 API 和解析材料，覆盖原 Tutor 显示/焦点/草稿及实际发送后的冻结引用。B5 行为面板部分使用受控 API fixture；持续三轮 Practice 由后端真实 ASGI/SQLite/Worker/Gateway 与本地 MockTransport 覆盖，不能据此声称真实供应商质量/费用或原生执行成功。浏览器只使用测试 API18765/Vite5174、随机测试凭据和独立合成数据，未使用长期 18770/5183；原有 teardown 校验专属 PID/路径后清理自己的合成库，日志和失败 trace 保留。

**因果与失败记录。** Activity/current/版本/原子继续，Practice 新绑定拒绝/互斥、入队及完成故障回滚，完整预算拒绝无 Message/Snapshot/Run/Usage 残留，引用片段/策略 CAS，关闭来源拒绝恢复，引用预览零 DML，以及历史切换未保存问题均有实际 RED→GREEN。引用子任务首轮缺模块导入只记环境/脚手架失败，不作业务 RED。完整回归曾暴露来源校验抽取遗漏当前源原件/result/能力/关联复核（4 失败），恢复严格复核后又暴露旧无身份记忆数组应先剥离的兼容合同（1 失败）；现通过瞬时投影只保留可证明的冻结记忆，再复用严格当前源核验，历史派生仍严格核验，原快照不改写。最终 220 集合通过，未削弱原断言。PDF 「询问导师」真实焦点时机已修复；旧浏览器全局引用选择器在新增消息引用后歧义，改为草稿容器定位，冻结引用断言保留。

一次并行运行期间隔离 Vite 5174 消失，导致后续连接拒绝；没有据此修改业务或宣称根因已修复。待后端/构建结束后以 `DEBUG=pw:webserver` 串行完整九项通过，原中断日志保留，确切进程退出原因仍未证实。串行日志还有 PowerShell 对子进程 Error 流 XML 的解析提示，测试报告本身九项通过。首次构建的全局 D:\pip_tmp 权限错误通过进程专用 TEMP/TMP 处理，未改用户全局配置。中间失败日志与测试失败现场保留；其中错误请求头可能含已失效的临时测试能力，交付不输出原始请求头，未记录/使用持久控制凭据。

**迁移和恢复。** 当前唯一源码 head `20261101_0022_conversation_lock`：0019 记忆版本；0020 Activity/current/回执/nullable Session 绑定；0021 Session 引用策略/回执；0022 扩同 Session chat/assist 活动唯一索引。三项统一迁移测试单独 **3 passed / 1.95s**，并包含在最终 220 集合：合成 0018→0022 的所有旧列/旧表/消息/Run/费用逐行不变、旧 Session 绑定 NULL、旧记忆 revision=1、FK/完整性通过；SQLite 一致性备份在独立文件恢复后完整 dump 相同。含策略/活动数据的盲 downgrade 拒绝；活跃 chat/assist 冲突拒绝升级且行不删除。A 的独立 0019 升降级/恢复和普通启动 fail-closed 也继续通过。上述只证明合成数据，不替代持久对象上的备份恢复验证。

**持久前态与接入停止点。** 只读核对既有 acceptance-runtime manifest 对象、schema `20261025_0018_material_library`、quick_check/FK 和 queued/running/awaiting_approval/awaiting_review 四状态计数为零；结果 `persistent-readonly-preflight.json`。这不是当前进程身份、源配置或在线健康证明。正式 `data/learning.db` 主文件 SHA256 与 A 前态一致，原 B6 计划字节、HEAD/空暂存区及 scripts/依赖/AGENTS/.gitignore 保持；验收主文件大小保持，但 A 起始 hash 不可用，未核 WAL，不能声称全库字节未变。当前文档差异及未跟踪 B5/B6 计划的 **37 处本地链接、9 个锚点有效**；差异空白、源码单 head 和候选文件哈希由 `check_delivery.py`/`delivery-check.json` 记录。

源码和隔离验证已完成，现有产品入口未更新，统一产品验收未开始。下一步按 [B5 接入提案](superpowers/plans/2026-10-31-v0.3.3-phase-05-learning-activities.md#本次执行b5-统一开发2026-11-01) 请求针对既有 **0018 验收库→0022、一致性备份/副本恢复验证、前端同步及原入口重启** 的明确授权；原因是 AGENTS §2/§5 对已有持久库结构迁移要求 Level3 确认，而本次连续开发授权未说明该数据操作。正式 0015 不动，不合并数据库、不新建长期验收库、不取消活动 Run、不调用真实模型。保护目录为 `E:\learning-os-protection\v033-b5-upgrade-<timestamp>`；副本核验通过后才改原库，失败停止，恢复前须保护新增业务和 Usage，不能拿 Git 或旧备份盲覆盖。授权接入并核验后才沿原产品入口提交统一 `WAITING_FOR_USER_ACCEPTANCE`；不要求用户逐技术子任务判断测试或安全。

**证据位置。** `.task-temp/v033-b5-unified-20261101/`：`final-confirmed-backend.log`、`ruff-final.log`、`typecheck-final.log`、`build-release-review.log`、`candidate-release-review/`、`browser-serial-confirmed.log` 与对应测试报告、`unified-migration-final.log`、`persistent-readonly-preflight.json`、`delivery-check.json` 和各 RED/中间失败记录。相关子任务证据还在 `.task-temp/b5-b-20261101/`、`.task-temp/b5-reference-agent/`、原 A/source/review 目录。证据均留在 Git 外；没有提交、发布或用户验收结论。

## 历史：v0.3.3 B5-A（2026-11-01；WAITING_FOR_USER_ACCEPTANCE）

**授权/保护。** 用户“根据计划文档开始v0.33B5的开发”，按 B5 §9 从 A 开始，到 A 门停止，未合并 B/C/D/O。基线 HEAD=`944e8137a1fe81e19c71f71f93cb4f6622a51124`，工作区/分支为 `E:\learning work` / `codex/v033-learning-experience`，暂存为空。原四份跟踪文档差异、未跟踪 B5/B6 计划已分别复制到 `.task-temp/v033-b5-a-20261101/before/` 并保存 before.patch；原 `learning work/`、`output/`、旧 worktree 和全部用户数据保留。沿计划限制不 commit/merge/push，不启动服务或使用真实供应商。

**实际改动。** F01：MemoryEntry.revision 及冻结迁移 0019；context 冻结 ID/revision/hash/scope，Worker 不补执行时新记忆、剥离旧无身份数组；记忆 PATCH/DELETE 与 Gateway 普通/流式请求使用同库 OS 锁，跨 Project personal 也生效。发送前再复核，正文发送结束即放锁；不持数据库写事务等模型。明确取消前未发正文则释放预算，已开始发送无真实 usage 记 unknown_usage，旧 stream_interrupted 语义保留。F02：现有 lifecycle/access 的 Session write 统一拒绝 completed 草稿，paused 合法写入和独立改名保留。F04：agents/dependencies 唯一解析材料来源，专属删除预览及 graph/access/Worker 共用；四种活动状态的引用 Run 进入摘要及删除阻断。合法历史名单固定消息/hash/来源快照根，关闭来源后多来源答案和后续派生退出未来输入；旧依赖不可证明 assistant 保守排除，独立用户问题和历史正文不删。只有聊天发送冻结会实际消费的历史，Work/其他无历史正文消费者不新增相关依赖。未实现 Activity/current、持续 Practice 或引用继承 UI。

**本轮新验证。** 在 backend 用进程专属 TEMP/TMP、`python -B -m pytest -q -p no:cacheprovider --basetemp <新目录>`，最终执行 `test_b5_memory.py test_b5_sources.py test_b5_migration.py test_domain_migrations.py::test_fresh_upgrade_has_domain_tables_and_retires_legacy test_gateway.py test_contextual_learning.py test_f3_session_lifecycle.py test_b3_references.py test_practice_interaction.py`，**112 passed in 74.93s**（24 本批 B5/迁移、1 空库新 head、87 原有关联用例）。相关新增/修改 Python 文件 Ruff `--no-cache` 通过。子任务另跑材料/引用 29 项通过；该记录不扩大最终集合或冒充全仓测试。

**因果/失败证据。** 初始记忆撤销/改文、执行时不补新记忆、completed 三草稿、版本和 Gateway 撤销 9 项全部实际 RED；材料四状态漏 Run、旧无证明/顶层或嵌套无身份记忆污染有独立 RED。真实 OS 子进程持锁验证 API 无写入而返回 409；受控异步传输验证发送期间删除等待、请求体结束后响应仍在等待时删除成功、取消释放锁。正文已发取消时 reserved→unknown_usage 的缺口与独立审查发现的正文未发流式取消错误保留预算均先 RED 后修。末轮曾因新取消事件类型改变而使既有 Gateway 用例失败，修复为保持原 stream_interrupted，未削弱断言。Work 非聊天请求误纳无消费历史来源另有 RED，已按实际消费者收窄。迁移测试首次比较未排序行产生失败，修正比较顺序后保留全旧列/其他表断言通过；未当作迁移数据丢失。完整失败/中间日志保留。

**迁移/恢复边界。** 新增 `20261101_0019_memory_revision`，父 0018，冻结 SQL 定义只添加 revision 非空默认 1。全新合成旧库及其备份上验证 0018→0019：原列/其他表/消息/Run/费用不变、所有旧记忆 revision=1、foreign_key_check/integrity_check 通过；0019→0018 后字段及全表数据保持，独立 before-0019 备份恢复一致。普通启动对已有 0018 拒绝 DOMAIN_CUTOVER_REQUIRED，不能自动迁移。未把持久库复制为测试夹具；0015 正式库和 0018 持久验收库未执行迁移/覆盖/写入 API。初始 0018 主文件 hash 因共享占用获取失败，只有当时大小/mtime，不以元数据声称全库字节或 WAL 不变，也不声称当前运行健康。

**交付与验收。** 详细源码合同已同步 ARCHITECTURE/DOMAIN_MODEL/API_CONTRACT、开发入口、总计划/决策与 B5 活动计划。证据：`.task-temp/v033-b5-a-20261101/` 的 `final-verification.log`、各 RED 日志/临时库/备份；另有 `.task-temp/b5-source-agent/` 与 `.task-temp/b5-a-review-20261101/` 的独立来源/审查证据，全部保留在 Git 外。未跑前端构建/浏览器、真实模型、沙箱或服务同步；现有 0018 产品尚未承载本批，不能直接给出在线验收通过。用户可先审阅 B5 本次执行节与上述合同；接入已有持久环境须另行明确一致性备份、恢复、0018迁移和重启对象/授权，不创建新长期验收入口，不碰正式 0015。回退只精确撤本批差异，保留原计划、输出及新增业务/费用；Git 不能恢复数据库。当前 `WAITING_FOR_USER_ACCEPTANCE`，B5-A 停止，不推进 B/C/D/O、B6/R0、持久迁移或 Git 提交。最终文档/范围检查补记如下。

**最终范围检查。** 本批新增/修改文档的 29 个本地链接、7 个锚点全部有效，差异空白检查通过。原 B6 计划字节与 before 副本一致；HEAD/暂存区未变，前端、scripts、AGENTS 和 .gitignore 无差异。正式 0015 主文件 SHA256 与本轮前态一致；0018 验收主文件大小一致，但本轮起始 hash 不可用，未核 WAL 或据此声称数据库整体静止。`delivery-check.json` 保存结果；未清理任何失败证据、用户输出或旧目录。

## v0.3.3 B5/B6五项合同最小修订（2026-11-01；WAITING_FOR_USER_ACCEPTANCE）

**范围/基线。** 仅校准用户指定五项，不重审完整架构，不改批次。接手HEAD仍`944e8137a1fe81e19c71f71f93cb4f6622a51124`、分支`codex/v033-learning-experience`；暂存为空，上一轮四份已跟踪文档修改、两份未跟踪B5/B6计划及原`learning work/`、`output/`均保留。`3ced179..HEAD -- backend web scripts`无差异，原审查源码基线继续适用；两份计划接手为0.1，既有差异已按字节保护，本轮在其上局部改为0.2，总计划1.1。

**五项结果及证据。** ①Practice：模型无定义revision；API只有创建/生成，src未见定义原地改写，workspace/建议操作不改定义；schema_version是格式，workspace revision是状态。B5§3/11/12保留Space+practice_id，补同ID定义不变式/未来写入者核验，不新增practice_version；源码`practices/router.py:90-132`、`models/practices.py:7-65`、`interaction.py:188-193,217-270`，测试定义`test_practice_interaction.py:141-162`仅证明原评阅快照重放意图，未执行。②paused：`sessions/router.py:237-248`恢复会自行commit，无活动指针；结合`projects/service.py:29-36`写锁及`learning/planning.py:160-180`回执范式，B5§4/5/11建议continue_existing单次显式动作、双版本/签名及一次事务恢复+选择，禁止前端串联双提交冒充原子；旧未绑定/Work原合同保留。③B6§6/10明确FTS首版词法质量、未来三种策略/候选融合统一Store核验，模型/算法/费用不冻结。④B6§4.2/4.3/11六对象留存表，删除记忆不删消息、不追回供应商请求；快照留字节不等于未来可消费，期限/物理/备份清理待决；B5§6.4只引用该留存owner。⑤B6§2补完整交接，主计划/Decision Log只同步版本与唯一权威，无复制整套合同。

**结论/限制。** 未发现要求改变阶段路线的新高风险合同冲突；Practice应用层不变式不等于数据库硬性不可变、原子继续尚需抽取无内部commit的转换并注入故障证明，均列实施前条件。B5-A/B/C/D/O、B6-A/B/C不变；F03/B7、B8外发、R0、Work系统重构和正式切换不混入。本轮仅源码/测试定义阅读与文档/Git/哈希核对，未执行业务测试、数据库操作/迁移/索引、模型/Embedding、依赖/服务或任何Git写操作，不能称业务通过。结果完成后停止待审阅。

**文档与保护核对。** 9份v0.3.3计划/报告共211处本地链接（含33处锚点）有效，术语/版本/状态/批次交接无冲突；Git差异空白检查通过。300个受保护源码/配置/脚本及原审查报告SHA256不变，HEAD/main/暂存区及工作树文件状态集合不变；原未提交文档前态字节已保存在`.task-temp/v033-b5b6-contract-20261101/before/`，本轮增量单列`incremental-documents.patch`/`incremental-summary.json`，不把上一轮未提交内容算成本轮重写。数据库文件/索引/原件未触碰，未以“旧数据版本”冒充本轮运行结论。状态保持`WAITING_FOR_USER_ACCEPTANCE`，无提交或实施。

## v0.3.3 B5/B6合同与后续计划修订（2026-10-31；WAITING_FOR_USER_ACCEPTANCE）

**请求与执行边界。** 用户本轮逐项确认B5/B6产品及架构决策，要求只修计划、架构合同和必要决策/验证文档，完成后停止。已更新总计划/开发入口/Decision Log，创建[B5详细计划0.1](superpowers/plans/2026-10-31-v0.3.3-phase-05-learning-activities.md)与[B6详细计划0.1](superpowers/plans/2026-10-31-v0.3.3-phase-06-resume-memory.md)；原审查报告和历史长计划未改。本轮明确不commit/merge/push，覆盖既有默认自动本地提交和下方历史授权；未改业务源码、创建迁移/索引、安装依赖、连接或写入数据库、启动服务/模型、改变分支/worktree或清理用户改动。

**提交关系实核。** Git根`E:\learning work`、分支`codex/v033-learning-experience`、当前HEAD=`944e8137a1fe81e19c71f71f93cb4f6622a51124`。`108a3d34b4a7edcac86df9d39af08d53005543bf`是`3ced1792ed08dbac2144ab63207ca974de5b7ea2`的直接父提交；后者是当前HEAD的直接父提交。两次`git merge-base --is-ancestor`均退出0。`108a3d3..3ced179`包含Phase03源码/依赖/测试/文档共63文件；`3ced179..HEAD`仅四份审查文档，无backend/web/scripts差异。原报告的源码基线3ced179成立，不能把108a3d3当已有reader基线。开工时暂存为空，仅原未跟踪`learning work/`和`output/`，旧detached工作树继续保留。

**合同与状态。** B5四概念/四target、只有current接新消息、旧Run归属、显式resume/completed只读、CAS/签名/回执、Assist单Run及入队/完成事务、独立revision、引用自动继承/移除/超预算选择/实际冻结、消息来源回跳和派生停止未来消费入独立计划。B5仅F01/F02/F04/G01/G02/D01，F01不做检索；F05归B6、F03归B7前置。Office B5-O复用Phase03方案A，独立相邻小批。B6三层Store/Index/Audit、Tombstone最终撤销、Index/cache异步失效、两次Store核验、Snapshot/Audit不入RAG，与续学/历史/轻确认一起明确。首版本地FTS5、具体字段/索引/出站协调/参数及批次为技术建议，非已实施事实；Vector/留存/持久迁移与费用等仍需明确。计划`PLAN_REVIEW_PENDING`，用户确认产品/架构不等于批准本轮业务开工。

**验证方式。** 本轮只做Git关系/差异、源码与历史报告哈希、数据库文件元数据/哈希保护、文档路径/锚点/版本/范围/合同覆盖核对。建立299个backend/web/scripts及AGENTS/.gitignore跟踪文件的SHA256基线；未连接数据库或新建测试库。此前报告的67项测试与6个探针不重跑、不冒充本轮结果；未跑构建/浏览器/迁移/模型/沙箱。只查SQLite官方FTS5/外键/部分索引资料作为计划机制依据，未探测本机FTS或验证中文检索/Vector效果。最终一致性与保护结果在本节末记录。

**交付与停止。** 六份文档之外不改源码/产品事实真源。总计划1.0继续唯一持阶段状态，B5/B6各0.1持详细合同，Decision Log持确认/建议/待决/授权。既有正式0015与验收0018数据保持独立；数据版本/运行健康只引用前次记录，不作本轮新结论。完成文档核对后停止等待用户审阅和验收，不开始B5-A/B5-O/B6/R0，不自行生成迁移、提交、同步服务或补记功能验收。

**最终检查结果。** 9份v0.3.3相关计划/报告的210处本地链接（含32处锚点）全部有效；六份本轮文档新增/修改内容的30处链接（含5处锚点）有效，B5-C01—C12覆盖及B6三层/撤销/范围关键项检查通过。首轮锚点检查器漏识别HTML显式id而产生21项误报，补识别后0缺失，未为此修改B1/B2。B5 231行、B6 196行，代码围栏/版本/状态/问题归属与依赖核对通过；这是文档检查，不是未来API/数据库行为验证。299个受保护跟踪文件和原审查报告SHA256均未变；两库主文件大小/mtime/SHA256与本轮前态一致（未检查/操作其WAL增量，不以此声称运行静止）。HEAD/main/暂存区保持原状，Git差异空白检查通过；原未跟踪目录保留。证据在`.task-temp/v033-b5b6-plan-20261031/{baseline,document-first-check,document-check}.json`，未进入Git或清理既有现场。当前`WAITING_FOR_USER_ACCEPTANCE`，停止文档批次。

## v0.3.3 B5 及后续详细审查（2026-10-31；审查报告交付）

**请求与范围。** 用户要求审查B5及后续涉及板块、关系链、业务流程、数据库并出具详细报告。当前工作区 `E:\learning work`、分支 `codex/v033-learning-experience`、接手 HEAD `3ced179`；暂存区为空，既有未跟踪 `learning work/` 和 `output/` 保留。本轮审查不授权修复、活动实现、持久迁移、模型外发或服务变更。新报告保存本轮详细证据，版本状态仍由[总计划](superpowers/plans/2026-10-25-v0.3.3-master-plan.md)持有；同步开发入口及活动总计划，不重写原历史计划或既有验收事实。

**成果与结论。** [B5及后续详细审查报告](superpowers/plans/2026-10-31-v0.3.3-b5-onward-audit.md)包含模块责任、当前与拟议调用链／业务流程／实体关系图、B5—B9及独立R0依赖、两套数据库结构与数量、拟议Schema／约束／迁移恢复、快捷发问扩展、问题分级与推荐实施边界。已复现P1：消息入队后删除MemoryEntry，当前查询为空但最终模型payload仍带冻结旧正文，未执行真实外发。已复现P2：completed的三类草稿写入仍200；拒绝候选B后基于active A生成相同A2，能力版本1→2→3、当前mastery从applied变unknown，旧状态仍在；材料删除预览漏queued引用chat、删除200但随后Worker正确拒绝；准确Session来源Run在Project历史可见、Space过滤后丢失。历史引用未重建进入后续原始上下文、消息侧引用未展示列功能缺口；材料派生assistant正文的关闭/继续消费列需定版风险，未冒充已发生泄漏或明确违约。

**本轮新验证。** 在backend执行 `python -B -m pytest -q -p no:cacheprovider --basetemp <本任务新目录> tests/test_contextual_learning.py tests/test_practice_interaction.py tests/test_f3_session_lifecycle.py tests/test_history_api.py`，结果 **67 passed in 42.89s**。使用任务专用进程TEMP/TMP，未改全局设置；未跑整仓。6个独立临时探针全部退出0并断言观察事实：completed-drafts、graph-ABA、deleted-memory、source-history、source-close、history-scope。使用真实ASGI/服务/model_input和全新合成SQLite；source-history的assistant正文为人工合成标记，不代表真实模型输出。探针验证问题仍存在，不能记为修复后通过。

**持久数据库只读证据。** 使用SQLite `mode=ro`＋`query_only=ON`及读事务，正式 `data/learning.db` 为 `20261016_0015_node_resources`、56表、Session17/Message26/Run40/Usage59；验收 `data/control/b2-acceptance-8c8be864c0c44ccbbb50e1cf7dcad8e8/learning.db` 为 `20261025_0018_material_library`、67表、Session8/Message1/Run11/Usage0、Material8/ParseResult9。两者quick_check=ok、foreign_key_check违规0，queued/running/awaiting_approval均0。只输出结构及聚合数量，没有读取展示真实业务正文；未迁移、合并、覆盖或写入业务数据。验收注册文件记录18770及原实例ID，但本轮未核API/进程/浏览器，不据ready字段声称运行健康。

**证据与保护。** `.task-temp/v033-b5-audit-20261031/` 保存6个探针脚本／结果／合成库、targeted-pytest.txt、两库Schema与聚合摘要、source-baseline.json。对283个相关源码/测试/脚本/迁移做前后SHA256核对；最终文件和文档检查结果补记于本节末。全部临时和失败/问题证据保留在Git外，不清理旧目录、嵌套仓库或用户输出。官方SQLite外键/部分索引和Alembic batch文档只用于约束/迁移语义核对，未验证供应商当前图像能力或价格。

**未验证与停止。** 没有业务修复、B5/B6实现、未来迁移/恢复演练、浏览器、构建、服务重启/同步、真实模型/图像/RAG/沙箱或用户产品验收。B0/B1/B2整体验收、B7/B8费用、持久迁移、正式切换、main合并及发布状态不变。推荐下一项为B5合同定版及相关修复范围确认；本轮到详细审查交付停止，不把问题单直接执行成开发。回退只撤本轮报告与三份责任文档的精确差异，不覆盖数据库/旧实现/用户后续改动。

**交付检查。** 283个相关源码／测试／迁移／脚本前后SHA256零变化；报告502行，含4个Mermaid关系／流程图，4份本轮文档新增的7处本地链接全部有效，11项证据产物存在，Git差异空白检查通过。`source-final-check.json` 与 `document-check.json` 已保存。按当前AGENTS.md验证后自动本地提交规则，仅把本报告和三份进度／验证文档纳入开发分支检查点；不纳入合成库／脚本、真实数据、个人输出或嵌套仓库，不push／merge／发布。具体提交哈希以包含本记录的文档提交为准；本地提交不是产品验收或实施授权。

## 本批本地开发提交检查点（2026-10-31）

用户明确“先提交这批改动”，授权将 Phase 03 阅读器／引用／保护修复、PDF 选区询问导师及相关计划／结构审查文档做一次当前开发分支本地提交，覆盖此前本阶段“不提交”限制；不授权 push、main 合并、发布或下一阶段实施。本记录随本批提交，具体 Git 哈希以包含本记录的提交结果为准，不把开发检查点当作整个版本产品验收。

提交前核对 E:\learning work／codex/v033-learning-experience／基线108a3d3，初始暂存区为空。显式文件清单共63项（37项原跟踪修改、26项本批新增），包含必要源码、测试、依赖锁和文档；原未跟踪 learning work/ 嵌套仓库及 output/ 个人PDF／PPTX未纳入。data／数据库／凭据／web/dist／.task-temp／运行日志继续忽略并保留。凭据字面扫描未发现真实密钥；首次宽匹配命中 ask-tutor 任务目录名中的 sk-tutor 子串，人工核对后使用正确词边界复核，不输出敏感内容。

本轮实际提交前验证：`test_app.py test_control_boundary.py test_b2_materials.py test_b3_readers.py test_b3_references.py test_b4_office.py test_contextual_learning.py` **68 passed in64.42s**，使用本任务独立临时数据目录、禁用缓存／真实模型凭据；相关 Ruff --no-cache 通过。TypeScript --noEmit --incremental false 通过，uv lock --check --offline 通过（44 packages），144处本地链接／17处锚点无缺失。代码归属与暂存文件类型／忽略规则、差异空白另在实际暂存内容上核对。此前5项快捷／Office浏览器验证与隔离构建的对应记录保留，本轮没有无变化重复运行浏览器或重建正在使用的dist。

本次不修改业务实现、不重启服务、不调用模型或操作持久数据。只在当前开发分支创建本地开发检查点；旧工作树、个人输出、历史证据与用户业务数据保持。未推送、未合并、未打发布标签，B5／B6及快捷扩展仍以总计划第8节的准备审查状态为准。

## 当前交付认可、后续文档与结构关联审查（2026-10-31）

**用户依据与范围。** 用户在 PDF 选区“询问导师”交付后明确“嗯，可以继续开发后续内容了，先回写更新文档，然后根据计划逐项审查代码结构关联模块”，并要求该快捷功能正式记录，未来扩展到其他文档与普通对话。记录为当前局部交付认可与后续推进／本轮准备审查授权，不追认 B0／B1／B2、全部 Office 真实样本或整个版本正式验收；本轮没有 B5／B6 代码实现或高风险数据操作。既有不提交／不推送／不合并限制继续保留。

**实际完成。** 先同步开发入口、总计划、决策台账与 Phase 03 当前交付认可，再按历史计划 B5→B6→B7／B8→B9 核对现有代码结构／函数／字段、调用者、消费者、迁移链与测试定义；独立只读后端／前端审查由主 agent 合并核对。详细结果唯一持有于[总计划第 8 节](superpowers/plans/2026-10-25-v0.3.3-master-plan.md#8-后续计划与代码结构关联审查2026-10-31)，不另建重复审查真源或改写历史长计划。PRODUCT 正式区分已实现 PDF 快捷与后续文档／消息扩展，UX 记录显式目标、草稿保护与零自动调用；ARCHITECTURE 记录当前协调责任，不把拟议模块写成已有架构。

**关键审查结论。** B5 活动模型／端点尚不存在，精确图版本／节点修订键不能与 node＋competency 候选键混用；新绑定才施加活动锁定，保留旧未绑定会话合法 focus／memory 行为。整份上传资料 focus 尚不能直接复用旧 manifest path 合同。练习 assist 无准确 Session／双版本／公共 Message／持续前文，需同事务单 Run 接入；当前 chat-only 唯一约束不覆盖 assist。B6 仍为本地最近访问与历史投影，无服务端 resume 或 context_space_id，冻结与调用前两个 memory 消费者需同步约束。B7 缺交接派生链，B8 缺图片计量／附件审计，B9 缺未来迁移专项验证与失败库保留；不得拿旧方案文件名或测试名冒充已实现。

**快捷扩展记录。** 优先复用 OfficeReader 已有块／形状／单元格引用及 MaterialLibraryPanel 原草稿协调；文本／代码行段需先有真实 locator，图片保持仅位置引用。普通对话入口属于掌握 Session／Message 身份的消息容器，Markdown 只安全渲染；未来消息来源须独立核验并接入现有草稿 CAS／冻结／关闭投影，不能伪装 Material，也不能把纯复制文本标为已核验引用。主／辅讨论目标和练习 assist 事务边界继续保持。以上扩展均未实施。

**本轮新验证。** 核对当前 Git 根 E:\learning work、分支 codex/v033-learning-experience、HEAD 108a3d3、旧 detached worktree 与混合未提交修改；暂存区为空。对 285 个源码／测试／迁移／脚本文件做审查前后 SHA256 对比，0 变化；历史长计划无 Git 差异。AST 精确核验 8 个直接相关现有测试函数定义存在，没有执行这些测试。文档新增链接／锚点、事实状态和 Git 差异空白按交付检查；结果回写在本节末尾。此前 5 项快捷浏览器通过、构建与真实页面记录只是对应历史批次证据，不作为本轮新运行结果。

**交付检查结果。** 144 处本地链接、其中 17 处锚点均有效，0 缺失；当前审查状态、PDF 已实现／后续扩展未实施以及 5 个拟议后续模块／脚本尚不存在的事实检查通过。Git 差异空白检查通过，暂存区仍为空。

**限制及下一步。** 未运行业务测试／构建／浏览器／服务／解析／模型／沙箱，未查询或操作持久数据库，未更新静态资源，未安装依赖或改变分支／worktree。技能包所述 check_project_guardrails.py 在项目及当前两处技能目录未发现，未执行或声称通过；采用针对现有责任文档的路径／锚点／状态和文件不变性检查。下一步先按总计划 §8.6 校准 B5 活动合同与兼容／事务／迁移边界，再进入明确范围的实施；持久迁移、旧会话重绑、跨版延续和额外付费仍须具体授权。只撤本轮文档精确差异即可回退，不能撤此前实现、清理旧数据或覆盖用户后续修改。本轮文档与静态结构审查完成，不设新增技术子任务人工门，也不将审查视为新功能已完成。

## PDF 选文询问导师快捷入口（2026-10-31；WAITING_FOR_USER_ACCEPTANCE）

用户截图选中文字并要求增加“询问导师”。在现有引用合同内新增局部快捷入口，未新增 API／表／迁移／Session 生命周期。PdfReader 在有效页内文字选区旁显示按钮，鼠标点击保留选区，支持键盘选区；翻页／缩放／换资料清空浮层。MaterialLibraryPanel 复用同一引用构造、来源验证、CAS 保存函数与同步防重锁。LearningNode 仅把 focusMatchesNode＋active＋可写、非 binding／busy 的当前 Tutor ID 经 NodeResourcePanel 显式传入，避免猜选会话。

引用保存成功后，通过原回调只同步引用与版本；LearningWorkspace 显露原已挂载 Tutor（桌面仅主区转分屏，窄屏显示 Tutor），不重建 Session、不改 focus。已有正文（含未保存本地编辑）不覆盖，空正文可预填“请解释这段内容。”，沿原自动保存；用户确认发送才创建消息／Run。没有当前 Tutor 时快捷操作仅定位原引用卡并聚焦显式目标选择，无会话提示手动开始，不自动创建／恢复。失败与超限沿原错误路径保留输入。

源码范围：web/src/materials/PdfReader.tsx、materials/readers.css、MaterialLibraryPanel.tsx、NodeResourcePanel.tsx、LearningNode.tsx、LearningWorkspace.tsx。增强既有 web/tests/v033-b3-pdf-reader.spec.ts，复用 B4 用例做回归；同步本记录、开发计划、Phase 03 活动计划与 UX。

实际验证：新增节点用例先 RED，缺少“询问导师”按钮而失败，前置解析／选区已正常。修复后首轮 PDF 集合 1 passed／1 failed，失败在新增测试的解析准备：默认 expect.poll 5s 等待不足；改用与已有解析 UI 相同的 20s 等待边界，产品代码和断言未削弱。最终 PDF 集合 **2 passed（27.1s）**：独立资料库快捷只聚焦选择器、目标仍空且引用草稿未写；节点快捷显露并聚焦 Tutor、保留正文、页码／原文引用冻结正确，主动发送前消息仍0；窄屏第二次选文复用同 Session、空正文预填且不增加消息。Office 引用及原节点草稿回归 **3 passed（40.7s）**。测试均单 worker 串行，解析 Worker 在聊天发送前终止，未外调模型。TypeScript --noEmit --incremental false 和隔离 Vite build 通过，保留既有大包警告。

同步与实际入口：旧 dist 保护后，73 个候选生成文件哈希核对，先资产后原子替换 index，保留旧资产；未重启后端或写入真实业务数据。真实 18770 节点入口在只允许 GET／HEAD API 的诊断浏览器打开用户已选 PDF，16页，选文后按钮可见且可用，侧栏仍为原浅色，无 pageerror；没有点击写入用户真实草稿。原用户标签未自动刷新，以保留当时选区和阅读页码，用户刷新后体验。

证据：`.task-temp/ask-tutor-20261031/{red-results,green-results,green-confirmed-results,regression-results,candidate,build.log}`。保护：`data/control/ask-tutor-20261031-706fe8833bdb4208b2a2da4ca6fa9d00/` 含 dist-before、assets.json、browser-verification.json。回退只精确撤本次六个前端模块／测试／文档差异及候选资源，保留此前修复及业务／费用数据。未提交／推送／合并，当前 WAITING_FOR_USER_ACCEPTANCE；真实模型效果、用户实际体验仍未验收。

## PDF 样式导致侧边栏变黑（2026-10-31；WAITING_FOR_USER_ACCEPTANCE）

用户截图反馈主导航侧边栏变黑且对比度下降。源码核实全量 pdfjs-dist/web/pdf_viewer.css 含独立 .sidebar（背景 light-dark(#fff,#23222b)、宽度239px）与 :root color-scheme: light dark，lazy 阅读器加载后覆盖原应用背景 #f0f0e9／248px，与业务数据或用户主动切换主题无关。

修复：PdfReader.tsx 移除整套 PDF 查看器样式；materials/readers.css 只保留 .pdf-reader 后代的必要 textLayer 布局／选择样式，带原 Mozilla Apache-2.0 归属；局部设置 PDF 实际缩放与舍入变量，防止删除全量样式后文字层尺寸失效。未更改应用主题、导航或其他工作流。

验证：增强既有 PDF 浏览器用例，系统深色偏好＋真实 PDF 加载后检查主侧栏颜色／宽度，并确认文字层字体非零、选文／引用／发送原链。RED 1 failed，实测 rgb(35,34,43)；修复后同用例 1 passed（15.3s 总计，用例6.0s）。TypeScript --noEmit --incremental false、隔离 Vite build 通过，保留既有大包提示。未新增无关测试。

运行：完整旧 dist 保护后，73 个生成文件逐项哈希核对并同步，先资产后原子替换 index，保留所有旧资产；未重启后端、未迁移或写入业务数据、未调用模型、未提交／推送／合并。确认原页面输入为空后通过 Chrome 重新加载按钮刷新原标签。真实 18770 节点入口加载用户已选 PDF，深／浅媒体模式均得到背景 rgb(240,240,233)、宽248px、根 color-scheme normal；PDF 16页，文字层字体8.8px、区域非零，浏览器无 pageerror。该检查使用只读 GET／HEAD API。

证据与回退：`.task-temp/pdf-style-isolation-20261031/{red-results,green-results,candidate,build.log}`；静态保护 `data/control/pdf-style-isolation-20261031-0645bd23020b4e879efaba6d4f3e0ddc/` 含 dist-before、assets.json、browser-verification.json。回退只撤本次三份源码／测试差异及相应静态候选，不恢复数据库或覆盖先前修复。当前 WAITING_FOR_USER_ACCEPTANCE，等待用户视觉体验确认，不自动进入下一阶段。

## 原标签 PDF 仍失败与 02.doc 上传反馈（2026-10-31；WAITING_FOR_USER_ACCEPTANCE）

**用户事实与复现。** 用户再次提供同一 18770 节点地址与原页面文本，确认仍为第 1 / ? 页、PDF 无法打开；02.doc 返回旧英文“不支持 B2”。通过 Windows UI Automation 只读取匹配 Learning OS 的 Chrome 地址及错误文字，确认用户 Chrome 156 原标签正常刷新后仍失败；新 Chrome 同节点 URL 可正常显示 1 / 16 页。上一轮新浏览器检查未覆盖旧页面保留的失败 worker 表示，不能据此声称用户页面已恢复。

**修复。** PdfReader 对内容未改变但 MIME 已改变的 worker 使用新稳定 URL 缓存键 module=javascript-v1，SPAFiles 对 .mjs 增加 Cache-Control: no-cache，保留 JavaScript MIME、HEAD／Range、404。没有清理全局浏览器缓存／站点数据。library 对 .doc 明确中文拒绝并引导在 Word／WPS 另存为 .docx；不转换或改名用户原文件、不扩展旧 Office 支持。解析完成文案把 ready＋partial 计作可读，另显示部分可读数。该真实 PDF 解析包含 16 页，其中 14 text／2 no_text，所以 partial 合理，不是无法读取；保留原不可变结果，不自动重解析。

**本轮验证与失败。** 新增／收紧回归先 RED 2 failed（无缓存策略、旧 .doc 缺少指引）。后端 app／control／B2 组合 24 passed／1 failed，唯一失败是新测试错误使用 /materials 而非既有 /materials/library；修正测试 URL 后该用例定向 1 passed，未改业务断言。相关 Ruff、TypeScript 与隔离 Vite build（390 modules）通过，保留既有大包警告。PDF＋Office 浏览器组合默认 2 workers：3 passed／PDF 1 timeout（30s，trace 保留）；随后仅将该 PDF 用例串行执行，1 passed（14.9s，总用例本身 6.6s），未放宽超时或修改产品代码以救测试，不声称原组合一次全绿。Office 的三项用例涵盖定位、页面解析／连续插入／发送、已挂载 Tutor 正文保护；合计 4 个不同浏览器用例已有通过证据。临时失败与串行复核位于 `.task-temp/pdf-word-followup-20261031/{browser-results,pdf-serial-results}`；构建位于同目录 candidate。

**运行同步与原标签核验。** 原 0018／18770 身份及 pending_runs=0 核对后，保护当前 dist 与数据库一致性副本，经原 shutdown／start-v033 协议重启，新 instance_id=6ff8a230d1574e5094138a78e4718975。75 个候选文件逐项哈希一致叠加同步，不删旧资产。确认原网页输入字段为空后，通过 Chrome 重新加载按钮刷新原标签；直接读取该原标签可访问页面，得到第 1 / 16 页，正文存在、PDF 错误消失，而非另建浏览器替代。worker 实际 Content-Type=text/javascript、Cache-Control=no-cache。源 0015 数据文件 SHA256 保持；0018 仅 runtime_state 指纹变化，所有业务表保持，quick_check=ok、外键违规0、pending_runs=0。未迁移、未调用模型，未提交／推送／合并。

保护：`data/control/pdf-word-followup-20261031/live-94af305b94b040b784bda7056063b225/`，包含 dist-before、acceptance-before.db、before.json、after.json。回退只精确撤本轮差异及静态资源，先保护业务与费用增量，绝不以旧 DB 覆盖；前次保护仍保留。用户的 .doc 原件未转换，另存后的 .docx 真实兼容性尚待用户验证。当前 WAITING_FOR_USER_ACCEPTANCE，用户反馈不记作已通过验收。

## PDF 无法打开：静态模块 MIME 修复与运行同步（2026-10-31；WAITING_FOR_USER_ACCEPTANCE）

**触发与根因。** 用户提供节点工作台截图，PDF 显示“无法打开”、页码未知。真实 18770 浏览器只读复现：`pdf.worker.min-*.mjs` HTTP 200 但 Content-Type 为 text/plain，模块 worker 及 fake worker 均被浏览器严格 MIME 校验拒绝。既有 Vite 测试绕过 FastAPI 静态服务，未覆盖此边界。

**修改与针对性验证。** `backend/src/main.py` 的 SPAFiles 为成功返回的 `.mjs` 指定 `text/javascript; charset=utf-8`，不改用户全局注册表／mimetypes 或认证边界。`backend/tests/test_app.py` 增加一项真实静态 ASGI 回归：模拟 Windows MIME 映射返回 text/plain，同时核对 GET、HEAD、Range 与缺失 worker 的 404。先 RED **1 failed**，修复后 `tests/test_app.py tests/test_control_boundary.py` **7 passed in 2.88s**，相关 Ruff 通过。重新隔离 Vite 构建 **390 modules** 通过，保留既有大包提示；未新增依赖。

**受控同步与保护。** 只读预检确认主目录／分支、源码 Schema 与当前 0018 库相符、原受控实例 49dae987c552405ea5f29c00ab845866、pending_runs=0。先保护完整旧 web/dist，再通过既有 `/runtime/shutdown` 协议关闭并核对所属 API／Worker／supervisor 全部退出；用 SQLite 一致性 backup 留存当前库与逐表指纹，非数据回退。75 个新候选文件逐项哈希一致叠加同步到 web/dist，不删除旧资产；经 `start-v033.ps1 -NoBrowser -Detached` 启动同一 18770 环境，新 instance_id=2a0d4d818ad24d8c92f97d1fc533d427，Worker alive，pending_runs=0。无迁移、无模型／沙箱调用、无业务夹具写入。原 0015 数据库及 WAL／SHM 文件 SHA256 全部保持；0018 所有业务表指纹保持，只有 runtime_state 因重启变化；quick_check=ok、外键违规0。

保护目录：`data/control/pdf-worker-live-20261031-fe9f2722d3e141a0937958d00ae6bf91/`，包含 `dist-before/`、`acceptance-before.db`、`before.json`、`after.json`、不含论文正文的 `browser-verification.json`。候选：`.task-temp/pdf-worker-live-20261031/candidate/`。

**真实文件浏览器检查。** 沿当前正常入口打开用户已选入的 `s41587-025-02761-2.pdf`，worker 返回 JavaScript MIME；原件请求 200／206。显示第 1 / 16 页，下一页显示第 2 / 16 页；首两页画布 654×869，文字层分别 198／339 项，无浏览器 warning／error。诊断浏览器禁止所有非 GET／HEAD API，未写入会话、引用或解析请求，未调用模型。既有解析结果仍为 partial，保留原结果，包含 16 页；未为了验收重写它。此前尚未同步在线环境的限制已由本记录更新。

**产品验收与限制。** 用户刷新当前页面后核对 PDF 显示、翻页、缩放、选文引用以及此前修复范围；技术验证不等于用户验收。真实检查仅覆盖这份用户选入 PDF 的前两页渲染／文字层，不宣称全部 PDF、全部 16 页、字体／大文件性能或真实模型效果均通过；未扩展为 Office 原样还原或历史引用回跳。

**回退。** 若出现新问题，先沿原协议确认无活动任务并停机，按本次精确代码差异和 dist-before 静态保护恢复；保留新增业务与费用，不将 acceptance-before.db 或旧 0015 备份覆盖现有增量。没有提交／推送／合并，当前 WAITING_FOR_USER_ACCEPTANCE，停止本阶段。

## v0.3.3 审查修复批次（2026-10-31；WAITING_FOR_USER_ACCEPTANCE）

**授权及结果。** 用户在本轮现状审查后明确“更新一下文档，然后开始修复吧”，授权先同步文档，再连续修复已确认的 8 项缺陷及直接相关阻断。沿用 `E:\learning work`／`codex/v033-learning-experience`／HEAD `108a3d3`，保留原有混合未提交修改、嵌套仓库与个人输出；未提交／推送／合并。8 项修复已完成技术验证，当前等待统一用户产品验收，不追认 B0／B1／B2 或整个版本验收。

| 修复项 | 实际结果与验证 |
| --- | --- |
| Worker 引用来源 | 调用前复核生命周期、Project／reading Space／关联、实际原件字节、结果归属及 source hash／定位／受控原文；隔离 DB＋真实 model_input 覆盖 5 类拒绝，另验证 current 推进不误拒绝合法旧冻结结果；未实发供应商 |
| Reader 资源门禁 | Job 设置失败不启动子进程，绑定失败显式终止已启动进程，清理有界；PDF／Office 二次核验限制；真实子进程验证非零退出 |
| Office 引用发送 | 三种 locator 与标签正确投影；连续插入清除派生字段后发送成功；不再静默截断第九条引用 |
| 节点资料重关联 | 前端消费 collection_revision；解除最后一条后能重关联 |
| 已挂载 Tutor 引用同步 | 通过显式回调更新匹配 Session 的引用及版本，不覆盖正文；插入后再编辑正文并首轮发送通过；不默认选择第一条讨论 |
| 解析后阅读刷新 | 同一资料解析完成立即读取最新文档与 Office 内容；PDF／Office 页面点解析后直接阅读与引用通过 |
| PDF 截断 | 页数／单页文字／总文字受限标记 partial，保留诊断 |
| XLSX 零值 | 0 与 False 保留并可引用，None 才为空值 |

**范围。** 后端涉及 lifecycle/access、runtime/domain_handlers、materials/references、readers/{sandbox,pdf,office,office_worker}；前端涉及引用投影／类型、NodeResourcePanel、MaterialLibraryPanel、LearningNode 与 api，DomainWorkspace 仅恢复既有 send 排版；复用／增强 B2／B3／B4 测试。backend/uv.lock 同步已有四项锁定 reader 及其传递依赖，未安装依赖或修改当前 venv。同步 DEVELOPMENT_PLAN、总计划、授权台账、Phase 03 及 API／领域／架构责任文档。无新表、列、索引或迁移。

**本轮实际验证。**

- 后端先 RED：11 failed in 14.99s，均为预期缺陷。修复后 `tests/test_b3_readers.py tests/test_b3_references.py tests/test_b4_office.py tests/test_b2_materials.py tests/test_contextual_learning.py`：**60 passed in 58.59s**。收紧错误码断言后 5 项来源用例定向复核 **5 passed in 6.47s**（属于上述行为，不额外计数）。相关 Ruff `--no-cache` 通过。
- 前端核心 **4 passed**，相关回归 **8 passed**，共 12 个不同浏览器用例；覆盖节点重关联、三类 Office 输入、Office 页面解析／连续插入／发送、已挂载节点 Tutor 及其正文保护；另覆盖 A1 四条、PDF 页面解析后引用发送、节点草稿三条。测试全部串行，使用临时合成环境；解析 Worker 在聊天发送前停止，不调用真实模型。
- TypeScript `--noEmit --incremental false` 通过；隔离 Vite build 通过，390 modules，主包 939.91 kB／PDF 439.25 kB／worker 1.26 MB，保留既有大包警告。输出 `.task-temp/frontend-review-fixes/build`，不改 web/dist。
- `uv lock --check --offline --cache-dir .task-temp/v033-repair-uv-cache`（实际 cache 为根目录下绝对路径）通过，44 packages；更新后的锁文件未改原有依赖版本。交付前文档文件路径检查 131 处无缺失；Git 差异空白检查通过。

**失败与证据。** 浏览器首轮部分失败为旧选择器同时命中两个按钮／两条通知，收窄后重新确认真实产品缺陷再修复；GREEN 首轮 3/4，其中旧 status 选择器歧义，修正后核心 4/4，未删产品断言。全部失败 trace 保留在 `.task-temp/frontend-review-fixes/{red-results,red-corrected-results,green-results,green-confirmed-results,regression-results}`。后端 RED 日志：`.task-temp/v033-backend-review-red-52f5a764e9ca494ba4688ec090dfa9f9/red.log`；GREEN：`.task-temp/v033-backend-review-green-50c2f1c0b3124b8ca0508675fccf5c5a/green.log`；来源最终复核：`.task-temp/v033-backend-source-final-286439ad0306477e819f5ebe36af0c61/final.log`。

**未验证／待验收。** 未重启或替换持久实例、未同步 web/dist，因此现有在线 18770 页面尚未加载本轮全部修复；本轮是源码与隔离候选验证，不能宣称在线修复或用户验收通过。产品体验前须按原协议核对实例、Schema、活动 Run、保护当前静态资源并受控同步，不能迁移旧 0015 库以求启动。真实用户文件、CJK 字体、大文件性能、真实供应商效果及历史引用回跳仍未验证／未交付；历史两项无关数据库路径失败未扩修。R0／B5+ 未开始。

**回退与停止。** 只精确撤销本修复批次差异，保留进入本轮前已有未提交实现和新增业务／费用；不得 reset／clean／整仓覆盖或以旧数据库覆盖增量。当前 `WAITING_FOR_USER_ACCEPTANCE`，停止本阶段，不自动部署、迁移、开始后续阶段或建立验收提交。

## v0.3.3 Phase 03 03-B／03-A2／03-C 与统一集成（2026-10-30；`WAITING_FOR_USER_ACCEPTANCE`）

**范围与授权。** 用户在上述 03-A1 交付后明确“继续，全部做完后我统一验收”，据此连续完成 Phase 03 余下工作包：03-B（PDF／图片阅读、公共引用、草稿与消息合同、Tutor 插入）、03-A2（节点集合版本）、03-C（Office 包校验与 DOCX／PPTX／XLSX 阅读）、03-D（统一集成与回归）。仍遵守：不提交／不推送／不合并、不迁移正式或持久数据库、不调用真实模型、不 OCR／不图片外发／不 RAG、PDF／Office 阅读不使用系统转换器；工作目录 `E:\learning work`、分支 `codex/v033-learning-experience`，未新建根目录／worktree、未 reset／clean／`git add .`，交接的四份文档修改、未跟踪 `learning work/` 与 `output/` 保留。

**修改范围。** 后端新增 `materials/readers/{__init__,identity,limits,sandbox,pdf_worker,pdf,office_worker,office}.py` 与 `materials/references.py`；修改 `materials/{b2_router,library,access}.py`、`runtime/{material_handler,queue,worker}.py`、`agents/context.py`、`lifecycle/access.py`、`sessions/router.py`、`pyproject.toml`；新增测试 `tests/test_b3_readers.py`、`tests/test_b3_references.py`、`tests/test_b4_office.py`、`tests/conftest.py`（共享隔离 app fixture 从 `test_b2_materials` 提出）。前端新增 `materials/{PdfReader,ImageReader,OfficeReader,ReferenceChips}.tsx`、`materials/{readers.css,references.ts}`、`vite-env.d.ts`；修改 `MaterialLibraryPanel.tsx`、`LearningNode.tsx`、`DomainWorkspace.tsx`、`domainApi.ts`、`domainTypes.ts`、`types.ts`、`api.ts`；新增浏览器用例 `v033-b3-pdf-reader.spec.ts`、`v033-b4-office-reader.spec.ts`、`tests/document-helpers.ts`；`package.json`／lock 增加 `pdfjs-dist@6.4.299`。**无新表、列、索引或迁移**（head 仍为 `20261025_0018_material_library`）。

**有界读取（03-B 核心）。** reader 在独立子进程内执行，Windows Job Object 施加内存上限（`PROCESS_TERMINATE|PROCESS_SET_QUOTA|PROCESS_QUERY_INFORMATION`）、关闭即杀；父进程计时并在墙钟或输出超限时 `TerminateJobObject`，按字节上限读取 stdout，超限先杀进程再排空管道，用轮询退场码代替 `Process.wait()`（实测该调用在已终止子进程上会卡住 30s）。固定预算：输入 ≤25 MiB、输出 ≤4 MiB、wall ≤30s、内存 ≤512 MB、PDF ≤500 页、每页 ≤20 万字符、总量 ≤150 万字符、内容流 ≤64 MiB；Office 另加 ≤2000 块／≤300 幻灯片／≤5000 形状／≤50 工作表／≤2000 行／≤20000 单元格。子进程用 `-X utf8`，否则中文经 cp936 输出会让 JSON 解码失败（本轮实测并修复）。

**03-B 后端验证（本轮实际执行）。** `backend/.venv/Scripts/python.exe -B -m pytest -q tests/test_b3_readers.py`：**6 passed**（多页 ready、无文字 partial、加密 unsupported、损坏 unsupported、wall／output／内存三项资源上限、parser 身份）。`tests/test_b3_references.py`：**5 passed**（引用核验与降级、越界／错误 hash／跨项目／未知资料拒绝、图片区域按原图核验、引用草稿 CAS 与保留 target、只写引用不覆盖正文、发送冻结＋幂等＋来源关闭投影）。`tests/test_b4_office.py`：**6 passed**（DOCX 块顺序与块引用、PPTX／XLSX 抽取与引用、宏／悬空关系／超高压缩比拒绝、损坏包拒绝）。`tests/test_b2_materials.py`：**17 passed**（含新增 A2 集合版本用例与改用真实 reader 的 PDF 用例）。`ruff check src tests`：**All checks passed**。

**03-B 前端与端到端（本轮实际执行）。** `npm run test:e2e -- tests/v033-b3-pdf-reader.spec.ts`：**1 passed**——真实 PDF.js 渲染“第 1 / 2 页”、选中文本层文字、资料库“引用到讨论”写入草稿、讨论 composer 显示已核验 chip、发送后消息快照含 `text_verified=true` 的 `pdf_page` 引用且 chip 清空；该用例在测试内启动一次性 Worker（Playwright API 不启动 Worker），并在 `finally` 终止。`tests/v033-b4-office-reader.spec.ts`：**1 passed**——docx 经有界解析后按块显示，引用第 2 块写入草稿并核对 `docx_block`／`text_verified`。`tests/v033-a1-material-library-states.spec.ts`、`tests/v033-b2-material-library.spec.ts` 与上述两项合计 **8 passed**。回归 `tests/v032-learning-workspace.spec.ts` **10 passed**、`tests/workspace.spec.ts tests/contextual-learning.spec.ts` **31 passed**（composer 增加引用 chip 后既有会话／草稿／重试用例全绿）。`node node_modules/typescript/bin/tsc --noEmit --incremental false` 通过；`npx vite build` 在 `TEMP/TMP` 指向任务目录时成功，主包 936 kB、PDF.js 独立 chunk 439 kB、`pdf.worker.min-*.mjs` 1.26 MB 均为本地资源。

**03-A2 验证。** `tests/test_b2_materials.py::test_node_material_collection_revision_reports_the_real_set`：空集合 0 → 关联 1 → 再关联 2 → 解除 3 → 重关联 4，并分别断言链接行 revision；既有 `test_node_material_multi_link_unlink_and_replay_aba` 按新语义更新期望版本后通过（旧 create 不复活、旧 unlink 不删新 link）。

**03-C 验证。** 见上 `test_b4_office.py` 与浏览器用例；包校验在**登记前**执行（宏伪装、悬空关系目标、2 MiB 零字节填充造成的高压缩比、损坏 ZIP 均 422／413 且资料库无残留）。xlsx 公式 `=SUM(B2:B2)` 与普通值同表读取，`cached` 缺失时不伪造缓存。

**03-D 统一集成检查。** 跨格式串扰：PDF／图片／Office 引用各自带 `material_id`＋`source_sha256`＋`parse_result_id`，切换资料时面板清空当前选区与引用卡（用例覆盖 PDF→讨论与 docx→讨论两条路径）；草稿正文与引用两个版本独立推进，资料库只写引用、composer 只清自己的部分；来源关闭后历史投影把引文置空（后端用例）且不影响原有消息正文；`unsupported` 结果不推进 `current`、失败保留旧 current（B2 用例覆盖）；Learning／Work／旧 Session 入口由 `workspace.spec.ts` 与 `contextual-learning.spec.ts` 回归覆盖。

**相关回归与既有失败。** 定向集合 `tests/test_b3_readers.py tests/test_b3_references.py tests/test_b4_office.py tests/test_b2_materials.py tests/test_contextual_learning.py`：**49 passed**。更早一轮 `tests/test_b2_materials.py tests/test_contextual_learning.py tests/test_app.py tests/test_business_api.py` 等 6 个文件：**56 passed / 2 failed**，失败仍是既有 `sqlite3.OperationalError: unable to open database file`（`test_project_delete_scrubs_model_payload_and_removes_only_owned_files`、`test_space_manual_task_creates_independent_identity_and_only_selected_association`），与本轮无关，未扩大范围修复。浏览器首轮出现的 `net::ERR_CONNECTION_REFUSED` 经排查是两个 Playwright 运行并发争用同一 5174 端口导致（`reuseExistingServer: false` + `--strictPort`），取消并发后复跑全绿；不是产品缺陷。

**未验证边界。** 未使用用户选入的真实论文／扫描件／照片／DOCX／PPTX／XLSX；合成样本只证明对应分支。PDF.js 文本层偏移未映射到 pypdf 偏移，引用固定在页级并可选核对原文；未打包 CMaps／标准字体，个别 CJK PDF 的文字选择依赖系统字体。Office 图表、SmartArt、动画、批注、页眉页脚、合并单元格语义未读取（明确为缺失，不称原样还原）；Office 引用粒度为整块／整形状／单格范围，无块内偏移。大文件首屏与滚动性能未在真实样本上实测；未做多工作表百万行压力测试（预算已硬编码）。节点工作台入口经同一资料库面板写入同 Space 讨论，未在节点工作台内自动定位节点 Session（无会话时不自动创建／恢复）。真实网络中断后的重放只在受控路由下验证。

**遗留与已知问题。** 上述 2 项既有后端失败未修复；历史 `unsupported` 行仍持有旧 current 指针（只读可见）；Playwright API 不启动 Worker 属既有设施边界，需要真实解析的用例各自启动一次性 Worker；`test_b2_materials.py` 中一行中文在更早的 03-A1 轮次前已是 GBK 乱码（本轮修复过程中确认来自 HEAD 内容本身，未改动其语义，也未扩大范围重写文件）。

**用户可操作的验收入口。** 双击桌面“Learning OS v0.3.3 启动.cmd”（或 `scripts/start-v033.ps1`）进入 18770（当前实例已按原协议重启并加载本轮构建）。建议核对：① 资料库选一份 PDF，应看到页内文字、翻页与缩放；选中文字后出现“已选资料引用”，选择目标讨论并写入，进入该讨论应看到引用 chip，发送后消息带来源；② 选一张图片，拖拽框选后可“引用此区域”，只发送位置；③ 上传一份 docx，解析后应显示“Word 正文块”，可“引用此段”；④ 同一份 PDF 删除后再看旧消息，引用原文应显示为已隐藏而不是继续返回正文；⑤ 既有 Learning／Work／历史 Session 入口与草稿行为不变。若出现空白、401、解析失败或引用未写入，请反馈入口、步骤与错误文案，不要粘贴私有正文、控制凭据或密钥。技术通过不等于用户验收：当前状态 `WAITING_FOR_USER_ACCEPTANCE`。

**回退。** 只精确撤销本轮新增 reader／引用模块、前端阅读器与 composer 引用改动、测试与依赖条目及文档回写；`web/dist` 有本轮构建前备份（`data/control/task-temp/03b/dist-before` 等任务目录）可恢复旧前端产物。不 reset／clean、不整仓覆盖、不删除验收数据或新增业务数据；未迁移任何数据库，Git 回退不影响既有资料与对话。

## v0.3.3 Phase 03 03-A1 六项共享基础修复（2026-10-30；`WAITING_FOR_USER_ACCEPTANCE`）

**范围与授权。** 用户要求按已审阅的 [Phase 03 计划](superpowers/plans/2026-10-30-v0.3.3-phase-03-document-readers.md)执行首批 03-A1 六项修复，并明确：本轮不需要逐个技术子任务申请批准、不提交／不推送／不合并、不迁移正式或持久数据库、不调用真实模型、不安装 PDF／Office reader 依赖、不提前实施 03-A2／B3／B4。工作目录 `E:\learning work`，分支 `codex/v033-learning-experience`，接手 HEAD `108a3d3`；交接时的四份文档修改、未跟踪 `learning work/`（main／5bb712c）与 `output/` 全部保留，未新建根目录／worktree、未切换分支、未 reset／clean／`git add .`。

**修改范围（8 个代码／测试文件 + 2 个新增 + 文档）。** 新增 `backend/src/materials/parse_state.py`（解析阶段 CAS 与归属唯一所有者）和 `web/tests/v033-a1-material-library-states.spec.ts`；修改 `backend/src/materials/{access,b2_router,library}.py`、`backend/src/runtime/{material_handler,queue,worker}.py`、`backend/tests/test_b2_materials.py`、`web/src/MaterialLibraryPanel.tsx`、`web/src/materialLibrary.css`。无 Schema／迁移／依赖／配置变化，无新表、列或对外端点。文档同步 [API_CONTRACT](API_CONTRACT.md)、[DOMAIN_MODEL](DOMAIN_MODEL.md)、[ARCHITECTURE](ARCHITECTURE.md)、[DEVELOPMENT_PLAN](DEVELOPMENT_PLAN.md) 与 Phase 03 计划 §4.7／§11。

**先重现（RED，修改前源码实测）。** ① 无 `Content-Length` 的上传被 `411 LENGTH_REQUIRED` 拒绝，未按实际字节受理；② `dir/a.py` 与 `dir./a.py` 同一批上传返回 201，而 Windows 实际把两者落为同一文件；③ Project 暂停时显式 `space_id` 读取 409、省略 `space_id` 读取仍 200；④ 解析 Run 的 `input_data` 没有 `space_id`／`document_revision`（`KeyError`）；⑤ 归档 Space 或发布前文档被接管时旧代码仍然发布并覆盖 current；⑥ 无 parse 回执的旧 queued Run 照样成功发布；⑦ 4 项浏览器用例在修改前的 `MaterialLibraryPanel.tsx`（HEAD 快照，备份后临时替换并在 `finally` 恢复，逐文件 SHA-256 复核一致）上全部失败：多选文件一次请求即 422 整体失败、迟到资料库响应清空新上传项、迟到目录正文写进新选中资料、迟到解析完成回调把结果写到另一资料并把选择抢回旧资料。

**修复后（GREEN，本轮实际执行）。** `backend/.venv/Scripts/python.exe -B -m pytest -q tests/test_b2_materials.py`：**16 passed**（原 9 项 + 新增 7 项）；`ruff check src tests`：**All checks passed**。新增用例覆盖：无长度上传受理、声明超限在读体前 413、实际字节超限中途 413 且未读完、恰好 30 MiB 上限受理／多一字节拒绝、拒绝后无 Material 与暂存残留；7 类 Windows 别名各 422 `INVALID_PATH` 且无登记、正常目录仍 201 且原件字节正确；Project 暂停与 Space 归档下显式／省略 Space 同码 409；Run 冻结 12 个字段、queued→running→ready 各推进一次；迟到 `finish_run_related`／`cancel_run`／`Worker.recover` 不改写后来 Run 的文档；归档 Space 与发布前接管均失败并保留旧 current；`unsupported` 结果不再成为 current；旧 queued Run 仅凭唯一回执恢复、无回执者失败且 diagnostics 记录原因。

**浏览器验证。** `npm run test:e2e -- tests/v033-a1-material-library-states.spec.ts tests/v033-b2-material-library.spec.ts`：**5 passed**（4 项新用例 + 既有 B2 资料库用例）；同一批新用例在修改前快照上 **4 failed**，形成 03-A1 的 RED→GREEN 对照。用例使用 Playwright 自带隔离数据目录与合成文件；解析完成分支用受控延迟响应模拟，因为该浏览器环境只启动 API、不启动 Worker（此边界已写入用例注释）。`node node_modules/typescript/bin/tsc --noEmit --incremental false` 通过；`npm run build` 在把 `TEMP`／`TMP` 指向工作区任务目录后成功（默认系统临时目录出现 esbuild 删除临时文件 `Access is denied`，与历史记录一致，未改全局设置）。

**相关回归与既有失败。** 定向运行 `tests/test_b2_materials.py tests/test_runtime.py tests/test_runtime_handlers.py tests/test_business_api.py tests/test_lifecycle.py tests/test_app.py`：**128 passed / 3 failed**。3 项失败为 `test_named_permissions_allow_ordinary_reads_and_only_workspace_writes`、`test_project_delete_scrubs_model_payload_and_removes_only_owned_files`、`test_space_manual_task_creates_independent_identity_and_only_selected_association`，均为 `sqlite3.OperationalError: unable to open database file`；把本轮修改的 7 个后端文件临时换回 HEAD 快照后同样 **3 failed**，确认与本轮改动无关（未扩大范围修复，失败保留）。恢复快照后复核 6 个文件 SHA-256 与 16 passed，工作树回到修复态；期间一次 `Copy-Item` 因 Windows 文件占用失败，已按哈希逐文件重试并全部复原。

**真实 Windows 落盘探测。** 在任务临时目录实测：写入 `dir\a.py`（`first-bytes`）后再写 `dir.\a.py`（`second-bytes`），`dir\a.py` 内容变为 `second-bytes` 且目录中只有一个 `a.py`；写入 `space\b.py` 后再写 `space\b.py `（尾空格），最终只有一个 `b.py` 且内容为尾空格写入值。即别名确实会覆盖原件，本轮的逐段拒绝是有效保护。

**环境核对与实际启动。** 本轮开始时 18770／5183 未监听、无常驻实例；只读查询 `data/control/b2-acceptance-8c8be864c0c44ccbbb50e1cf7dcad8e8/learning.db`：head `20261025_0018_material_library`，4 条 Run 全为终态（succeeded×3、failed×1），无 queued／running，3 份 Material（2 ready、1 unsupported）。`scripts/start-v033.ps1 -Check` 输出 `source_root=E:\learning work`、0018 库、18770、`pending_runs: 0`。随后用同一正常入口 `-NoBrowser -Detached` 启动：`/api/v1/health` 200、`/` 返回新构建的 `index-DFVM-4va.js`（构建产物中已含“原件已保存”等新文案）、`/runtime/lifecycle` 为 `managed=true, closing=false, pending_runs=0`，带控制凭据的只读 GET 仍看到原 3 份资料与既有 Project/Space，未写入任何业务数据。最后一处后端收尾加固完成后按原退出／启动协议从容重启一次（`POST /runtime/shutdown` → 等待端口关闭 → `start-v033.ps1 -NoBrowser -Detached`）：重启前 `pending_runs=0`、未取消或迁移任何任务；新实例 `eba890b745cf446d882b88aa2cb507f7`，health 200、pending 0、Worker alive 且解释器来自本工作区，静态入口仍为同一 bundle。未启动 Vite 开发前端，未运行模型、迁移、沙箱或图片外发。可复现证据保留在 `data/control/task-temp/03a1`（`dist-before` 回退用旧前端产物、`head-swap` 修改前源码快照、`alias-probe` Windows 别名探测目录）与 `data/control/playwright-results`（浏览器失败快照／trace）；其余 pytest 临时库已按任务范围清理。

**未验证边界。** 真实 PDF／Office／图片 reader、真实样本、首屏与解析性能属 03-B／03-C，本轮未安装依赖也未实现；带真实用户文件的多选上传、真实网络中断后的同身份重放、`chunked` 反向代理链路只在合成请求与受控路由下验证，未在真实代理或真实磁盘构造恶意上传；Windows 别名的拒绝以路径字符串与临时目录探测验证，未使用真实用户资料；旧持久库中先前由旧规则写入的 `unsupported` 且带 current 指针的历史行保持原样（不改写历史，新解析才会按新规则处理）；浏览器用例的解析完成分支为受控响应模拟，不等于真实 Worker 端到端。

**遗留与已知问题。** 上述 3 项既有后端失败仍未修复（与本轮无关）；Playwright 环境不启动 Worker 属既有测试设施边界；历史 `unsupported` 行仍持有旧 current 指针（只读可见，无写入风险）。本轮不提交、不推送、不合并，未建立已验收检查点。

**用户可操作的验收入口。** 双击桌面“Learning OS v0.3.3 启动.cmd”（或本工作区 `scripts/start-v033.ps1`）进入 18770；当前实例已启动，重复启动应复用同一实例。建议核对：① Learning → 资料库，原有 3 份资料仍在、`ready` 两份可预览原件、`unsupported` 一份仍只显示不支持；② 上传多选两个文本文件，应出现两件独立资料、逐件状态依次显示“上传中”→“原件已保存 · 未解析”，不自动解析；③ 同一批混入一个 `.html`，应保留成功项并提示“N 个文件上传失败”；④ 选中 A 后立刻点“解析资料”再切到 B，B 的正文与选择不应被 A 的解析结果替换；⑤ 把 Project 暂停后刷新资料页，应提示当前 Project 不可用而不是仍能读正文。若出现旧界面、401、空白或上传后条目消失，请反馈入口、步骤与错误文案，不要粘贴私有 HTML、控制凭据或密钥。技术通过不等于用户验收：当前状态 `WAITING_FOR_USER_ACCEPTANCE`，不自动开始 03-B／03-A2／03-C。

**回退。** 只精确撤销本轮 8 个代码／测试文件改动、2 个新增文件与文档回写；`web/dist` 有本轮构建前备份（`data/control/task-temp/03a1/dist-before`）可恢复为启动时所用的旧前端产物。不 reset／clean、不整仓覆盖、不删除验收数据或新增业务数据；Git 不能恢复数据库，本轮也未迁移任何数据库。

## v0.3.3 Phase 03 总计划审查与交接（2026-10-30；仅文档）

用户要求再次结合现状审查附件 Draft 0.1，没问题后交 DeepSeek；本轮保留原附件，形成 Phase 03 0.2 详细计划并同步版本总索引、决策记录和开发入口。用户明确确认节点／独立资料库两处都支持引用插入，显式选择已有可写讨论，无会话时走原入口手动开始。

审查基线为 `E:\learning work`／`codex/v033-learning-experience`／`108a3d3`，修改前主仓跟踪文件无差异、暂存区为空；原有未跟踪嵌套仓库（main／5bb712c）和个人输出保留。复核了 Run／Document 阶段版本、节点集合与 link 行版本、消息／草稿现有合同及 Office 实际阈值；只读核对相关官方资料，未安装依赖或执行专项格式解析。

8 项问题仍未修复，本轮不复跑上一轮临时复现或 3 个既有测试，也不把它们当作本轮新运行结果。未改业务代码／Schema／原长计划、未查询业务库、未启动服务／浏览器／模型。配置中的 18770／0018 是已有入口目标，不是本轮健康验证。

计划核验后状态为 `REVIEWED_READY_FOR_03_A1_HANDOFF`：用户条件性交接范围只激活 DeepSeek 的 03-A1 六项共享修复，完成后保持 `WAITING_FOR_USER_ACCEPTANCE` 并停止；其余包、正式迁移、真实模型和发布未获当前执行授权。没有直连 DeepSeek 的投递工具，交接成果为落盘计划和可复制提示词，不声称实施模型已收到或开工。B0／B1／B2 和整个版本的产品验收状态不变。

本轮文档核验：5 份新增／修改文档范围正确，31 处新增或修改行中的本地链接／锚点通过，工作包／来源／引用／交接条款一致性通过，原附件 SHA-256 与历史长计划原始正文 SHA-256 均保持；既有 VERIFICATION 正文、业务代码和嵌套仓库不变。Git 差异检查通过，暂存区为空；按本阶段附件特别限制保留文档未提交、未推送、未合并。本条只记录文档审查证据。

## v0.3.3 B3 执行方案修订（2026-10-30；仅文档）

用户要求修正 B3 计划。已在总计划第 7 节按实际 `library.py`／`material_handler.py`／`MaterialLibraryPanel.tsx` 明确复用基础、待建 reader 接入、引用定位、进程资源限制和结果发布保护；原 §10 的“扩展已有 B2 readers 包”假设由该节覆盖。同步历史长计划前言、开发入口和决策记录；原长计划原始正文、业务代码、依赖、数据库与产品验收状态不变，B3 未实施、未记录业务实施授权。

本轮只核对文档差异、修订引用／锚点、源码路径／责任与历史正文保留；未运行业务测试、构建、服务、迁移或模型。资源上限、真实格式兼容、首屏性能及阅读器行为仍待获准实施后的实际验证。撤回只处理本次五份文档差异，保留历史记录、用户输出和所有数据。

核验结果：修改行中的 13 处本地引用及锚点、6 个现有源码责任路径、B3 复用／范围条款和 Git 差异检查通过；既有验证正文保持不变。原长计划原始正文逐字节不变，SHA-256 仍为 `32e212f259223d105932df024c296ff10be68149f67ad940821b000760c14c6b`；业务源码无差异。

## v0.3.3 阶段状态校准与 B3 准备审阅（2026-10-30；仅文档）

用户要求更新混杂的阶段状态，并详细说明 B3 计划接入与解析保护差距。本轮仅校准总计划、决策记录、DEVELOPMENT_PLAN 及本记录；旧长计划和业务源码不改。当前开发目录为 `E:\learning work`／`codex/v033-learning-experience`，本轮修改前 HEAD 为 `a482d8c`；原有未跟踪嵌套仓库和个人输出保留。

当前事实：B0／B1／B2 已技术完成，有既有技术验证记录，仍待统一用户产品验收；B2／C05 完整推荐包已批准并实施；E1 工作区归并已获用户验收；B3 处于准备／方案审阅，尚未实施、未记录实施授权。总计划阶段表、当前工作区和合批规则已对齐；此前文档整理与 E0 段落标明历史范围，不删除旧证据。本次文档核验和本地提交不构成 B0／B1／B2 产品验收，也不授权下一阶段。

本轮验证范围为 Markdown 差异、当前状态一致性、修改涉及的本地引用与锚点；不运行业务测试、构建、服务、迁移、沙箱或模型调用，不重新宣称历史测试或运行环境通过。B3 阅读器、真实样本、资源上限和首屏性能均未在本轮验证。回退只精确撤回本次四份文档的差异，保留既有代码、数据、未跟踪文件及验收历史。

核验结果：四份文档的阶段／授权状态一致性检查通过，新增或改写行中的 10 处本地引用及锚点通过，Git 差异空白检查通过。既有 E1 及更早 VERIFICATION 正文、原长计划和业务源码保持不变；本次新增差异未检出私钥或密钥模式。

## v0.3.3 E1：工作区归并（2026-10-30；USER_ACCEPTED）

用户验收记录（2026-10-30）：用户在本次归并交付后明确反馈“嗯，没什么问题”，本次E1工作区归并验收通过（USER_ACCEPTED）。验收基线为源码提交349c770及验证记录提交385c08b；本次验收记录提交作为开发分支上的验收检查点。该确认不自动追认B0/B1/B2整体版本验收，不授权R0/B3+、0015正式数据迁移、main合并、发布或旧目录清理。

用户明确授权归并到固定主目录 `E:\learning work` / `codex/v033-learning-experience`，现已完成技术归并、0018环境复制、入口校正及相关验证。原0015数据库和全部旧目录保留；不合并main、不push、不启动R0/B3+。详细选取、数据核对、验证、失败修正、回退和验收步骤见 `docs/VERIFICATION.md` 的E1记录；本节为当前事实，下方旧目录与未实施段落按历史日期理解，不追认其他批次验收。

本地提交 `349c770d68d25841e998e79c2b3f1081f728d6e7` 已记录194个变更文件；主目录目标分支跟踪源码无未提交修改，原有嵌套仓库与两份个人PDF/PPTX继续未跟踪保留。main保持原引用，未推送、未建发布标签。提交前仅移除5个文件末尾多余空行以通过差异检查，无行为改动。旧worktree303项文件和个人输出哈希复核保持。

两处原始非忽略文件238/303个，已保存ZIP、SHA256、完整差异、原index和本地保护引用。305个路径记录选取；主目录最新宪法优先，其余有效v033增量及既有安全修复保留，实际复制138个差异/新增文件。旧worktree仅脱离分支，源文件保持。个人PDF/PPTX和嵌套仓库不纳入提交。

数据：0018一致性复制到主目录 `data/control/b2-acceptance-8c8be864c0c44ccbbb50e1cf7dcad8e8`，仅调整新副本3条Material.snapshot_path。67表核对，其余业务表保持；实际启动后仅runtime_state心跳改变。原0015数据库及WAL哈希保持，56表一致性备份已验证。资料原件/解析/应用关联文件按字节核对。

验证：后端针对性64 passed，另1项受子PowerShell执行策略影响，在仅调整任务进程环境后定向重跑1 passed，共65项；Ruff、TypeScript和隔离构建通过；导航/资料库/Work浏览器22 passed。首次测试/构建有临时目录权限失败，改用工作区任务目录解决，未改全局设置或业务断言。实际18770页面资料库可见、0页面错误，3份既有资料原件和解析均HTTP200；旧正式/旧开发凭据均401。复制脚本曾改变新副本2个文本文件换行并触发409，现已从未改动的旧原件按字节恢复，全部关联文件复核一致。

保护和日志：`E:\learning-os-protection\v033-consolidation-20261030-154403`。含BASELINE、SOURCE-DECISIONS、SOURCE-COPIED、FORMAL-BEFORE、DATA-COPY、ASSOCIATED-FILES-VERIFIED、LIVE-VERIFICATION、pytest日志、browser日志及实际页面截图。本地保护提交main=`a92a107b0d86d2db49e4526826676aed2c2d1f2c`，v033=`6ff75394f2ec348ba80fbf822c48625df2d38430`，均非验收稳定版本。

验收：双击任一Learning OS桌面入口进入18770，核对既有项目的学习概览/地图/记录、资料库原件与解析、节点关联、Work历史。既有0018项目和Session应连续保留；如启动失败、历史缺失或原件打不开，反馈入口、操作和错误。原0015真实历史未并入新验收库；真实模型、付费Coding/Apply、原生沙箱本轮未调用。

回退：先受控停止当前服务，保留新增业务数据和账务，再按保护清单恢复对应源码与环境绑定；不得整仓覆盖或用旧备份抹去增量。旧目录、正式库、保护目录及历史测试证据均保留。当前技术验证和本次归并用户验收完成，USER_ACCEPTED，不自动进入后续阶段、main合并或发布标签。


## v0.3.3 E0：开发入口隔离交付（2026-10-30；WAITING_FOR_USER_ACCEPTANCE）

1. **本批次完成内容**：用户在本聊天审阅限定建议后调用sliver-vibe-coding并回复“开始吧”，授权统一v0.3.3开发入口。新增本工作区独立桌面入口“Learning OS v0.3.3 启动.cmd”，绑定既有B2 0018验收库/18770；可选Vite使用5183→18770。预检拒绝缺失/越界验收记录、错误端口/旧Schema、缺失库和活动Run，不自动建库、迁移、恢复或取消任务。当前服务已实际启动；技术验证不代表人工验收。

2. **修改范围**：新增`scripts/v033_environment.py`、`start-v033.ps1`、`install-v033-desktop.ps1`及`backend/tests/test_v033_entry.py`；本工作区`start-desktop.ps1`仅增加白名单EntryScript参数，默认仍调用原start.ps1，复用失败弹窗；Vite serve要求显式API绑定，build不要求API。更新README、ARCHITECTURE、DEVELOPMENT_PLAN、本总计划E0及本记录。桌面新增名字独立，原目录`E:\learning work`的238项非忽略文件和旧“Learning OS 启动.cmd”逐项保持；没有Settings/模型/迁移/业务API修改，没有移动工作树或更改共享Git结构。

3. **本轮测试结果**：

   - `backend/.venv/Scripts/python.exe -B -m pytest -q tests/test_v033_entry.py tests/test_schema_startup.py tests/test_python_launch.py tests/test_desktop_lifecycle.py tests/test_control_boundary.py --basetemp E:/learning-work-v032/.task-temp/v033-entry-final-regression -p no:cacheprovider`：exit0，**34 passed /25.51s**；包含13项入口用例、原Schema/Windows启动/生命周期和认证负向回归，仅使用隔离测试库。
   - `ruff check --no-cache src tests migrations ../scripts/v033_environment.py`：exit0；`node node_modules/typescript/bin/tsc --noEmit --incremental false`：exit0；`npm run build -- --outDir <证据目录>/frontend-build`：exit0，381 modules、69 files，保留>500kB chunk与独立outDir不清空提醒。69项候选文件与现有web/dist逐字节一致，没有同步或覆盖正在使用的dist。
   - 真实RED：前端未绑定时实际解析为旧8000，1 failed；中文桌面安装脚本首次9 passed/1 failed，确认PowerShell5把无BOM的UTF-8中文名读错，保留BOM后10 passed；复用桌面错误反馈的合同先1 failed后修正；活动Run三状态先3 failed后加拒绝；中间一项未使用导入和Vite空对象联合类型错误分别由Ruff/TypeScript发现并修正。最终上述34项及静态检查通过，未改弱断言。原失败夹具保留，摘要见test-summary.json。
   - 独立只读复核：三个PowerShell AST均0错误；本批范围最终无未解决P1/P2。主线实际`start-v033.ps1 -Check`返回正确源目录、0018库、18770/5183、pending0；安装和`-NoBrowser -Detached`均exit0；再次执行复用同一instance `5a2482e465b6499aa30129760d8fb92d`和Worker PID52404。
   - 本机HTTP：health、runtime/lifecycle、runtime/status、projects均200，managed=true、closing=false、pending0；Worker alive且解释器来自本工作区venv；页面根及JS/CSS均200并与本工作区dist哈希相符。缺少凭据、旧正式凭据、旧开发凭据访问新项目接口均401。Chromium1223真实18770资料库烟测：标题及3份既有资料可见，0 pageerror、0 API写请求，截图已目视核对。
   - 三个数据库一致性备份/检查均integrity ok、外键违规0。启动后正式0015及默认开发0017所有表/Schema不变；0018验收库仅runtime_state心跳改变，66张非心跳表及Schema不变，Run仍4条、Usage仍0。未运行全量pytest/Playwright、模型、沙箱探针或任何迁移。`check_project_guardrails.py`本机技能目录仍未找到，未运行、未声称通过。

4. **用户验收指南**：双击桌面“Learning OS v0.3.3 启动.cmd”，应进入18770；重复双击应复用当前服务。浏览器查看B2验收样例的Learning→资料库，应见3份既有资料，Learning/Work/项目入口仍可达。旧“Learning OS 启动.cmd”保留为旧正式环境，不用它验证本批。可从本工作区执行`start-v033.ps1 -Check`核对数据目录及版本。页面内“退出Learning OS”只关闭当前18770所属进程；再次从新入口打开应恢复同一验收数据。若进入8000/18832/5182、出现401/空白/个人历史或重复实例，请反馈端口、步骤和错误文案，不粘贴私有HTML、控制凭据或密钥。当前聊天绑定项目仍为旧目录，后续开发请在Codex选择本工作区；本轮全部执行均显式指定本工作区，没有修改Codex全局设置。

5. **已知问题与未验证**：等待用户验收。当前sandbox_ready/execution_enabled/network_execution_enabled均false；本批不刷新探针，不能验收原生执行。开发Vite完整交互进程未另行启动，绑定/serve拒绝/显式代理和build已验证；可体验入口是已启动的18770生产前端。API health的version字段仍为历史0.3.0，本批以真实源码目录、Schema、实例及Worker解释器核对版本，不修改无关版本字段。此前三项性能/资源审查问题、混合未提交源码的归档及B0/B1/B2产品验收不在本批修复范围。

6. **风险与回退**：保护及证据位于`data/control/v033-entry-isolation-20261030T054632Z/`：before精确文件前态、Git差异、旧桌面字节、源码哈希、三个一致性数据库副本与逻辑指纹；live-checks、browser-check、preservation-checks、test-summary及截图提供实际证据。无业务Schema/数据回滚需求；如撤回，只精确撤销本批文件改动及新增桌面入口，先通过当前应用受控退出；保留所有其他混合改动和业务/费用增量。不得整仓reset/clean、删除原目录或用保护库覆盖运行增量。未暂存/提交/推送，未建立已验收稳定检查点。

7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`。E0技术交付完成，18770 API/Worker保留运行供用户体验；未自动打开用户浏览器。停止，不开始其他修复、R0/B3+、正式切换或Git归档；B0/B1/B2统一产品验收状态保持。


## v0.3.3 B2 上传资料库交付与验证（2026-10-25；WAITING_FOR_USER_ACCEPTANCE）

用户批准 B2 全推荐包，B2 功能与自动验证已完成，当前等待人工验收。
四表迁移 20261025_0018_material_library、单文件与目录上传、安全资料库、原件 HEAD/Range、不可变逐件结果、非模型 material_parse、幂等回执、节点多关联、删除恢复、reading/Work 门控、安全 DTO、生命周期与文件图和第二目录备份已实现。

### 自动验证
- B2 责任测试 9 passed：上传幂等、安全 DTO、原件 Range/HEAD、reading 门控、解析保留、节点多关联与重放、Work 拒绝、删除恢复、备份恢复、图片校验和损坏原件失败。
- 后端非集成全量最终重跑：395 passed in 376.04s；先前一次环境隔离导致的 Gateway socket 时序波动已单独复验通过。
- Ruff、TypeScript 无增量检查和 Vite production build 均通过。
- 浏览器最终 10 组共 144 passed：B2/布局/导航 15、contextual 15、workspace 17、desktop+proposal+sandbox 21、navigation 25、fixture-model 6、runs/history 13、v032 planning 8、work-layout 18、misc 6。
- 迁移：合成库 0015 到 0018 PASS；开发库副本 0017 到 0018 PASS，62 张旧表行不变、quick_check=ok、外键违规 0、四张新表为空。

### 隔离人工验收环境
已从开发库的 SQLite 一致性快照建立独立副本并迁移到 0018；未碰正式库。API、Worker 与 production 前端运行于 127.0.0.1:18770，使用独立 data/control 目录。
验收样例项目含 2 个已确认节点、3 个上传资料（文本、代码目录、PNG）、3 个本地解析结果和 3 个节点链接；浏览器已打开资料库与节点两个页签。
数据路径：E:\learning-work-v032\data\control\b2-acceptance-8c8be864c0c44ccbbb50e1cf7dcad8e8；运行摘要见该目录 control/acceptance-runtime.json。

### 边界与未覆盖
PDF/Office/图片的深度解析仍留给 B3/B4；B2 保留原件并显示真实 unsupported，不伪造结果。图片预览可用。
当前原生沙箱探针未刷新，execution_enabled=false；B2 上传、解析、关联、删除恢复不依赖模型或沙箱执行。
未正式切换数据、未公开发布、未 push、未进入 R0/B3-B9。最终状态：WAITING_FOR_USER_ACCEPTANCE。


<a id="v033-b0b1-20261025"></a>
## v0.3.3 B0+B1 技术实施与 B2 批准门（2026-10-25；WAITING_FOR_USER_ACCEPTANCE）

1. **本批次完成内容**：完成 B0 保护基线与 B1-A/B/C 技术实施。B0: 建立保护提交 `f8f6d87ef8b73e81a744cf79416cbc0ad4f649ac`，覆盖 281 个非忽略工作树文件; ZIP SHA-256 `85097D9DD71D60C9C34D0ACD3256DE9E40AF6D9CD61982754E9B90AD4E9DF625`; 完整差异补丁 SHA-256 `BD3C18798E97E2EC1F9B2136D81B2CC967FA25350D9623BA0F39E95F6FD21252`; 正式库与开发库 SQLite 一致性副本 integrity_check=ok; 原数据目录 63,956 files / 8,273,675,940 bytes 哈希清单, 2 个权限锁文件和 89 个扫描时消失条目已逐项记录。B1: 四入口、旧 planning/reading 规范化、材料/路径深链、history 服务端分页前过滤、map active/planning 两态、无 Session 决策不选最近/首条、默认主区+Tutor、内部对照、覆盖式笔记、恢复默认、390/1024/1440 几何。B2 未实施。

2. **修改范围**：B0 另建保护目录 `E:\\learning-os-protection\\v033-b0-20261025-192719`，不进入 Git。B1 代码修改集中在 `web/src/navigation.ts`、`App.tsx`、`DomainWorkspace.tsx`、`LearningWorkspace.tsx`、`learningWorkspace.css`、`LearningOverview.tsx`、`LearningRecords.tsx`、`learningOverview.css`、`HistoryCenter.tsx`、`historyTypes.ts`、`api.ts`、`backend/src/history/router.py`、`backend/src/history/service.py` 及责任测试。文档同步 master、phase-01、decision-log、PRODUCT、UX、API_CONTRACT、DEVELOPMENT_PLAN 与本记录。原目录 `E:\\learning work` 与嵌套仓库未写入; 正式 8000 和开发 18832/5182 未重启、未强杀、未覆盖 web/dist; 未调用模型、未迁移或切换业务库。

3. **测试结果**：以下均为本轮实际命令。

   - 后端 `pytest -q tests/test_history_api.py tests/test_v032_history.py tests/test_learning_planning.py --basetemp <isolated>`: exit 0，**42 passed / 37.67s**。其中新增 history Project/Space 分页前过滤用例先真实 RED 失败，首次断言发现返回错误体非预期字段后修正测试为检查 INPUT_INVALID 文本，再 GREEN。
   - 后端全量 `pytest -q -m "not integration"`: 首次 basetemp 位于仓库 `data` 下，4 个 sandbox permission 用例因测试工作区落在私有 data 根被正确拒绝，结果 382 passed / 4 failed / exit 1；同一 4 项改用仓库外任务 TEMP/basetemp 后 4/4 passed / exit 0，随后全量重跑 386 passed / 249.88s / exit 0。原始失败与重跑目录均保留，不把前次失败抹掉。
   - 后端 `ruff check src tests migrations`: exit 0，All checks passed。
   - `node node_modules/typescript/bin/tsc --noEmit --incremental false`: exit 0。
   - `npm run build -- --outDir <isolated>`: exit 0，69 files / 2,628,796 bytes，保留 916.44 kB 主 chunk 警告; 未写正在使用的 `web/dist`。
   - 新增 `v033-learning-navigation.spec.ts`: 3/3 通过，覆盖四入口、旧 planning 规范化、返回地图清参、无 Session 节点不选历史且显式创建。
   - 新增 `v033-learning-workspace-layout.spec.ts`: 1/1 通过，覆盖 1440x900、1024x768、390x844 几何、默认 65% 分屏、Tutor 展开、笔记覆盖不推主区、Esc 焦点回退、内部对照、上下/默认恢复、无横向溢出及布局零业务写。
   - `v032-learning-workspace.spec.ts`: 10/10 通过（58.8s）；`v032-learning-map.spec.ts v032-learning-planning.spec.ts v032-planner-boundaries.spec.ts v032-learning-history.spec.ts`: 8/8 通过（52.5s）；`u1-navigation.spec.ts f1-space-context.spec.ts f2-node-practice.spec.ts history-center.spec.ts`: 19/19 通过（约 2.0m）；`work-layout.spec.ts`: 18/18 通过（约 2.1m）。
   - 文档检查: 指定的 15 份真源/计划共 342 个本地链接与锚点扫描, 16 个历史缺失项全部位于忽略的旧 data/control 证据路径, 0 个本轮新增路径/锚点缺失; 本轮 32 个源码/测试/文档文件 trailing whitespace/tab 检查 0 错误。`check_project_guardrails.py` 仍不存在, 未运行、未声称通过。

4. **用户统一验收指南**：在隔离体验环境打开当前 `codex/v033-learning-experience` 构建，不需要使用正式 8000。建议顺序: (a) 打开 Learning 项目 Space，确认主导航只有学习概览/学习地图/学习记录/记忆管理，资料与练习可从概览或地图进入; (b) 学习地图默认显示 active，点击路线共创后保存候选、刷新、拒绝或确认，再返回地图; (c) 从学习记录打开真实来源，确认暂停会话打开后仍只读且需显式继续; (d) 打开一个准确节点，确认默认主区+Tutor 左右分屏，输入未发送草稿后切上下/内部对照/仅 Tutor/恢复默认，确认草稿、Session 和内容归属不变; (e) 打开目标与笔记，确认覆盖而不把主区推下，Esc 回到按钮; (f) 在 390x844 检查资料/练习/Tutor/笔记均可触达且无横向溢出; (g) 打开一个无 session 节点深链，确认显示没有讨论和明确开始按钮，不自动选最近讨论。失败时反馈地址去掉凭据、对象标题、操作顺序和截图。

5. **已知问题**：B1 尚未由用户实际体验验收；新四入口和布局只在隔离 Playwright/合成 API 验证，未证明真实个人历史与正式数据迁移。B1 仍不提供 B5 完整每活动持续讨论或 B6 服务端续学/记忆深化; 学习记录显示现有 Project/Space 真实投影，但不宣称聚合全部练习证据。Material 逻辑恢复、节点多关联、上传/解析和文件—数据库第二副本恢复均未实施，不能以 B1 绿灯代替 B2。`check_project_guardrails.py` 仍在项目及本机技能目录未找到，未运行、未宣称通过。Playwright teardown 失败仍可能删除临时库，KEEP_TEST_DATA 未实现。真实模型、RAG、图片外发、原生沙箱、正式切换与发布均未在本轮验证。

6. **风险与回退**：保护提交、ZIP 和补丁不是用户验收检查点; 不提交/推送，不 reset/clean，不覆盖混合工作树或原目录。B1 前端改动可按 `f8f6d87e...` 与本轮当前快照的精确文件差异撤回; 无 B1 业务 Schema 迁移。B2 无迁移/数据改动。正式/开发数据库仍有本轮前后保护副本; 不得用旧库覆盖新增业务或费用记录。失败测试、初轮失败和重跑日志均保留在 `data/control/v033-*` 隔离目录，未以一次重跑掩盖原始失败。

7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`。B0 与 B1-A/B/C 技术完成，等待用户统一体验; B2 因 [决策记录 §9](superpowers/plans/2026-10-25-v0.3.3-decision-log.md#9-b2-集中待批合同推荐尚未批准) 的 C05、数据增量、逻辑恢复和权限后果未明确批准而保持未实施。用户回复完整推荐包、基础包或调整后，才恢复 B2 相关动作。不自动进入 R0、B3-B9、正式切换或公开发布。

### 本轮失败与重跑保留

- history 新过滤用例首轮 exit 1（分页前过滤尚不存在）; 实现后首轮又因错误体字段断言 exit 1，保留后改为检查 INPUT_INVALID 文本，最终 1 passed。
- B1-A 首轮浏览器 2/2 失败: 默认仍落 map、旧 planning 历史点击 URL 未规范化；修正初始 tab 与 `go` 规范化后 2/2 通过，后续补无 Session 节点用例 3/3。
- B1-C 首次回归 `v032-learning-workspace.spec.ts` 10 项中 3 失败: 旧文本按钮名、Work 导航遗漏项目阅读、planning URL 断言；修正后同套 10/10 通过。
- B1-B 首次 `map/planning/boundaries/history` 8 项中 4 失败: 空地图路线共创入口、旧 planning 规范化和 history 返回未清参；修正后 8/8 通过。
- 共享回归首轮 19 项中 8 失败，第二轮 4 项中 3 失败; 修复 Work memory/resources 白名单、Work 首页无 Project、独立 Work item 地址、节点精确 Session 和迟到响应清空后，最终 19/19 通过。

### 保护基线详情

- 保护目录 `E:\\learning-os-protection\\v033-b0-20261025-192719`; 保护 ref `refs/protection/v033-b0-20261025-192719`; 281 个非忽略文件。
- B1 技术完成后另建非验收最终保护快照 commit `7cf22b853e373b88d89bf5f52c0c2681789aec5b` / ref `refs/protection/v033-b1-final-technical-20261025`; `working-tree-b1-final-technical.zip` SHA-256 `1F030E77FC7584F9E5C32E18D7B319C7B3C5584F23D9F6AB070FD5C6BB83F948`, `b0-b1-final-changes.patch` SHA-256 `4864CD6AFB8F2078F4D249D456AA8DCDC43345D8B5746D5C4970A475AA0EA75A`; 32 个本轮变化文件。此前技术快照 `ea1b471e...` 保留，最终快照仍不是用户验收检查点。
- 数据副本: 正式库 `active-data/original-learning.db` integrity ok / head `20261016_0015_node_resources`; 开发库 `active-data/learning.db` integrity ok / head `20261023_0017_practice_workspace`。
- 原数据哈希清单 `original-data-manifest.jsonl`; summary 记录 63,956 files / 8,273,675,940 bytes / 91 errors: 2 PermissionError (活跃 lock), 89 FileNotFoundError (运行临时路径扫描时消失)。这不是完整可读备份，缺失项不能声称已保护。
- 其他文件: `working-tree-snapshot.zip`、`complete-source.patch`、`snapshot-files.txt`、`worktree-before-branch.json`、`worktree-after-branch.json`。切换新分支前后 status SHA 与 281 文件 entries SHA 完全一致，暂存仍为空。



## v0.3.3 B2 独立计划文档整理（2026-10-25；仅计划审阅，WAITING_FOR_USER_ACCEPTANCE）

1. **本批次完成内容**：形成 [B2资料上传、资料库与节点关联独立计划0.1](superpowers/plans/2026-10-25-v0.3.3-phase-02-material-library.md)，承接原§9及§1–5／16–18适用合同。包括四类待审模型、选择／目录／限流／事务、八组API、非模型解析／旧结果、统一关闭／逻辑恢复缺口、C05独立门、测试／样本／迁移／第二副本恢复与原要求迁移矩阵。推荐基础接入／节点关联两子批次，仅为待审建议，未改变现有执行顺序或授权。全部功能未实施。
2. **修改范围**：新增上述B2计划；最小同步 [总计划0.3](superpowers/plans/2026-10-25-v0.3.3-master-plan.md) 的B2索引、[决策记录0.3](superpowers/plans/2026-10-25-v0.3.3-decision-log.md) 的技术与授权依据、[历史长计划](superpowers/plans/2026-10-25-v0.3.3-learning-experience-implementation.md) 前言、DEVELOPMENT_PLAN及本记录，共6份Markdown。原§9与全部0.1正文不改，B1计划／设计和PRODUCT／UX／ARCHITECTURE／API／DOMAIN生效合同不改；原E:\learning work未写入。
3. **测试结果**：本轮未运行pytest、Ruff、typecheck、build、Playwright、上传／解析试验、迁移、服务、模型或业务数据库查询；只读核实实际代码、测试名及迁移源码链。内联Python（-X utf8 -，无落盘脚本）检查7份相关计划／设计／索引全文248处本地链接（含31处锚点）与本节4处新增链接，均有效、0缺失；不声称整份历史VERIFICATION旧证据已复查。条款覆盖／原§9十任务迁移／围栏／空白检查通过，15个已列后端测试函数名在真实测试源码中存在；这不是运行通过。状态字面扫描首次exit1：正文“未获实施授权”未匹配“未授权”，补明确状态句后exit0；没有业务失败被重跑掩盖。B2两段PowerShell仅用Parser::ParseInput语法检查，均exit0，未执行其中命令。原0.1正文SHA-256仍为32e212f259223d105932df024c296ff10be68149f67ad940821b000760c14c6b。506项原有源码／测试／文档／脚本／配置范围逐文件hash检查，除5份获准既有文档外501项未变，新增仅B2计划；两个目录HEAD／分支／worktree清单、空暂存及index哈希均未变。git diff --check和目标文档空白检查exit0。初次内存全量文档快照输出超工具限额，未建立该快照，后改用目标小文档快照与逐文件hash；一次rg对Windows未展开*.py路径返回exit2，改为目录加-g后exit0。check_project_guardrails.py在项目及两处本机技能目录仍无命中（rg exit1），未执行／未声称通过。
4. **用户验收指南**：无需启动应用或操作数据。先读B2§1／3确认B0和B1前置、C05与两子批次建议，再读§4–7的四表／上传／API／逻辑恢复待审后果，最后核§9–10的真实样本、核心验收和第二副本恢复，配合决策记录§7–8。重点选择是否批准C05完整范围、是否接受两门及额外迁移／备份成本、是否纳入Material逻辑恢复；批准计划审阅不自动批准任何实施。
5. **已知问题**：现有Material无逻辑恢复，Space旧导入无显式reading门控，material_parse未注册，旧共享／overview通用序列化会暴露路径，新原件/解析结果／节点链接未进旧文件影响图；已列为待审增量或实施停止条件，未在本轮修复。独立复核补明document／original／results显式space_id与HEAD／Range同校验，以及旧shared／overview对新资料的安全DTO分派；旧Material输出兼容仍须审阅。依赖版本／Windows wheel、实际运行库head、真实解析／资源行为、文件事务与恢复效果均未验证；旧脚本不证明新B2恢复，失败Playwright库保留开关仍未实现。
6. **风险与回退**：只操作获准计划与必要文档入口，不动正式／开发服务、业务DB／原件、账务、依赖、web/dist、启动器、沙箱或全局配置。若撤回，只精确处理B2新计划及本轮master／decision／历史前言／索引／验证段，保留B1成果、原始正文、所有已有及后来工作；不整仓reset／clean，不覆盖旧库，不创建分支／worktree／检查点，不暂存／提交／推送。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`。B2仅处于计划审阅状态，**未授权、未实施、未验收**；C05、建议B2-A／B2-B与后续阶段均待明确批准。B1原验收／授权状态未改变。本轮交付后停止，不开展上传、解析、迁移或任何业务开发。

## v0.3.3 计划文档重组与 B1 独立成文（2026-10-25；仅文档，WAITING_FOR_USER_ACCEPTANCE）

1. **本批次完成内容**：建立 [唯一总计划0.2](superpowers/plans/2026-10-25-v0.3.3-master-plan.md)、[B1独立计划0.2](superpowers/plans/2026-10-25-v0.3.3-phase-01-learning-workspace.md)、[决策与授权记录0.2](superpowers/plans/2026-10-25-v0.3.3-decision-log.md)。B1拆为A导航兼容、B地图共创、C工作台，分别设任务、测试和人工门；附原§8九任务及几何／回归／共同合同迁移矩阵。明确四主入口、记录／记忆分离、active／候选分离、Tutor默认展开左右分屏、统一面板不合并Session、Work系统优化延后。计划修订不表示功能已实施。
2. **修改范围**：新增上述3份计划；给 [原0.1长计划](superpowers/plans/2026-10-25-v0.3.3-learning-experience-implementation.md)前置历史说明，保留全部原始正文；同步DEVELOPMENT_PLAN、既有设计入口及本记录，共7份Markdown文件。B0／R0／B2–B9技术方案未重写，仍按原章节参考；没有把其详细计划全部提前拆分。实际修改位于既有E:\learning-work-v032；原E:\learning work未写入。
3. **测试结果**：本轮只读核实源码／真实测试定义；未运行pytest、Ruff、typecheck、build、Playwright、服务启动、探针、迁移、模型或业务库查询。文档检查采用内联Python（-X utf8 -，未生成脚本）扫描本轮六份计划／设计／索引全文及本节链接，核相对路径、锚点、代码围栏、空白、占位及条款迁移；首次exit1发现既有DEVELOPMENT_PLAN的F1锚点f1-space与标题实际slug不符，精确改为f1space后复核exit0。六份正文186处本地链接（含21处锚点）及本节4处链接有效、0缺失；不把此结果扩大为整份历史VERIFICATION证据均可用。B1两段PowerShell代码仅经Parser::ParseInput语法检查，均exit0，没有执行命令。原计划正文SHA-256仍为32e212f259223d105932df024c296ff10be68149f67ad940821b000760c14c6b，确认历史技术内容按原字节保留。git diff --check与新文档空白检查通过；503项原有源码／测试／文档／脚本／配置范围逐项hash复核，除4份获准旧文档外499项未变，新增仅3份计划。两目录HEAD／分支、worktree清单、空暂存与index哈希均保持；不是对ignored运行数据的全量快照。独立只读复核指出符号应为LearningNode.focusMatchesNode，以及前端历史预览不能取消合法生成／阻止符合CAS的服务端落库，两处已修订。check_project_guardrails.py在项目和两处本机技能目录检索无命中（rg exit1），未宣称该工具通过。
4. **用户验收指南**：无需启动服务或操作数据。先核总计划§1–3的范围、B0–B9／R0顺序与门，再读B1§3产品合同、§4／5／6三个独立子批次、§10迁移矩阵，最后看决策记录§4／5的技术缺口和授权台账。重点审阅Session绑定不足时B1／B5的边界、history同owner过滤建议、旧偏好恢复／默认展开及删除后来源审计边界；这些技术建议仍待相应批准，文档审阅不等于准许开工。
5. **已知问题**：新的业务功能全部未实施，本文没有真实UI／模型／数据库运行结论。现有独立资料／练习缺完整活动当前Session；history没有Project／Space查询且learning过滤不含全部练习证据；GraphVersion仅三状态且能力基准比较存在原B7记录的风险；Memory删除会清来源；这些已静态核实并列入待审／停止条件。现有Playwright失败teardown也会删测试库，保留开关尚未实现；仅凭本轮未运行任何业务测试不能推定相关行为通过。旧历史证据在隔离副本的可用性限制沿前轮记录保留，不复制控制凭据或重写旧证据。
6. **风险与回退**：未操作正式8000、开发服务、数据库／文件原件、账务、依赖锁、web/dist、启动器、沙箱或全局配置。仅精确撤回本轮新三文档、旧计划历史前缀、索引／设计入口及本记录，保留原正文和其他未提交／后来工作；不整仓覆盖、不用旧DB回滚数据。没有新分支／worktree、暂存、提交、推送或产品验收检查点。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`。**文档体系已整理，B1已独立成文并完成计划修订，等待用户审阅与批准。B1尚未开始实施，其他阶段也没有获得开工授权。** 本轮到文档审阅停止，不进入B0／R0／B1或其他阶段；R0原已确认的范围／上限保留但未执行。

## v0.3.3 Learning 执行文档（2026-10-25；仅文档，WAITING_FOR_USER_ACCEPTANCE）

1. **完成内容**：根据最新设计、grilling讨论和实际源码，形成[给DeepSeek的执行文档](superpowers/plans/2026-10-25-v0.3.3-learning-experience-implementation.md)，列出B0／R0／B1–B9、文件责任、接口与拟议存储、任务复选框、依赖、测试、费用、验收、风险和回退。R0的10题两组／最多20次／USD0.10范围已确认；资料真实关联与目标变化交接的具体批次继续标为待批准，不追认迁移或额外摘要费用。
2. **修改范围**：新增上述执行文档；[原设计](superpowers/specs/2026-10-24-learning-experience-design.md)追加第19节讨论记录和最新入口；DEVELOPMENT_PLAN新增执行索引；本文件记录文档交付。PRODUCT／UX／DOMAIN／API正式合同、全部业务源码、依赖锁、迁移、图片及构建产物没有本次修改。
3. **测试结果**：本轮未运行pytest、Ruff、业务浏览器、build、迁移、真实模型或沙箱。已做实际文件核对、公开官方资料／包版本元数据核对、SQLite内存连接的版本及FTS5编译选项只读检查；后者不等于已验证FTS索引或RAG效果。执行文档、设计和开发索引共92个本地链接命中、0缺失，本节新增2个引用也有效；代码围栏成对、无行尾空白，计划／设计无占位，1个嵌入Python示例通过AST语法检查。一次自定义条款扫描因未显式写出current_focus字段名返回1，补明字段后重跑为0。扩展扫描整份历史VERIFICATION时返回1：15处旧证据链接在隔离worktree不存在；逐项只查存在性后确认15处均仍在原E:\learning work对应位置，不复制旧控制文件／凭据，不改写历史证据。git diff --check与最终范围／附件哈希复核用于本轮文档验证，不引用旧业务绿灯。
4. **用户验收指南**：无需启动服务或操作数据。优先读执行文档第1.2节授权表、第2节批次、第7节RAG试验、第9节资料关联、第14节学习交接；随后核对第17–19节测试、回退与交接入口。重点确认C04／C05的具体后果及数据增量是否纳入，批准文档不自动批准所有开发批次。
5. **已知问题**：全部新功能仍未实施；真实语料／兼容样本、安装后的库行为、跨版本连续性、多模态预留和真实调用效果仍未验证。R0额度已确认但尚未执行，不能把它转给图片或交接。旧验证记录有15处证据引用需回原目录查看，是隔离副本的历史阅读限制，不阻断本次计划正文。check_project_guardrails.py在项目及两处本机技能脚本路径仍不存在，未宣称该工具通过。
6. **风险与回退**：仅新增计划与三份文档的精确改动，未改正式8000／开发服务、Schema、原件、费用或控制凭据。若撤回，只调整本次计划／补充／索引／记录，保留混合工作树及用户后来改动；不使用整仓回滚，不提交／推送。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`。执行文档初稿已形成，停止等待审阅；未进入B0／R0或其它开发批次。

## Learning 体验设计 v1.0 定稿（2026-10-24；纯文档批次，WAITING_FOR_USER_ACCEPTANCE）

1. **完成内容**：将 v0.1 讨论稿并入一轮系统评审（21 项修订 R1–R21）与四项用户确认取舍（D1–D4），重写为 v1.0 正式版设计；在 PRODUCT、UX、DEVELOPMENT_PLAN 增加或更新指向该设计的索引，并在 VERIFICATION 记录本批次。未修改业务代码、接口、数据库、依赖或构建产物。
2. **修改范围**：[设计正式版](superpowers/specs/2026-10-24-learning-experience-design.md)（重写）；[PRODUCT.md](PRODUCT.md) 与 [UX_V0_3.md](UX_V0_3.md) 各新增一条索引小节；[DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) 顶部小节改为 v1.0；本文件新增本节。两张预览图未改动。
3. **测试结果**：本轮为文档批次，未运行 pytest、Ruff、类型检查、构建或浏览器测试，不能用旧批次结果冒充。实际执行三类检查：（a）对第 14 节代码依据逐条复核文件与方法级事实——`learning_graph.space_id` 可空唯一、独立条目提交候选要求 Space、`session.space_id` 非空、页签白名单与 capabilities 门控、材料导入仅接受本机目录、无 material↔node 关联、练习协助为幂等单 Run、网关 2 MB 请求体上限；（b）核对官方 Responses API 文档的文件与图片输入能力（文件输入不支持，`deepseek-flash` 支持 `input_image` 且仅限 user/developer 消息）；（c）扫描设计正式版全部 49 个相对链接与两张预览附件，逐一 `Test-Path`，结果 **49 项命中、0 项缺失**。以上均不能证明上传、PDF/Office 文本视图、按页看图或活动讨论已实现。
4. **用户验收指南**：打开设计正式版，优先核对第 4 节（独立条目能力矩阵）、第 9.1 节（资料承诺线 T1／T2a 与未承诺项）、第 10.2 节（每个活动一个 Session）、第 11.3 节（续学状态分层）、第 5.5 节（旧地址承接表），再看第 13.3 节合同变更清单与第 17 节开放问题。验收标准是"设计条款可否被实施与验收"，不是页面效果；本次不要求启动服务或操作业务数据。
5. **已知问题**：设计目标尚未实现——上传入口、PDF 原页与文本抽取、Office 文本/结构视图、按页看图、活动讨论、续学派生均为待做项；节点目标与笔记区的几何缺陷仍未修复；第 17 节 8 项开放问题待用户确认。真实解析效果、真实模型图片调用与性能预算均未验证。
6. **风险与回退**：仅文档与索引变更，不触及数据库、正式 8000、`web/dist` 与运行进程。需要撤回时按文件精确撤销本次四处文档改动，不回滚混合工作树、不使用 reset/clean。若发现设计条款与既有真源冲突，先改文档再谈实施。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`；本批次到文档审阅停止，未编写正式实施计划，未进入开发。

## v0.3.2 Python创建入口移除（2026-10-24；WAITING_FOR_USER_ACCEPTANCE）

1. **完成内容**：用户再次明确指出节点“Python测试工具”仍残留。本轮实际移除节点按钮/说明，以及练习页手工Python创建表单、模板状态和提交处理；不是折叠或CSS隐藏。当前节点继续保留“生成节点练习”。原有Python练习与尝试/点评、历史和受门禁保护的执行能力保留，数据库和后端API未改。
2. **修改范围**：新工作树LearningNode.tsx、DomainWorkspace.tsx，3份相关浏览器测试，以及现有产品/UX/阶段文档。旧测试不再通过被删除入口创建题目，改为准备已有题目验证同一节点绑定与历史读取；迟到Session响应不能改写当前页签的断言保持。未展开其他页签/资料/路线重构。
3. **测试结果**：`run_checks.py browser-python-removal-red v032-learning-workspace.spec.ts --grep "removes manual Python"` exit1，正确失败于按钮仍存在；实现后`browser-python-removal-green v032-learning-workspace.spec.ts contextual-learning.spec.ts u1-navigation.spec.ts --grep "removes manual Python|node workspace keeps|saved Python practice|late explicit node binding"` exit0，**4 passed/25.8s**。覆盖节点/练习页没有创建控件，已保存Python题目打开/刷新、节点绑定、Tutor草稿/布局及迟到ACK导航保护。`build-python-removal` exit0，含TypeScript检查、输出隔离candidate；保留905.09kB主chunk警告。`node …/python-removal-review.cjs` exit0，实际5182中用户截图节点和练习页均核对通过，0业务写入、0页面异常。源码检索无这两处控件、对应表单状态或默认solve模板；未跑无关后端套件，也未调用模型/探针/执行。
4. **验收指南**：刷新当前5182页面，进入节点“动手练习”，应只见关联练习和“生成节点练习”，没有“Python测试工具”。返回地图→练习页，应没有手工Python表单及起始/答案/测试模板。已有Python题目仍可选中并恢复。若旧字样还在，反馈页面端口和截图，不发送私有入口凭据。
5. **已知问题**：本轮仅移除明确要求的创建入口，三个旧页签/资料整合/路线共创重构仍待确认。旧文档中的显式Python入口保留描述属于历史规则，由本条新授权覆盖；不把用户要求解释成删光所有Python历史或执行能力。真实模型与执行能力未在本轮验证。
6. **风险与回退**：只动前端和测试/文档，不迁移或删除数据，不改正式8000/dist。两工作树原有修改保留，无暂存/提交/推送；必要时精确撤销本次前端差异，保留其他改动及新增业务记录，不使用reset/clean或覆盖旧库。
7. **状态**：局部清理已实施并验证，WAITING_FOR_USER_ACCEPTANCE；停止，不自动开始其余R1/R2或V6。

## v0.3.2 首轮体验反馈与地图跳转修复（2026-10-24；WAITING_FOR_USER_ACCEPTANCE）

1. **完成内容**：用户指出Python手工表单仍在、保留新路线后地图打不开，建议合并三个旧页签并重构路线交互。本轮先修复已确认流程的地图返回缺陷：带候选版本的规划深链切到地图时遗留version，导航校验拒绝、路由不变；现在切顶层页签清理节点/版本，仅进入规划时保留显式指定版本。未将本次反馈记为验收通过；导航/资料/规划重构仍为待审阅方案。
2. **修改范围**：仅新工作树`web/src/DomainWorkspace.tsx`两处导航状态清理、`web/tests/v032-learning-planning.spec.ts`新增因果用例，及本记录/活动计划/DEVELOPMENT_PLAN。没有后台、数据库、API、依赖或正式dist修改。当前18832由用户重新启动，本轮未重启API；5182已退出，本轮仅用既有Vite和18832代理恢复隔离前端。
3. **测试结果**：实际5182只读复现：带version点击地图保持planning，不带version能跳转；全程0业务写入。新用例经过有效目标与显式确认弹窗的夹具修正后，RED准确失败于URL仍为planning；修复后`run_checks.py browser-feedback-route-green v032-learning-planning.spec.ts v032-planner-boundaries.spec.ts v032-learning-history.spec.ts` exit0，6 passed/31.0s。覆盖保存新候选、深链返回、清理参数、刷新、旧active/候选/工作区revision保持及0额外业务写入。`typecheck-feedback`与`build-feedback` exit0（构建隔离输出），保留907.38kB主chunk警告。实际验收页面再次只读确认URL变为map且移除version。证据`data/control/v032-merged-20261024/feedback-audit-before-fix.json`、`feedback-audit.json`及上述命令同名日志。后端未变，不重跑旧384项冒充本轮证据。
4. **用户验收指南**：刷新5182，在带具体版本的路线共创页点击“能力地图”或“返回能力地图”，应看到已启用地图/无已启用路线时的明确空态，地址不残留规划version，刷新仍在地图。保存候选本身仍不等于启用，只有明确确认才替换active；候选保留可回看。若失败请反馈入口及截图，勿提供访问凭据。
5. **已知问题**：Python表单只是折叠仍存在；项目阅读/Session与导师/记忆与成果三入口仍在；图四仍为两栏大表单，这些均未修好。当前只完成地图返回修复；待设计的资料页、导航和路线流程不借旧V1–V5授权自动开工。真实模型/正式历史/沙箱边界保持。
6. **风险与回退**：只改变前端页签目标清理，不写业务数据；原8000/正式源码数据不动，无提交/推送。需要回退时对照本次两处差异及新增用例精确撤回，保留工作树其他修改；不reset/clean或覆盖数据库。恢复前端只影响5182，不属于正式切换。
7. **当前状态**：局部缺陷已修复并技术验证，WAITING_FOR_USER_ACCEPTANCE。推荐方案见活动计划§9.3，交互重构未执行；等待用户确定后续产品范围。

## v0.3.2 V1–V5合并交付（2026-10-24；WAITING_FOR_USER_ACCEPTANCE）

1. **本批次完成内容**：用户明确“嗯，接下来全部做完后我统一验收”，合并V1–V5的开发和技术验证，最终保留一次人工验收；V0及旧批不补写验收通过。已实现真实关系SVG地图（包含分组、前置箭头、缩放/平移/定位/列表）、路线讨论与手工编辑/不可变候选/差异比较/明确确认、节点资料视频与可调Tutor工作台、三种交互练习（预测选择/分步操作/代码修改）、选中代码提问及AI建议先对比再接受、精确历史来源恢复。成功运行提示4秒收起，失败/审批/待审阅仍可达，轮次条固定紧凑间距；节点和Work隐藏重复上级页签，Work原有操作保留在可发现入口。仅合成环境已部署，正式8000未切换。

2. **修改范围**：全部修改限`E:\learning-work-v032`、`codex/v032-learning-workspace`。前端由`LearningWorkspace/LearningNode/NodeResourcePanel`负责节点壳和资源，`LearningMap/learningMapLayout`负责真实图，`LearningPlanner`负责规划，`PracticeWorkspace/PracticeCodeEditor/PracticeStep`负责动手练习，`App/DomainWorkspace/navigation/HistoryCenter/RunStatus/RunTray/ConversationTimeline`负责必要导航及恢复。后端`learning/planning`、`practices/interaction`、相应模型/严格合同/Worker处理器及`history/service`负责持久化、归属、CAS、幂等、上下文冻结、答案隔离和历史投影；不凭模型输出自动授权或写掌握度。冻结迁移0016/0017仅升级合成库；`verify_domain_upgrade.py`及迁移测试更新当前head/新增可空列预期，新增合成升级恢复验证脚本。仅新增并精确锁定六项CodeMirror模块，旧依赖版本未变。相关产品/架构/领域/API/计划/README同步。合并基线240文件（原236项+快照前新建4项任务文件），逐文件SHA、原差异和合成一致性备份在`data/control/v032-merged-20261024/`；新增和改动清单见`final-protection.json`。原工作树源码/依赖/dist/正式库与启动器未改，不提交/推送。

3. **测试结果**：以下为本轮实际证据，日志、退出码和命令都在上述control目录。不同集合有交叠，不加总为独立用例数。

   | 检查及命令（均在新工作树/隔离数据） | 实际结果和证明边界 |
   | --- | --- |
   | `run_checks.py backend-final`：通过新venv上下文运行`pytest -q -m "not integration" --basetemp …/backend-final` | exit0，**384 passed /195.43s**。初轮375通过5失败来自旧迁移head/列假定，保留原日志；修正验证责任后55项迁移回归和全量通过。不是付费模型/原生执行集成证据。 |
   | 规划最终窄改后`pytest tests/test_learning_planning.py tests/test_v032_history.py tests/test_runtime_handlers.py -q` | exit0，**37 passed /16.91s**；冻结已保存讨论、排除后续消息/未发送草稿、生命周期与历史来源。原97项owner回归早于最后窄改，不冒充最终全量。 |
   | `run_checks.py ruff-final`：`ruff check src tests migrations`；`run_checks.py build-final`：`npm run build -- --outDir ../data/control/v032-merged-20261024/frontend-candidate` | 均exit0；构建含TypeScript检查，没有覆盖正在使用的dist。保留主JS907.41kB、超过500kB警告。初构建子进程0但外层打印GBK报错，已保留并修正输出编码后再次exit0。 |
   | 地图纯布局测试、各owner职责浏览器组、原Work18项 | 布局5通过；V1新增9、地图/规划4、规划边界/历史5、V4原2等组通过，具体日志保留。真实SQLite/API与浏览器；模拟模型仅证明供应商适配边界。 |
   | `run_checks.py browser-verified`：职责组合44项；3个失败原样单独复现 | **41通过3失败，exit1**；Vite到隔离API出现ETIMEDOUT。未改代码/断言/超时单独复跑3项**3通过 /20.9s，exit0**。宿主连接异常根因未确定，不能写原44项一次全绿。更早旧导航测试10个失败的中止记录也保留；已按新可见入口适配并复验。 |
   | `run_checks.py browser-ai-green v032-practice-workspace.spec.ts --grep "AI collaboration"` | exit0，**1通过 /26.0s**；真实选中片段→解释→diff→拒绝→重新建议→接受→刷新→interactive_review→刷新恢复，4个真实Worker Run，仅外部Gateway MockTransport。第一次测试定位器错误（有diff却未找到）修正为相对定位，生产代码未为绿色修改，失败保留。 |
   | `run_checks.py browser-fixture-green f2-node-practice.spec.ts v032-practice-workspace.spec.ts` | exit0，**6通过 /37.7s**；兼容旧文本生成/点评/刷新、无效深链、迟到ACK保护，以及新三种交互/CAS/AI协作。初轮5通过1失败因旧测试寻找已收起的节点控件；改走目标笔记抽屉和显式旧API默认模式，保留原笔记/点评/刷新/归属断言后通过。 |
   | `verify_v032_upgrade.py --source …/synthetic-before.db --destination …/upgraded-verified-v2.db --synthetic` | exit0；0015→0017，原55表22行逐旧列保持，quick_check/外键、恢复、可弃副本降级重升通过，源备份未变。初次脚本模块路径失败保留；正式历史未复制，此结果不能证明正式资产迁移。 |
   | `node data/control/v032-merged-20261024/app-review.cjs` | exit0；真实5182/18832中5节点地图、节点Tutor、练习编辑与布局、具体候选恢复、非代码选择可用。实际B站公开课程BV1et411b73Z第1/2集，播放时间均超过2秒、paused=false、readyState4、error=null，均观察到全屏；外部控制头0、页面异常/API错误/禁止写入0。首次未滚动显示播放器控制条的探测超时保留，未伪称播放通过。截图`review-map.png/review-node-practice.png/review-planning.png/review-video-*.png`。文档跨域加载受站点策略限制，外部出口保持。 |
   | `python -B …/final_audit.py` | exit0；原236源码、77保护文件（含原dist/凭据/index/venv配置）、55非心跳表及Schema不变；正式同一实例。两工作树0暂存，交叉凭据401。合成head0017、quick_check ok、外键违规0，message/execution_run/run_event/usage_record/approval均0；Worker alive，无模型密钥/probe/执行。测试用模拟运行独立保存在各测试库，不伪造到验收库。 |

4. **用户验收指南**：当前服务已经运行，无需安装或启动正式版本。打开新目录[私有验收入口](../data/control/open-v032-review.html)（前端5182、API18832），不要用旧8000判断本次效果。页面预置两个明确标为“合成验收”的项目，未复制个人历史。

   - 进入“C++ 入门 · 0.3.2 合成验收”的学习Space，能力地图应看到5个节点和真实包含/前置关系，可缩放、拖动、全览、切列表，选择节点查看目标；无关系节点不画假线。
   - 双击“读懂并修改 hello.cpp”进入节点：上级页签和大标题收起，右侧Tutor可见；“目标与笔记”按需打开。拖动分隔条或聚焦后按方向键，切换左右/上下、独占/还原，预期不丢草稿、不重建讨论。
   - “资料 / 视频”选择公开课程第1/2集，点击播放或全屏；若当前网络或站点阻止，使用“外部浏览器打开”。链接和选择会保存，跨域视频进度不会自动同步，不支持登录课程或完整浏览器。
   - “动手练习”打开“预测、排错、修改：让程序输出6”，依次选择预测、勾选步骤、修改hello.cpp，可切“思考记录.txt”、撤销/重做，检查当前步骤并刷新验证恢复；结果注明规则检查，未编译运行。Python创建表单不再常驻，保留显式测试工具入口。
   - 返回地图进入“路线共创”，已有未确认的手工候选；改目标/节点/关系、保存为新候选、刷新、对比。确认前active地图不变；明确确认后新地图启用，旧版本和历史仍可读。讨论/生成/提示/建议/点评按钮接真实Run，但本开发实例没有模型密钥，本轮没有替你配置或消费；真实教学质量和两轮真实AI打磨未验证。可以先验手工交互；不要把空对话误作失去正式聊天记录。
   - 切换“学习方法 · 0.3.2 合成验收”，看到非编程的选择/步骤练习，无默认Python编辑表单。检查独立Learning/Work入口、Work原工具及历史中心列表/详情/来源定位。验收库没有个人历史；completed/paused/redacted以及规划/练习Run精确恢复由隔离回归证明，真实历史副本未授权。
   - 预期：切布局不跳走，成功通知收起后仍可找Run，失败/审批/待审阅不消失。若出现白屏、练习未保存、旧候选覆盖新输入、来源错位或视频失败，反馈**端口/项目/入口、操作步骤、可见错误和截图**即可；不要发送私有入口HTML正文或凭据。

   若服务已退出：先确认18832/5182没有未知进程。在新建的专用PowerShell终端中进入`E:\learning-work-v032`，仅为该终端设置`LEARNING_OS_DATA_DIR=E:\learning-work-v032\data`、`LEARNING_OS_PORT=18832`、`LEARNING_OS_GATEWAY_URL=http://127.0.0.1:18832/api/v1/gateway`、`LEARNING_OS_API_ORIGIN=http://127.0.0.1:18832`；保持无继承模型密钥、无.env，运行既有`.\scripts\start.ps1 -NoBrowser -Detached`。在同一环境的web目录运行`npm run dev -- --port 5182 --strictPort`，再打开私有入口。不要运行setup、自动迁移或默认8000命令；原实例不属于停止范围。

5. **已知问题**：组合测试的3个ETIMEDOUT独立复跑通过，原因仍未知；保留完整失败，不能声称所有浏览器一次通过。构建主chunk907.41kB警告不阻断本地验收。真实模型的教学质量、真实两轮路线/出题/协作、付费费用及原生沙箱/Python/C++执行未验证；本轮没有新增C++执行器。公开视频本轮两集实测成功，不保证未来站点、登录课程或所有资源可内嵌。正式历史副本/资产迁移及正式切换未验证、未授权。人工产品验收尚未发生；已知技术证据未见阻断合成界面验收的问题。

6. **风险与回退**：没有已验收稳定提交；两工作树均保留混合未提交修改、同源HEAD`4a6b7aa`、无暂存/提交/推送。原目录和正式8000仍可用，本次开发数据独立，退出新页面只停止所属18832/Worker，不应停止原8000。撤回代码须按本批before.json/source-before和精确diff逐项核对，保留其他改动，不给整仓reset/clean或旧库覆盖命令。新合成库head0017不能直接搭配旧0015源码运行；如需恢复，先保存验收期间新增的状态/数据/费用，再决定修复或在独立目录恢复合成备份。迁移降级演练只对可弃副本，不意味着可自动降级有新数据的开发/正式库。开发实例私有入口与凭据留control、未进入普通源码/报告；不对外发布。

7. **当前状态**：V1–V5已合并实施并完成上述技术验证，**WAITING_FOR_USER_ACCEPTANCE**。到此停止，等待统一体验反馈；不自动执行V6正式迁移/切换、真实模型调用、探针/执行、正式历史复制或Git提交/推送。用户实际验收与下一步授权分别记录。


## v0.3.2 V0隔离基线交付（2026-10-24；WAITING_FOR_USER_ACCEPTANCE）

1. **本批次完成内容**：用户明确“开始吧，先把v0做了”，本批仅执行[v0.3.2计划V0](superpowers/plans/2026-10-23-v0.3.2-learning-workspace.md#v0保护基线分支与隔离运行环境)。已保护现有混合工作树，在`E:\learning-work-v032`建立`codex/v032-learning-workspace`，带入完整当前实现236项（186 tracked+50必要untracked，首次冻结3,460,385字节），逐项SHA256一致。新目录有独立CPython3.11.4 venv、锁定web依赖、全新合成库、API18832/Worker及Vite5182。合成主题“V0 合成验收 · C++”含两个Space、一个手工确认的合成节点和一个空节点Session及关联元数据。新UI/地图可视化/视频/路线共创/交互练习尚未实施，V1–V6无开工授权。
2. **修改范围**：原目录只更新本记录、DEVELOPMENT_PLAN和v0.3.2活动计划3份文档，并精确同步到新工作树；233项非本批文档源文件相对开工前保持。原Git仍为`feat/v03-domain-upgrade`、HEAD`4a6b7aabf445f94916a751edcb9a23d2f32a8fc4`，原61项tracked修改/53项untracked的路径状态及index不变，新目录同一HEAD、61项tracked修改/50项必要untracked。两处均0暂存，无提交/推送。独立嵌套仓库、原data/凭据/个人output/旧dist/旧依赖未复制；没有产品、接口、数据库结构或启动器源码改动。证据保存于原`data/control/v032-v0-20261024/`并镜像到新`data/control/v032-v0/`，不含正式正文或控制凭据明文；新实例自行生成的启动HTML留在私有control目录。
3. **本轮测试结果**：以下均为本轮实际执行结果，命令/退出码摘要保存在`test-summary.json`，具体日志/JSON及截图同目录。既有业务源码未改，本批复用因果相关回归和实际运行检查，不新增镜像测试。

   | 检查/实际命令 | 结果与边界 |
   | --- | --- |
   | 新backend：`uv sync --locked --python C:\Users\g\AppData\Local\Programs\Python\Python311\python.exe --cache-dir D:\pip_tmp\learning-os-uv` | exit0；新venv来自既有3.11.4，fastapi/sqlalchemy/uvicorn/pydantic_settings模块均位于新目录，uv.lock哈希不变。 |
   | 新web：`npm ci --cache D:\pip_tmp\learning-os-npm` | exit0，194 packages；package-lock.json哈希不变，没有新包或升级。 |
   | 新backend：通过基础Python与新venv启动合同执行`pytest -q tests/test_schema_startup.py tests/test_python_launch.py --basetemp E:\learning-work-v032\.task-temp\v0\pytest-basetemp` | exit0，7 passed in3.71s；覆盖旧库拒绝自动升级、空库初始化及真实Windows服务子解释器/失败关闭，仅在隔离测试目录写入。 |
   | 新web：`node .\node_modules\typescript\bin\tsc --noEmit --incremental false` | exit0，无诊断；未构建/复制dist，不能据此称完整构建或全量业务回归通过。 |
   | 已有`scripts/start.ps1 -NoBrowser -Detached`，独立进程变量；Vite现有入口，host127.0.0.1/port5182/strictPort | exit0；数据/18832网关/Vite代理一致，Worker alive、pending0；新旧实例不同，无控制头/旧凭据访问新实例/新凭据访问旧实例均401。子进程清除继承模型密钥和代理，没有改全局环境。 |
   | Chromium1223实际页面烟测（`v0_browser.cjs`，通过新5182和真实18832） | exit0，6项：独立Learning、独立Work、项目列表、合成地图、节点与Tutor输入、项目Work；无pageerror/API错误。仅创建空合成节点Session及association/context_snapshot/retention等关联数据，未发送对话/生成/运行；message/execution_run/run_event/usage_record/approval全部0。 |
   | `v0_verify.py verify`逐项文件/Git/Schema/逻辑表指纹/健康核对 | exit0；236项源/新目录一致，原233项源及77项dist/index/控制/venv保护哈希未变；正式Schema和55张非runtime_state表一致，原8000同一实例/Worker仍在线。新库head0015、quick_check ok、外键违规0，无模型密钥/DPAPI/probe，三项执行开关false。 |

   首次使用原venv直接执行复制器出现目标`.env.example`的PermissionError；核对目标ACL和基础Python写入打开正常，未修改权限。改由已核验3.11.4基础解释器执行同一标准库复制器后236项全部核验通过；原因未定位为产品代码缺陷，失败/恢复记录保留于`copy-first-attempt.json`。安装/测试/启动未失败，未借故修改原环境。独立只读复核未见V0阻断；类型检查空日志的退出码补入实际命令记录，没有为复核重跑检查。
4. **用户验收指南**：当前新实例已启动，无需先启动正式应用。用浏览器打开`E:\learning-work-v032\data\control\open-learning-os-5182.html`（不要复制其中令牌或使用正式8000的凭据），确认地址端口5182；该文件只用于本机授权跳转。左侧选择“V0 合成验收 · C++”→“学习”，应见现有地图列表及“认识 C++ 程序入口（合成节点）”；进入节点，目标、导师输入与返回能力地图可达。切到“工作”Space，应见原Work主工作区/新建主会话；全局Learning、Work、项目入口仍可访问。此轮只验收环境，页面外观仍是原版本；不要以此验收V1功能，也不需要点发送/生成/探针/代码运行。另打开原桌面入口或原8000窗口，应仍见原个人项目/历史。若出现401、无法连接、个人历史出现在合成库、端口跑到8000或空白报错，请反馈端口、页面步骤与错误文案，勿发送私有HTML/令牌。阅读本节及活动计划V0勾选项即可核对保护与授权边界。
5. **已知问题与未验证**：V0没有实现用户反馈的新交互，旧布局/常驻页签/地图列表仍可见，待V1及以后另行开工；不是本批回归。新库只有合成内容，没有迁移个人历史；没有配置模型密钥，真实模型/视频/新编辑器/代码执行未验证。执行门禁保持关闭，未重新探针。API18832根路径没有SPA（新dist未生成），用户页面应走5182私有入口。未跑全量pytest/Playwright套件或生产构建，不声称发布可用或用户验收通过。首次复制PermissionError已在最终逐项校验中排除来源缺失；未发现V0交付阻断。
6. **风险与回退**：原保护基线`source-before.json`、`tracked-diff-before.patch`、`documentation-baseline/`及冻结源文件`export/`均保留；这是保护快照，不是已验收稳定提交。新工作树与原仓库共享Git对象/refs，但独立index、源码目录、依赖、data、凭据和端口；避免两处重复处理同一未验收改动。若暂不用新环境，先在5182页面点“退出 Learning OS”关闭它自己的18832 API/Worker，再按`data/control/v032-v0/vite-process.json`记录的PID与创建时间核对后关闭Vite；该页面退出不负责独立Vite。保留新工作目录和合成数据，不递归删除、不整仓reset、不用任何旧库覆盖正式增量。不动原8000进程、桌面快捷方式和正式data。文档如需调整只对照3份前态撤销本批精确差异；无需数据库回滚，本批只在全新开发库初始化现有0015。若服务已停止，后续重启必须显式使用V0计划的18832/5182、数据目录、代理设置及去除继承密钥的子进程环境，不能在新目录用默认8000启动来替代。
7. **当前状态**：V0技术执行、隔离运行和限定检查完成，`WAITING_FOR_USER_ACCEPTANCE`。停止；本批人工验收与V1开工均未记录。用户仅确认V0通过时才可建立明确来源的开发检查点，不自动进入V1；旧v0.3.1各批待验收状态保持。

## v0.3.2 执行计划文档交付（2026-10-23；WAITING_FOR_USER_ACCEPTANCE）

1. **本批次完成内容**：用户确认grilling五项推荐并要求写具体执行文档。新增`docs/superpowers/plans/2026-10-23-v0.3.2-learning-workspace.md`，写明确认/未授权边界、当前实现、工作流前后变化、唯一责任、分支/环境保护、路线/练习持久化与请求合同、V0–V6分批任务、测试/用户验收、费用上限、迁移/回退和需求覆盖。产品方向确认不等于整份实施方案或正式切换获批。
2. **修改范围**：新计划1份，DEVELOPMENT_PLAN和本记录同步入口/状态，v0.3.1活动计划§16增加来源冻结/指向新计划，共4份文档；新计划是v0.3.2唯一活动批次真源，既有PRODUCT/UX/领域/API合同在具体实施获批后同步，未把未来能力写成当前实现。3份原文档及Git状态已保存于`data/control/v032-planning-20261023/`。
3. **本轮实际检查**：读取真实源码/脚本/数据库模型与锁文件，核对启动器要求新工作树自己的CPython3.11.4 venv、现有草稿类型限制、图版本目标缺口及Attempt来源约束；据此修订计划，不照搬“共用旧venv/随意存JSON/无Run的Attempt”。官方B站外链播放器和MDN嵌入/全屏/站点限制已查阅；CodeMirror直连文档返回403，改查同域官方指南/参考搜索索引，未安装或验证本机构建。纯文档采用路径/相对链接、需求覆盖、占位与状态扫描、精确差异和213项源码/配置/index哈希核对，实际退出码与计数保存到本批`documentation-verification.json`；不能据此宣布业务、视频或新编辑器已通过。未运行pytest/Playwright/build、模型/探针、服务启动或迁移。
4. **用户审阅指南**：先读新计划第0节的重要限制、第1节确认记录、第3节页面/工作流、第5节批次和第8节整条验收脚本。重点确认公开文档/B站公开视频边界、无新增C++内置执行器、独立Learning/Work旧入口保护、逐批停止，以及下一拟授权仅V0。无需启动应用或操作正式数据；反馈文档章节和希望修改的产品后果即可。
5. **已知问题与未验证**：执行计划尚未获审阅通过，全部新功能仍未实施；真实视频可播放/分集/全屏、CodeMirror本机构建、规划/交互迁移、模型教学质量、全链恢复与真实执行均未由本轮验证。历史v0.3.1待验收/宿主异常及沙箱门禁不变；未把缺口掩盖为已支持，也没有开始旧源码/历史目录清理。
6. **风险与回退**：本轮只改文档，原代码/正式库/dist/服务与Git暂存保持；回退只对照本批原文档基线撤销精确差异，保留其余脏改。新增计划如需退出，先移至用户可检查的归拢位置，不默认删除。将来V0需精确带入当前未提交实现；V3/V4迁移仅隔离环境，V5副本/费用验证及V6正式切换各有明确授权边界。没有建立已验收稳定检查点、分支或提交。
7. **当前状态**：执行文档已编写供审阅，`WAITING_FOR_USER_ACCEPTANCE`；计划本身`PLAN_REVIEW_PENDING`，V0开工授权尚未记录。停止，不创建分支/worktree、不执行任何实现批次。用户只确认文档时不自动开始V0。

## 学习地图、路线修改与轮次条补充反馈（2026-10-23；方案待确认）

- **用户反馈**：缺少真正可视化地图总览；轮次条按参考图改为紧凑短刻度；制定路线应可多轮打磨，生成后应有修改方案入口。本次作为前一轮练习/通知反馈的补充，不补写任何旧批验收通过。
- **源码核对**：地图在`DomainWorkspace.tsx`仅通过`activeVersion.nodes.map`呈现capability-list，未用已有GraphEdge画关系；候选页只显示节点及确认/拒绝。后端`learning/router.py`已有候选提交、版本确认/拒绝、contains/prerequisite边与DAG校验，`domainApi.candidate`目前仅供Space创建流程使用；不能把后台有接口称为用户已有编辑功能。生成接口可绑定Session，仍缺少前端路线共创界面及指定草案继续修订的明确合同，不能称为已实现多轮打磨。轮次条`styles.css`使用ticks的flex:1/space-between及item的flex:1 1 0，导致少量刻度被拉满容器；现有稳定消息ID跳转和长对话分组逻辑应保留。
- **本轮实际修改/边界**：仅更新DEVELOPMENT_PLAN、本记录与活动计划§16，保存3份前态到`data/control/v031-learning-experience-design-20261023/map-timeline-feedback/`。未改业务源码、正式数据、前端dist或运行服务，未重新出图/出路线、调用供应商、执行模型/探针/迁移或跑业务测试。计划重排为A界面与地图总览、B路线共创与修改、C交互练习（原B）；这是未批准方案修订，不是扩大既有授权。
- **预期及停止**：A以页面证据核对紧凑刻度、关系图全览及旧节点路径，B验证讨论/修改/对比/明确确认后的新版本与旧历史保护，C另验实际练习交互。现有问题尚未修复，设计和首批范围待用户确认。

## 用户实际体验反馈与设计核对（2026-10-23；方案待确认）

- **实际反馈**：用户提供三张页面截图，指出成功运行条仍占顶部、C++节点练习退化为长篇书面提交、手工Python入口仍常驻。用户明确选择“AI生成多样可操作练习”与“代码/文件为中心的AI协作工作区”结合。原F2测试记录继续只证明当时的文本评阅合同，不代表这一产品预期已实现或验收通过；F3及其他批次验收状态不据此补写。
- **本轮只读源码证据**：`App.tsx`的watchedRuns保留最多8项终态并全部在content之前渲染；`RunStatus.tsx`始终渲染摘要，无成功自动收起或通知关闭逻辑。`DomainWorkspace.tsx`的所有无coding_config题型共用“你的回答”textarea；`practice_handlers.GeneratedQuestion`仅含type/title/instructions/difficulty，Gateway出题规则明确要求文本提交；`create_review_attempt`也只接受非空submission.text。`LearningNode.tsx`与练习页均无条件提供手工Python创建入口。该因果链与截图一致，未调用模型重新出题。
- **变更与验证边界**：只更新DEVELOPMENT_PLAN、本记录及活动计划§16设计草案；保存这3份原文档基线于`data/control/v031-learning-experience-design-20261023/`。Git核对为61项修改、52项未跟踪、0暂存；未改业务源码、数据库、正式dist，未执行测试/构建、供应商调用、探针、重启或迁移。后续文件/链接/精确差异检查只证明本轮文档，不证明问题已修复。
- **当前状态**：产品方向已确认，设计与首批实施范围待确认；通知与练习问题尚未修复。不继续文件清理、不退役旧源码、不把方向选择扩成全部开发授权。

## 文件整理C1首批归拢（2026-10-23；WAITING_FOR_USER_ACCEPTANCE）

1. **本批次完成内容**：用户在完整文件梳理报告和精确11项范围问题中选择“执行首批归拢（推荐）”。已将11个ignored位置（10个目录、1个文件）按原相对层级移至`data/control/待手动删除_项目整理_20261023/`：883个原有文件、234,510,113字节，含226个测试数据库。0直接删除，磁盘空间尚未释放。目标另附`说明.txt`和`原路径清单.json`两个辅助文件，故目标共885个文件；这些数字不包含审计目录。前次三项修复及旧批产品验收仍待用户。
2. **修改范围**：仅移动批准清单内的`.task-temp/audit-fixes-20261023-{backend,browser,build}`、`backend/.pytest-sandbox-network`、`.pytest_cache`、`.ruff_cache`、`pytest-of-u1-{green,red,regression}`、`backend/tests/__pycache__`和`web/tsconfig.tsbuildinfo`，并同步本记录、DEVELOPMENT_PLAN及活动计划§15。此前审计已对README和旧审查工单作事实注记，原文档基线保留。完整11项映射、逐文件SHA256、预检、即时移动日志与验证结果位于`data/control/file-hygiene-audit-20261023/`；没有业务源码、Schema、依赖、正式库、备份、恢复资产或运行资源改动。
3. **本轮实际验证**：在项目根执行`backend/.venv/Scripts/python.exe -B data/control/file-hygiene-audit-20261023/c1_verify.py preflight`，exit0；检查全部绝对路径/同卷/目标不存在/无重解析点，11项均ignored且tracked=0，883个文件大小及SHA256吻合，无可识别的pytest/Playwright/Vite进程。`c1_relocate.ps1`按LiteralPath逐项移动，日志11项MOVED；其外层命令将未设置的LASTEXITCODE误判为非0并exit1，未发生移动失败，也未重复移动。随后独立`c1_verify.py verify` exit0：11个原位置退出、全部883文件大小/哈希匹配；213个源码/配置/Git index和75个静态资源/控制文件哈希未变，移动期间Git状态一致（61项修改、52项未跟踪、0暂存）。正式库以mode=ro、query_only和显式只读一致性事务获取前后指纹：Schema及55张非runtime_state表的13,787行一致，quick_check=ok、外键违规0；仅runtime_state心跳变化。前后健康HTTP200、同一正式实例、managed=true、closing=false、pending_runs=0。未跑pytest/build来重新制造缓存，未调用模型、探针或业务清理器；本轮文件证据不证明业务全量回归或真实执行能力。
4. **用户验收指南**：打开上述待手动删除目录，核对说明、原路径清单和保留的backend/.task-temp/web层级；空的`.pytest-sandbox-network`目录也应存在。完整可读报告为`data/control/file-hygiene-audit-20261023/文件梳理报告_20261023.md`。正式服务保持运行，可刷新已有授权页面（或沿原桌面入口打开），只读查看Learning、Work及已有历史；预期入口和历史可正常打开，不要求生成练习、提交任务或删除业务记录。若页面打不开、历史缺失或清单数量不符，反馈入口、操作和可见提示，保留归拢目录，不要提供凭据或私有正文。
5. **已知问题与未验证边界**：含重解析点的另外11个候选目录全部保留；混有恢复/验收证据的历史data/control大目录尚未逐子树审定。旧Materials/Work/Memory退役仅为C2建议，未实施。人工页面体验与回迁实际执行未验证；尚不能宣称全项目无效文件已清完或业务健壮性已由本批证明。旧沙箱门禁和前次宿主异常未由本批改变。
6. **风险与回退**：测试或构建可重新生成原缓存位置；需要恢复时仅按`原路径清单.json`逐项移回，原位置已有新内容须先保留、比对，不覆盖。逐文件证据、移动日志和验证结果保存在归拢目录之外，用户手动删除归拢目录后仍可阅读审计事实，但被删夹具将不能靠清单恢复。没有数据库变更，不需旧库覆盖或Git reset；没有建立已验收稳定检查点，不stage/commit/push。最终删除由用户手动执行。
7. **当前状态**：授权C1已实施并通过文件/运行/数据保护验证，`WAITING_FOR_USER_ACCEPTANCE`。停止等待用户检查；不自动执行C2、扩展历史文件整理或补写此前产品验收通过。

## 现状审查三项修复交付（2026-10-23；WAITING_FOR_USER_ACCEPTANCE）

1. **本批次完成内容**：用户在三项P2审查及限定修复批建议后回复“OK开始吧”。节点Tutor自动保存ACK只确认已提交文本，保留后来编辑的dirty，并拒绝把旧Session的响应写入当前状态；程序内退出复用节点已有leave guard。独立复核发现重叠保存会被单个boolean提前解除阻止，新增因果失败门后改用未完成请求计数，全部请求返回前继续阻止退出。练习Attempt列表逐条验证来源，只过滤`CONTENT_LIFECYCLE_CLOSED`条目；合法答案/点评完整保留，全隐藏为200空列表，归属/结构错误仍拒绝。未据此宣布产品验收通过。
2. **修改范围**：业务owner仅`web/src/LearningNode.tsx`、`web/src/DomainWorkspace.tsx`、`backend/src/practices/router.py`；测试为`web/tests/contextual-learning.spec.ts`、`backend/tests/test_node_practice.py`；同步API_CONTRACT、DEVELOPMENT_PLAN、本记录及v0.3.1活动计划§14，共9个责任文件。没有Schema/迁移、依赖、启动器、沙箱、全局设置或三栏布局改动。Git现有混合工作树、嵌套仓库与个人材料保留，未stage/commit/push。
3. **本轮实际验证**：
   - 后端在`backend`运行`.\.venv\Scripts\python.exe -m pytest -q tests/test_node_practice.py -k 'attempt_history or review_rejects_hidden_source or forged_run_link' --basetemp <本批.task-temp>/red`：RED为3 failed/3 passed/13 deselected，exit1，失败均是原列表410。修复后同一筛选为6 passed/13 deselected，exit0。随后`tests/test_node_practice.py tests/test_f3_session_lifecycle.py tests/test_lifecycle.py tests/test_history_api.py`合并回归115 passed/58.99秒，exit0；覆盖混合来源、独立Assessment来源隐藏、全隐藏不泄露、历史记录保留、跨Project/Space与伪造Run仍404。旧单条隐藏用例的410改为200[]源于本批明确列表合同，其“来源隐藏后模型不调用”断言保留。
   - 浏览器新增旧ACK和保存失败退出两项先RED（2 failed/exit1），最小修复后2 passed/18.7秒/exit0。独立复核追加的重叠保存用例先RED（1 failed/exit1，仍有首请求未ACK时错误弹出放弃确认），计数修复后通过。最终源码的职责分组：`contextual-learning.spec.ts f2-node-practice.spec.ts f3-lifecycle.spec.ts`为21 passed/1.3m，`work-layout.spec.ts`为18 passed/1.3m，`desktop-lifecycle.spec.ts`为11 passed/33.9秒，均exit0；50个不同相关用例，单worker、不自动retry。所有模型/停机替换仅在测试外部边界，真实隔离API/SQLite/前端保留，没有真实模型、原生任务或正式停机调用。
   - 中间失败完整保留：初轮49项为48 passed/1 failed，原因是本批选用.task-temp路径，而既有F2模型夹具强制要求data/control下的命名隔离目录；只纠正调用进程的`LEARNING_OS_TEST_TEMP`，未改夹具断言。一次最终定向组合为2 passed/1 failed，Playwright工作进程异常退出code=3221226505，未形成业务断言失败；原因未证实。随后50项组合前9项通过后Vite5174停止监听，余41项失败，组合exit1；不计作全绿。检查Windows应用错误日志未得到可用原因；当时可用内存约2729MB，此数不证明故障原因。之后按上述21/18/11职责分组完成，未修改生产环境、测试断言或依赖。失败日志和trace保留，不能声称宿主稳定性已修好。
   - `python -B -m ruff check --no-cache src tests migrations`、`node ./node_modules/typescript/bin/tsc --noEmit --incremental false`均exit0；`npm run build -- --outDir ../data/control/v031-audit-fixes-20261023/frontend-candidate`含tsc-b，exit0，JS为`index-CcFepEu_.js`845.71kB/gzip254.45kB，保留既有>500kB chunk提示。默认Git配置`git diff --check` exit0，LF/CRLF提醒保留。独立静态复核最终无重要未解决代码问题；测试末尾追加等待本地已保存文案，避免服务器已写入而浏览器未收到ACK时过早退出。
4. **用户验收指南**：本批未启动正式服务。沿原桌面入口，或项目根执行`.\scripts\start.ps1`，打开并刷新`http://127.0.0.1:8000`。Projects→Learning Space→已确认地图→节点讨论，连续编辑草稿，等待保存后刷新，应恢复最终文本；节点原消息/笔记与学习状态不变。未保存退出提示时先取消，应保留当前输入；明确确认后才进入原退出流程；保存/发送中不应放行退出。若需手测保存失败，可用一次性测试会话，不用重要草稿。练习历史过滤的隐藏/混合来源已由隔离API测试证明；若要手测正文隐藏，仅用一次性会话，隐藏正文不可页面恢复，其他会话合法提交应继续可读。确认Learning/Work独立入口与Work主辅三栏仍可访问。反馈页面入口、步骤和可见提示即可，不提供密钥或私有正文。
5. **已知问题与未验证**：本批三项的因果失败门及相关回归已通过；测试宿主异常退出和Vite停止原因仍未知，不能据分组通过宣布环境稳定。当前正式服务未启动，未做新构建的正式HTTP/浏览器smoke；真实供应商、Python/Codex执行与Apply未验证，也未重跑过期沙箱探针。旧计划入口滞后、大bundle等既有事项未扩入本批。所有旧批产品验收状态保持。
6. **风险、保护与回退**：`data/control/v031-audit-fixes-20261023/baseline/`保存9个责任文件及Git状态，属于保护快照而非已验收检查点。正式SQLite及关联WAL/SHM、AGENTS、启动/服务脚本、沙箱、依赖锁、Git index等本机实际存在的10个保护文件哈希在同步前后均一致，没有正式数据或费用变化。8000无监听时保存旧`web/dist`71文件并核对备份哈希，再叠加同步候选62文件、原子切换生成入口；62项全部匹配且旧资源路径全部保留，未手改生成代码或删除资源。回退只能按基线撤销本批精确差异，并按`pre-sync-dist/`恢复旧资源；保留其他脏改和后续业务/费用，不整仓reset、不覆盖数据库。证据与清单均在本批私有控制目录。
7. **当前状态**：三项修复、相关技术验证与本机静态资源同步完成，`WAITING_FOR_USER_ACCEPTANCE`。正式API/Worker保持未启动；下一次沿原启动器启动才加载新后端并提供新静态入口。没有产品验收完成、Git稳定检查点、推送或发布，不进入下一批次。

## v0.3.1 修复批 F2/F3 合并交付（2026-10-18—19；WAITING_FOR_USER_ACCEPTANCE）

1. **完成内容与审查结论**：F1已校正Space内容边界/节点历史路径，仍待产品验收。本批完成F2按已确认节点版本目标生成coding/quiz/writing题目、文本回答与逐次AI点评；取消普通节点默认Python，旧Python unittest仍是显式执行能力。F3接通Project/Space管理及Session改名、归档、恢复、正文隐藏；并修复普通chat回答快照永久阻止归档和Task→Proposal来源Session活动Run漏检。S5并非全部现成：Project/Space impact/状态接口原已存在，Session可恢复归档及其UI此前缺失，本批新增，不将其补写为旧批已验收。
2. **修改范围**：主要责任为practices、runtime/practice_handlers、context、Gateway用途登记、learning证据校验；lifecycle/access/graph/sessions、sessions/router与content_sharing委派；前端DomainWorkspace/LearningNode/NodePractice、App/HistoryCenter/LifecycleManagement、navigation与共享API/类型/Run标签。具体文件及内容哈希在`data/control/v031-f23-20261018/batch-file-manifest.json`；同步产品/UX/架构/领域/API/活动计划。本批无新表或迁移，AGENTS、既有启动器、沙箱实现、共享样式与依赖锁定文件哈希均与本批基线一致，未改三栏设计。清单按本批基线精确重算，保留原有未提交修改。
3. **技术验证**：后端全量`BASE -m pytest -q --basetemp ../.task-temp/f23/full-final` **344 passed / 164.24秒 / exit0**；BASE为固定项目基础解释器且进程内`__PYVENV_LAUNCHER__`指向现有venv。Ruff `backend/src backend/tests backend/migrations`通过。初次使用venv redirector及data/control下pytest夹具时330 passed/5 failed；四项为私有目录被沙箱正确拒绝，一项为解释器Job上下文拒绝，调整测试宿主/任务临时目录后相关44 passed；未放宽安全断言。随后一次全量341 passed/1 failed（Session GET新增只读生命周期字段，create响应未投影），统一session_value后上述344全绿。F2 15个后端新用例、F3归档恢复/间接来源/自动回答例外及其负向、历史redacted元数据因果测试均包含其中。

   前端最终`npm run build -- --outDir ../data/control/v031-f23-20261018/frontend-dist-final`含typecheck退出0，342 modules，JS `index-BcykAJad.js` 845.54kB（gzip254.34kB）；保留已有>500kB chunk非阻断提示。最终分组Playwright通过学习/F2/F3 **18 passed / 1.0m**、F1/U1导航 **17 passed / 50.3秒**、Work/历史/运行/既有工作流 **56 passed / 2.8m**。最后修正文案“代码测试暂不可用；文本AI点评不受影响”，相应F2及Python沙箱门禁补验 **5 passed / 19秒**（含3项F2重复，合计93个不同相关用例）。补验首次在page.reload发生ERR_CONNECTION_RESET，1 failed/4未运行；独立重跑上述5项通过，未修改业务来掩盖连接异常。此前85项组合80 passed/5 failed，定位后修复Session草稿被清、地址互斥及旧入口断言；随后27项组合21 passed/6 failed，其中两个导航时序问题已修，其余后半段出现Vite5174连接拒绝，不能计为全绿。后续采用独立隔离分组复验，不掩盖环境异常。新增ACK晚到后编辑与AI点评后笔记保留均先RED后GREEN；所有模型模拟仅替换供应商HTTP边界，真实API/SQLite/Gateway/Worker保留，不据此宣称真实模型质量。
4. **人工验收入口**：本地8000前后端已同步并留运行；使用桌面Learning OS启动入口或刷新已有授权页面。可直接检查合成项目“v0.3.1 F2 合成验收（2026-10-19）”中的真实C++题目和点评，或自行使用当前节点。Learning→任一已确认能力地图→节点→“生成节点练习”→填写回答→“提交AI点评”，核对题目与节点目标、每轮提交/反馈、停止/失败反馈、刷新及返回原节点；原笔记和用户自评不得变化。Python项目可从明确手工测试入口及已有练习继续，原Session草稿/提交记录仍可访问。Projects卡片/结构→管理项目或管理Space，检查改名、影响预览、归档/恢复、标记删除及阻断说明；设置与用量→历史与运行记录→会话→管理会话，检查改名、归档、恢复仍暂停。删除会话正文不可页面恢复，只在明确一次性试验会话上验收；不要用重要历史做删除测试。检查两个Project/Space隔离、深链接刷新/返回、Work三栏与原Proposal/Task/Run/Artifact入口。失败反馈应包含入口/操作/可见提示，无需发送密钥或私有正文。
5. **已知问题与边界**：Project/Space只暴露deleted_pending标记删除及恢复，未接终态逻辑finalize或永久GC；Session正文隐藏后保留审计与索引，不开放正文恢复。通用AI点评不执行代码或验证本机环境，C++原生执行仍属backlog；教学质量需用户实际验收。当前runtime/status报告`sandbox_ready=false`、`execution_enabled=false`：保存的探针checked_at为`2026-10-16T08:01:50.620568+00:00`，已超过现有24小时有效期。本批没有重跑原生探针、没有重做沙箱或放宽门禁；Python测试/Codex执行的真实验收受此阻断，文本出题/AI点评不依赖沙箱且已真实通过。历史大数据性能、iframe任意站点兼容和真实Codex/Coder/Apply未由本批证明。既有折叠/资料/状态/时间轴继续保留，不重做或扩为v0.3.2。后续优先以本批实际使用反馈作为v0.3.2起点，范围另行确认。
6. **风险、保护与回退**：源码保护基线保存215文件及Git状态，混合脏工作树未stage/commit/reset。`pre-sync-20261019`在正式服务停止且无活动Run时一致性备份0015：56表/13,124行，备份/恢复副本逐表指纹一致、integrity ok、外键违规0；27关联文件及旧前端69文件均已保存/校验。无数据库结构改变；回退仅按基线撤销本批精确差异、保留已有脏改和新业务/费用，不整仓reset、不自动用旧库覆盖增量。真实供应商验证最多两次，使用合成Project/Space并保留唯一Usage账本，不自动重试。
7. **当前状态与停止点**：F2/F3技术实施、相关自动验证、本机同步及授权两次真实DeepSeek验证完成，`WAITING_FOR_USER_ACCEPTANCE`。没有据此宣布F1或本批用户产品验收通过，不提交或进入v0.3.2。真实Codex/Python执行因现有探针过期仍未验证，见第5项；该限制不被服务健康或模拟测试覆盖。

**正式同步与真实证据**：同步前确认正式服务已停止、无排队/活动/待验收Run，head与源码0015相同；候选62文件逐项哈希验证后叠加到web/dist，保留旧哈希资源。原启动器`.\scripts\start.ps1 -NoBrowser -Detached`恢复API/Worker，未改启动脚本/全局配置、未迁移。根页面引用`index-BcykAJad.js`，health/history/根页面/JS/CSS均HTTP200；管理实例ready，Worker在线。正式浏览器6项只读检查通过（Practice、真实反馈、刷新、Project管理、独立Work与通用Learning），没有业务写请求或页面异常；截图和`formal-browser-evidence.json`保存在本批控制目录。

合成Project/Space仅作授权验证并保留，未清理原用户数据；两次供应商请求分别node_practice_generate和practice_review均succeeded/settled，总input1802/output2403 tokens（合计4205）。ProviderConfig无价格日期/单价，cost=null表示未知，不是免费；唯一账本保留。逐次Attempt/Assessment、原节点目标快照及结果均可重开，AI评价未确认、无自动掌握更新；核对供应商输入不包含confirmed_memory。没有第三次模型请求或自动重试。证据`real-f2-evidence.json`、`post-sync-data-verification.json`、`test-summary.json`。正式同步/真实验证后54张受保护表的全部原记录保持逐行一致（排除本次合法更新的runtime_state与budget），integrity ok、外键违规0；1份答案/1条评价保留。原生探针不在本批重新执行。



## 桌面启动与程序退出（2026-10-14；WAITING_FOR_USER_ACCEPTANCE）

1. **本批次完成内容**：用户提出桌面一键启动、程序内退出，并在具体六项方案后回复“OK”，授权当前整批及正式服务短暂切换。桌面已安装 `C:\Users\g\Desktop\Learning OS 启动.cmd`；后台启动正式 8000，重复启动复用实例。左侧底部退出按钮保护未保存编辑、确认待停止任务，取消排队/执行 Run，关闭本应用 API/Worker/已登记执行子进程，保留历史、已完成/待验收成果和账务。服务停止后显示可关闭页面，重启访问原历史。附带修复旧自动保存响应清除较新编辑的竞态；无收费调用、Apply、迁移或全局设置改动。C 产品验收仍 pending，不由本次授权倒推通过。
2. **修改范围**：scripts/start.ps1、serve.py、新 start-desktop.ps1/install-desktop.ps1 负责启动；新 runtime/processes.py、lifecycle.py、api_service.py 及 main/router/worker/queue 负责认证、实例归属、取消和收尾；App.tsx/api.ts/DomainWorkspace.tsx 负责按钮、提醒和退出页面。新增后端 lifecycle 与前端 desktop-lifecycle 测试；同步 README、产品/UX/架构/API/开发计划、本记录和活动计划。Vite 在隔离 artifacts 构建后经绝对路径检查切换 web/dist，正式已加载 `index-KHgFtz0c.js`；未手改生成物，保护本批之前的脏工作树和未跟踪 learning work/。
3. **测试结果（均为本轮实际证据）**：
   - 缺失退出接口先 RED，实际 SPA fallback 返回 HTML 200，JSON 合同失败；实现后定向回归 39 passed。新增 Windows 短命父进程及 PID 快照复用用例后，lifecycle 9 passed。后端全量 `BASE -m pytest -q --basetemp backend/pytest-of-desktop-lifecycle-20261014-final --tb=short`：**280 passed，131.28 秒，退出 0**。BASE 为项目固定 CPython 3.11.4，进程内设置项目 venv launcher；TEMP/TMP 仅本批可写目录。Ruff `src tests migrations ../scripts/serve.py` 退出 0。
   - 后端第一次全量 12 failed/268 passed（临时目录子进程权限错误），第二次 4 failed/276 passed（夹具位于私有 control，原沙箱正确拒绝）；改为项目已忽略的 backend/pytest-of-* 专用夹具位置后，相关 64 passed，再全量 280 passed。没有削弱断言或放宽私有数据边界。
   - 前端退出/较新编辑保护先 RED/GREEN；初版全量 39 passed。真实正式退出发现健康请求每 2 秒被中止、重发，连续无法获得连接拒绝；延迟拒绝回归先 RED（10 秒无退出提示），改为单请求 8 秒、总检查期限 60 秒后 targeted 10 passed，并新增超时不冒充停止的负向用例。最终 `npm run test:e2e -- --workers=1 --max-failures=1 --trace=off --reporter=line`：**41 passed，2.0 分钟，退出 0**，日志 `data/control/desktop-lifecycle-20261014/browser-final.log`。中间一轮 2 passed/39 failed，Vite5174中途无监听；停止原因未证实，单独重跑全量通过，不归因为某个未证明的进程终止来源。
   - `npm run build -- --outDir artifacts/desktop-lifecycle-20261014-final`（含 tsc -b）退出 0；保留已有 >500 kB bundle 非阻断警告。三个 PowerShell 脚本解析无错误，实际 Windows PowerShell 5.1 Detached 启动及桌面入口运行通过；git diff --check 退出 0。
   - `verify_isolated.py` 对隔离 8016 真实启动/复用、原生 MXC 离线/L0/联网共 **29 项检查**、Python 正确练习、45 秒长任务与排队任务取消、已观察短命父子清理及重启保存进行了验证。退出约 **0.89 秒**，登记的 **50 个子进程身份**均停止，另一个 Python 保留；重启后成功/取消状态与 usage=[] 保留。没有用 UI mock 证明原生进程退出；证据 `isolated-evidence.json` complete=true。
   - 正式 `verify_formal_desktop.mjs` 实际调用桌面 CMD、正式管理 API 和静态页面，无 runtime/任务接口 mock。实际正式 probe 29 项通过，API/Worker 解释器/token 身份一致；最终退出 **3.272 秒**，旧启动器/API/Worker及收据子进程身份全部停止，再调用桌面 CMD 启动新实例，Learning/Work/Projects及原 Space Session API可读。最终重验复用本轮已通过的正式 probe 缓存，没有补写为新探测；证据 `formal-desktop-evidence.json` complete=true。中间重启验证因同路径 hash 导航未重载 App 失败，只修诊断脚本显式 reload 后通过。真实用户桌面双击与产品体验仍须人工验收。
   - 正式源/库 head 均 `20261012_0014_content_lifecycle`。切换前无活动 Run/待恢复 Apply；SQLite 在线一致性备份和第二副本恢复演练通过（55表 schema/行数、integrity/FK、备份/恢复哈希一致，source_unchanged=true）；119关联文件及旧62文件前端已备份验 hash。最终对账 **54业务表、10,454历史行、119关联文件完全保留**，原40用量记录及总额不变，integrity=ok、FK违规0；日常 Codex config.toml/auth.json/共用codex.exe哈希不变。没有业务记录追加或数据副本替换。旧8014/5175在正式切换前已无监听，结束原因未验证，未按陈旧PID额外终止。
4. **用户验收指南**：双击桌面「Learning OS 启动.cmd」，应打开正式页面且可访问原项目/历史；再次双击应复用实例。点击左下角「退出 Learning OS」，有未保存编辑或待停止任务时先确认；取消确认应保留页面，确认后先显示停止中，随后显示已退出，可关闭标签。再次双击应恢复原历史。已有页面请刷新加载新按钮。若出现启动弹窗、持续无法确认退出、退出失败或历史缺失，请反馈弹窗/页面文字和发生步骤；无需提供控制凭据或密钥。
5. **已知问题**：表单编辑保护较保守，部分已保存表单仍可能提示确认；大 bundle 警告保留。完全脱离且未被观察到的祖先链、启动器被外力强杀/断电、退出期间真实收费供应商费用收尾未验证；正常受控流程、实际长任务取消和负向权限路径已验证。本轮发现的退出页面和旧草稿响应问题已修复，无已知阻断当前正常验收的缺陷。一次并发回归中测试 Vite 停止原因未知，最终单独全量已通过；不宣称全系统进程永不发生外部退出。
6. **风险与回退**：退出会取消未完成任务，不自动验收/应用文件；未保存编辑经确认可丢弃。浏览器和日常 Codex不在正常退出清理范围，系统浏览器实际在退出后仍存活。执行前16文件内容基线在 `data/control/desktop-lifecycle-20261014/pre-change`，不是已验收检查点；正式一致性备份/关联文件/旧生成前端在 pre-sync（含 old-live-dist）。回退须只恢复本批明确文件/生成前端、移除新桌面入口，保护原有脏修改；queue.py本批前无改动，其基线可核对父HEAD4a6b7aa。不得整仓覆盖或自动以旧库覆盖新业务/账务；数据库恢复另行确认。正式已从桌面受控链重启，保留运行供人工验收。
7. **当前状态**：**WAITING_FOR_USER_ACCEPTANCE**。本批技术实施/验证完成，用户产品验收待确认；C验收仍单独pending，无Git提交/推送/发布，不自动开始下一批或收费验证。

本批私有证据目录：`data/control/desktop-lifecycle-20261014/`。启动日志：`data/control/launcher/*.stdout.log`；不把凭据、数据库或日志正文纳入Git。

最终摘要诊断 `final_check.py` 首次因 Windows 默认 GBK 读取 UTF-8 HTML 报错；只将诊断读取显式设为 UTF-8 后重跑。该错误未计为业务验证通过，最终结果保存为 `verification-final.json`。

## C 正式运行同步与无模型 Python 验证（2026-10-13；待用户验收）

用户在上一批修复交付后回复“OK，继续下一步吧”。分别记录 B-W/截图修复获用户认可与
C 正式同步获授权；不补写用户具体重试操作、整个 v0.3 全面验收或收费 Coding 授权。

1. **本批完成内容**：正式 8000 已从已验证 start.ps1 启动链重启 API/Worker，并加载含练习
   默认代码修复的新静态前端。正式原生 MXC 探测通过，execution_enabled 与
   network_execution_enabled 均 true；真实 Python 的 API 与页面提交路径通过。原数据库
   0014 保留，没有 Schema 迁移或数据副本替换；只追加标记明确的「C 正式沙箱验收」合成项目、
   一个练习及五次无模型提交。没有自动验收/应用原文件，没有提高预算或调用收费模型。
2. **修改范围**：本批业务源码不变；Vite 生成前端到 web/artifacts/c-frontend-20261013，再
   经路径与文件哈希校验切换至 web/dist。更新 README、PRODUCT、UX_V0_3、ARCHITECTURE、
   DEVELOPMENT_PLAN 的当前运行事实，以及本记录和活动计划；产品/接口/领域规则未变。
   data/control/sandbox-windows-c-20261013 保存明确文件清单的已验收 B-W 内容检查点、正式
   备份、恢复演练、摘要对账与本批验证器。保护此前脏文档和未跟踪 learning work/，无 Git
   提交/推送/发布。不同日期的既有段落保留历史含义，最新运行状态以本节为准。
3. **本轮实际测试与证据**：
   - 切换前 metadata 检查：源码迁移 head 与正式库均为 20261012_0014_content_lifecycle；
     无 queued/running/awaiting_approval Run，无待处理文件应用恢复。只停止核实归属的旧正式
     启动进程树，8014/5175 隔离实例与日常 Codex 不在停止范围。
   - 后端 `-m pytest -q --basetemp <本批进程临时目录>/regression`：**271 passed，122.88 秒，
     退出 0**；Ruff src/tests/migrations/serve.py 退出 0。前端 `npm run build -- --outDir
     artifacts/c-frontend-20261013`（含 tsc -b）：退出 0。使用本次 TEMP/TMP，没有全局变量改动。
     本轮未重复全量浏览器 30 项；上一批的 30 项属于上一批，新正式页面证据见下。
   - SQLite 一致性备份与第二副本恢复演练 verify_s6_backup.py 退出 0：55 表 schema/行数一致，
     source_unchanged=true，备份/恢复 integrity=ok、foreign_key_check 空、SHA-256 相同。
     104 个关联文件（约 3.01 MB，材料、Scratch/应用文件、原配置与控制凭据）在受保护目录
     完成备份和第二副本恢复哈希检查；没有输出秘密内容。旧前端 62 文件完整备份并逐一验 hash。
   - 正式从 start.ps1 -NoBrowser 启动：API PID **39056**、Worker PID **7372**、父服务
     PID **30164**；同一基础 CPython 3.11.4、项目 venv、sandboxed=false、elevated=true。
     新正式 probe 的 offline/readonly/online 共 **29 项检查**全部通过，API/Worker identity
     一致。旧 probe 原 ready=false 未冒充成功，已由正式新结果替换；native 失败不降级绕过。
   - verify_formal.py 退出 0：正确提交 succeeded（三项测试），错误提交 failed（三项真实断言），
     联网提交访问管理 API 返回 401 后 succeeded。SSE seq 检查通过；浏览器控制凭据不能
     当 Run Bearer 使用。基础 Learning/Work/Projects API 可读。原模型密钥仍配置，本批未调用。
   - verify_browser.mjs 直接打开正式 8000 静态页面，**没有 mock runtime/任务接口**，退出 0。
     页面实际加载 index-17JzgvOC.js；默认模板 POST 与编辑框相同，不再传空代码，三测/零
     import errors，模板 pass 未实现故 failed；改为加法后 Run
     `8df74169-7a75-40b3-981a-6ec2c4de149f` succeeded，三项真实测试通过。用户无需转到 Vite 验收。
   - 同步后对账：**54 个既有业务表、10,408 条历史行摘要、104 个关联文件哈希均保留**；
     仅允许 runtime_state 的 worker/probe 更新和本批新增记录。Schema 相同，integrity=ok，
     外键违规 0；原 **40 条用量记录及总额不变**。原私有入口/环境配置不变，未覆盖业务历史。
   - 日常 config.toml/auth.json/共用 codex.exe 前后哈希相同；不修改全局 Codex、WSL、Python、
     系统用户/ACL/防火墙，不执行 elevated setup。final_check.py 与 git diff --check 最终退出 0。
   - 诊断自身失败如实记录：第一次停机前 PowerShell 引号解析错误，工具退出 0 但检查未完成，
     未计成功；再次查明旧 PID 仍在，改为参数化 SQL 后验证/停机/备份成功。final_check 初次
     在 -I 下未显式加入诊断模块目录，退出 1；只修正诊断 import 路径后重跑退出 0，未改产品。
4. **用户验收指南**：刷新或重新在浏览器打开
   [正式 8000 私有入口](../data/control/open-learning-os-8000.html)。以后正常启动仍用
   scripts/start.ps1；已有服务可用 scripts/open.ps1 建立连接，Ctrl+C 停止所属 API/Worker。
   当前重试回到 **8000**；原 8014/5175 隔离数据保留，不合并进正式库。
   - 「设置与用量」应显示 Worker/沙箱就绪；原项目、Session、Learning/Work 条目仍可访问。
   - 项目「C 正式沙箱验收」→ 学习分区 →「加法与正式执行验收」，提交
     `def add(a,b): return a+b` 应通过三项测试；改为 `return a-b` 应显示真实测试失败。
   - 首次默认模板仍含 pass，失败属于未实现，不应出现由空提交导致的 add 导入错误。
     本次手工 Python 不调用模型。看到旧页面时重新打开私有入口/刷新；若失败反馈端口、Run ID
     与错误文字，不发送控制凭据、密钥或完整私有日志。
5. **已知问题与边界**：C 的技术同步完成，用户产品验收仍 pending；完整真实收费 Coder/
   Apply 没有测试，不能据此宣布它们验收完成。固定 CPython 3.11.4、当前 CLI/UAC 上下文
   的兼容与关闭控制台/强杀父进程回收限界继续保留；正常停止使用 Ctrl+C。之前可信测试环境
   token 暴露的轮换未执行，仍需独立授权；本批未新增凭据输出。大前端 chunk 警告非本批阻断。
6. **风险与回退**：B-W 验收后内容检查点在本批 checkpoint/manifest.json（16 个明确文件，
   父 HEAD 4a6b7aa；文档包含当时授权上下文，验收指 B-W 实现，不指 C 已验收）。采用本地
   内容快照以保留既有脏文档，未把混合增量提交；它不同于 C 的产品稳定检查点。
   正式一致性备份与关联文件/恢复验证在 pre-sync，旧 dist 在 pre-sync/web-dist 和
   pre-sync/old-live-dist。需要回退时只恢复本批前端/启动版本，保留本批新增项目/练习/Run 和
   用量；正式 DB 不自动用旧备份覆盖，先处理增量并另行确认。原启动链会重新遇到沙箱不可用，
   属可回退边界，不以不隔离执行维持绿色。
7. **当前状态**：**WAITING_FOR_USER_ACCEPTANCE**。正式 8000 的 Python 执行已技术验证，
   日常 Codex 三文件保护核对一致；停在 C 产品验收，不进入收费 Coding、Apply 或公开发布。
   证据入口：本批 verification-final.json、formal-status.json、formal-api-worker.json、
   formal-browser.json、history-reconciliation.json、备份报告、保护 hash、构建和测试日志。

## B-W 截图验收反馈：默认代码显示与提交不一致（2026-10-13；修复待重试）

用户在本批验收中提交失败截图（8014），属于当前 B-W 的反馈，不是正式同步 C 或下一批授权。
已核对原 Run `4e001149-5689-4237-a54e-4a08492a80d4`：PracticeAttempt 的提交代码长为 0，
任务 solution.py 为空，stderr 为 `cannot import name 'add' from 'solution'`。编辑框当时显示
默认 starter_code，但 runPractice 发送原始空 practiceCode；原测试先点击练习选择器，恰好初始化
状态，未覆盖自动选择首题路径。沙箱已执行 Python，本次根因在前端显示/提交值不同步。

1. **完成内容**：统一 Practice 的编辑框、运行、提示请求和草稿保存使用同一个有效代码值，
   保留既有默认模板显示方式；不修改答案、测试、网络或执行权限。此处局部修复是解决本批
   用户实际验收阻断，未新增页面或产品交互，B-W 尚未获用户验收通过。
2. **修改范围**：web/src/DomainWorkspace.tsx、web/tests/sandbox-network.spec.ts；本记录、
   活动计划与 README 同步修复版验收入口。后台/数据库/启动器本轮未改，正式 web/dist 未重建。
   忽略目录 data/control/sandbox-windows-bw-20261013/ui-feedback 保存本轮前端基线、日志与
   原生浏览器验证；隔离构建输出 web/artifacts/bw-ui-20261013。原未提交修改均保留。
3. **实际测试**：
   - `npm run test:e2e -- sandbox-network.spec.ts --workers=1 --trace=off --reporter=line`：
     RED 1 failed / 1 passed，退出 1，明确显示界面模板与实际 POST 的空 code 不同；GREEN
     2 passed，13.1 秒，退出 0。新增断言自动选择默认练习的 POST 与编辑框相同，手工修改后
     POST 使用修改内容，保留 sandbox_ready=false 的停用断言；没有通过模拟结果证明沙箱可用。
   - `npm run typecheck` 退出 0；同入口全量 `npm run test:e2e -- --workers=1 --trace=off
     --reporter=line` **30 passed，约 1.3 分钟，退出 0**。这些是本轮新结果，测试 API/数据独立。
   - `npm run build -- --outDir artifacts/bw-ui-20261013` 最终退出 0。首次使用继承的 D:/pip_tmp
     因 esbuild 临时文件删除拒绝而退出 1，失败保留；仅改本次进程 TEMP/TMP 为任务目录后重跑
     成功，没有更改全局环境或业务断言。既有大 chunk 提示仍为非阻断警告。
   - 修复版 Vite 5175 → 原隔离 API/Worker 8014 的真实浏览器验证 verify-browser.mjs 退出 0。
     使用用户原练习：默认模板实际提交非空、运行三项测试/无导入错误，因 pass 未实现而 failed；
     编辑为正确加法后实际 POST 与编辑框一致，Run `02888a43-41c3-461e-9ca1-e1c760d0ddae`
     succeeded，三项真实测试/0 errors。没有 mock runtime 或任务接口，模型 usage records=[]。
     用户原失败 Run 未覆盖，新验收 Run 单独保留。
   - git diff --check 退出 0；正式 web/dist/index.html 哈希不变，正式 8000 PID 28252 与隔离
     8014 PID 41896 未重启。本轮仅新起隔离 Vite 前端（5175）。后端未改，未重复引用旧 pytest
     作为本轮验证；未调用模型或操作正式业务数据。
4. **用户重试指南**：打开
   [修复版隔离私有入口](../data/control/sandbox-windows-bw-20261013/acceptance-data/control/open-learning-os-5175.html)，
   地址应为 `http://127.0.0.1:5175/`；它代理原 8014 API，因此已有隔离项目与历史仍可访问。
   进入原「B-W 原生执行验收」的学习分区 →「加法与沙箱边界」，在 Python 编辑框粘贴：

   ```python
   def add(a, b):
       return a + b
   ```

   点击运行，预期三项测试通过；默认模板中的 pass 未实现时仍应真实失败，但应是断言失败，
   不再出现因提交空代码导致的 add 导入错误。8014 的静态前端与正式 8000 尚未加载此修改，
   本次重试使用 5175 私有入口。若异常，反馈 Run ID/界面端口/错误文字，避免发送控制凭据。
5. **已知问题**：本轮已知原因已修复并取得实际浏览器/Worker 证据；用户产品验收仍未完成。
   5175 为临时开发前端，停止后需在 web 目录设置本次进程 LEARNING_OS_API_ORIGIN=
   http://127.0.0.1:8014，再运行 `npm run dev -- --host 127.0.0.1 --port 5175 --strictPort`。
   真实付费 Coding/Apply 与正式切换仍未执行；此前凭据暴露及固定解释器限界见下方 B-W 报告。
6. **风险与回退**：ui-feedback/baseline 保存本轮两个前端文件的原始内容；可精确撤销这两个
   文件的本轮差异和新增文档段落，保留此前 B-W 修改与用户数据。停止本次 Vite 即恢复使用原
   静态前端；不以 Git/旧库覆盖验收或正式数据。未创建已验收检查点、提交或发布。
7. **当前状态**：**WAITING_FOR_USER_ACCEPTANCE**，等待本批修复重试；B-W 人工验收仍
   pending_after_reported_failure，正式 C 未批准。保留 5175/8014 隔离服务供体验，停止后续实施。

## B-W Windows 启动链与权限接入（2026-10-13；隔离交付待用户验收）

用户在 B-W 具体方案后回复“继续”，授权本批项目启动链、权限及隔离 API/Worker 验证。
正式服务同步 C、付费 Coding、全局 Codex/Python/WSL 设置及 elevated 初始化仍未授权。
本节不补写 W1 或整个产品已获人工验收。

1. **本批完成内容**：start.ps1 使用现有 pyvenv.cfg 对应的基础 CPython，保留项目 venv
   依赖；serve.py 的 API 与 Worker 使用同一启动合同，避免再次进入 venv redirector Job。
   共享校验位于 runtime/python_launch.py：固定当前验证的 CPython 3.11.4，检查基础路径、
   venv、依赖来源和 Windows token，不匹配时失败关闭。没有替换解释器、重建 venv 或改变全局环境。
   MXC 权限改为普通文件只读、当前任务按 L0 读/L1 写、正式及当前 data/backend/data、
   项目/任务 .env、用户 .codex 与显式 CODEX_HOME 拒读。data 中仅当前 scratch 任务可例外访问，
   control、备份、数据库/WAL/SHM、密钥和浏览器控制凭据保持拒读。联网与文件授权仍分离。
   新探测包含 offline/readonly/online，指纹加入基础解释器文件身份、Python/venv/token 与策略。
   **已在实际隔离 API/Worker 跑通，正式 8000 未加载本批完整启动链，未写正式 ready。**
2. **修改范围**：scripts/start.ps1、serve.py；runtime/codex.py、sandbox.py、worker.py，
   以及新的同责任模块 python_launch.py（统一启动校验与身份，供启动器、App Server 和指纹复用）。
   worker.py 只增加非秘密启动身份到 heartbeat；handlers.py、业务路由、前端、Settings、
   Provider、预算与 Schema 未改。新增 test_python_launch.py，更新现有 runtime/sandbox 测试；
   同步 README、ARCHITECTURE、API_CONTRACT、本记录与活动计划。忽略目录
   data/control/sandbox-windows-bw-20261013 保存诊断、保护基线、新隔离数据库及验收入口；
   .task-temp/sandbox-windows-bw-20261013 为本批进程临时目录。原有脏文档和未跟踪
   learning work/ 保留；未提交、推送或发布。
3. **本轮实际验证**：
   - RED：启动/权限定向首次 8 failed / 9 passed，退出 1；随后修正诊断 Win32 参数，真实旧
     子进程用例明确失败于 sandboxed=1，退出 1。GREEN：同责任定向 42 passed，退出 0。
   - 基础解释器 + 项目 venv 上下文运行 `-m pytest -q --basetemp <本批临时目录>/regression`：
     **270 passed，123.29 秒，退出 0**。随后补充基础二进制身份与指纹用例，最终
     test_python_launch.py / test_sandbox_network.py / test_runtime.py **43 passed，10.19 秒，退出 0**。
     全量结果在新增该用例之前取得，不写成 271 项全量已跑。Ruff src/tests/migrations/serve.py
     最终退出 0；git diff --check 退出 0。前端未改，未构建、未重跑浏览器，不覆盖正式 web/dist。
   - 最终项目入口 `acceptance.ps1 -NoBrowser → scripts/start.ps1 → serve.py → API/Worker`，
     本机 8014、新独立数据库，从空库按已有迁移初始化，未复制或迁移正式库。API/Worker
     identity 一致，用户 g、elevated=true、sandboxed=false、原 .venv 依赖、同基础 Python。
     **29 项原生探测**通过：离线/L0/联网文件与环境边界、PowerShell、普通读、私有目录/
     单文件拒读、写入边界、localhost/HTTPS 与管理 API 401。旧上下文保存的 probe.ready=true
     仍被新指纹判为 execution_enabled=false；新探测后隔离服务执行/联网 readiness=true。
   - verify_bw.py 最终退出 0，真实 Worker 的七类提交：正确代码 succeeded、错误代码 failed、
     普通读取/六个合成私有文件拒读/子进程拒读/环境过滤 succeeded、联网 HTTPS 与管理 API
     拒绝 succeeded、200,000 字节输出截断导致报告不完整 failed、15 秒超时 failed、取消 cancelled。
     检查 Run 与真实 SSE 的递增 seq；输出不足时没有假成功。所有合成私有哨兵哈希不变、
     目录外未写入。后续 verify_aliases.py 退出 0：真实宿主链接创建成功，Worker 通过该链接
     与 ../ 路径读取私有合成文件均被拒绝。
   - verify_lifecycle.py、verify_exception.py、prepare_ctrlc.py/verify_ctrlc_result.py 最终均退出 0。
     超时/取消先确认子 PID 在宿主确实 alive，结束后确认进程消失，再等到原延迟写入时点检查文件不存在。
     API 异常退出与真实终端 Ctrl+C 均在 Worker/子进程已运行时触发，所属父/API/Worker/子进程
     消失、无延迟写入；所属 App Server 无残留。正式监听 PID 始终 28252，公开健康检查 200。
   - 管理接口匿名/假 Bearer 返回 401，浏览器控制凭据不能当 Run Bearer 使用；原有认证、预算、
     取消、Apply 前源文件保护和哈希冲突拒绝由本轮后端回归覆盖。**真实付费 Coding/Apply 未跑**，
     不能用模拟边界或 native command 检查替代完整模型交付验收。隔离 usage records=[]，无模型密钥配置。
   - 日常 Codex config.toml/auth.json/共用 codex.exe 的前后哈希相同。WSL 不再改动；没有
     系统 setup、账号/ACL/防火墙初始化。保护文件核对不等于日常 Codex 全功能验收。
   - 诊断失败保留：一次把 SSE 当 JSON 解析失败，修正为按真实 text/event-stream/seq 检查后重跑；
     一次 Ctrl+C 准备尚未确认子进程已启动就触发停止，准备器超时，未计为通过，后续确认 alive 再重跑。
4. **用户验收指南**：8014 隔离服务已运行，浏览器打开
   [隔离私有入口](../data/control/sandbox-windows-bw-20261013/acceptance-data/control/open-learning-os-8014.html)。
   若本批服务已停止，在普通 PowerShell 新进程执行下面命令；关闭该终端前用 Ctrl+C：

   ```powershell
   powershell -NoProfile -File 'E:\learning work\data\control\sandbox-windows-bw-20261013\acceptance.ps1'
   ```

   在「设置与用量」应见沙箱/Worker 就绪、模型密钥未配置；不要混用正式 8000 入口。
   进入 Projects 的「B-W 原生执行验收（最终）」→ 学习分区 →「加法与沙箱边界」。提交
   `def add(a,b): return a+b` 应通过三项测试；`return a-b` 应展示真实失败输出。
   查看已有成功/失败/联网/取消记录，切换 Learning/Work 基本入口应仍可用。
   本次只验收手工 Python，不点击 AI 生成/Coding/Apply；没有真实模型链验收授权。
   如异常，反馈 8014 端口、操作步骤、Run ID 与错误文字，不发送控制凭据或密钥。
5. **已知问题与未验证边界**：内部 __PYVENV_LAUNCHER__ 约定只验证当前 CPython 3.11.4，
   升级解释器需独立兼容验证。当前身份 elevated=true；不同 UAC 身份、不同 Windows/CLI 版本
   尚未验证，其探测指纹不能沿用。宿主强杀父进程/断电/关闭控制台窗口的回收未验证，使用 Ctrl+C。
   正式服务切换和真实 Coding/Apply、浏览器产品体验仍待各自批准/验收。
   现有 scripts/verify_execution.py 仍引用旧 exercises 路由，本批未扩张修复它；验证使用
   本批专用 verify_bw.py 的当前 Practice API。直接 venv 入口的原生诊断不作为新启动链验收入口。

   **凭据暴露记录**：一次 pytest 失败展开了可信测试子进程继承的环境，工具输出含
   `ANTHROPIC_AUTH_TOKEN` 的敏感值。已停止这类输出，后续测试只传
   白名单变量，本批诊断日志已脱敏并检查未含继承的敏感值；已产生的对话工具输出不能靠仓库
   回退消除。未自动轮换凭据，轮换该环境 token 需用户另行授权；不在记录中再次写出值。
6. **风险与回退**：本批未触及数据库结构或正式数据，验收数据库与模型密钥独立，正式 8000
   保持原进程。保护基线位于 data/control/sandbox-windows-bw-20261013/baseline；worker.py 与
   原测试原本为干净文件，可按本批精确差异恢复；新增 helper/test 单独移除。
   两份原本脏文档应保留此前增量，仅撤销本批新增段落，不能整仓 checkout 或覆盖正式 DB。
   无用户验收稳定检查点/提交；开发前快照不冒充已验收检查点。普通文件广泛读取是用户已确认的
   权限取舍，私有目录、执行级别、网络、审批和资源门保持独立。
7. **当前状态**：**WAITING_FOR_USER_ACCEPTANCE**。B-W 已实施并在隔离环境技术验证，
   用户验收仍 pending；正式 C 未批准、未开始，付费 Coding 未批准。停止后续实施，保留 8014
   供本批体验。详证 data/control/sandbox-windows-bw-20261013/ 下 api-worker.json、
   worker-aliases.json、worker-lifecycle.json、service-exception.json、service-ctrlc.json、
   acceptance-status.json、verification-final.json 及测试日志。

## W1 实测与 Windows MXC 复核（2026-10-13；当前诊断交付待验收）

用户明确批准 W1，随后要求“实在不行就回 windows 试试”；本轮 Windows 复核只覆盖独立的
无模型、合成资料沙箱验证，不授权业务修改、正式重启、全局配置或 elevated 初始化。
详细因果证据与下一批提案见[活动计划最新记录](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。

1. **完成内容**：普通 PowerShell 的 external.json 仍失败，因此纠正前一轮将沙箱标记
   倾向归因于 Codex 工具的推断。项目 .venv/python.exe 与 Python 3.11.4 自带的 venv
   转发启动器哈希相同；同版本基础解释器保留项目 venv 上下文后，WSL 身份与严格 stdio nonce
   回传成功。Windows MXC 的同 argv/env 对照中，venv 转发入口退出 1 / native MXC unavailable，
   基础解释器入口退出 0。Windows App Server 的离线/L0/联网文件与环境保护、网络分离及
   输出/超时/取消均在独立合成环境取得真实通过证据，**没有接入正式产品**。
2. **修改范围**：仅本记录、活动计划，以及忽略目录
   `data/control/sandbox-wsl-w1-20261013` 中的诊断/源码/安装包/合成材料/结果。
   WSL 的新 Linux Codex 安装在 `/home/g/.local/share/learning-os-w1-20261013`，
   下载 111,435,698 字节、解压 294,451,848 字节，版本 0.162.0-alpha.17.2，SHA-256 与
   官方发布元信息相符。没有改业务源码、项目启动器、正式库、日常 Codex 或 WSL 配置；
   没有新服务、全局安装、提交/发布。安装和证据保留，没有删除已有用户资料。
3. **实际检查与退出码**：
   - `host_launch.py external` 内部身份启动返回 4294967295 / Wsl/E_ACCESSDENIED，stdio 未跑；
     `base-python` 与 `base-with-venv` 均退出 0，后者 sys.prefix 指向项目 .venv、FastAPI/
     SQLAlchemy 可发现，TokenIsSandboxed=0。没有改变 token 或系统策略；仅独立诊断进程使用
     CPython 启动器已有的进程环境约定。当前证明的是该固定 3.11.4 上下文，非任意 Python 版本。
   - Linux 包校验/安装/版本检查退出 0；真实 App Server 初始化及 config/read 成功，原生
     command/exec 返回 `bwrap: Can't mkdir /run/WSL: Read-only file system`，验证器退出 1。
     同版本源码 3 个 Git blob 已与发布树核对：WSL 互操作 mask 在文件挂载之后追加，
     与 /run 父目录 deny 冲突；增加只读子路径仍失败，保留失败并停止，不关闭 mask。
     Linux 文件/互操作/网络/资源用例均未运行到，不能称 WSL 原生边界通过。
   - Windows `windows_mxc_probe.py` 基础入口退出 0；venv 入口控制组内部/脚本退出 1。
     `windows_verify.py` 文件阶段最终退出 **0**：离线 L1、L0 各 15 项文件/环境断言及两次
     PowerShell 校验通过。resource 阶段最终退出 **0**：联网 L1 同样 15 项通过；
     离线 localhost/HTTPS 拒绝、联网 localhost 与无凭据 pypi HEAD=200；stdout 20,000 字节
     被截为 1,024；1,500 ms 超时实测约 1.56 秒/exit 124；显式 terminate 返回 exit 1。
     两类操作均有子进程已启动、Windows PID 不再存在、5.5 秒后没有延迟写入的独立证据。
   - 诊断自身失败也保留：初次 stdio bootstrap 因 Python readline 预读吞掉 initialize 而
     超时，固定双行输入证明内核管道为空但消息仍在 TextIO 缓冲；改为逐字节读 bootstrap 后
     握手成功。补充用例的一次取消检查误将 2 秒轮询超时当作 10 秒总期限，退出 1；修正为
     在原总期限内继续等待并回收 pending task，最后重跑退出 0。没有放宽实际命令超时/输出上限。
   - `verification-final.json` 的日常三文件/WSL 配置/哨兵/语法/子进程检查均 true；
     Linux 与 Windows 本批 App Server 均无残留。模型、setup、业务 Run、正式重启次数均 0。
     没有业务实现变化，因此未重跑 pytest/Ruff/前端/浏览器；不引用旧通过冒充本轮结果。
4. **用户验收指南**：阅读活动计划的启动器根因、Windows 验证范围和待批准 B-W 方案。
   本轮只需确认继续采用 Windows 的产品方向和下一批范围；不要求操作正式数据库或启动模型。
   现有应用的执行按钮仍可能停用，因为正式启动链与权限组合尚未修改；这不代表本轮已放行。
5. **已知问题**：WSL 仍有原生 mask 准备冲突；正式 API/Worker、真实 Python/Coder/Apply
   仍未恢复或验收。本轮启动上下文 elevated=1，目标日常启动身份及更新后的服务入口须在下一批
   真实验证。CPython 的 __PYVENV_LAUNCHER__ 是启动器内部约定，源码明确不是普通用户配置；
   本轮验证其因果，不将临时诊断直接当作稳定业务启动实现。联网模式未访问正式管理 API/Gateway，
   认证/预算/业务路径还需要后续隔离 API 集成证明。
6. **风险与回退**：日常 config/auth/共用程序哈希与保护基线一致；Ubuntu /etc/wsl.conf
   哈希一致，全局 .wslconfig 仍不存在，Linux 默认 .codex 配置/登录文件仍不存在。
   没有改 Windows 用户/ACL/防火墙或执行 elevated setup；这些文件核对不证明日常 Codex
   全功能已验收。仅本批新增目录/证据和文档需要按精确范围回退，保留未知业务增量；不整仓回滚、
   不注销 Ubuntu、不停止全部 WSL/Docker。正式 DB 无本轮写入，不能用旧库覆盖。
7. **当前状态**：本轮诊断 **WAITING_FOR_USER_ACCEPTANCE**。
   WSL W1 为 **BLOCKED_AT_NATIVE_STARTUP**；Windows 候选为 **VERIFIED_IN_ISOLATION**。
   推荐 Windows MXC 的项目启动链修正与权限接入，但 B-W 未批准，正式运行同步 C 未批准。
   elevated A/R 的原阻断/未批准状态保留，不把本次成功写成正式产品 ready 或用户已验收。

## W1 安装前置排查（2026-10-13；等待普通启动对照）

本节为当时的历史判断；外部结果与启动器因果已由上面的最新记录纠正，当前不再等待外部命令。

用户对上一轮 W1 方案明确回复“OK，开始吧”，授权 W1；W2/W3、宿主 elevated、
系统/发行版设置或正式切换没有获准。当前进展见
[活动计划 W1 记录](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。

1. **完成内容**：已建立可复现的项目 Python→WSL 只读脚本，并定位到当前诊断工具环境中
   Python 与 PowerShell 的原生 token 标记差异；普通启动尚未对照，未宣布根因全部查明。
2. **修改范围**：本记录、活动计划及忽略目录 `data/control/sandbox-wsl-w1-20261013`；
   未改业务模块/启动器，未安装 Linux Codex、添加服务或切换执行器。
3. **检查结果**：项目 Python 是普通安装的 3.11.4 / 64 位，GetCurrentPackageFullName
   返回 15700（没有包身份）。筛选环境、句柄处理不改变拒绝访问；`host_launch.py direct`
   外层退出 1；一次隐藏 Start-Process 对照也退出 1。内部 WSL 都返回
   4294967295 / Wsl/E_ACCESSDENIED，双向通信前置未通过、未运行。
   `token-comparison.json` 实际显示 Python TokenIsSandboxed=1、PowerShell=0，
   两者 restricted=0/AppContainer=0/elevated=1。这纠正了“非受限且管理员就等于无沙箱”的
   不充分判断，不能由此推定正式 Worker 同样失败。脚本 syntax/记录/保护检查另有本轮证据；
   没有业务实现变化，不重跑业务回归。
4. **需要的用户操作**：在普通 PowerShell（非 Codex 内终端）执行以下一条只读命令：

   ```powershell
   & 'E:\learning work\backend\.venv\Scripts\python.exe' -I -B 'E:\learning work\data\control\sandbox-wsl-w1-20261013\host_launch.py' external
   ```

   预期结果保存到该目录 external.json；只需反馈已运行，无需提供日志或凭据。
   必须由本 agent 读取内部 exit_code/token/严格 nonce 结果，不能由外层命令成功替代。
5. **已知问题**：当前工具环境的启动门未通过，普通环境及全部 Linux Codex 边界未验证。
   [类似用户报告](https://github.com/openai/codex/issues/21470) 支持调查方向，不是本机已确诊
   原因；[Microsoft token API](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ne-winnt-token_information_class)
   是接口依据。本轮未变更 token 或采用绕过系统限制的启动方式。
6. **风险与回退**：目前没有安装/模型/任务/正式数据增量；本轮 baseline 保留文档原状及
   日常文件/WSL 配置保护信息。撤销仅限精确文档增量和本批新增诊断项，不覆盖业务数据。
7. **当前状态**：**WAITING_FOR_EXTERNAL_LAUNCH_EVIDENCE**；W1 已批准、尚未完成。
   安装/原生隔离验证等待必要外部证据，W2/W3 未开始；正式执行继续停用。

## WSL 候选评估（2026-10-13；接入未批准）

用户要求“可以考虑 wsl 方案，电脑上也有”。本轮授权为读取现有环境和准备方案，
不是安装、执行器切换、网络暴露或正式 Run 授权。具体候选、批次及停止门见
[活动计划末尾](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。

1. **完成内容**：确认本机 WSL 2.7.11.0、Ubuntu WSL2；通过 PowerShell 启动 Ubuntu
   读取公开环境信息。Ubuntu 26.04 LTS 中已有 bubblewrap 0.11.1、Node 22.23.2、
   Python 3.14.4；PATH 未发现 Linux Codex 或 pwsh。bubblewrap 的合成命名空间启动退出 0。
   官方同版本 `rust-v0.162.0-alpha.17.2` Linux x64 musl 包存在，压缩包 111,435,698 字节，
   发布元信息的 SHA-256 为 `e537d5467761567f355f515187a6258c0e4c9d4039fbd23b7cff8c4048f2cdd1`；
   只读取元信息，未下载、安装或运行 Linux Codex。基础可用不等于接入完成。
2. **修改范围**：本记录、活动计划，以及忽略目录
   `data/control/sandbox-wsl-assessment-20261013` 中的评估/官方包元信息、文档保护基线和哈希。
   未修改业务源码、正式库、日常 Codex 配置/登录/程序、Ubuntu 配置或全局 WSL 设置。
   Ubuntu 从 Stopped 启动供检查；没有结束它的共享服务、执行 `wsl --shutdown` 或触碰 Docker。
3. **本轮检查**：`wsl --version`、直接 PowerShell 的 `wsl --list --verbose` 和
   `wsl -d Ubuntu --exec /usr/bin/id` 均退出 0；Linux 只读 Python 盘点退出 0；
   `/usr/bin/bwrap --unshare-all ... /usr/bin/true` 的内部/外部退出均 0。
   项目 `.venv` Python 的 `subprocess.run` 启动 WSL 列表/身份检查实际返回
   **4294967295，Wsl/E_ACCESSDENIED**；使用绝对 wsl.exe、CREATE_NO_WINDOW 或空 stdin
   仍失败。Python 当前令牌 elevated=true、restricted=false、AppContainer=false，
   因此不能简单归为“没有管理员权限”；原因及正式 Worker 环境尚未验证。
   最初盘点包装器还因 Windows GBK 输出替换字符失败（外层退出 1）；随后诊断输出改为 ASCII JSON，
   没有修改产品处理逻辑。模型/业务 Run/安装/系统沙箱初始化均 0；无业务变更，未重跑业务套件。
4. **用户核对指南**：阅读活动计划的 WSL 前置门、首批范围与回退条款；本轮不需操作业务数据。
   日常 Codex 三个文件哈希与此前保护基线相同，只证明文件未变，不证明全部日常功能已验收。
5. **已知问题**：Python→WSL 启动链阻断接入；Linux Codex 原生边界未测。
   当前 Ubuntu 挂载 Windows 盘且 Windows 程序互操作开启；不能把 WSL 本身当作私有文件隔离。
   WSL 使用 NAT，当前 Windows Gateway 的 127.0.0.1 地址不能直接照搬；未尝试访问正式 Gateway
   或管理 API。Linux Python 与 Windows 解释器版本、路径、大小写及依赖可能不同，需另验证。
6. **风险与回退**：本轮只有证据和文档增量，无安装/业务数据增量；文档原状在本轮 baseline。
   只撤销本轮精确增量，不覆盖之前提案或未跟踪 `learning work/`。后续候选只允许任务专用目录，
   不改 .wslconfig、Ubuntu 的 /etc/wsl.conf、默认用户、sudo、Windows 账户/ACL/防火墙；
   需要这些更改时另报方案。不能承诺共享 WSL 的资源和网络对日常工具绝无影响。
7. **当前状态**：评估 **WAITING_FOR_USER_ACCEPTANCE**；WSL 安装/接入批次未批准。
   A 的 elevated 就绪阻断和 R 未批准状态保留，B/C 未开始；正式执行继续停用。

参考：[OpenAI WSL](https://learn.chatgpt.com/docs/windows/wsl)、
[Linux 沙箱前提](https://learn.chatgpt.com/docs/sandboxing)、
[Codex App Server](https://learn.chatgpt.com/docs/app-server)、
[Microsoft WSL 设置作用域](https://learn.microsoft.com/en-us/windows/wsl/wsl-config)、
[WSL NAT 与 localhost](https://learn.microsoft.com/en-us/windows/wsl/networking)、
[同版本官方安装包](https://github.com/openai/codex/releases/tag/rust-v0.162.0-alpha.17.2)。

## updateRequired 只读定位（2026-10-13；处理方案待批准）

用户引用 A 报告中的“先定位具体更新内容，再提出环境处理与回退方案”，要求“那先做这一步吧”。
本轮只做定位与方案，不初始化、不解密旧账户凭据、不做登录校验，不改变机器权限或正式执行。

1. **完成内容**：取得官方 `rust-v0.162.0-alpha.17.2` 标签，commit
   `f04373e4fb0767b92277665293da747bcc0cb27c`，与本机 CLI 版本一致。
   [readiness 源码](https://github.com/openai/codex/blob/f04373e4fb0767b92277665293da747bcc0cb27c/codex-rs/app-server/src/request_processors/windows_sandbox_processor.rs#L317)
   显示 elevated 初始化不完整时返回 updateRequired；
   [初始化检查](https://github.com/openai/codex/blob/f04373e4fb0767b92277665293da747bcc0cb27c/codex-rs/windows-sandbox-rs/src/identity.rs#L79)
   先核对当前 CODEX_HOME 的版本 5 marker，再核对账户凭据等。本项目独立 HOME 两者均缺失，
   **marker 缺失已足够解释状态**。该返回值不要求升级 Windows 或 CLI；后续执行兼容性仍未验证。
2. **修改范围**：本记录、活动计划，以及 `data/control/sandbox-update-readonly-20261013`
   内的 `confirm_diagnosis.py`、8 个主要官方源文件/辅助参考、机器公开元信息和诊断结果。
   未修改业务源码、正式 DB、.env、日常配置/登录/共用程序，未初始化系统，未提交/发布。
3. **本轮验证**：根目录 `.\backend\.venv\Scripts\python.exe -B
   data/control/sandbox-update-readonly-20261013/confirm_diagnosis.py` **退出 0**，结果如下。

   | 检查 | 实测 | 证明及限制 |
   | --- | --- | --- |
   | 官方源码来源 | 8 个文件 Git blob SHA-1 与版本标签树一致 | 同版本源码分支；非其它用户 issue 的推断 |
   | 实际候选配置/RPC | elevated，规则严格匹配，readiness=updateRequired | 本轮重新复核；只读 RPC，无 command/exec |
   | 独立 HOME 工件 | marker 和 sandbox_users.json 均不存在 | 初始化完整性首项失败；没有伪造标记 |
   | 日常 marker/旧错误 | 2026-09-30 的空标记与防火墙拒绝访问 | 历史遗留，不作为本轮新失败 |
   | 机器环境 | 25H2 / 26200.9457；两账户 enabled，服务 running；检查进程有管理员令牌，Firewall LocalPolicyModifyState=0 | 不证明实际 setup 或私有拒读已通过 |
   | 日常 config/auth/codex.exe 哈希 | 三者与本轮开始一致 | 保护文件核对，不证明全部日常交互 |
   | setup/model/command；解密/登录次数 | 全部 0 | 未发生这些动作，不产生模型费用 |
   | 私有拒读、其它原生边界、密码恢复 | 未运行/未验证 | 不将源码支持或配置识别写成执行通过 |

   原 raw 源码 URL 因路径移动/访问返回 404，未当作有效引用；通过官方版本标签树和 Git blob API
   获取并校验实际文件。没有业务实现变化，pytest/Ruff/前端构建/E2E 未重跑。
4. **用户验收指南**：读取[活动计划的新定位与 R 方案](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)，
   重点核对初始化目标、机器级账户影响、恢复能力不足即停止和授权范围；不需要操作正式数据，
   不发送凭据。诊断结果为 `diagnosis.json`，机器元信息为 `host-facts.json`。
5. **已知问题**：补初始化会涉及机器级共享账户；
   [账户配置源码](https://github.com/openai/codex/blob/f04373e4fb0767b92277665293da747bcc0cb27c/codex-rs/windows-sandbox-rs/src/setup_provisioning/sandbox_users.rs#L66)
   的更新路径会生成新密码并更新既有账户。独立 HOME 不能隔离这一系统后果。旧加密账户凭据文件
   存在，但未读取正文、解密或验证是否匹配当前密码；恢复有效性未知，不能直接承诺可无损初始化。
   当前编码 Run 各自使用独立 CODEX_HOME；初始化本轮诊断目录不等于完成生产接入。
   B 仍需单独处理初始化责任与 Run 隔离，不能每个 Run 自动重设机器账户。
6. **风险与回退**：本轮仅只读检查与证据写入；文档 baseline 已保留，无系统/DB 回退需求。
   推荐 R 先做受保护备份及旧 Windows 账户凭据恢复检查，任何前置失败不初始化；通过且用户
   明确批准后，再用官方 CLI 初始化独立 HOME 并续做 A 合成边界。ACL/防火墙按具体项恢复，
   密码必须用事前验证有效的旧值恢复，不能靠复制配置文件回退。完整范围、命令与边界在活动计划，
   R 仍待批准，不把当前进程拥有管理员权限当成操作授权。
7. **当前状态**：本轮只读定位 **WAITING_FOR_USER_ACCEPTANCE**；A 仍
   **BLOCKED_AT_READINESS**。R 未执行，B/C 未开始，真实执行入口没有放行。

## 沙箱权限对齐 A：只读就绪检查阻断（2026-10-13）

用户先要求放宽至普通 Codex 的开发文件权限，随后明确要求继续保护 Learning OS 的数据库、
模型密钥和浏览器管理凭据，并回复“OK，开始吧”批准[活动计划 A 批次](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。
本轮仅允许合成文件与独立环境验证，不授权机器级初始化、业务接入或正式执行放行。

1. **本批实际内容**：当前 CLI 为 `0.162.0-alpha.17.2`。独立 App Server 的有效设置选择
   `elevated`，识别广泛只读、任务目录写入与私有路径 deny，配置值匹配，profile allowed=true。
   `windowsSandbox/readiness` 返回 **updateRequired**，未达到执行前置条件。本轮没有发送
   command/exec，没有读取真实私有文件来测试，也没有系统 setup 或模型请求。
2. **修改范围**：仅本记录、活动计划及忽略目录 `data/control/sandbox-align-20261013` 内的
   `inspect_elevated.py`、合成哨兵、独立 CODEX_HOME 与诊断结果。业务代码/正式 DB/.env/日常
   Codex 配置及登录/共用程序未修改，没有重启正式服务或执行 Git 提交/发布。
3. **本轮验证**：根目录运行 `.\backend\.venv\Scripts\python.exe -B
   data\control\sandbox-align-20261013\inspect_elevated.py`，首次外层沙箱内 **退出 1**，
   子进程 `3221225794`（0xC0000142，DLL 初始化失败）。经执行审批在外层沙箱之外运行仅含
   只读 RPC 的同一脚本后能启动；诊断比较曾受可选 null 字段影响，按实际语义修正并保留失败记录。
   最终 **退出 0**，实际结果如下；该退出码不代表原生边界通过。

   | 检查 | 本轮实测 | 证据范围 |
   | --- | --- | --- |
   | config/read 与 profile/list | elevated；有效规则匹配；allowed=true | 只证明配置识别，未证明隔离执行 |
   | windowsSandbox/readiness | updateRequired | 执行前置条件未满足；未确定具体更新内容 |
   | command/exec / setup / model 调用数 | 0 / 0 / 0 | 未进行任务执行、系统初始化或付费模型验证 |
   | 日常 config.toml、auth.json、codex.exe 前后哈希 | 全部相同 | 文件保护核对；不替代日常 Codex 全部产品实测 |
   | 普通读取、私有拒读、越界拒写、L0、网络、超时/终止、输出上限 | 未运行 | 因 readiness 门禁停止，全部未验证 |
   | pytest/Ruff/前端构建/E2E | 未运行 | 业务实现未变化，不用无关绿套件替代原生证据 |

4. **用户核对指南**：读取本节及 `inspection.json`，预期 `status=blocked_at_readiness`、
   `readiness.status=updateRequired`、`protected_files_unchanged=true`，三类调用数均 0。
   本批不需要启动应用或操作正式数据；Python/Coder/Apply 没有放行，其它功能验收独立继续。
   若日常登录/配置异常或执行入口意外放行，反馈入口与错误，不发送凭据。
5. **已知阻断**：elevated 未就绪，A 未达到可接入验收标准。协议仅给状态枚举，没有说明需更新
   的具体配置/组件；没有据此认定 Windows 需要升级或管理员初始化一定有效。现有日常
   `.sandbox/setup_error.json` 的防火墙拒绝访问是历史记录，不是本轮系统操作或根因证明。
6. **风险与回退**：本批 App Server 已关闭，正式数据及日常文件保持原状；只读 RPC 检查未修改
   系统账户、ACL 或防火墙。更新前文档保存在本轮 `baseline`；回退仅核对本批文档增量，不动
   既有提案、未跟踪目录、业务和费用增量。诊断与证据保留在忽略目录，没有数据库回退需求。
   后续须先定位具体更新与恢复边界，再提出环境处理方案；机器级变更和 B/C 仍未批准。
7. **当前状态**：**BLOCKED_AT_READINESS**，本批未达验收标准；按计划停止，不进入后续接入，
   不将只读检查成功写成沙箱恢复、隔离有效或用户产品验收通过。

证据：`inspection.json`、`candidate-profile.json`、`protected-before.json`、`protected-after.json`、
`inspection-outer-sandbox-failed.json`、`inspection-profile-format.json`、`inspection-first-readiness.json`。
只读官方核对：[Windows sandbox](https://learn.chatgpt.com/docs/windows/windows-sandbox)、
[App Server](https://learn.chatgpt.com/docs/app-server)。官方说明 elevated 初始化需要管理员批准，
但本机 updateRequired 的具体更新与撤销范围未由这些资料确定。

## 正式验收进程启动（2026-10-13；等待用户实际验收）

用户明确要求“把全功能可用的进程拉起来，我先验收其它功能”。本次授权覆盖正式本机 API/Worker 的补丁加载、前端构建同步和打开验收入口；继续保留 Python/Coder/Apply 的沙箱门禁，不调用正式 probe，不扩展到下一开发阶段、付费模型测试、Git 提交或公开发布。

1. **完成内容**：使用既有 `scripts/serve.py` 启动正式 API 与独立 Worker，提供本轮修复后的后端和新前端构建。正式入口为 `http://127.0.0.1:8000`，保留原有 5 个 Project 及其历史；8013 无模型/Worker 的示例实例另行保留。通过 `scripts/open_app.py --port 8000` 打开私有正式入口，凭据未打印或放入查询串。
2. **修改范围**：没有新增业务实现或数据库迁移。重新构建前端并将构建文件同步到 `web/dist`，保留旧资源；按核对过的项目进程身份停止空闲的旧 API/Worker，使用隐藏窗口启动既有 supervisor。同步 README、七份相关真源说明与活动计划的当前运行事实。证据与保护备份在 `data/control/user-acceptance-20261013`。
3. **实际验证**：`npm run build -- --outDir <本轮目录>/web-build` **退出 0**，包含 TypeScript 编译和 Vite 构建；JS 751.25 kB、CSS 70.46 kB，大 chunk 提示保留。health=200/v0.3.0；runtime、settings、projects、learning-items、work-items 与首页均 200。Worker alive，模型凭据 configured=true，`execution_enabled=false`、`network_execution_enabled=false`。只读 Chromium 1223 检查 Learning、Work、项目、设置四入口全部通过，JavaScript 错误 0、HTTP 失败 0、写请求 0。首次浏览器检查误用导航标签作为设置页标题，定位实际标题后通过；没有修改产品或弱化断言。原库与启动前一致性备份的 **54 张非 runtime_state 表逐行一致**，revision=0014、integrity=ok、FK 0；运行状态表按正常启动刷新。启动与检查没有模型调用，未重新执行完整 pytest/E2E，因为源码没有新增实现变化。
4. **用户验收指南**：浏览器已打开，后续可用[私有正式入口](../data/control/open-learning-os-8000.html)或根目录 `.\scripts\open.ps1` 重开。依次检查 Learning 的独立保存/重开及项目内节点、Tutor 历史；Work 的手工任务与 Work Space；项目/Space 导航、材料读取和标注；Session 历史与生命周期提示；设置/用量及 Run 历史。AI 请求仅在你显式提交后按现有配置和预算执行。验收已保存内容的修改、归档和删除会影响正式数据，请选择你用于验收的对象；失败时反馈入口、操作和界面错误，不发送密钥。
5. **已知边界**：真实 Python/Coder/Apply 仍受原生执行器不可用阻断，不能宣称全功能真实执行可用。凭据已配置和 Worker 在线不证明供应商凭据有效或教学质量通过；本次没有代用户运行真实模型请求。跨关联 Project 完整掌握矩阵、跨上下文续聊、永久 GC 等未交付项保持原范围，不因服务启动变成已实现。
6. **风险与回退**：启动前无活动 Run、无待恢复应用 journal；先用 SQLite backup 取得一致性库并核验完整性/外键，另备份材料、应用目录、旧前端与修改前文档。备份 `before/learning.db` SHA256 为 `4d01ee1a1987274dbcb64d32d26b06a2b3312853ebf8f8c01cf31b6764d80fc4`。用户开始验收后可能新增业务和费用记录，不能直接覆盖回该旧备份；遇到问题先保留增量，只针对确实需要的代码/构建差异处理。没有改动日常 Codex 配置、系统权限或安装程序，未暂存/提交/推送/标签/发布。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`（其它已实现功能）。真实原生执行恢复仍为 BLOCKED。等待用户实际使用反馈，不自动进入下一阶段。

实际日志：`build.txt`、`preflight.json`、`api-smoke.json`、`browser-smoke.json`、`data-after-start.json`、`service-out.txt`／`service-error.txt`。服务由本轮后台 supervisor 保持运行；其启动 PID 为 47848，首次就绪 Worker PID 为 42844，PID 只是当时证据，不当作永久运行事实。

## Codex 接入隔离复核（2026-10-13；恢复阻断）

用户授权优先处理 Learning OS 项目内的 Codex 接入兼容问题，保护日常 Codex 的配置、登录状态和安装程序；未授权机器级初始化、系统权限修改、共用程序升级或正式执行放行。本次使用独立 `CODEX_HOME`、合成哨兵和任务专用临时目录，直接复用当前 `CodexClient`，没有付费模型调用。

| 本轮检查 | 实际结果 | 证据边界 |
| --- | --- | --- |
| 本机可执行文件与协议导出 | `0.162.0-alpha.17.2`；`app-server generate-json-schema --experimental` 退出 0 | 只读使用现有程序，协议写入隔离目录 |
| 实际客户端 `config/read`、`permissionProfile/list` | `learning_os` 被识别，filesystem 与 network 配置完整，stderr 无对应警告 | 生产参数构造没有复现旧诊断脚本的 profile 错误；不证明原生隔离有效 |
| `windowsSandbox/readiness` | `status=ready` | 该结果不能代替 MXC 命令执行与边界探测 |
| MXC `command/exec`，保留／移除 `outputBytesCap` | 两者均报 `native MXC is unavailable on this executor` | 删除输出参数未证明能解决当前阻断；不推断 elevated 对该字段的支持 |
| 相同可执行文件、相同 profile 的 CLI，显式 `windows.sandbox=mxc` | 退出 1，同样报执行器不可用 | 失败不限于 app-server；旧未显式选择 MXC 的成功命令不能证明 MXC 可用 |
| 当前 `_probe_profile(..., network_enabled=False)` | `ready=false`、`checks={}`，同样报执行器不可用 | 未运行到文件与网络边界检查；不称越界检查已完成或失败 |
| backend：`python -m pytest tests/test_sandbox_network.py tests/test_runtime_handlers.py -q --basetemp <隔离目录>/pytest` | **20 passed / 3.44s，退出 0** | 环境过滤、网络授权、过期／分模式 readiness、无沙箱拒绝执行及现有运行处理回归；不证明真实执行恢复 |
| 日常 Codex 的 `config.toml`、`auth.json`、共用 `codex.exe` 前后 SHA256 | 三者均一致 | 本轮未改动这些文件；日常 Codex 的全部交互功能未做产品实测 |
| 正式 `GET /runtime/status`，只读 | `sandbox_ready=false`、`execution_enabled=false`、`network_execution_enabled=false`、Worker alive | 未调用正式 probe；未重启服务或修改正式业务数据 |

**旧判断纠正**：2026-10-12 的 `diagnose_s6_mxc.py` 将路径直接放入 `permissions.learning_os`，漏了 `filesystem` 层；不能把它产生的警告归因于生产 `permissions_profile()`。当前配置实际支持 `mxc`／`elevated`，也不是不可配置的硬编码选择。通用 readiness 的 `notConfigured`／`ready` 不能单独解释 MXC 能力；更底层不可用原因仍未定位。官方说明 MXC 不要求管理员初始化，显式 MXC 在能力不可用时失败；本轮不把这种失败转换成系统配置授权。参考 [Windows sandbox](https://learn.chatgpt.com/docs/windows/windows-sandbox)、[Permissions](https://learn.chatgpt.com/docs/permissions)、[App Server](https://learn.chatgpt.com/docs/app-server)。

**完成与修改范围**：完成实际参数、协议、独立 CLI 和原生离线探测的隔离复核，更新本记录与活动计划，保留诊断证据；没有修改业务实现、模型、迁移或测试断言。后端全套、前端构建和浏览器套件本次未重跑，因为业务代码与前端没有变化；此前结果按其日期保留。

**用户核对路径**：可继续打开日常 Codex 检查登录、已有聊天与正常文件操作；Learning OS 设置应继续显示执行停用。Python 练习、Coder 和 Apply 尚不能进行真实产品验收。出现登录状态变化、普通 Codex 异常或 Learning OS 意外放行时，反馈入口和错误文本；勿发送凭据。

**风险与回退**：当前授权范围内尚未找到经证据证明有效的项目接入修复，不能宣称恢复。进一步安装／系统处理的范围及回退方案尚未明确，不自动实施；也未证明所有项目内办法均不可能有效。本轮仅两份既有文档变更，原文本已保存在 `data/control/sandbox-compat-20261013/baseline`，回退须逐段核对新增编辑；不需要数据库回退，不覆盖已有脏工作树。

**当前状态**：`BLOCKED`（真实原生执行恢复）。v0.3 三缺陷修复原有 `READY_FOR_USER_ACCEPTANCE` 状态不因此变成全面产品验收。证据目录为 `data/control/sandbox-compat-20261013`，包括 `rpc-before.json`、`rpc-confirmation.json`、`cli-mxc.json`、`targeted.txt`、`protection-final.json`；诊断使用的脚本和导出 Schema 均保留在忽略目录。没有提交、推送、标签或发布。

## v0.3 缺陷修复最终验证（2026-10-12；待用户产品验收）

本节为三项缺陷修复的最终证据。下方按日期保留旧批次验证，“正式库未切换”和 WAITING 等历史描述不代表当前状态。原大版本审查已定位为 [review.md](../data/control/audit-v03-20261012/review.md)；本轮证据保存在 `data/control/v03-repair-20261012`，不是新产品真源。

| 本轮命令/检查 | 最终实际结果 | 证明范围 |
| --- | --- | --- |
| backend：生命周期/runtime 全套及两条既有 Gateway 掩码用例（完整命令见本轮 validation-commands.txt） | **86 passed / 35.53s，退出 0** | 84 项生命周期/Worker 用例及2条相邻存储格式合同；原始/共享、来源、并发、摘要和故障 |
| backend：`python -m pytest -q --tb=short -p no:cacheprovider --basetemp <隔离目录>/cases` | **260 passed / 119.04s，退出 0** | 最后一次业务代码修改后的完整后端回归；比输入审查 202 项增加 58 项 |
| backend：`python -m ruff check src tests migrations` | **All checks passed，退出 0** | 源码、测试及迁移静态检查 |
| web：`npm run typecheck` | **退出 0** | TypeScript |
| web：`npm run build -- --outDir <本轮目录>/web-build-final` | **退出 0**，JS 751.25 kB / gzip 225.81 kB | 隔离构建，未覆盖 web/dist；大 chunk 提示保留 |
| web：`npm run test:e2e -- --workers=1` | **30 passed / 1.3m，退出 0** | 最终代码的隔离 API、浏览器回归；真实执行/回答仍未验证 |
| 正式库/服务只读核对 | **0014，integrity ok，FK 0；health 200 / 0.3.0；Worker alive；execution_enabled=false** | 正式切换现状，不能证明旧进程已加载本轮补丁 |
| 新隔离验收 API :8013 | **health/runtime 200；Worker false；execution_enabled=false；active/archived messages 200，redacted 410；正文从 overview 撤下** | 新代码实际进程、独立示例库，无 UsageRecord、无付费调用 |

最终日志：`handoff/targeted.txt`、`handoff/backend.txt`、`static-final.txt`、`completion-frontend/typecheck.txt`、`completion-frontend/build.txt`、`handoff-e2e.txt`、`final-readonly.json`。中途235/252/257项通过属于较早代码，completion/backend.txt曾有2条Gateway格式断言失败；已按原合同修正并保持原断言，最后全套260项通过。本机沙箱内Python `_ctypes` DLL、Node spawn EPERM 已按执行审批改在沙箱外运行，不改全局设置或安全断言；Task/AppError夹具错误先校正后重新RED，不算漏洞证据。

### 根因、修复与因果测试

1. **生命周期 P1**：共享读取检查了台账，原始 Router、聚合及 Context/Run 边界缺少同一规则。新增 `lifecycle/access.py`，按对象和动作判定；接入 materials/sessions/learning/work/projects/spaces、共享、上下文、队列和运行入口。项目写锁串行化 Annotation 与关闭，关闭确认重读 Session、Run/Approval 依赖。来源保护覆盖源 Session、历史源 Run/快照、冻结 Evidence、派生 Artifact/Proposal/Task 和掌握建议，保留归档 Origin 的独立使用与冻结快照。定向 RED 曾明确复现 17 个入口失败，复核补充的 13/2/3/5 个有效失败随后 GREEN。
2. **Worker 脱敏 P1**：RunEvent 脱敏没有覆盖 `str(exc)` 持久化。Worker先脱敏再截断，保留异常类；redactor补齐Authorization/JSON、短值、特殊字符和带空格引用值，按既有合同整段遮盖敏感赋值。API再次处理不改变已脱敏诊断。数据库、GET Run、事件/SSE、结构化错误与历史DB不改写共**9项合成故障回归通过**；短值3项、诊断稳定性7项的RED与Gateway旧格式失败均保留。
3. **最终删除 P2**：finalize_delete 预览却按 request_delete 确认。state.py 匹配目标 operation，graph.py 将 lifecycle state/revision 纳入摘要。Project/Space 的 archived → deleted_pending → deleted、错误 operation、依赖变化、revision 冲突、活动阻断和 deleted 不可复活共 **10 项回归通过**；未关闭摘要检查。

### 生命周期检查范围与边界

- Material：原文件列表/正文、标注读写、解释、两类练习生成、Context 冻结、Task 源材料、共享及 Project/Space 当前聚合。
- Session：列表、详情、消息/草稿读写、resume/patch/证据选择、共享消息/快照、Run/成果/事件读取、SSE 与取消控制；活动 Session/四类活动 Run 阻止关闭。
- Evidence：评价列表/决策、Session/Navigator 选择、模型输入、掌握历史/建议、跨项目冻结引用与缺少直接 Session 外键的历史 Origin。revoked 历史仍可读，新的使用阻止。
- Artifact/Proposal/Task：当前聚合、共享与版本入口、新版本/新关联、方案编辑/确认、Task 读取/排队，以及实际服务端结果 ID 指向的 Proposal 来源链。withdrawn 保留原版本审计。
- 检查的是持久化可信来源关系，不是任意文本去重或全库正文搜索。未验证真实模型返回、Python/Coder/Apply、物理 GC、外部导出/备份清除；没有增加生命周期管理 UI。无 source_run/快照/服务端结果关系的历史手工复制文本无法自动推断来源，不宣称已消除所有可能的文本副本。

### 账本、仓库与风险

正式库对象数量与审查一致：5 Project、10 Space、5 Session、11 Message、1 Task、1 Material、8 Artifact、12 Run、37 UsageRecord；活动 Run 0。settled **351,849 tokens**，budget.used 同值、reserved 0；37 条费用未知。本轮只读，没有业务数据修复或迁移。

S6-C 隔离账本仍为 settled **6,739 tokens**（3 条），超过历史授权 6,000 **739**；另有 1 条未知用量 reserved **6,995 tokens**，budget.used/reserved 与其一致，4 条费用均未知。活动 Run 0 不证明供应商无费用。历史授权上限在验证脚本中主要事后核对，Gateway 有 per-run/day 的事前预留门，但没有将此次 6,000 的整个验证工作流上限作为同一硬约束。最小后续建议：在发送前把工作流剩余额度与未决预留一并交给统一预算门，限制 max_output；未知用量经供应商证据核定，不释放为零。本轮只报告，不扩展预算实现。

主 Git 根为 `E:/learning work`，HEAD **3500e3f**；当前 **61 个跟踪文件变化、26 个未跟踪源码文件、暂存 0**。清单为 `git-manifest.txt`。README 与包元数据/锁文件的本项目版本同步为0.3.0，依赖不变。新增两条忽略规则只屏蔽 `/backend/data/` 与 `/backend/pytest-of-*/` 本机测试产物；未删除任何文件，0013/0014 迁移、lifecycle 模块、security.py、测试和 S5/S6 脚本仍待审查纳入。既有删除/修改保留，不能把整个 diff 当成本轮变更。保护基线 f986980 是 S6-0 快照，不是最终验收检查点；本轮36份精确基线备份保存在 baseline，不自动提交。

此前正式 Run.error 的凭据形状只读抽查匹配数为 0；这不证明任意格式的历史秘密都不存在。新 API 保护历史响应，正式历史行保留；如后续发现真实持久化秘密，需另外批准轮换与数据处理。正式 :8000 仍是修复前进程，本轮没有重启它；不要从它验证补丁生效。隔离 :8013 使用新代码，密钥为空、没有 Worker、Provider 指向不可用本机地址；预置问答明确标注“验收示例”。

### 用户验收、回退与停止

打开[本轮私有隔离入口](../data/control/v03-repair-20261012/acceptance-data/control/open-learning-os-8013.html)，进入 **127.0.0.1:8013**。若实例已停止，在项目根运行 `backend\.venv\Scripts\python.exe data\control\v03-repair-20261012\acceptance_server.py`，再打开上述文件；不要重复 --prepare 覆盖验收数据。生命周期缺陷由隔离 API 测试验证，用户不用删除正式历史来证明修复。

1. Learning 打开“隔离验收：独立学习”，修改/保存、返回列表、刷新重开；应保留内容且无需 Project/Runtime。
2. Work 打开“隔离验收：手工任务”，保存并更改进度；应保留且不创建执行 Run。
3. Projects 打开“v0.3 修复验收（隔离示例）”，查看来源学习区/交付区、Material example.py 和用户笔记；原有导航、代码/Markdown 展示应正常。
4. 重开“可继续的历史示例”和“已归档的只读历史”，预置消息应在原 Session；归档继续/修改应明确提示只读，已隐藏正文不应出现在当前列表/共享正文。示例回答没有真实模型调用。
5. 在 Work Space 审阅“可编辑方案”，可编辑或明确确认创建交付 Task；真实运行应保留沙箱禁用提示，审阅/Apply 门不被自动跳过。该实例没有 Worker；不用于真实 Tutor/Navigator/模型生成验收。

反馈请包含入口、具体操作、预期/实际结果与报错文案。真实模型、沙箱、外部发布仍未验证/未授权。回退仅比较 baseline 与本轮精确文件差异，先保留新增用户编辑、验收库和账务；不整仓 reset、不以旧数据库覆盖增量。正式恢复流程继续使用 S6 的一致性备份与增量保护规则，本轮无需数据库回退。

**当前状态：READY_FOR_USER_ACCEPTANCE。** 待最终用户实际产品验收；不执行下一阶段、正式补丁加载、Git 提交/推送/标签或发布。

## 跨 Workspace 授权缺口修复（2026-10-11，Lead 亲自复跑验证）

用户 2026-10-11 授权修复 AI 链路审计中的 1 号阻断项（动作授权缺口）。范围为**纯授权校验与负向测试**，不含任何 AI 链路功能，也不改变同 Workspace 的既有行为。

| 项 | 结果 |
| --- | --- |
| 修复前实测（外 Workspace 调用者） | `POST /sessions/{id}/messages` → **201**（写入消息 + 建 chat Run + 冻结他人项目上下文）；`GET/PUT /sessions/{id}/drafts/...` → **200**（读到并改写他人草稿 revision 2→3）；`POST /assessments/{id}/decision` → **200**（把他人证据改成已确认）；`GET /assessments` 返回全库行；`PATCH /sessions/{id}/evidence` → **200** 且响应体是他人 Session 的 serialize（标题/焦点/状态） |
| 修复内容 | `sessions` 域 4 处补 `require_owned_space`（`send_message`、`get_draft`、`put_draft`、`replace_evidence`）；`assessments` 2 处补 `require_owned_project` 与 Workspace 过滤 |
| 约定来源 | `require_owned_space`（`src/content_sharing.py:67`）经 `require_owned_project` 抛 `NOT_FOUND`/404，与既有 `list_messages` 一致（读自源码，非假定） |
| 测试 | 新增矩阵用例 `test_session_endpoints_reject_cross_workspace_callers`；RED 为 `assert 201 == 404`。`replace_evidence` 原属 open item，经 Lead 批准纳入，属一次记录在案的偏离（原定 5 个端点 → 6 个），其断言由 Lead 补入 |
| 回归（**Lead 亲自跑**） | 定向矩阵 **1 passed**；全量 `pytest -q` → **159 passed / 93.61s**；`ruff check src tests migrations` → All checks passed |
| 副作用边界 | 被拒请求未产生 Message/Run/SessionEvidence，他人草稿 revision 与 Session 标题不变（用例断言） |
| 数据边界 | 正式库未连接未迁移，仍 `20261009_0003`（size 4124672 / mtime 2026-10-10 12:11:37 未变） |
| 工作树清理 | 删除 Codex 测试遗留的 `.task-temp/`（89 文件 / 31.2 MB）与 Office 锁文件 `~$26-10-09-v0.3-domain-upgrade.md`，并把 `.task-temp/` 加入 `.gitignore` |

遗留（**未修**，建议独立批次）：`GET /nodes/{id}/mastery`、`GET /graphs/{id}/versions`、`POST /graphs/{id}/generate` 仍为裸 `require_entity`；且给 mastery 端点补校验会暴露 `resolve_mastery_scope` 的既有 NO-OP 缺陷——`lock_project` 已在其前面 404，新校验不会真正触发。

## AI 链路检查（2026-10-11，只读审计；发现阻断，未修复）

用户原文：“OK，接下来检查一下目前Ai功能的各个链路是否正常”。本轮授权为链路检查和隔离验证，不是修复、恢复完整 AI、正式迁移、付费模型/原生执行或 S3–S6 实施授权；没有把这句 OK 扩写为 S2-A/B/C 详细产品验收。沿用 sliver-vibe-coding 的项目体检方式与 systematic-debugging 根因调查。

**结论：当前 AI 链路不能判定全部正常。** 当前 5184/18824 是 S2-B/C 隔离验收环境，不是正式运行环境：本轮实际 GET runtime/status 返回 worker.alive=false、sandbox_ready=false、execution_enabled=false、network_execution_enabled=false；codex_available=true 仅表示找到程序，不证明原生沙箱可用。只读隔离库 head=0012、execution_run=0、usage_record=0、provider_config 尚无行、独立 deepseek.dpapi 文件不存在；没有读取或复制正式密钥，未凭文件存在性宣称真实凭据有效。未启动 Worker 进程或修改其运行状态。

### 逐链路结果

| 链路 | 实际路径与本轮证据 | 结论 |
| --- | --- | --- |
| Session 聊天 / SSE | UI send → POST messages → freeze_context → chat → handle_model/Gateway → Message/Artifact；已有模拟 provider 的历史截断、落库、事件与网关用例本轮通过 | 基本适配有证据，当前运行环境无 Worker；证据丢失、scope 串读和草稿回填缺口使其不能判定完整正常 |
| 地图生成 | POST graphs/{id}/generate → graph_generate → JSON/GraphCandidate → draft → 用户 confirm；入队与手工候选确认回归通过 | handler/入口存在；本轮没有运行真实模型生成，不以手工候选通过代替 AI 生成验收 |
| 材料解释 | POST materials/{id}/explain → 快照/hash/行号 → explain → 文本 Artifact | 后端入队与快照检查通过；前端 async 缺 catch/busy，错误提示整合缺失（静态确认）；真实回答未验证 |
| 材料生成练习 | POST materials/{id}/practices/generate → exercise_generate → Python/JSON 校验 → Practice/CodingConfig | 模拟生成及答案隔离通过；Reading-only 请求 409，UI 可点击；当前 Session 参数错放并被忽略，节点/Session 上下文断接已隔离复现 |
| Python 练习运行 | POST practices/{id}/attempts → exercise → 原生沙箱固定 Python unittest → Attempt/报告 | 取消/沙箱拒绝/测试报告判定回归通过；当前沙箱未通过，真实执行不可用；该链不调用模型 |
| 分级提示 / 查看答案 | hints → hint → Gateway；solution 是显式 GET 存储答案，没有模型 Run | 提示入队、答案隔离有回归；真实提示未验证，查看答案不列为 AI 调用 |
| AI 掌握度评价 / 确认 | POST nodes/{id}/assessments → mastery_assess → Assessment/pending MasteryProposal → 用户确认 | 有已完成 attempt 时 API 201，隔离 Worker.execute 在 provider 前 AttributeError→failed；当前 UI 没有评价/证据/掌握候选确认入口，完整流程不可用 |
| Navigator | POST projects/{id}/navigator → navigator → 验证最多 3 个允许引用 → 建议列表 | 路由/handler/展示存在；UI 固定 assessment_ids=[] 且无选择控件，本轮未验证真实模型结果，不宣布正常 |
| AI Proposal | POST proposals/generate → proposal → draft → 用户确认 Task | 审计时缺少可达生成入口；R4 已补 Work 表单并以浏览器验证只排队、打开 Run 详情。真实 Provider 生成与 Proposal 持久化未验证 |
| Codex Task 执行 / 验收 | Proposal Task runs → coding → 沙箱/隔离副本/Codex/Run Bearer 网关 → awaiting_review → 用户 Apply | R4 已补 Work 必经对象的 Workspace 校验、Run/成果重开入口和 RunPanel 人工审阅勾选；浏览器用隔离回放验证 UI。真实 Coder、原生沙箱、测试报告生成及真实 Apply 未验证；当前 app-server 执行器返回 MXC 不可用 |
| 独立 Learning / Work 与共享只读 | 独立入口仅基础内容/任务生命周期；共享 Session 只读，显式返回有效来源才继续 | 这是已确认产品边界，不归类为 AI 回归；不擅自扩展独立 Tutor、manual Task 执行或跨 Context 续聊 |

所有当前 Run kind 均有 handlers.py 的分派，未发现“已入队但没有 handler”。AgentDefinition 的策略字段目前主要记录角色/版本，实际规则由固定代码与 Gateway PURPOSE_RULES 执行，不把 AgentDefinition 存在当成完整策略管线。

DeepSeek 当前官方 [Responses API](https://api-docs.deepseek.com/api/create-response/) 与[调用指南](https://api-docs.deepseek.com/guides/responses_api/)确认 /responses、deepseek-flash、完整历史 input 与语义 SSE；代码中的接口和模型名符合该合同。此项是官方合同核对，没有向 provider 发送请求，不能证明密钥、网络、模型质量或真实预算结算。

### 已核实问题与排序

1. **P1 / 动作授权：Workspace 校验未闭合。** sessions/router.py:153 的 send_message 没有 GET/resume 所用 require_owned_space，freeze_context 只验对象同 Project，queue.create_run 不验默认 Workspace。隔离同一所有人的第二 Workspace 复现：GET Session=404，而 POST messages=201/queued。没有真实发送该内容给模型。其他 AI 路由（generate、hint、explain、Navigator、Proposal/Task runs）存在同类静态缺口，需按各自责任模块核验；不是匿名外网攻击证据。先修授权，再开放真实 AI。
2. **P1 / 评价确定失败。** runtime/domain_handlers.py:150 访问 PracticeAttempt.project_id，但 models/practices.py:38 的 PracticeAttempt 继承 Entity，没有该字段。有效非空 attempt_ids 的 API 201；隔离直接调用 Worker.execute 后 status=failed、error="'PracticeAttempt' object has no attribute 'project_id'"，provider_called=false。没有后台 Worker 进程。无 attempt 分支不证明有证据评价正常。
3. **P1 / 掌握度范围进入 AI 时串读。** agents/context.py:102–104 未选 scope_key，domain_handlers.py:307 的评价提案基线读取也未选 scope。本轮节点 Project=learning、general=mastered，发节点消息后的冻结 mastery 却为 mastered/revision=1，且无 scope 字段。只读 UI scope 显示修复不等于这条 AI 上下文已修好；评价确认可能错误冲突/引用错误基线，后者为静态风险，未真实生成提案。
4. **P2 / 选入证据未进入聊天。** sessions/router.py:221–235 写 SessionEvidence；发送 :175 不读取或传 assessment_ids。本轮 selected_rows=1，chat Snapshot.evidence_refs=[]。模型输入只读这些 refs，用户选入记录没有进入该次对话。
5. **P2 / 生成练习上下文和能力条件错接。** DomainWorkspace.tsx:1287 把 active Session ID 当 domainApi.ts:330 的 node_revision_id；practices/router.py:146 的自由 dict 不读取此字段或 session_id。Combined Space 请求201，但 Run.session_id=null、input 无 node revision；Reading-only Space 请求409，前端仍显示按钮。实际 /practices/generate 路由存在，不将路径404误报为问题。
6. **P2 / 发送后草稿未清。** 发送 API 成功后服务器 message_composer draft.content 仍非空、revision=1；DomainWorkspace.tsx:439 只清本地 composer 并置 draftDirty=false，:218–235 每1.8秒重读会回填旧草稿。服务器残留已复现，页面回填是源码因果证据，未新增浏览器录屏。
7. **P2 / 其他前端 AI 流程缺口。** 当前 UI 仍不调用 domainApi.assess/assessmentDecision/masteryDecision/sessionEvidence、不展示 pending 评价与掌握候选；Navigator 没有证据选择；材料解释的直接 async 不进入现有错误提示。AI Proposal 可达入口已由 R4 增加，但真实生成未验证。R2 已将 learning+work 组合 Space 普通聊天选择为 Tutor；真实模型行为后果仍未验证。不能要求用户用 API 代替已承诺的产品路径。

### 新鲜验证、范围与保护

- 后端责任回归：在 backend 运行 `.\.venv\Scripts\python.exe -m pytest -q tests/test_gateway.py tests/test_runtime_handlers.py tests/test_runtime.py tests/test_contextual_learning.py tests/test_business_api.py tests/test_domain_api.py` → **69 passed / 23.68s，exit 0**。TEMP/TMP 指向 data/control/ai-chain-audit-20261011/temp，数据均为隔离夹具。证据 [offline-regression.txt](../data/control/ai-chain-audit-20261011/offline-regression.txt)。没有新增测试文件、重复全量构建或变更断言。
- 复用现有 business_client fixture 和真实路由/ORM/Worker 方法的 6 项受控复现 → **exit 0**，证据 [isolated-reproductions.json](../data/control/ai-chain-audit-20261011/isolated-reproductions.json)。这表示缺口已核实，不是产品功能测试通过。第一次诊断夹具误用非法 Assessment.kind=manual 触发 CHECK，改为已有合法 self_report 后完成；该 exit 1 不计产品问题。没有改实现或持久化测试代码。
- 运行状态只读证据 [runtime-safe.json](../data/control/ai-chain-audit-20261011/runtime-safe.json)，仅记录状态和计数，不保存密钥、控制凭据或原用户正文。
- 本轮未重跑浏览器、类型/构建、真实 DeepSeek、Codex、沙箱探测或正式切换。上批 158/18 通过只是历史范围，不替代本轮各条 AI 的实证；本轮 69 项通过也没有覆盖上述失败组合。
- 未修改业务代码、配置、数据库 Schema、测试或 Git；受控写入仅在新诊断库，当前验收库仅 GET runtime/status 与只读统计。正式 data/learning.db 未连接，仅文件哈希比较；旧删除、来源、mastery scope、执行链均未修复或重构。

### 推荐下一步与停止

推荐下一批先闭合 AI 动作 Workspace 校验、评价 attempt 取归属与 scope 查询、Session 证据冻结这组后端合同；之后再修前端参数/草稿/缺失入口。修复前给出局部九要素方案，用户批准后实施与阶段统一回归。当前不启动既有有队列环境的 Worker；真实模型/沙箱验证应另在新隔离环境、明确费用/预算/调用范围并保护执行沙箱后进行。

本轮仅完成检查、复现与证据记录；未执行上述修复。`WAITING_FOR_USER_ACCEPTANCE`，等待用户确认检查结论或另行授权修复/真实验证。

## S2-B/C 合并技术交付（2026-10-11，等待用户统一产品验收）

用户已授权 B→C 合并实施并自行推荐产品选项；另回复“OK，按你的来，继续吧”，接受本轮来源组织删除返回 409 的临时保护。中间验收节点的例外仅用于本批，不永久修改 AGENTS.md，不补写 S2-A 用户验收，不授权 S3–S6。

### 实际实现与验证边界

- B 四类：Material、Session、已确认 Assessment/Evidence、accepted/project Artifact 的多 Project/Space 关联、去重、只读原身份/历史/版本、移除单关系及 Workspace/目标校验。共享 Session 不 resume、不改 revision、不生成消息/快照/Run；材料安全读取仍使用原快照，不搬迁/复制内容或改 Origin。
- C：Space 内手工 Task、手工地图候选（用户确认后生效）、材料导入、Session 创建/重开。Task 保留 Origin=work、四个归属字段为空，只追加当前 Space 关联；地图确认保留旧节点/边，公开接口不能通过 source=model 选择可信后台路径；材料失败 rollback 并清理本次孤立快照。材料仍只有原 Project 来源，当前 Space 是关联，不能声称补出不可变 Space Origin。
- C-AI 的有限范围：保留原 Project/Space 的显式 Session 对话/图候选生成入口、既有用户确认机制。没有新增跨上下文续聊、共享材料的跨项目 AI、Agent/Run 类型、Worker、预算或执行能力。没有运行真实模型或沙箱；这部分仅入口与既有适配回归，不声称 AI 服务可用。
- 追加冻结迁移 0012（父 0011），只创建四张关联表与 content_retention，不重建既有表。ContentRetention 是持久化来源删除保护，不是授权或内容身份真源；解除全部关系后仍保留，删除前追踪后续真实历史/FK/文件依赖，不扫描任意模型 JSON 制造保留。旧未共享且非本轮新建保留内容的删除行为/测试保持。

### 本轮命令、退出码与因果证据

所有 pytest/npm 使用仓库内本批 TEMP/TMP。浏览器使用 Chromium 1223 的指定路径、隔离 API/数据、--workers=1；所有构建显式 outDir 到 data/control，不写 web/dist。

| 本轮检查 | 实际结果 |
| --- | --- |
| B 最小 RED | 四个新增关联用例因端点缺失失败：4 failed，exit 1；复用既有 test_domain_api.py |
| B 责任回归 | `pytest -q tests/test_domain_api.py tests/test_domain_models.py tests/test_domain_migrations.py`：65 passed / 25.67s，exit 0；含迁移原表逐行保真、约束、删除保护、历史/文件依赖、证据/成果权限 |
| C 最小 RED | 4 个缺失创建/越权失败门，exit 1；公开 source=model 绕过用例先失败（201，预期 404），修复后通过；复用既有文件 |
| C 责任回归 | `pytest -q tests/test_business_api.py tests/test_contextual_learning.py`：17 passed / 7.78s，exit 0；含真实 SQLAlchemy commit 故障注入、文件清理与图边 FK 顺序 |
| 启动门禁 | `pytest -q tests/test_schema_startup.py`：新 head 和旧 0011 拒绝启动先 2 failed，随后 5 passed / 1.38s，exit 0；旧库 dump 不变 |
| 完整后端（主 agent） | `backend: .\.venv\Scripts\python.exe -m pytest -q`：158 passed / 68.15s，exit 0；原始输出 data/control/s2bc-20261011/backend-full.txt |
| 最后权限/依赖复核（主 agent） | `pytest -q tests/test_domain_api.py -k 'sharing_rejects or later_dependency or run_file_origin'`：3 passed / 21 deselected / 2.36s，exit 0；覆盖最后权限/历史依赖改动 |
| Ruff / 迁移链 | `python -m ruff check src tests migrations`：All checks passed，exit 0；`python -m alembic heads`：单 head 20261011_0012_content_associations，exit 0；未连接正式库 |
| 初次集中浏览器（主 agent） | `npm run test:e2e -- workspace.spec.ts contextual-learning.spec.ts --workers=1`：16 passed / 2 failed / 58.7s，exit 1；输出 data/control/s2bc-20261011/browser-full.txt。失败保留，不作为最终通过 |
| 浏览器失败修正 | 项目数增加使旧“查看结构”定位多义，改为按本用例项目标题定位；掌握度通用状态被 action.refresh 引发的后台 graph 读取覆盖为项目状态，基线 ZIP 证明旧页面已有竞态。加强现有用例，等真实刷新响应与渲染后 RED 稳定失败；页面按 node_revision_id+scope 保存读取结果，CAS 使用对应 revision，不改后端或作用域语义。原断言保留 |
| 定向浏览器 GREEN | 两个失败用例修复后 2 passed / 14.4s，exit 0 |
| 最终完整浏览器（责任 agent） | 同上两个 spec、--workers=1：18 passed / 53.0s，exit 0；覆盖三入口、共享 Session/材料、来源精确继续与不可用拒绝、Space Task/Session/材料/节点创建、既有掌握度切换 |
| 最终类型与构建（责任 agent） | `npm run build -- --outDir ../data/control/s2bc-20261011/frontend-build`：exit 0，含 tsc -b；当前 index 引用 JS 730,993 bytes、CSS 69,988 bytes。保留既有 >500 kB chunk 提示；web/dist 仍为 10-10 12:06 的旧生成物 |
| 独立验收运行检查 | API 18824 health=ok，前端 5184 HTTP 200，本机控制认证的 Project 列表可读；仅新验收库 head 0012，foreign_key_check=[]，integrity_check=ok，execution_run=0，exit 0。首轮诊断误写 run 表名导致 exit 1，修正为 execution_run 后通过；不是运行代码故障 |
| 保护检查 | 本轮保护基线的 AGENTS/runtime/agents/model_gateway/原领域模型共 21 个路径哈希无变化；Git HEAD df1fc72、提交数 1，未执行任何 Git 写操作。正式 learning.db 大小/mtime/hash 与基线完全一致，本轮未连接 |
| 文档与差异 | 六份文档 38 个本地链接全可解析，0 尾随空白，exit 0；阶段/授权/停止与宪法哈希检查通过。相关已跟踪责任文件 git diff --check exit 0（仅 LF/CRLF 提示） |

没有新建测试文件；新增用例均复用现有 6 个后端文件与 2 个浏览器文件。启动 bootstrap 的既有 head 断言随追加迁移更新到 0012；项目浏览器定位只限定本用例数据；掌握度用例增加稳定等待和断言，没有削弱原语义。模型/沙箱、正式旧数据切换、跨关联 Project 状态矩阵、真实付费调用均未执行/未验证。只读独立复核不当作额外测试通过。

### 用户验收入口与操作

私有启动文件：[打开本轮隔离验收入口](../data/control/s2bc-20261011/acceptance/control/open-learning-os-5184.html)。前端 http://127.0.0.1:5184/，API http://127.0.0.1:18824/。浏览器首次须通过本机私有 HTML 获得控制凭据；不要复制文件正文或带凭据链接。本轮是新验收库，不显示正式库历史。进程已启动，未启动 Worker；若进程退出，只用本批 acceptance 数据目录启动 API/Vite，不运行默认 start.ps1 或升级正式库。

若上述进程已退出，在两个 PowerShell 窗口分别启动（只使用本轮隔离目录）：

```powershell
$env:LEARNING_OS_DATA_DIR = 'E:\learning work\data\control\s2bc-20261011\acceptance'
$env:LEARNING_OS_DEEPSEEK_API_KEY = ''
$env:DEEPSEEK_API_KEY = ''
& 'E:\learning work\backend\.venv\Scripts\python.exe' -m uvicorn src.main:app --app-dir 'E:\learning work\backend' --host 127.0.0.1 --port 18824
```

```powershell
Set-Location -LiteralPath 'E:\learning work\web'
$env:LEARNING_OS_API_ORIGIN = 'http://127.0.0.1:18824'
$env:TEMP = 'E:\learning work\data\control\s2bc-20261011\root-temp'
$env:TMP = $env:TEMP
npm run dev -- --host 127.0.0.1 --port 5184 --strictPort
```

1. Projects 建两个 Project/Space。进入其中 Space 的“直接创建”，新建手工 Task：Work 列表可重开、编辑和改基本状态，返回 Space 仍是同一任务，没有自动执行。
2. 在有 learning 能力的 Space 保存手工节点候选：确认前地图不变，确认后新节点出现，旧节点/边仍在；有待确认候选时先确认或拒绝再提交下一版。
3. 在 Space 导入材料、创建命名 Session：材料只关联当前 Space；Session 列表可重开，新建不自动发送消息。模型按钮不属于本轮真实 AI 验证，未启动 Worker 不会执行队列。
4. 从第二个 Project/Space 的“共享内容”显式关联上述 Material/Session：查看同一内容、材料快照或原历史，显示来源与当前浏览 Context。共享 Session 为只读；明确返回来源才允许继续，来源 Project/Space 不可用时应明确拒绝。
5. Project 汇总同内容去重；移除其中一条关联，其他关联及原内容仍在。删除仍承载本轮保留内容的来源 Project 返回 409 说明，而不是删除内容。删除仅作为关联目标的其他组织，只清理目标关系。
6. Evidence/Artifact 共享要求已有用户确认的证据、accepted/project 成果；新空验收库不伪造这些成果。此类权限、撤销、原版本/历史和掌握度不变由隔离 API 用例覆盖；若要实际产品体验，需要另经授权产生或导入符合条件的数据，不自动调用真实模型。

### 已知限制与恢复

- 来源 Project 尚不能完成删除：临时 409 保留保护已获接受；移除全部关联也不解除保护。旧未共享/非本轮保留内容仍有历史级联删除，不能宣称整体生命周期已安全，完整来源解绑与恢复对账留 S5。当前没有 Space DELETE 接口。
- S2-A 只支持 general 和节点原 Project，任意关联 Project 状态矩阵与上下文汇聚未选 scope_key 的既有集成风险仍保留；本轮只修页面显示竞态，不改该合同。
- S2-C 创建 LearningNode 仍依赖已有 Space Graph 与原 Project 归属，未做领域归属大迁移；材料没有新增不可变 Space Origin。跨上下文续聊、文件应用、执行/预算、Memory/RAG 均未交付。
- 保护快照为 data/control/s2bc-20261011/preimplementation-source.zip 与 baseline-hashes.json，不含正式 DB、密钥、凭据；部分最小 RED 用例已在快照前加入，不能当作全部测试的原始快照或已验收稳定检查点。恢复只逐文件核对本批精确差异，不整仓覆盖、不执行 Git 回退；验收库新增内容/关联先保留，再讨论快照恢复。0012 downgrade 拒绝，不未经批准删除新表或覆盖数据库。

状态：`WAITING_FOR_USER_ACCEPTANCE`。技术交付完成，不表示用户验收通过；不开始 S3 或任何下一批次。

## S2-B/C Codex 接手核对（2026-10-10 历史；冲突已于 10-11 接受临时保护后解除）

- 用户明确授权 B→C 合并实施、明日统一产品验收，并委托 AI 按推荐选择顺序及有限 AI 范围；授权与九要素方案记录在[活动计划](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)最新接手节。没有修改长期宪法，没有补写 S2-A 的用户验收。
- 本轮实际只读命令：`git status --short --branch`、`git log -1`、`backend: .\.venv\Scripts\python.exe -m alembic heads`（exit 0，单 head `20261011_0011_mastery_scope`）、相关源码/测试/文档读取，以及正式库 Get-Item/Get-FileHash；没有数据库连接、Git 写操作或业务代码改动。
- 正式库文件核对仍为大小 4,124,672、mtime `2026-10-10 12:11:37`、SHA256 `E3EE18D5B6CB7C943EC1821CD76B481866778E37BC0B22A9EF1B8C11408378AB`。revision 0003 只引用既有记录，不声称本轮读取库内状态。
- 阻断证据：Material/Session/Assessment/Artifact 的来源 Project 外键仍 CASCADE，Session/ContextSnapshot 还受 Space 引用级联影响；delete_project 会清理材料/Run 文件；既有删除测试要求来源材料快照消失。只加关联表不能实现来源组织删除后保留内容与历史。推荐临时阻止承载共享/新建保留内容的来源组织删除（409），完整生命周期留 S5；该产品限制未获确认，尚未实现。
- 另记录 S2-A 有限边界：API 只接受 general 或节点原 Project，其他关联 Project 返回 404；上下文汇聚的 mastery 查询未显式选 scope_key。本轮不修改这些语义，不把 Lead 技术通过外推为完整状态矩阵或 AI 集成已验证。
- B/C 未实施，未进行 RED/GREEN、后端测试、前端构建、浏览器或真实模型/沙箱验证；本轮文档检查仅证明条款、链接与差异。Lead 的历史测试证据保留在下节，不冒充本轮结果。
- 文档验证：四份已跟踪文档的 `git diff --check -- docs/API_CONTRACT.md docs/PRODUCT.md docs/DEVELOPMENT_PLAN.md docs/VERIFICATION.md` exit 0；六份修改文档的 Python 链接/空白检查首轮 exit 1，发现活动计划三处旧链接误从计划目录解析 backend 路径，修正为 `../../../backend/...` 后复查 **36 个本地链接、0 缺失、0 尾随空白，exit 0**；最新方案九要素及授权/实施/验收分离检查通过。文档文件哈希比较仅六份发生改变，AGENTS.md 未变；正式库末次大小、mtime 与 SHA256 同基线，Git 提交数仍为 1。

状态：`WAITING_FOR_CONTRACT_RESOLUTION`。当前只完成文档与方案，不是 B/C 交付完成。

## S2-A 状态隔离（2026-10-11 实施完成，Lead 复核通过，等待用户验收）

粒度 A：通用状态 + 每 Project 状态（同 Project 各 Space 共用）。`mastery_state` 增加非空 `scope_key`（`'general'` 或 `'project:<id>'`），唯一键改为 `(user_id, node_id, competency_version, scope_key)`；既有行全部回填为 `project:<原 project_id>`，**不生成任何 general 行**；掌握度读写接受并返回 `scope`，默认值等于改造前行为。

| 检查 | 结果（含 Lead 亲自复核项） |
| --- | --- |
| 最小 RED | 4 个相关测试文件：**6 failed / 51 passed**（基线 49 passed）。失败均为功能缺失：`Unconsumed column names: scope_key`、响应缺 `scope`、head 仍为 0010、非法 scope 返回 200。原始输出 `data/control/s2a-state-evidence/red-focused.txt` |
| 定向 GREEN | 同 4 文件 **57 passed / 22.48s，exit 0**（`green-focused.txt`） |
| 后端全量（**Lead 复跑**） | `pytest -q` → **140 passed / 59.85s，exit 0** |
| Ruff（**Lead 复跑**） | `ruff check src tests migrations` → All checks passed |
| 迁移链（**Lead 复核**） | 单 head `20261011_0011_mastery_scope`；`down_revision = 20261010_0010_task_associations`；base 0001 |
| 迁移保真 | 新用例 `test_mastery_scope_migration_preserves_every_mastery_row_and_backfills_scope` 通过（在 Lead 全量回归中）；独立脚本证据：行数 3→3、仅新增 `scope_key`、11 个原列逐行相等、其余表逐行相同、`backfilled_scope=project:p1/p1/p1`、`manufactured_general_rows=0`、`foreign_key_check=[]`、`integrity_check=ok`、iterdump 240→240 行；报告 `data/control/s2a-state-evidence/migration-preservation.json` |
| 前端 | `npm run typecheck` exit 0；隔离构建 `data/control/s2a-state-web-build-20261011-final` exit 0（JS 716.58 kB / gzip 216.78 kB，CSS 69.99 kB / gzip 17.67 kB），**未写入 `web/dist`**（Lead 复核仍为 10-10 12:06 的 `index-BNk8EL1z.js`） |
| 浏览器 | `contextual-learning.spec.ts workspace.spec.ts --workers=1` → **15 passed / 49.3s**；改动后复测 contextual-learning → 3 passed / 17.2s |
| 数据边界（**Lead 复核**） | 正式库 `learning.db` 大小 4,124,672 / mtime `2026-10-10 12:11:37` / `SHA256=E3EE18D5B6CB7C943EC1821CD76B481866778E37BC0B22A9EF1B8C11408378AB`，与开工前一致；仍 `20261009_0003`，未连接未迁移；无残留监听端口 |

迁移机制：单条冻结迁移内受控重建（DDL 写死在迁移文件，不 import 应用模型）；要求连接 `PRAGMA foreign_keys=0` 否则拒绝；列名由 `PRAGMA table_info` 枚举做全列复制；双向 `EXCEPT` 对账、行数与归属可解析校验；随后 DROP/RENAME/重建索引；最后 `foreign_key_check` 与 `integrity_check`，任一失败即 raise。`downgrade()` 主动拒绝。

适配过的既有测试（保留原意）：① 0010 迁移用例改为钉住 `TASK_ASSOCIATION_REVISION`（0011 会重建 `mastery_state`，其保真改由新用例覆盖）；② S1-W 迁移用例把 `mastery_state` 从整表比较中显式拆出，并新增 11 个原列逐行相等断言；③ 迁移测试 `insert()` 辅助为 NOT NULL 无默认值的 `scope_key` 补 `project:<project_id>`。

需用户确认的口径：`project:<id>` 只接受节点自身所属 Project（其他 Project 404）；若产品需要"跨 Project 查看同一节点的状态矩阵"，须改口径。另确认 `learning/router.py:315` 的退化分支已随本批重写消失。

## S2-WT 手工 Work Task 多 Project / Space 关联（2026-10-10，技术交付完成，用户已验收）

S2-A 关联半区的第二个批次：手工 Task 可关联多个 Project/Space，Project 汇总去重、Space 只显示自己的、各入口打开同一 Task，移除关联或删除组织只移除关系。**未改动 Task 表结构与既有约束**，新增独立关联表 `task_association`（追加迁移，不重建）。

| 检查 | 最终结果与覆盖 |
| --- | --- |
| 最小 RED | 实现前 4 failed：关联端点缺失、`task_items` 缺失、`task_association` 表缺失、启动 head 未更新 |
| 后端完整回归 | `backend: .\.venv\Scripts\python.exe -m pytest -q`：**136 passed / 62.03s**（本批 +3）；含关联读写、多 Project/Space 去重、跨 Workspace/无效目标拒绝、删除 Project 保留 Task、0009→0010 隔离迁移与降级保护、启动门禁 |
| 后端 Ruff | `ruff check src tests migrations` 与 `ruff check scripts`：All checks passed |
| 前端类型检查 | `npm run typecheck`：退出 0 |
| 前端构建 | `npm run build -- --outDir "E:\learning work\data\control\s2wt-web-build-20261010"`：退出 0；JS 715.74 kB（gzip 216.42），CSS 69.99 kB（gzip 17.67）；**未改写 `web/dist`** |
| 浏览器回归 | `npm run test:e2e -- workspace.spec.ts contextual-learning.spec.ts --workers=1`：**14 passed / 49.2s**（含新增 S2-WT 用例） |
| 数据边界 | 迁移为追加式 0009→0010，唯一约束/CHECK 拒绝重复、空目标与双目标；验收演示库由 S2-LA 演示库副本升级而来，原库未动；正式库保持 `20261009_0003` |

两次测试适配说明：既有 0009 迁移用例原先以 `"head"` 为升级目标，head 变为 0010 后其降级断言会先触发 0010 的拒绝，改为钉住自身 revision（断言未削弱）；新增浏览器用例首跑因同一次运行中 S2-LA 用例创建的项目造成「查看结构」匹配两处，改为按项目标题限定作用域后定向重测通过，再跑完整回归。

### 用户验收步骤与实际入口

隔离 API `127.0.0.1:18822`、前端 `127.0.0.1:5183`，私有入口为本机 `data/control/s2wt-acceptance-20261010-18e7501e872e4596/control/open-learning-os-5183.html`（凭据仅经 fragment 交付，不打印、不进 URL 查询参数）。**不得启动 Worker**：该演示库含一个 queued 的 `navigator` Run（`usage_record=0`）。

验收路径：Work 新建任务并保存 →「管理项目关联」添加 Project 与同项目 Space → 项目结构确认只出现一次、Space 内只显示自己的 →「在 Work 中打开」改名后各入口一致 → 移除关联后任务与其他关联保留。

用户验收记录：2026-10-10 用户回复“OK，同步一下文档继续进行下一步”，记录为 S2-WT 产品验收通过（用户未提出修改，并要求继续下一步）。

已知边界：只关联独立手工 Task；Proposal Task、执行链、材料/Session/证据/成果共享、掌握度作用域与 Space 内直接创建均未纳入，分属 S2-A 状态隔离半区与 S2-B/S2-C。

## S2-LA Learning 多 Project / Space 关联（2026-10-10，技术交付完成，用户初步验收通过）

本批只实现独立 Learning 条目与 Project/Space 的关联、Project 汇总去重、组织入口打开同一内容和移除关联。首次集中回归发现重复关联错误处理读取了 rollback 后已失效的 ORM 对象，并发现迁移验证器/启动测试仍使用旧 head；修正为保存稳定 Graph ID，并将隔离验证目标更新为 0009。浏览器用例初次使用固定标题时与持久化验收数据重名，测试数据改为唯一标题。之后的最终完整回归如下。

| 检查 | 最终结果与覆盖 |
| --- | --- |
| 后端完整回归 | `backend: .\.venv\Scripts\python.exe -m pytest -q`：**133 passed / 56.83s**；含 S2-LA API、多 Project/Space 去重、移除与 Project 删除保留、跨 Workspace 拒绝、0008→0009 隔离迁移、降级保护、迁移验证器与正常启动门禁 |
| 后端 Ruff | `ruff check` 覆盖 Learning/Project/Space 路由、Learning 模型、0009 迁移、领域 API/迁移/启动测试：退出 0 |
| 浏览器回归 | `npm run test:e2e -- workspace.spec.ts contextual-learning.spec.ts --workers=1`：**13 passed / 35.7s**；包括 S2-LA 完整操作及 S1-L/W/P、Session/阅读相关回归 |
| 前端类型检查 | `npm run typecheck`：退出 0 |
| 前端构建 | `npm run build -- --outDir "E:\learning work\data\control\s2la-web-build-20261010-b7e3"`，TEMP/TMP 指向任务专用目录：退出 0；JS 711.69 kB（gzip 216.09 kB），CSS 69.99 kB（gzip 17.67 kB），保留既有 >500 kB chunk 提示，未写 `web/dist` |
| 文件差异检查 | `git diff --check`：退出 0；仅有工作树现有的 LF→CRLF 提示，无空白错误 |
| 数据边界 | 后端与 Playwright 使用隔离临时数据库；额外验收演示库为空白新库，schema 为 `20261010_0009_learning_associations`。正式数据库仍为 `20261009_0003`，未连接升级；未调用模型、Worker 或执行链 |

第一次构建使用本机默认 `D:\pip_tmp` 时因访问拒绝失败；改用仓库内任务专用 TEMP/TMP 后构建成功。第一次完整回归的功能/状态问题均已修复，并在修复后重跑完整后端和浏览器回归；以上结果为最终代码后的证据。

### 用户验收步骤

独立验收前端地址为 `http://127.0.0.1:5182/`，API 为 `http://127.0.0.1:18821/`。请从[打开 S2-LA 私有验收入口](../data/control/s2la-acceptance-20261010-a91d/control/open-learning-os-5182.html)进入；入口文件通过本机私有控制能力连接，不要把该文件内容复制到消息或公开位置。此演示使用新建隔离数据库，不是正式库，也不是先前 S1-P 的 5181 演示数据。

1. 进入 Learning，新建一条学习内容并保存；点开它的“管理项目关联”。
2. 先选一个 Project，并让 Space 保持在“整个 Project”，添加直接 Project 关联；再给该条目添加同项目的一个或多个 Space 关联，也可添加第二个 Project。
3. 进入 Projects 的项目结构，预期每个 Project 只显示这条 Learning 一次；进入各 Space，预期只显示关联到该 Space 的条目。
4. 从 Project/Space 点击“在 Learning 中打开”，修改名称或目标并保存；返回 Learning 或另一个关联入口，预期看到同一条目和同一保存内容。
5. 在“管理项目关联”移除其中一条关系；预期对应组织列表不再显示该关系，但 Learning 条目、其内容及其他关联仍保留。

用户 2026-10-10 回复：“S2-LA 初步验收通过，我觉得可以继续推进等ai工作流正式接入后做一次具体详细的验收”。记录为 S2-LA **初步验收通过**，具体详细产品验收延后至 AI 工作流正式接入后统一进行；本次不记为完整产品验收。演示进程（18821/5182）以及三个 S1 遗留演示进程（18810/18811/5180）均已停止，并核验相关端口无监听。

### 当前已知边界与恢复

只关联独立 Learning 条目；旧 Space-owned Graph、Learning 掌握度/项目进度、Session/AI/练习、其他内容类型关联和显式内容删除均未纳入。0009 为追加 Schema，downgrade 主动拒绝删除可能含用户数据的关联。验收演示库为隔离库而**非空库**：初步验收前已含 1 条独立条目、1 个 Project（含两个默认 Space）、1 条直接 Project 关联及 1 个 `navigator` Run（status=queued、usage_record=0，未调用模型、无费用）；不得拿正式库迁移或整仓回退代替恢复。初步验收后按活动计划方案 A 在独立克隆建立检查点；如提出修改，继续修复本批并针对受影响检查重跑。

状态：S2-LA 初步验收通过；下一批（手工 Work Task 关联 Project/Space）方案已提交，等待方案批准（`WAITING_FOR_PLAN_APPROVAL`）。未获批准前不写代码、不改 Schema。

## S1-P Projects 独立组织技术交付（2026-10-10，用户已验收）

S1-L/W/P 基本功能已获用户验收。S1-P 技术交付后，用户动态体验并回复“OK下一步吧”；记录为本批基础组织流程验收通过，不扩展为对 Space 内内容创建、关联、AI/执行、删除生命周期或正式数据切换的验收。详细七项交付报告和后续 S2 提案见[活动计划](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。

| 检查 | 本轮证据 |
| --- | --- |
| 最小 RED | 当前实现 Project 创建返回 201，但没有 Projects 组织结构页；以本机 Chromium 重跑后 1 failed，确认真实行为缺口 |
| 定向 GREEN | S1-P 创建 Project/空能力 Space、Runtime 与 Navigator 请求隔离、刷新身份保持和独立 L/W 数据不变用例通过；最后一次监视断言调整后的重测 1 passed /11.2s |
| 集中浏览器回归 | `npm run test:e2e -- workspace.spec.ts contextual-learning.spec.ts --workers=1`：12 passed /30.5s，覆盖 S1-P、Learning/Work 独立入口及相关原项目、Session、阅读/Task 路径 |
| TypeScript/Vite 构建 | `npm run build -- --outDir "E:\learning work\data\control\s1p-web-build-20261010-9774302ac2914ec5834d17a3f81d9982"`：`tsc -b` 与 Vite 均退出 0；JS 707.07 kB（gzip 214.78 kB），CSS 69.56 kB（gzip 17.58 kB）；未覆盖 `web/dist`，保留 >500 kB 提示 |
| 后端与数据边界 | 未改后端/API/Schema，故未运行 pytest/Ruff；浏览器使用隔离临时 SQLite 调用既有 Project/Space API，校验 Space ID、空能力、零 Session/Run，且 Learning/Work 记录前后完全一致；正式库/演示数据库均未由测试改写 |

阶段验收使用任务 TEMP/TMP 和一次性浏览器数据库。首轮 Playwright 受全局浏览器路径配置影响，使用本进程配置到已安装 Chromium 后才运行产品断言；未改全局设置或放宽测试。最终代码变更后重跑了 S1-P 定向用例；未因小的类型守卫修正重跑未受影响的整套浏览器回归。

### 用户验收入口

隔离 API `127.0.0.1:18811` 与前端 `127.0.0.1:5181` 当前仍在运行；[打开 S1-P Projects 验收入口](../data/control/s1w-acceptance-20261010-76fe57f8/control/open-learning-os-5181.html)。在 Projects 创建 `Protein Design Research`，确认页面停留在 Projects 并列出默认 Space；新建一个 capabilities 全空的 `Model Experiment Space`，进入后确认显示“未启用能力”，再返回结构、刷新或重开。随后切 Learning 和 Work 检查独立记录。演示副本与正式数据隔离；启动细节和具体预期见活动计划。

用户验收记录：S1-P 基础 Project/Space 创建、结构浏览及 Learning/Work 入口保留已验收。随后用户确认 S2-LA Learning 关联产品规则，并先明确“暂不写代码”；后续用户另行授权“开始 S2 第一阶段”，本批已据此实现并等待产品验收。既有 S1-P 演示进程及其数据未被本批修改；新的 S2-LA 验收演示使用单独端口与全新隔离数据库。自动化证据不替代用户体验与验收。

## S1-W 独立 Work 技术交付（2026-10-10，历史；用户已验收基础功能）

S1-W 只实现独立手工任务基本生命周期；后续用户确认基础功能可用并授权 S1-P。该批逐项结果见[活动计划 S1-W 交付报告](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。模型/执行/Memory 与正式切换仍未授权。

| 检查 | 当前证据 |
| --- | --- |
| 核心失败门 | API 创建 404（1 failed）；浏览器缺少新建任务按钮（1 failed）；实现前观察 |
| 开发中必要检查 | API 2 passed；迁移保留/非法归属回滚及已有0007启动门禁7 passed；隔离 SQLite |
| 集中后端 | 五个相关既有文件56 passed /18.72s，退出0；最后 manual 旧读接口归属修正后仅相关4 passed /2.63s，退出0；Ruff受影响文件通过 |
| 集中浏览器 | 首次1 passed /10 failed，测试Vite进程退出导致连接失败；重新启动后只重测10失败项10 passed /26.2s；慢列表新建保护后的两个W用例2 passed /11.8s，均退出0 |
| 类型/构建 | 类型检查及最终含TS的独立Vite构建退出0，输出 s1w-demo-build-20261010；未写 web/dist，保留chunk体积提示 |
| 数据/实际重启 | 已验收L备份的新副本0007→0008，全表行摘要及两条学习保留；API 32636→35740，手工任务和Learning全字段一致，拒绝manual执行无Run/费用副作用；一致性备份FK/integrity正常 |

测试使用任务专用 TEMP/TMP 与新隔离数据/凭据，不重复无关绿色套件。测试前端首轮退出根因未确认，后续通过不等于根因修复；未运行全仓、付费模型/Worker/真实沙箱或正式切换专项。重复执行仅限失败项、后续修改影响和实际数据保护；没有新增测试文件。迁移首次工具调用缺少Python import path未执行，修正任务进程路径后副本验证通过，Schema/业务未因此改动。

验收环境已经运行：API 18811、前端5181；[打开 Work 验收入口](../data/control/s1w-acceptance-20261010-76fe57f8/control/open-learning-os-5181.html)。Work → 新建任务 → 填写名称/说明/完成标准 → 保存 → 改三个手工状态 → 保存 → 返回列表/重开；预期身份及最后保存值不变。切到 Learning 可读取原两条内容。具体启动/停止、冲突/未保存检查和恢复边界见活动计划。

S1-L accepted 检查点同时作为 W 开发保护基线：`data/control/dev-checkpoints/20261010-S1-L-accepted-S1-W-protection-bfc1be68ce114ae1b3c289a42980d048`；新隔离目录中的 demo-manifest、restart-evidence 和 verified-demo-baseline.db 保存实际数据与重启证据。原已验收L库、正式DB/WAL/SHM、旧迁移、配置与未授权源码保持原状态；用户增量数据需要另行保护后才能恢复。

最终文件检查退出 0：相对已验收 L 的 161 路径哈希清单，仅 20 个既有责任文件变化，新增唯一冻结 0008；42 个相对文档链接有效，S0 合同与旧 Work 实现原文保持。正式 DB/WAL/SHM、原迁移、配置及未授权责任文件哈希不变；Git diff --check 退出 0，未暂存/提交。首次文档检查发现新增私有入口链接多一层 ../，修正后文件检查通过；未因文档检查重复业务测试。final-scope-check.json 保存范围证据。

历史状态：S1-W 基础功能已获用户验收；S1-P 的技术证据及用户验收记录见本文顶部。

## S1-L 独立 Learning 技术交付（2026-10-10，历史；后已获基础功能验收）

用户已批准 S1-L，并选择“阶段结束统一回归，过程中保留最小必要检查”。只实施 Learning 条目创建/保存/编辑/列表/重开；W/P、AI、执行、Memory 与正式数据切换未实施。本轮技术验证不代表用户产品验收；阶段与授权真源见[活动计划](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。

| 检查 | 本轮结果与覆盖 |
| --- | --- |
| 最小 RED | API 核心用例 1 failed（404 而非 201）；浏览器核心用例 1 failed（没有“新建学习”按钮）。确认为行为缺口，不把目录权限或 spawn 错误计为 RED |
| 开发中必要 GREEN | 三个 API、三种异常归属迁移通过；保留快照用例先因 budget 无 id 的测试假定失败，改为完整行排序后仅重跑该项通过，未修改生产代码或削弱对账 |
| 集中后端回归 | `pytest tests/test_domain_models.py tests/test_domain_migrations.py tests/test_domain_api.py tests/test_schema_startup.py -q`：37 passed，10.18s，退出 0；真实隔离 SQLite/API、0006→0007、历史引用/内容、CAS/字段/归属、0003/0006 启动拒绝及空库 bootstrap |
| 静态/编译 | 本批四个 Python 源码、新增迁移和四个后端测试文件 Ruff 通过；`npm run typecheck` 退出 0 |
| 集中浏览器回归 | workspace/contextual-learning 两个既有文件 9 项首次 8 passed、1 failed；三个新的 Learning 闭环/409保留/失败保留均通过，旧节点/Session/草稿/渲染/项目阶段/设置相关回归通过 |
| 失败项定向重测 | trace 显示旧测试的独立 overview GET 在 21380.439ms 开始，Task decision POST 到 21424.109ms 才结束；标题断言不能证明 Task 已提交。补等待真实响应及 Task 数量断言后，仅重测 snapshot reading：1 passed，13.3s，退出 0。Work 业务代码未改，其余未受影响的八项不重复运行 |
| 独立构建 | Vite 输出 `data/control/s1l-demo-build-20261010`，退出 0；JS 697.07 kB/gzip 212.61 kB，CSS 68.95 kB/gzip 17.47 kB。保留 >500 kB 提示；没有写 `web/dist` 或优化无关模块 |
| 隔离进程重启 | API PID 32228→34196；重新读取同一条目，ID/title/goal/revision/origin/space/workspace/创建与更新时间/active_version 共十字段一致。证据 `data/control/s1l-acceptance-20261010-778d3e27/restart-evidence.json` |
| 一致性备份 | 同目录 `verified-demo-baseline.db` 使用 SQLite 在线 backup；只读检查 FK/integrity 正常、Graph=1、Project/Space/Session/Run/Usage=0，head=0007。仅保护验证时隔离记录，不是正式库备份，也未进行旧 Schema downgrade |

测试均使用工作区任务专用 `data/control/s1l-backend-test-tmp` / `s1l-browser-test-tmp` 和全新子目录，进程内 TEMP/TMP 重定向。D 盘权限/Node spawn 启动错误先行修正环境；没有修改全局设置、降低断言、使用真实密钥、调用模型或启动本批 Worker。

### 用户验收入口

隔离 API `127.0.0.1:18810` 与 Vite `127.0.0.1:5180` 已启动，私有入口为[打开 S1-L 验收页面](../data/control/s1l-acceptance-20261010-778d3e27/control/open-learning-os-5180.html)。此目录包含一条“保存与重启验证”记录，可另建 Python Fundamentals；正式历史未切换进此演示库。

1. 点击主导航 Learning → 新建学习，填写名称（目标可留空）→ 保存，预期看到“学习已保存”。
2. 修改名称/目标并保存，返回学习列表 → 刷新 → 继续学习，预期看到最后保存值，身份不变；不要求先创建项目。
3. 输入未保存文字后返回列表或切换导航，取消提示应保留编辑；两标签页重开同一条目，一边先保存、另一边旧版本保存应提示冲突且保留草稿。
4. 反馈具体操作、预期/实际页面和错误信息；保存失败、条目消失、误要求项目或输入被清空都属于本批需修正项。自动测试与最终产品验收分别记录。

若演示进程已结束，重新启动只使用以下隔离目录。三个 PowerShell 终端分别执行，不运行默认正式启动器：

```powershell
# 终端 A：隔离 API，已有 0007 验收数据原地保留，不启动 Worker。
cd 'E:\learning work\backend'
$env:TEMP = 'E:\learning work\data\control\s1l-backend-test-tmp'
$env:TMP = $env:TEMP
$env:LEARNING_OS_DATA_DIR = 'E:\learning work\data\control\s1l-acceptance-20261010-778d3e27'
$env:LEARNING_OS_DEEPSEEK_API_KEY = ''
.\.venv\Scripts\python.exe -m uvicorn src.main:create_app --factory --host 127.0.0.1 --port 18810

# 终端 B：前端，只转发到隔离 API。
cd 'E:\learning work\web'
$env:TEMP = 'E:\learning work\data\control\s1l-browser-test-tmp'
$env:TMP = $env:TEMP
$env:LEARNING_OS_API_ORIGIN = 'http://127.0.0.1:18810'
node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5180 --strictPort

# 终端 C：使用既有私有启动入口，不打印凭据。
cd 'E:\learning work'
$env:LEARNING_OS_DATA_DIR = 'E:\learning work\data\control\s1l-acceptance-20261010-778d3e27'
.\backend\.venv\Scripts\python.exe scripts/open_app.py --port 5180
```

结束演示时可在所属终端 Ctrl+C；后台进程的实际端口/PID先核实后再停止，避免误停已有服务。验收期间新增内容属于待保护增量，不能用旧隔离备份直接覆盖。本轮尚未建立用户验收后的代码提交/稳定检查点，开发前保护 ZIP 保留；正式库、旧迁移和运行构建保持原状态。

已知限制：Work/Projects 独立恢复尚未实施；组织删除级联、多处共享、Session 新 Context 生命周期、正式旧库转换均未完成。`scripts/verify_domain_upgrade.py` 仍为 0006 专项工具，本批不运行、不用于验证 0007；后续迁移阶段需先审其 head/对账假定。没有新的 AI/执行/费用/Memory 验收证据。

2026-10-10 用户回复“这几个基础功能没问题，继续下一步吧”：验收 S1-L 基础功能并继续推进；后续 S1-W、S1-P 基础功能也分别获用户验收。各次验收范围和对应授权见活动计划；AI/执行和正式切换仍未授权。

最终范围检查退出 0：开发前 160 个 Git 可见/正式数据路径哈希对比，22 个既有文件属于本批变化，另新增 1 个冻结迁移；八份文档与 AGENTS 的 40 个相对链接有效，S0 已验收合同与活动计划/验证文档历史原文保持，正式 DB/WAL/SHM、旧迁移及未授权模块哈希不变。结果保存于隔离验收目录 final-scope-check.json；未暂存或提交。该检查不扩大上述运行证据。

## v0.2 及后续历史记录

验收时间：2026-10-08（Asia/Shanghai）。这里区分真实服务结果和代码边界测试，不把模拟执行描述成真实 Codex 成功。

## 已通过

- **后端测试：** pytest 57 项通过，覆盖 Alembic 升级/回退、持久化、Roadmap 并发版本、记忆编辑历史、过滤密钥、审批边界、运行取消、未知用量预算保留、差异/哈希冲突和多文件回滚。Ruff 检查通过。
- **前端：** `npm run build`（TypeScript + Vite）成功；Chromium 1223 下 Playwright 6 项通过：导航、路线/记忆实际 API 持久化、设置密钥脱敏、项目快照标注与 Proposal 交付链、沙箱未就绪时执行禁用，以及桌面/手机布局和控制台错误检查。
- **真实模型接口：** 通过已配置 DeepSeek API，以固定文本提示实际调用 Responses 非流式及 SSE 流式路径。非流式用量为 113 输入 / 23 输出 Token；SSE 用量为 113 输入 / 2 输出 Token，收到 9 个事件并完成结算。
- **真实 API + Worker + DeepSeek SSE：** `scripts/verify_learning.py` 生成 3 节点 Roadmap 并确认，导入本仓库新建的 `examples/python-agent` 快照，随后调用 DeepSeek 生成一项项目练习；Worker 保存 Exercise，验证结果未暴露 `solution`。重新生成期间模型曾在默认推理设置下将 4096 个输出 Token 全用作内部推理并返回 incomplete；对结构化练习使用 low reasoning 后完整通过。临时项目已删除，账单用量留存。验收摘要在 `data/verification/learning-flow.json`。
- **删除与保留：** 删除项目会保留有效的个人记忆和数值用量记录，删除项目快照、副本、备份与独立 Codex 会话，并清除关联模型调用的原文/回答内容。`.\backend\.venv\Scripts\python.exe scripts\prune_orphaned_data.py --apply` 用于安全清理由早期开发版本遗留、且数据库已经没有所有者的 ID 目录；本轮已清理 6 份快照和 4 条孤立调用正文，保留了用量数字和费用快照。

## 初版沙箱限制（2026-10-08，已于 10-09 修复）

真实 `scripts/verify_runtime.py --sandbox` 通过本机 Codex App Server 执行探测，结果是 **ready=false**。已配置的 Windows unelevated restricted-token sandbox 拒绝受限读取配置，并报告：`windows unelevated restricted-token sandbox cannot enforce split filesystem read restrictions directly; refusing to run unsandboxed`。因此实际越界读取/写入及网络拒绝检查没有运行并通过，练习 `command/exec` 与 Codex Work 执行均保持禁用；Playwright 验证了此状态能被界面正确显示并阻止执行。

M4 的任务副本、审批判断、持久化事件、取消和验收应用由测试验证，但未运行真实 Codex coding turn、命令审批、文件批准或中途取消。部署前须让本机原生 Codex sandbox 在 Learning OS 专用工作区上通过正向/反向探测；本轮未运行 `windowsSandbox/setupStart`，也未更改用户 Codex 配置或 Windows 用户。

## 重跑检查

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m ruff check src tests migrations
Pop-Location
Push-Location web
npm run build
$env:PLAYWRIGHT_CHROMIUM_EXECUTABLE = 'C:\Users\g\AppData\Local\ms-playwright\chromium-1223\chrome-win64\chrome.exe'
npm run test:e2e
Pop-Location
```

## v0.3 UX P0（2026-10-09）

- 后端全量 pytest **83 项通过**（14.57 秒），Ruff `src tests migrations` 通过。新增上下文测试覆盖严格节点绑定、跨项目拒绝、旧路线继续讨论、学习状态、隐藏答案、完整有效历史、未确认记忆排除及旧数据库迁移保留。
- 前端 TypeScript 检查与 Vite 生产构建通过；全量 Playwright **8 项通过**（20.2 秒）。窄屏顺序与气泡尺寸调整后，受影响的两个节点场景再验证通过（9.9 秒）。
- 浏览器实际调用本地项目、路线、状态和对话创建 API；回答、运行状态和 SSE 使用本地测试响应，不产生付费模型调用。检查 Markdown、代码、表格、两类公式、危险 HTML/链接、远程图片抑制、断线游标补读去重、完成后清除连接错误、节点 A/B 历史隔离、返回路线与来源节点、桌面和窄屏无横向溢出。
- 截图 `web/artifacts/v03-node-workspace.png` 和 `web/artifacts/v03-node-mobile.png` 展示本地测试回答，不代表真实 DeepSeek 教学质量验收。
- 迁移 `20261009_0003` 已随本地服务重启应用。旧对话为项目上下文，新节点对话绑定确切路线版本和节点。
- 本轮未改变 Codex / Windows 沙箱；真实 Python 与 Work 执行限制继续有效。P1 能力地图/五级掌握度及 P2 主动导师尚未实施。

最终本地启动检查：API 为 ok，首页、最终构建 JavaScript 与 CSS 均返回 200；Worker alive=true 且无进行中任务。服务保持运行供用户截图与讨论。

## 原生沙箱与任务联网修复（2026-10-09）

- **根因与修复：** 原 `unelevated` 不支持严格读取隔离，改为显式 MXC；修复 App Server 和子进程缺少 Windows 平台目录变量、PowerShell 运行目录只读授权及工作目录解析。PowerShell 使用只指向任务副本的进程内 PSDrive，不放宽用户目录或项目父目录权限。没有调用系统沙箱初始化、修改全局 Codex 配置或增加用户的 Token 预算。
- **原生权限：** 本机 Codex `0.162.0-alpha.2` 的离线与联网探测均通过。两者都能在任务目录读写，并拒绝目录外哨兵文件读写；Python 和 PowerShell 均可运行。离线拒绝 localhost 连接，联网允许 localhost 和 PyPI HTTPS HEAD。独立 L0 检查能读取任务文件，但拒绝在任务目录内写入。证据为 `data/execution-verification/report.json` 的 probe 和 `data/verification/readonly-sandbox.json`。
- **真实 API + Worker + Python：** 正确代码通过三项 unittest；错误代码保存真实失败；联网授权练习运行成功；无限循环超时；运行中取消停止命令。默认新建练习的测试模板也改为可发现的 unittest，避免原普通 assert 未被执行。
- **真实 Work 交付：** 导入临时项目，确认 Proposal，启动允许联网的 L1 Run，DeepSeek 通过 Codex 原生命令读取代码、确认基线失败、修复加法函数并测试。Run 到达 `awaiting_review`，独立测试报告包含三项通过，差异仅 `math_ops.py`；原项目验收前保持原内容，实际验收后应用修改。验收项目已删除，数值用量保留，事件摘要留在上述 report。此任务未使用外部依赖或触发原生命令/文件审批，不将边界测试描述为真实审批交互。
- **预算证据：** 较多工具轮次的前期验收曾被本地 100,000 Token 单 Run 上限拒绝（Codex 报 429）；失败不应用源码。最后合并读取/基线及修改/测试命令后完成完整验收，没有调整预算或放松预算预留算法。较大 Work 任务仍可能触发既有预算上限。
- **自动检查：** 后端 pytest **94 项通过**（最终 16.07 秒），Ruff `src tests migrations` 与新增验收脚本通过；Playwright **10 项通过**（22.9 秒），包括离线就绪/联网未就绪、联网已就绪的默认开关、提交参数和执行按钮。前端 TypeScript + Vite 生产构建成功，保留现有 bundle 大于 500 kB 的提示。
- **授权与状态：** 练习联网默认 false，Work 默认 true；仅接受严格布尔值，历史 Run 没有字段则离线。网络与文件授权独立；联网探测失败不撤销离线通过结果。运行状态、审批边界、源文件冲突及回滚继续由回归测试覆盖。
- **本机管理 API：** 独立审查发现联网任务可访问未授权的本地管理 API。已增加随机浏览器 capability：无凭据、伪造 localhost Origin 或有效模型 Run Bearer 均不能读取项目、导入文件或验收源码；真正的 Run Bearer 仍只可调用对应任务的 Gateway。`GET /` 不分发凭据；私有入口把它经 URL fragment 交给浏览器，前端保存后清除 fragment。运行中的联网 Python 练习也真实验证管理 API 请求返回 401，正常练习仍通过。
- **开发产物边界：** Playwright trace 存于私有 `data/control/playwright-results`，Vite 拒绝提供测试记录、截图目录及控制目录；浏览器回归通过写入无敏感内容的临时文件和尝试读取实际 capability 文件验证访问被拒绝。
- **安全回归后最终检查：** pytest **99 项通过**（39.23 秒），Playwright **13 项通过**（34.6 秒），前端 TypeScript 检查、生产构建、Ruff 与 `git diff --check` 通过；本机页面/API 返回 200，联网管理 API 探测通过，Worker 存活且无待处理授权。

首次启动由 `scripts/start.ps1` 打开私有浏览器入口。已有服务运行时用 `scripts/open.ps1`；前端开发服务器使用 `scripts/open_app.py --port 5173`，令牌不会打印或放入请求 URL。

重跑真实执行验收（API 和 Worker 已启动）：

```powershell
.\backend\.venv\Scripts\python.exe scripts\verify_execution.py
# 包含真实模型调用，使用当前预算，在临时源项目验收交付：
.\backend\.venv\Scripts\python.exe scripts\verify_execution.py --coding
```

## v0.3 领域升级回归（2026-10-10）

- **后端：** 完整 pytest **112 项通过**（40.36 秒）；Ruff `src tests migrations` 通过。覆盖分域模型、旧数据迁移/维护、Space 与 Session 归属、草稿 revision、消息幂等、焦点快照、能力图版本与环检测、Practice 答案隔离、Work 提案及运行边界。测试使用隔离 SQLite；Windows asyncio socket 测试在获准的测试环境运行。
- **浏览器：** Chromium 1223 下 Playwright **11 项通过**（21.0 秒）。覆盖项目阶段在 Learning/Work 切换后保持、能力节点创建聚焦 Session、草稿刷新恢复、Markdown/节点历史隔离、快照阅读到 Proposal/Task、隐私入口和练习沙箱状态。API/Worker 由测试专用端口 `18765` 启动，使用临时 SQLite 和临时 capability；模型回答为本地测试响应，不产生付费模型调用。
- **前端：** `npm run typecheck` 通过。完整 Vite 生产构建写入独立 `D:/pip_tmp/learning-os-v03-build-verified-20261010` 临时目录，未覆盖运行服务使用的 `web/dist`；产物 JS 692.42 kB（gzip 211.33 kB），CSS 68.95 kB（gzip 17.47 kB）。仍保留 Vite 单 chunk 大于 500 kB 的提示。
- **构建诊断与配置：** 默认 Rollup tree-shaking 在 React 19 `react-dom/client` CommonJS 图上重现 Node heap OOM；Markdown 单入口和 App 单入口构建通过，ReactDOM 单入口在默认 tree-shaking 下 OOM，而 `treeshake: false` 完整构建在 1.12 秒完成。`web/vite.config.ts` 现关闭 Rollup tree-shaking、保留生产压缩。该权衡需在升级 Vite/Rollup 后重新评估；当前 bundle 的 gzipped 体积已记录，不能将它描述为无代价优化。
- **回归修复：** Space 概览现在通过公开 Practice 序列化返回 language、runner 和 starter code，同时不暴露答案/测试源码；工作区父级刷新不再清除当前 Session；阶段浏览器断言改为使用创建响应中的项目 ID，再读详情验证阶段未变。
- **阶段边界：** 这些结果只证明当前源码与隔离测试环境。当前本机服务未重启，正式库仍为 `20261009_0003`；本轮没有执行 v0.3 数据库切换。D2 的新版 Work Run 端到端及用户验收仍待完成，D5 不得据此推进。

## S2-R R-2 / R-3 合并实施验证（2026-10-11）

本节是技术回归证据，不是用户产品验收。用户已授权 R-2 与 R-3 合并实施并一起验收；用户验收仍待进行。R-3 的真实练习运行受到原生沙箱 readiness 阻断。

- **R-2 后端**：最小用例曾因消息 DTO 不接受 `expected_draft_revision` 复现 422；上下文用例曾观察到 general mastery 被读入节点 Project 快照。修复后草稿 CAS／证据冻结／Project scope／组合 Space Tutor 角色定向回归通过；最终额外复核 **2 passed**。全量后端 `pytest -q`：**181 passed / 78.17s**；Ruff `check src tests migrations`：All checks passed。TEMP/TMP 指向仓库内任务目录 `backend/data/control/s2r-r23-pytest-temp-20261011`。
- **R-2 / R-3 浏览器**：`npm run test:e2e -- contextual-learning.spec.ts --workers=1`，Chromium 1223，最终 **8 passed / 31.7s**。覆盖节点草稿发送／重开／冲突保留、用户消息历史、Markdown 安全渲染、事件故障下的手动重连 UI、排队 Run 取消、Practice 草稿刷新恢复、原 Attempt 的 Run 详情重开。事件断线是浏览器注入 503；Attempt 为 queued；均不证明真实 Tutor SSE 或真实执行。
- **前端**：`npm run typecheck` 通过。隔离构建写到 `data/control/s2r-r23-web-build-20261011`，JS 742.60 kB（gzip 223.66 kB）、CSS 69.99 kB（gzip 17.67 kB）；未覆盖 `web/dist`。Playwright 测试使用 `PLAYWRIGHT_CHROMIUM_EXECUTABLE=C:/Users/g/AppData/Local/ms-playwright/chromium-1223/chrome-win64/chrome.exe`。
- **R-3 原生离线探测**：在 [隔离证据目录](../data/control/s2r-r23-native-20261011/offline-probe-summary.json) 的独立 SQLite 与 scratch 下，通过 `_probe_profile(..., network_enabled=False)` 调用本机 Codex CLI。CLI 版本为 `0.162.0-alpha.17.2`；探测返回 `ready=false`、`checks={}`、错误存在但无法安全归类，退出码 1。因离线沙箱探测未 ready，没有进入 Worker/Python unittest 阶段，也没有产生 Attempt／测试报告。在线网络 profile 未运行；真实模型调用为 0；未调用系统沙箱初始化。
- **数据／服务边界**：正式 `data/learning.db` 仅核对文件大小与时间戳，没有连接或迁移；当前用户演示服务未启动、停止或更新。测试工具启动的是独立临时 Playwright API/UI 服务和隔离 SQLite。未提交、暂存或执行 Git 写操作。新增临时目录按用户指示保留，待后续批量清理。

当前结论：R-2 技术交付待用户产品验收。R-3 的 fail-closed、代码草稿和 Run 历史入口已由隔离测试验证；真实 Python 沙箱运行没有验证，不能称 R-3 完成。状态：`WAITING_FOR_USER_ACCEPTANCE`；环境级沙箱修复须另获明确授权。

## S2-R R-4 Work 实施验证（2026-10-11；等待产品验收）

用户授权在 R-2/R-3 自动化回归后继续 R-4；这不是 R-2/R-3 或 R-4 的产品验收。R-4 验证结果如下：

- **Work UI / 材料输入**：`DomainWorkspace.tsx` 可从学习/阅读来源 Space、材料和目标显式排队 AI Proposal；RunPanel 显示 queued 状态。模型输入从当前 Project 所选 Material 的不可变快照读取文件，稳定排序后合计最多 32,000 字符；逐文件通过 SHA256 校验，标为不可信并记录截断。Proposal 卡片呈现来源和方案正文，确认后创建 Task。Coder Task 运行详情沿用同一个 Run 和 Artifact 读取路径；卡片不再直接 Apply，RunPanel 只有在差异/测试报告可见且“已检查”勾选后启用应用。执行禁用时展示沙箱 readiness 提示。
- **授权**：`test_work_execution_and_review_routes_reject_foreign_workspace_without_side_effects` 的 RED 显示 `POST /projects/{foreign}/proposals` 与 `POST /projects/{foreign}/artifacts` 都返回 201；补齐校验后矩阵 **1 passed**。覆盖 Work Proposal 创建/生成/编辑/确认、manual 与 Proposal Task 读取/运行、Run 读取/取消/事件/成果、Approval 决策、Artifact 创建/列表/版本读写；断言未新增 ContextSnapshot、Usage、Task、Run、Artifact 或 ArtifactVersion。其他 Workspace 统一 404。
- **回归**：Proposal 材料输入用例先因缺少 `source_material` RED，修复后 **1 passed**，覆盖快照正文、32,000 字符上限和截断标记，不调用模型。最终后端全量 `..venv\Scripts\python.exe -m pytest -q` **183 passed / 78.17s**；`..venv\Scripts\python.exe -m ruff check src tests migrations` All checks passed。最后一次 `npm run typecheck` 通过。最终 UI 文案后的 Chromium 1223 定向回归 **3 passed / 16.4s**（原有材料标注→手工 Proposal/Task，AI Proposal 仅入队，Coder 详情及审阅门回放）。隔离构建 `data/control/s2r-r4-web-build-20261011` 通过（最终 JS 745.28 kB / gzip 224.33 kB；CSS 69.99 kB / gzip 17.67 kB），未覆盖 `web/dist`。测试只证明隔离 API/ORM 和 UI 状态，不证明模型结果、真实 Coder 或用户体验验收。
- **R-3/R-4 沙箱边界**：离线 `_probe_profile` 的 app-server 执行失败原因为 `native MXC is unavailable on this executor`；Codex CLI 单命令 MXC 检查 `echo MXC_OK` 退出码 0，不能代替 app-server readiness。Worker Python 练习与 Coder 均未运行；未测网络 profile，模型调用为 0。未改 Codex/Windows 全局状态。
- **数据与服务**：`data/learning.db` 仍为 4,124,672 bytes，SHA256 `E3EE18D5B6CB7C943EC1821CD76B481866778E37BC0B22A9EF1B8C11408378AB`；只读校验，未连接或迁移。用户当前演示未被更新或停止；构建、pytest、Playwright API/UI 均在隔离目录/临时服务执行。`git diff --check` 退出 0，未做 Git 写操作。

R-4 的 AI Proposal 可达入口、Workspace 授权门和人工审阅 UI 已实施；真实 Proposal/Coder 及 Apply 仍未验证。R-3 真实练习也未完成。因此 R-4 代码技术交付等待用户产品验收，S2-R 的实际学习/工作任务标准暂未因测试通过而宣称达成。状态：`WAITING_FOR_USER_ACCEPTANCE`。

## S3 安全门实施验证（2026-10-11；等待统一产品验收）

用户明确授权将 S3-A 至 S3-E 合并实施并统一验收。本节记录技术事实，不把自动化测试或真实服务检查写成产品验收。

- **已实施范围**：项目、Space、材料、练习、记忆和 Navigator 的读写动作统一先校验当前 Workspace；越 Workspace 统一返回 404，授权失败前不创建快照、Run、Task、成果或用量。模型 Gateway 与浏览器 capability、Run Bearer 仍分离；持久化的请求、响应、Run 事件、模型产物和诊断错误使用脱敏副本；发往供应商的内存输入不被静默改写。供应商请求体与响应体各有 2,000,000 字节上限；既有单 Run／每日预算和未知用量保留规则未放宽。
- **授权矩阵证据**：新增跨 Workspace 负向矩阵先复现项目列表泄露（RED），修复后定向安全与脱敏／限额用例 **4 passed**；最终后端全量 `TEMP`/`TMP` 指向仓库内临时目录，`pytest -q` **187 passed / 95.45s**，Ruff `check src tests` **All checks passed**。
- **前端回归**：`npm run typecheck` 通过；隔离构建写入 `data/control/s3-web-build-20261011-v3`，JS 745.28 kB（gzip 224.33 kB）、CSS 69.99 kB（gzip 17.67 kB），未覆盖 `web/dist`；Chromium 1223 定向 `workspace.spec.ts contextual-learning.spec.ts --workers=1` **25 passed / 1.3m**，Learning／Work 既有入口仍可用。
- **原生环境**：获授权运行 `scripts/verify_runtime.py --sandbox`，结果退出码 1，`ready=false`、`network_ready=false`，离线与在线 profile 均报告 `native MXC is unavailable on this executor`。没有修改 Codex/Windows 全局配置；因此 Python 练习和 Coder 仍由执行门禁停用。该结果是环境未就绪，不是代码安全门通过。
- **真实模型**：首次脚本探测因旧隔离库缺少 `project.workspace_id` 在本地建 Run 前失败，未触达供应商。随后在全新 `data/control/s3-real-model-20261011` 中执行一次固定提示和 `max_output_tokens=128` 的真实 DeepSeek 调用，结果 `completed`，输入 **205**、输出 **2** tokens；隔离库中的 UsageRecord 为 `settled`，成本为 `null`（没有价格配置）。密钥与完整响应未输出。该证据只证明一次受限真实链路与结算，不证明教学质量或大模型长期稳定性。
- **环境误差**：一次未设置仓库内 `TEMP`/`TMP` 的构建因 `D:\pip_tmp` 不可写失败；按项目约束改用仓库内临时目录后构建通过。`git diff --check` 退出 0（仅换行格式提示）。
- **边界与未验证项**：供应商侧日志留存无法由本地自动证明；原生 app-server 未 ready，真实 Python/Coder 执行和 Apply 未验证；正式 `data/learning.db` 未连接、未迁移、未覆盖，Git 未暂存或提交。S2-R 的产品验收不因本节测试通过而自动成立。

当前状态：`WAITING_FOR_USER_ACCEPTANCE`。用户可在隔离实例中检查越 Workspace 返回 404、密钥形状在诊断与事件中被脱敏、超限请求在发出前拒绝、沙箱未就绪时执行入口停用，以及一次真实模型调用的用量记录；验收后再分别记录后续授权。

## S4 执行生命周期与成果补偿实施验证（2026-10-11；等待统一产品验收）

用户明确授权“开始 S4，整个 S4 做完我再验收”。本节记录 S4-A 至 S4-D 的合并技术交付；自动化通过不等于用户产品验收，四个子批次仍分别保留证据边界。

1. **已实施范围**：
   - **S4-A 取消与终态一致性**：排队、等待审批和等待审阅的 Run 可立即进入 `cancelled`；等待审批的待处理审批一并过期。执行中的 Run 仍通过 `cancel_requested` 由 Worker 收敛到 `cancelled`，异常退出且未请求取消的活动 Run 收敛到 `interrupted`。终态 Run 的前端不再显示“等待执行器取消”的误导提示。
   - **S4-B 成果应用补偿**：应用前写入同目录原子 journal，记录原文件哈希、替换文件哈希和已应用路径；逐文件应用后更新状态。数据库提交失败时仅在能证明未提交时立即回滚；提交结果不明确时保留 journal 交给 Worker 恢复，不猜测数据库状态。
   - **S4-C 重启恢复**：Worker 启动先扫描 `data_dir/applications` 的 `applying/applied` journal。所有源文件仍为原版或可明确识别的替版时恢复到原版并标记 `rolled_back`，Run 保持人工审阅入口；源文件出现不可归类修改时不覆盖用户文件，journal 标记 `needs_review`，Run 进入 `interrupted` 并记录人工处理原因。
   - **S4-D 真实进程退出证据**：独立子进程领取 queued Run 后以 `os._exit(17)` 模拟进程崩溃；第二个 Worker 恢复得到 `interrupted`，清除 `worker_id`，事件链为 `queued → running → interrupted`。该证据没有连接正式库、没有调用模型或沙箱。
2. **修改范围**：
   - `backend/src/runtime/queue.py`：取消状态矩阵与待审批过期。
   - `backend/src/runtime/worker.py`：取消/中断终态、应用 journal 启动恢复、人工复核分支。
   - `backend/src/work/service.py`：应用 journal、逐文件进度、哈希判定、幂等回滚和歧义保护。
   - `backend/src/work/router.py`：应用后数据库 flush/commit 异常的可证明回滚与提交不确定保留。
   - `web/src/RunPanel.tsx`：终态取消文案收敛。
   - `backend/tests/test_runtime.py`：取消、进程恢复、journal 明确回滚与歧义保护回归。
   - 未改迁移、正式库、LearningNode/Task 归属字段、CHECK、mastery `scope_key` 或 S3 跨 Workspace 授权校验。
3. **测试结果**：
   - 后端全量：`TEMP/TMP=E:\learning work\data\control\s4-pytest-temp-20261011 backend\.venv\Scripts\python.exe -m pytest -q`，**192 passed / 98.54s**。
   - Ruff：`.\.venv\Scripts\python.exe -m ruff check src tests migrations`，**All checks passed**。
   - 前端：`npm run typecheck`，通过；隔离构建 `npm run build -- --outDir E:\learning work\data\control\s4-web-build-20261011`，通过，JS 745.30 kB（gzip 224.33 kB），CSS 69.99 kB（gzip 17.67 kB），未覆盖 `web/dist`。
   - 浏览器：Chromium 1223、仓库内临时目录、无真实模型调用；`workspace.spec.ts` **17 passed / 52.5s**，`contextual-learning.spec.ts` **8 passed**。先前一次合并运行出现 5174 `ECONNREFUSED`（5 passed、20 个连接级失败，未出现产品断言失败）；使用新隔离临时目录分拆重跑后两套均通过，因此将前一次记为环境失败，不作为产品失败或通过证据。
   - 进程退出专项输出：`crash_exit=17`、`recovery_exit=0`、`recovered=1`、`status=interrupted`、`worker_id=null`、事件为 `queued,running,interrupted`。
   - 定向 journal／取消回归合计 16 passed；未调用真实模型、未执行原生沙箱探测。
4. **用户验收指南**：
   - 在隔离 S4 入口创建/查看一个 Run，分别观察排队取消、等待审批取消和运行中请求取消：终态应是 `cancelled`，不再显示等待执行器；审批待办应失效。
   - 从 Work Run 详情执行一次已审阅应用后重开页面，确认成功提交仍保留成果；若模拟数据库失败，确认源文件自动回滚；若源文件在应用期间被外部编辑，系统应停在人工复核，不覆盖编辑。
   - 在独立实例停止 Worker/进程后重新启动，确认活动 Run 变为 `interrupted` 或已请求取消的 `cancelled`，且历史事件可重开。验收只应使用隔离库，不要连接 `data/learning.db`。
   - 该入口不自动运行 Worker、模型或沙箱，便于先核对 UI 与状态文案；真实 Python/Coder/Apply 仍需原生 app-server readiness 后另行验证。
5. **已知问题与未验证边界**：
   - 本轮没有真实 Python/Coder 执行、真实成果应用和用户源文件冲突的浏览器产品证据；当前环境的 app-server 原生 MXC 仍未 ready，S3 既有 fail-closed 结果保持有效。
   - journal 只对“原版/替版”哈希可明确判定的文件自动回滚；任何第三种内容进入 `needs_review`，由人工决定，不自动覆盖。
   - 正式库仍未连接/迁移，成本与供应商日志仍不在本批验证范围。
6. **风险与回退**：
   - 未执行迁移、正式业务库写入、Git 写操作或不可逆源文件覆盖；应用补偿先备份并在歧义时停手。
   - 回退只能按 S4 精确差异审查 `queue.py`、`worker.py`、`service.py`、`work/router.py`、`RunPanel.tsx` 及测试，保留新增 Run、事件、journal、用量和此前 S2/S3 用户改动；不得整仓回退或以旧库覆盖增量。
   - 本轮临时目录与隔离证据按用户此前指示保留，后续可批量清理。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`。S4-A 至 S4-D 已完成技术实施与隔离验证，等待用户统一产品验收；不自动进入 S5、正式迁移、原生沙箱修复或真实模型调用。

## S4.5-W1～W6 技术验证记录（2026-10-11）

S4.5 调整版已按用户授权连续实施。顶层 Learning/Work 项目选择、Work Context/Work Surface/Discussion、Learning 项目引导与既有 Proposal/Task/Run/Artifact 链路已接入。后端 192 项测试通过，Ruff 通过，前端 typecheck 与隔离构建通过；定向独立入口浏览器回归 2 项通过。未调用真实模型、未运行原生沙箱、未连接正式库。产品可用性、完整文件工作能力与真实执行仍等待人工体验验收。

当前状态：`WAITING_FOR_USER_ACCEPTANCE`。

## S5 生命周期、迁移与恢复记录（2026-10-12）

S5-A～S5-E 已完成技术实施与隔离验证。后端全量 202 passed，S5/迁移专项 70 passed，Ruff、前端 typecheck 与隔离构建通过。新增 Lifecycle Dependency Graph 只读预览、Project/Space 独立生命周期状态、对象级软删除台账、业务不变量快照、迁移/恢复验证脚本。正式库未连接/迁移，未执行真实模型、原生沙箱、永久删除或 S6 切换。

串行 Playwright 全量回归 `npm run test:e2e -- --workers=1`：30 passed；并行执行时出现的共享隔离数据竞争通过串行复跑排除为环境并发因素。

当前状态：`WAITING_FOR_USER_ACCEPTANCE`。

## Work 体验纠偏 R1 技术验证（2026-10-15；等待用户验收）

本记录只覆盖 Work R1；三栏 R2 尚未实施。独立桌面启动批次与 C 正式同步批次仍各自等待验收，本节不替它们补写验收。

1. **本批次完成内容**：Work 的 AI 目标可保存/恢复到当前 Project/Space 的 Work Session；无材料时 AI 起草与手工 Proposal 表单可继续；提交 Python、Tutor、Proposal 等 Run 后默认留在工作区显示紧凑状态，详情由“查看详情”主动打开，后台状态仍持续跟踪。Run 的取消、审阅和 Apply 人工门保留。没有调用真实模型；没有 Schema 迁移。
2. **修改范围**：主要为 `web/src/useProposalRequestDraft.ts`、`DomainWorkspace.tsx`、`App.tsx`、`RunStatus.tsx`、`useRunMonitor.ts`、`RunPanel.tsx`、`api.ts`、`domainApi.ts`、相关 Learning/Work 调用点与浏览器测试；产品与合同同步至 PRODUCT、UX、API、Domain、Architecture、Development Plan 和本文件。正式 API/Worker 未重启，正式数据库未写入。原阅读标注用例等待成功状态后再导航，避免把仍在进行的刷新误当成操作完成。
3. **测试结果**：完整 `npm run test:e2e -- --workers=1 --max-failures=1 --trace=off --reporter=line` **58 passed / 3.4m**；`npm run typecheck` 退出 0；`npm run build` 首次因默认 `D:\pip_tmp` 权限失败，TEMP/TMP 改为 `data/control/work-r1-20261014/build-temp` 后构建退出 0（JS 764.21 kB gzip 230.35 kB，CSS 70.46 kB gzip 17.79 kB，仍有 >500 kB chunk 提示）。真实隔离浏览器 Python 运行 succeeded（1 test passed），详情默认关闭且可手动打开/关闭，模型调用 0、用量记录 0，隔离服务已请求关闭。正式 C++基础页面只读检查通过：材料数 0、目标输入及保存/生成入口可用、请求没有任何变更方法或模型调用。前端同步报告保留旧 61 项资源并增加 62 项新资源，入口原子替换；API/Worker 未重启，数据库未改。测试证据和报告在 `data/control/work-r1-20261014/`。首轮全量浏览器曾有 1 项由于未等待操作完成就点导航而超时；用例现在等待“标注已保存”，随后完整 58 项通过。构建默认临时目录失败也已按项目规则重试通过。
4. **用户验收指南**：用桌面启动入口打开本地正式页面 `http://127.0.0.1:8000/`（如该页面已开先刷新），选择项目与 Work Space，进入“Proposal 与 Task”。不选材料，输入“AI 方案目标”，选择“保存到新工作会话”，等待“目标草稿已保存”；刷新后选择刚才的会话，确认原目标恢复。可再修改目标保存，观察不会重复创建会话。点击 Python/AI/Work 的运行操作时，应只看到紧凑状态；点击“查看详情”才展开结果，关闭后后台状态仍更新。请反馈具体页面步骤、实际看到的状态、是否丢失文本或弹出详情。正式页面目前已加载新前端；真实模型回答质量本轮未验证。
5. **已知问题**：R2 真实左/中/右三栏布局未实施；用户产品验收仍待进行。真实模型调用/回答质量与付费调用未测。正式界面检查仅覆盖无材料项目的入口状态，未点击保存或生成以避免写入正式业务数据；保存/刷新/冲突路径由隔离端到端测试覆盖。正式 `data/learning.db` 由正在运行的服务持锁，本轮哈希复核被系统拒绝；正式页面检查记录到 0 个变更 API 请求，且本批无数据库/后端数据写入代码，因此没有据此声称文件哈希已验证不变。旧临时目录和隔离测试数据按项目约定保留。
6. **风险与回退**：本批无数据库迁移或正式业务记录写入。`web/dist` 入口更新前的原 `dist` 已保存在 `data/control/work-r1-20261014/pre-sync/web-dist/`，旧哈希资源均保留；同步报告为 `data/control/work-r1-20261014/frontend-sync.json`。若需回退，只按本批变更精确恢复旧入口和 R1 源文件、保留新增资源/业务数据及其他脏改动；不要整仓 reset、删除历史会话或覆盖数据库。未创建 Git 提交，验收前不建立稳定检查点。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`。请先实际体验并确认 R1；等待期间不实施 R2、不调整桌面启动批次或 C，也不做额外部署/迁移。R1 验收与 R2 授权须分别明确。

## Work R1 补修交付：AI 总时限与材料入口（2026-10-15）

用户明确批准本补修，并在重启处理问题中选择“等待当前任务结束后再重启”。本记录不表示 R1 或此前 C/桌面批次已通过产品验收，不授权 R2。

1. **本批次完成内容**：模型网络调用新增 180 秒总时限，覆盖响应头、非流式响应体和 SSE；保活不重置期限。超时明确失败，已发送但未确认的用量为 unknown_usage、预算预留保留，不自动重试；用户取消仍走取消路径。收到终态事件不再等待 EOF。收起的 Run 状态显示错误摘要。无材料时说明材料是本地项目代码快照，提供当前 reading Space 的既有导入页入口；返回方案页保留目标，无 reading 能力时提供同项目阅读 Space 路径说明。
2. **修改范围**：`backend/src/model_gateway/service.py`，`backend/tests/test_gateway.py`、`test_runtime_handlers.py`；`web/src/DomainWorkspace.tsx`、`RunStatus.tsx` 与 Proposal/Run 相关浏览器测试；同步 PRODUCT、UX、API、Architecture、Development Plan、活动计划和本记录。无 Schema/迁移、权限/沙箱/预算规则或 Session 生命周期修改。
3. **本轮测试结果**：Gateway 三项因果用例先 RED（保活长期等待、响应头等待、终态后仍等 EOF），修复后 GREEN；空材料导入与收起态错误摘要两项浏览器用例也先 RED 再 GREEN。最终后端相关 `pytest -q tests/test_gateway.py tests/test_runtime_handlers.py tests/test_runtime.py` 为 **67 passed / 18.91s，退出 0**；Proposal 与 Run 浏览器相关套件 **19 passed / 54.0s，退出 0**；`npm run typecheck`、选定 Python 文件 Ruff 均退出 0；隔离构建 `npm run build -- --outDir artifacts/work-r1-ai-timeout-20261015` 退出 0（JS 764.81 kB / gzip 230.53 kB，CSS 70.46 kB / gzip 17.79 kB，仍有 >500 kB chunk 提示）。一轮后端测试目录误放 `data/control`，权限用例按规则拒绝该私有路径；改用仓库忽略的 `.task-temp` 后通过，未弱化断言。新增 Worker 用例曾误写事件属性名 event_type，改成实际模型字段 type 并按 seq 核对后通过。正式新前端只读浏览器检查通过：材料说明、导入入口和返回路径可用，**0 变更 API 请求、0 模型调用**。本补修没有重跑全量后端/浏览器，也没有调用真实付费供应商；模拟仅证明本地边界和持久化流程。
4. **用户验收指南**：从桌面入口打开正式 `http://127.0.0.1:8000/` 并刷新。进入项目 Work Space 的“Proposal 与 Task”，零材料应显示来源说明与“导入项目材料”；点击后打开原有“导入本地项目快照”，返回方案页目标应仍在。选择自己的本地项目目录导入后，材料下拉应出现该快照。仅按目标起草可继续不关联材料。未来由用户主动发起的 AI 调用若持续不完成，180 秒后应显示失败和总时限/未知用量说明，不自动新建 Run；详情仍需点击查看。请反馈具体步骤、Run 短 ID、状态和可见错误。人工验收仍待用户实际体验。
5. **已知问题/未验证**：这次修复限制本地长时间等待，不证明供应商已恢复健康。没有新发真实收费模型请求，因此真实成功率和回答质量未验证。旧第二条请求由旧代码在 02:06:56 UTC 因上游流结束无终态而 failed；第三条在正式应用退出流程中 cancelled，未被重放。R2 三栏布局尚未实施；材料仅列导入快照，目标/聊天/Proposal 不会自动变成材料。
6. **部署、风险与回退**：等待期间检测到正式服务通过既有 `POST /runtime/shutdown` 正常退出（退出记录 clean/requested 均 true）；本补修工具未发送最初这次退出请求。停机后核对活动 Run 为 0、正式 Schema 与源码均为 0014，制作一致性 SQLite 备份 `data/control/work-r1-ai-timeout-20261015/pre-sync/learning.sqlite` 和旧 `web/dist` 快照后同步新资源、原子替换入口，并通过 `scripts/start.ps1 -NoBrowser -Detached` 启动。首次工具启动继承 Codex 的额外 bundled PowerShell 路径，使权限指纹改变，旧探测按规则失效并停用原生执行；只读核对去掉该路径后的指纹与原记录完全一致，因此在活动 Run 为 0 时受控退出该实例，只在启动进程的 PATH 中排除该额外目录后再启动。未改全局 PATH、Codex 配置、沙箱策略，也未伪造/覆盖探测记录。最终实例 `4b325d0fb16a48f29d6362d84ba6f4ea`，API/Worker 存活、execution_enabled/network_execution_enabled/sandbox_ready 均 true，待执行 0；未执行迁移或新原生探测。重启后只读对账 **54 个历史表、10,488 行逐行哈希保持，完整性 ok、外键违规 0、新增模型用量记录 0**。证据在本批私有目录的 `frontend-sync.json`、`formal-smoke.json`、`runtime-final.json`、`history-reconciliation.json`；未来从 Codex 工具重启需保留这个进程环境边界，普通桌面启动不继承工具的额外目录。回退仅审阅本补修前文件快照与精确差异，恢复旧前端入口/补修代码后受控重启，保留全部新增业务数据和用量；不要用旧数据库覆盖增量，不整仓 reset。未建 Git 提交，既有脏修改保留。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`。技术实施、隔离验证及本地正式同步完成，等待用户产品验收；停止，不自动进入 R2，不追加收费模型验证或其他功能。

## Work R2 三栏交付（2026-10-15；产品验收待用户确认）

用户本轮明确要求“继续做R2吧”，授权本批；不倒推 R1、C 或桌面批次已验收。源码基线与私有证据在 `data/control/work-r2-20261015`，工作树此前已有大量未提交修改，本批未提交、未推送，也未建立冒充用户验收的稳定检查点。

1. **本批次完成内容**：项目 Work Space 已改为实际三栏：左侧现有导航/项目/Space 下集中主会话历史与“新建主会话”；中间默认主对话，消息区滚动、输入固定在底部，页签保留 Proposal/Task、项目阅读、记忆与成果；右侧辅助讨论可选择既有会话或明确新建，收起不丢草稿。主辅使用同一 Project/Space 的不同 Session，独立发送、草稿保存和刷新恢复，打开区域不调用模型。窄屏可切回主区，选主历史后显示主区。导航/退出保护两侧未保存或提交中的编辑，运行详情继续默认收起。主栏显式点击历史及 Origin 继续保留原恢复语义；刷新恢复只读，辅助暂停历史须另点恢复，完成历史只读。
2. **修改范围**：`web/src/App.tsx`、`DomainWorkspace.tsx`、新增 `WorkDiscussion.tsx`、`domainApi.ts`、`styles.css`；新增 `web/tests/work-layout.spec.ts`，原 proposal-request/run-details/workspace 测试仅调整获批的新默认页签/标题路径。App 提供左栏挂载点，领域工作区保留主 Session 责任，辅助组件管理独立 Session；共享 ID 引用在异步提交前检查排他。未改后端、Schema、Session 类型、沙箱或全局 Codex 配置。同步 PRODUCT、UX、ARCHITECTURE、API_CONTRACT、DEVELOPMENT_PLAN 与活动计划。
3. **本轮测试结果**：最终 `npm run test:e2e -- --workers=1 --trace=off --reporter=line` **71 passed（2.7 分钟），退出 0**，日志 `full-e2e-reviewed-final.log`。其中 11 项 R2 用真实隔离 API/SQLite 验证实际列位置、底部位置、主辅消息/草稿归属、显式创建、刷新恢复、CAS 冲突、迟到保存、跨项目拒读、暂停/完成限制、窄屏及并发选同会话；其余覆盖独立 Learning/Work、Origin、方案目标、运行默认收起、审阅、沙箱开关和退出协议。`npm run typecheck`、`npm run build -- --outDir artifacts/work-r2-20261015`、`git diff --check` 均退出 0。实际检查桌面 1440×900、手机 390×844 渲染。

   保留真实失败：初始缺失历史区域 RED；刷新/Origin 初始化取消后标记未重置；窄屏选主历史后仍显示辅助区；输入底部位置断言 698.375 < 876；只读复核指出的并发选同会话丢辅助输入、发送前旧轮询回填文本，两项均先 RED 再 GREEN（`review-races-red/green.log`）。原轮询用例曾因断言重试掩盖短暂回填，已改等待旧响应交付后直接读取值。首轮完整回归为 62 passed/7 failed，其中 1 个 Origin 回归、后 6 项伴随测试 Vite 断开；断开根因未确认，未修改断言规避。修正后完整 70 项曾通过，最终增加竞态用例并修复后 71 项通过。一次窄屏测试误在 760px 寻找仅 640px 以下显示的菜单按钮，已纠正测试路径；后续因果 RED 与 GREEN 单独保留。首次构建因 `D:/pip_tmp` 的 esbuild 临时文件删除拒绝失败，改用本进程专用 `.task-temp/work-r2-build` 后通过，未改全局环境。构建仍有大于 500KB 的 chunk 提示。后端 pytest/Ruff 和新真实原生执行未运行：本批没有后端改动，未把旧原生结果当本轮新探测。只读复核确认两项竞态修复后无剩余重要阻断；不替代测试或用户验收。
4. **用户验收指南**：保存当前编辑后刷新正式页面，或从桌面启动入口打开现有实例；进入 Work → 项目 Work Space。左侧打开/新建主会话，中间应显示当前会话与底部输入；右侧选另一个历史或“新建辅助讨论”，两侧输入不同草稿，收起/重开右区及刷新后应各自恢复。分别发送时只进入所选会话，主区保持，详情须手动点击；发送会真实调用模型并沿用现有预算，本批工具未代发。进入“Proposal 与 Task”确认原目标草稿/方案入口，进入“项目阅读”确认材料导入入口；窄屏打开辅助后可关闭返回，左侧选主历史应回到主区。失败迹象包括会话互换、草稿丢失、横向溢出、输入滚出底部、自动弹详情；请反馈步骤、会话名/Run 短 ID 与可见错误。
5. **已知问题/未验证**：没有发现阻断本批体验的未解决问题；真实供应商回答成功率、质量、收费 Coder/Apply 未在本批验证。既有材料仍须导入快照，聊天/目标/Proposal 不自动变成材料。新建 Session 响应完全丢失仍不具幂等保证，不自动重放创建。极短屏幕与全部缩放比例未穷举；布局检查覆盖上述桌面/手机和 760px 切换。最终用户体验尚待确认。
6. **正式同步、风险与回退**：构建在独立目录完成，制作在线一致性 SQLite 只读源备份、旧前端快照 `pre-sync/learning.sqlite`、`pre-sync/web-dist`；保留旧散列资源，新增资源校验后原子替换入口，没有直接手改 dist 生成内容。正式只读浏览器脚本阻止非 GET/HEAD/OPTIONS API 请求，实际尝试写入 0、阻止写入 0；验证真实三栏、原历史/主辅读取、收起/展开、方案/材料入口。加载 `/assets/index-DBDvy6lf.js`，API/Worker 保持实例 `4b325d0fb16a48f29d6362d84ba6f4ea`，无重启；execution_enabled/sandbox_ready 仍 true（本轮读取状态，不是新原生探测）。正式前后 **54 表、10,500 行逐行哈希完全一致，完整性 ok、外键违规 0、业务写入及新增模型调用 0**，Schema 保持 0014。证据 `frontend-sync.json`、`formal-smoke.json`、`history-reconciliation.json`、桌面/手机 PNG。回退只按 R2 写前快照及精确差异恢复本批前端/文档和旧生成入口；新增 WorkDiscussion/work-layout 文件只在确认属于本批时处理，run-details 测试撤销本批增加的页签点击行。保留此前脏改和全部新增业务/费用，不整仓 reset，不用旧数据库覆盖当前数据。静态资源切换期间已打开页面继续旧资源，刷新才加载 R2。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`。R2 技术实施、最终回归、本地正式前端同步及只读检查完成；等待用户实际体验并明确验收，停止，不自动进入后续批次、提交或新增收费验证。

### R2 用户体验启动复检（2026-10-15）

用户要求“把服务拉起来我看看全流程能不能跑通”，授权启动并准备人工体验，不表示 R2 验收通过。检查时 8000/8014 无监听；正式 Schema 与源码仍匹配 0014，使用既有 `scripts/start.ps1 -Detached` 启动。仅在本次进程 PATH 排除 Codex 附带 PowerShell 目录，沿用此前已确认的启动环境边界，未改全局环境或源码。新实例 `01e4b76ec4724121b7dc042439fbce3f`。

初始 API/Worker 正常但旧探测不匹配，执行按规则禁用；通过既有 `/runtime/probe` 重跑实际原生检查，离线 9、只读 9、联网 11 项全部通过，共 29 项，无模型调用。最终健康 ok、Worker 存活、execution_enabled/network_execution_enabled/sandbox_ready 均 true、待执行 0；模型密钥配置存在，只读核验未发供应商请求。正式 R2 界面只读复检通过，实际 API 写入/阻止写入均 0；完整 AI/Coder/Apply 闭环仍由用户实际体验，未记为已跑通。

本次证据为 `data/control/work-r2-20261015/startup-probe-20261015.json`、`startup-status-20261015.json`、`startup-ui-20261015.json/png`。复用旧私有 UI 检查脚本时也重新生成了 `formal-smoke.json` 与 `formal-desktop.png`，这两个文件现对应本次启动实例，不冒充旧实例的原始记录；上节旧实例数据是当时交付记录。没有新增开发批次、迁移、收费模型验证或 Git 提交，仍待用户验收。

## v0.3.1 U0：现状审查与正式实施方案制定（2026-10-15；仅文档）

1. **本批次完成内容**：按用户U0授权完成只读技术预审，形成 [现状审查报告](superpowers/plans/2026-10-15-v0.3.1-current-state-audit.md) 与 [分阶段实施方案](superpowers/plans/2026-10-15-v0.3.1-implementation-plan.md)，覆盖U1–U6的责任文件、复用/差距、局部方案、数据库/安全边界、依赖、测试、可操作验收和回退。未实施任何U1–U6功能。前序聊天已发现的材料上下文、草稿竞态及Work衔接问题列入backlog，不自动扩展本版。R1/R2/C/桌面用户验收状态原样保留。
2. **修改范围**：新增上述两份规划文档；DEVELOPMENT_PLAN仅增加U0入口；本记录仅追加U0证据。用户允许新建分支且要求不切换工作区，因此创建codex/v031-u0-20261015引用，指向4a6b7aa，活动分支仍feat/v03-domain-upgrade。没有提交/推送；该引用不包含混合未提交修改，不能当成已验收检查点。私有保护基线/诊断摘要在data/control/v031-u0-20261015，不纳入Git。
3. **本轮实际检查**：Git根/分支/最近提交/状态、包配置、相关源码/API/模型/迁移、当前真源及测试入口只读核对；SQLite通过mode=ro和连接级query_only查询Schema元数据，退出0，正式revision为20261012_0014_content_lifecycle、55表；服务GET检查退出0，19:12左右health=ok、Worker alive、pending_runs=0、execution/network/sandbox_ready=true，实例仍01e4b76ec4724121b7dc042439fbce3f。读取原probe，不是重跑沙箱；未读Key正文。相对链接/代码引用核对、git diff --check及原修改基线哈希核对完成；独立文档复核指出的迁移head回退、逐批检查点、20轮刻度与iframe网络限界已写清。首轮原文哈希核对把本次追加段的分隔空行误计入原文，校正比较边界后原文哈希一致，未恢复覆盖文件。初次rg使用Windows通配路径、两处候选模块不存在以及命令输出截断未作通过证据，改按真实目录/责任文件继续核对。T0文档批次未运行pytest/Ruff/e2e/build/probe或启动脚本，未调用模型，不引用旧71项为本轮回归。check_project_guardrails.py在本机相关技能和项目未找到，未声称其通过。
4. **用户验收指南**：阅读报告第3–8节，核对U1–U5真实定位与能力边界；阅读方案第2节批次依赖、第3–9节验收/回退及第10节产品决定。重点确认通用首页不扩成完整独立AI、历史首版搜索/最近语义、节点链接/主聊天时间轴范围，以及U5-A1/A2保留验收门。无需启动程序或修改业务数据；需要纠正时反馈文档条目。确认U0文档和授权U1须明确，不自动连续开发。
5. **已知问题与未验证**：当前没有业务深层路由、统一历史API、桌面折叠rail、节点URL表/iframe或消息时间轴；它们是规划目标。真实供应商/收费Coder/Apply、任意网站嵌入、200轮性能和未来副本迁移尚未在U0验证。旧节点focus恢复缺陷有本聊天前序受写入拦截保护的页面证据，本轮只读复核代码，未重新点击新建。已确认产品交互不重设计，平台限制明确保留。
6. **风险与回退**：本轮只修改文档，未修改业务代码、Schema、正式业务数据、dist、配置/密钥或全局环境。49个已有文件保护基线及50项状态在baseline.json；除两个获准追加的现有文档外，原文件哈希保持，原文可通过去除本次新增块复核。回退只删除两份本轮新文档并撤销DEVELOPMENT_PLAN/本记录的本次新增块，保留此前所有修改；分支引用若需移除应先确认无人使用，不自动删除。未来U5-A另需一致性备份/副本恢复、正式迁移授权及增量保全，不能用Git回退覆盖数据库。
7. **当前状态**：**WAITING_FOR_USER_ACCEPTANCE**。U0审查/规划文档交付，等待用户确认正式方案；U1尚未开工、无实施授权，不自动进入后续批次、正式同步或收费验证。

## v0.3.1 U1：导航修复与 Learning 通用化（2026-10-16）

1. **本批次完成内容**：按用户“开始U1吧”的明确授权，实现导航地址状态、逻辑父级返回/浏览器历史/面包屑分工、深层路由刷新只读恢复、Space来源返回、通用Learning首页和最近学习入口；兼容旧`type=node`焦点并修复节点恢复与异步切换时的会话串用/意外跳转。最近列表只保存并验证有限的路由元数据，不保存消息正文或密钥。保留Python地图、节点、练习、评估、笔记与历史。没有新增API端点、数据库表或迁移，没有实现独立无Project AI、U2–U6、正式服务同步或真实模型调用。用户于2026-10-16明确确认U1验收通过，并另外授权U2；这不补写此前其他批次验收。
2. **修改范围**：前端主要责任文件为`web/src/navigation.ts`、`RecentLearning.tsx`、`App.tsx`、`DomainWorkspace.tsx`、`Learning.tsx`、`LearningNode.tsx`、`Work.tsx`；旧focus兼容涉及`backend/src/agents/context.py`、`serialization.py`、`sessions/router.py`。新增/更新`web/tests/u1-home.spec.ts`、`u1-navigation.spec.ts`及隔离测试harness，并调整现有导航/空间测试以显式表达路由。产品与架构真源、活动计划及本文件同步U1语义。工作区含此前批次未提交修改，上述共享文件有混合差异；本记录只把U1相关行为归入本批，不把整文件或整个Git状态都归为U1。正式`web/dist`、正式服务与数据库未触碰。
3. **测试结果**：最终单worker定向浏览器回归 **27 passed / 1.5m，退出0**，覆盖U1首页/路由、Learning/Work独立入口、Project/Space往返、Proposal材料页签路由、三栏与窄屏回归；命令：

   ```powershell
   npm run test:e2e -- tests/u1-home.spec.ts tests/u1-navigation.spec.ts tests/workspace.spec.ts tests/work-layout.spec.ts tests/proposal-request.spec.ts --workers=1 --grep 'U1 |S1-W independent Work|S1-L independent Learning persists|S2-LA opens|S2-WT opens|S1-P Projects creates|project creation and Learning / Work navigation preserve project stage|empty proposal materials explain|three actual columns|narrow screens can return from auxiliary discussion'
   ```

   `npm run typecheck`退出0；隔离输出目录构建退出0（335 modules transformed，仍有chunk大于500 kB警告；没有写入`web/dist`）。U1相关后端回归日志记录101 passed，旧focus定向用例3 passed、12 deselected；Ruff定向检查退出0。日志/隔离构建位于`data/control/v031-u1-20261015/`。一次并行浏览器运行发生共享隔离API/SQLite竞争与请求取消，未作为通过证据；改为单worker后以最终27项结果作为本批浏览器证据。测试仅覆盖隔离API/SQLite及指定浏览器路径，不等同全量回归或产品验收。没有启动模型、Codex执行器或沙箱，也没有使用正式数据库。
4. **用户验收指南**：当前正式前端没有同步U1版本，因此正式页面不能验证这批交互。若后续获准打开隔离预览或同步环境，请按以下路径实际体验：根入口（分别保留旧偏好与清空偏好）应进入通用Learning首页；创建/继续学习条目后刷新和直接打开深层地址，应恢复相同内容；分别用逻辑“返回上一级”、浏览器后退/前进、面包屑，确认三者目标符合来源；从Project Space打开关联Learning/Work内容后应返回原Space；从地图打开已有节点和旧Session，刷新/重复进入不得新建替代Session或跳错地图。还应确认Projects创建/查看结构、Work独立入口和Proposal阅读页签可用，原Python地图/练习/笔记仍在。反馈实际入口、步骤、页面结果及是否丢失草稿/历史即可；本轮自动化结果不要求用户代为判断技术正确性。
5. **已知问题与未验证**：用户对产品交互尚未验收。未在正式或隔离运行应用中进行人工页面体验；未做正式前端同步、正式API/Worker重启、正式数据库读取/写入或迁移。真实模型回答/费用、Codex执行与沙箱、本版之外的长对话时间轴性能均未验证。构建保留大chunk提示；该提示不影响构建退出状态，但性能影响未在本批测量。单worker回归不是全量E2E，窄屏/各类历史数据组合仍需实际验收。
6. **风险与回退**：无Schema变化和正式业务数据写入；不需要数据库回滚。U1前保护快照及文件清单在`data/control/v031-u1-20261015/`。当前分支`feat/v03-domain-upgrade`未切换，未提交；工作树包含许多此前修改和一个嵌套仓库，故回退必须对照U1前快照逐项审查并仅撤销确认属于U1的差异，保留其他批次/用户改动，禁止整文件从HEAD覆盖、整仓重置或清理未跟踪项。用户验收前不建立稳定Git检查点。
7. **当前状态**：U1验收已由用户明确确认通过。该确认不表示U2验收通过；U2另有明确实施授权并见下方独立交付记录。

## v0.3.1 U2：统一历史与基础设置（2026-10-16）

1. **本批次完成内容**：实现设置四分类与只读统一历史：Learning条目、Learning/Work/通用Session、Task、Run及可见Artifact可按类型筛选、元数据搜索、创建/更新时间排序、稳定游标分页；列表显示可读标题/来源/关联，详情支持返回原Session或来源；Run从设置入口只读打开现有详情。模型API与Key、用量/价格/预算、执行环境仍复用原配置来源；历史区域独立加载，通用偏好区未添加新配置。保留Learning最近入口及Work Space局部会话历史。没有数据库表、迁移、第二套配置系统、真实模型调用、正式前端/服务同步或正式数据库访问。
2. **修改范围**：后端新增`backend/src/history/router.py`、`service.py`，由`backend/src/main.py`注册；`backend/src/identity/service.py`新增只读默认Workspace查询，避免空库GET通过身份初始化产生写入。前端新增`web/src/HistoryCenter.tsx`、`historyTypes.ts`，更新`Settings.tsx`、`App.tsx`、`api.ts`、`RunPanel.tsx`、`RunStatus.tsx`及`styles.css`。新增`backend/tests/test_history_api.py`与`web/tests/history-center.spec.ts`，更新Settings相关浏览器断言。API/架构/产品/UX/开发计划/本活动计划与本记录同步U2语义。工作树含既有混合未提交改动；共享文件差异不整体归入U2。`web/dist`、正式服务、正式数据库、迁移目录均未改。
3. **测试结果**：
   - 后端隔离回归：`tests/test_history_api.py tests/test_domain_api.py tests/test_lifecycle.py tests/test_control_boundary.py`，**96 passed / 51.01s，退出0**；隔离目录使用`data/control/v031-u2-20261016/pytest-final`，未连接正式库。包含跨Workspace/生命周期隐藏、归属、超过旧overview条数分页、游标边界、Run payload不泄露、Key掩码指示及GET不写身份等检查。
   - Ruff：`ruff check src/history src/main.py src/identity/service.py tests/test_history_api.py`，All checks passed，退出0。前端`npm run typecheck`退出0。
   - Playwright：`history-center.spec.ts` **2 passed**，覆盖暂停Work Session筛选、只读返回精确Session/刷新历史位置，以及Runtime读取失败时历史和设置仍可用；`workspace.spec.ts`设置密钥/预算/执行/偏好用例 **1 passed**（串行重跑）。一次并行运行出现`Failed to fetch`；改为串行后该Settings用例通过，暂未证明并行失败的具体根因，不把失败运行算作通过。
   - Vite构建在独立目录`data/control/v031-u2-20261016/frontend-dist`退出0（336 modules）；保留既有大于500kB的chunk提示，没有写`web/dist`。合成隔离库2 Project、18 Session、1 Task、103 Run、2 Artifact的`EXPLAIN QUERY PLAN`显示Project、Space、Session、Task、Run及Artifact归属过滤使用现有单列索引；5次热请求中位：all首30条30.12ms（首样本85.23ms）、session 17条28.79ms、run首30条30.20ms、第二页Run 30.03ms。仅代表本机小型合成数据。另有一次诊断脚本因启动路径未包含backend模块、一次只读EXPLAIN诊断使用了错误复数表名而退出非零；已修正后重跑成功；两次失败均未改应用或正式数据，不作为通过证据。
4. **用户验收指南**：当前正式前端未同步U2，需使用获准的隔离预览/随后另行获准的同步环境体验，不能在当前正式页面验证本批。打开“设置与用量”，确认默认“历史与运行记录”；分别筛选Learning、Work、会话、Task、Run、成果，搜索标题/来源，切创建/更新时间升降序，翻页并选择记录。确认人类可读标题、详情来源/关系/状态/时间；打开暂停Session应返回准确Project/Space/Session，且不resume、不丢主辅草稿；Run详情应只读，不能触发取消、审批或Apply。再访问“模型与 API”“执行环境”“通用偏好”，确认单一Runtime错误不遮蔽历史/模型、密钥只显示掩码状态、原预算/未知费用仍在、偏好页未新增未确认选项。继续确认Learning最近快捷入口和Work左栏会话列表仍可用。反馈使用环境、筛选/搜索/分页步骤、记录可读标题和实际结果；不要粘贴API Key或完整私有正文。
5. **已知问题与未验证**：历史服务目前按Workspace投影并全量收集记录，在内存搜索、排序后分页；大数据量/正式数据延迟尚未验证，分页限制响应大小但不限制全量扫描量。代表性测试仅覆盖103 Run/18 Session；超大历史响应性能与SQLite并发负载未测。真实正式资源中Settings/API行为和页面布局尚未人工体验；构建的大chunk提示保留。Artifact类型筛选及Run详情只读控件已有实现/后端投影检查，但未覆盖每种Artifact生命周期状态的浏览器验收。并行浏览器失败的根因仍不确定。没有已知阻断本批的后端归属/序列化问题；产品验收仍待用户。
6. **风险与回退**：无Schema迁移和正式业务数据写入；正式库及其WAL/SHM不在本批操作路径，`web/dist`未触碰。不需要数据库回滚。隔离日志、性能库、临时构建与Playwright/pytest文件保留在`data/control/v031-u2-20261016/`。回退需对照U2前保护基线，仅移除确认属于U2的History组件/API/只读默认Workspace helper/样式和精确真源段落；共享`App.tsx`、`api.ts`、`Settings.tsx`、`RunPanel.tsx`、`RunStatus.tsx`、`styles.css`含此前改动，不得整文件从HEAD恢复或整仓重置。保留所有既有用户Session、Run、成果、费用和未提交修改。用户验收前不建立稳定Git检查点。
7. **原交付状态**：U2技术完成后曾标记`WAITING_FOR_USER_ACCEPTANCE`。用户于2026-10-16随后明确要求合并U2–U6，全部完成并同步前端后统一验收；U2验收现并入该统一门，相关代码、测试和风险记录保留。此授权不等同于U2产品验收已通过，也不单独授权U5-A正式数据库切换。

## v0.3.1 U2–U6：合并实施与综合回归（2026-10-16）

1. **本批次完成内容**：U2历史中心与设置四分类、U3全局左栏/Work右栏折叠、U4 Learning Tutor/Work主辅聊天响应状态与停止/明确重发、U5-A节点资料持久化和受限网页阅读、U5-B离散式消息时间轴、U6综合技术回归已实现。U1仍按此前用户确认通过记录。代码和自动化测试的技术覆盖不代表产品验收；U2–U6统一人工验收尚未进行。真实供应商、收费Coder/Apply、真实用户页面操作没有验证。
2. **修改范围**：业务实现包括Learning、Work、Projects/Space与History前后端、Run进度、节点资料模型/API及唯一迁移`2026-10-16_node_resources.py`（head `20261016_0015_node_resources`）；共享文件同时包含此前批次和用户未提交改动，不能按整文件回滚。正式部署的业务数据/静态资源分别写入`data/learning.db`（受控0014→0015迁移）与`web/dist`（候选文件叠加）；备份/对账证据位于`data/control/v031-formal-sync-20261016`，启动器及私有入口元数据位于现有`data/control`，服务配置未改。旧哈希资源保留。
3. **测试结果**：
   - `backend\.venv\Scripts\python.exe -m pytest -q --basetemp backend\.venv\v031-u6-pytest-20261016`：**297 passed / 1 failed / 331.35s**。唯一失败`test_service_children_keep_venv_dependencies_without_redirector_job`；当前Windows执行宿主让测试继承venv redirector Job，服务启动器正确fail-closed拒绝继续，因此正向脱离Job未能在此宿主证明；未改弱隔离条件。
   - `ruff check src tests migrations`：All checks passed。`npm run typecheck`退出0。隔离`npm run build -- --outDir ...`退出0（340 modules）；输出`data/control/v031-u6-20261016/frontend-dist-unified-acceptance`，JS 821.29kB、gzip 247.37kB，Vite保留>500kB chunk提示；没有覆盖`web/dist`。
   - 单worker完整Playwright：**101 passed / 1 worker process 异常退出 / 9.2m**，整体退出非零。异常发生于`U4 node Tutor reports a running wait until its persisted text-delta evidence arrives`，worker退出码`3221226505`；该用例单独隔离重跑**1 passed / 18.6s**。所以不记全量100%通过。全套中的History、U1路由、U3几何/偏好、U4主辅与事件流、U5-A、U5-B、Work流程和Settings用例通过；Vite代理有一次隔离API `ETIMEDOUT`日志，最终Settings测试仍通过。
   - 修正的练习重开用例遵循U1深链刷新后显式返回地图再进入节点，隔离重跑1 passed/16.7s；项目切换失败提示隔离重跑1 passed/20.6s；Run事件保留用例隔离重跑1 passed/21.3s；Space S2-B/S2-C定向重跑2 passed/15.1s；U3短屏首次几何修复定向重跑1 passed。`git diff --check`检查时退出0（Git仅提示既有LF/CRLF工作副本转换提醒）。
   - U5-A一致性副本演练见`data/control/v031-u5a-rehearsal-20261016/rehearsal.json`：源revision `20261012_0014_content_lifecycle`只读在线备份后升级到`20261016_0015_node_resources`；54张既有表行数与SHA-256不变，Usage及RunEvent摘要不变，新资源表0行；备份/迁移/恢复副本integrity均ok，外键违规0，restore snapshot匹配；`formal_database_written_by_rehearsal=false`。这是副本证据，不是正式迁移。
   - 正式同步：受控停机/干净退出；备份与恢复、备份副本迁移、正式迁移后54张旧表逐表指纹对账通过；候选62文件哈希匹配，根页面和JS/CSS均HTTP 200；重启后Worker在线且无活动Run，DB integrity ok、外键违规0。
4. **用户验收指南**：打开`http://127.0.0.1:8000`（正式本地服务已启动）。从Learning通用首页检查创建/继续及旧Python地图、节点、练习、笔记和Session刷新恢复；在“设置与用量→历史与运行记录”检查类型筛选、搜索、排序、分页、可读标题、详情与返回原会话；折叠/恢复全局导航和Work辅助栏并检查草稿、Session及滚动位置；在节点资料面板保存链接、刷新/重启恢复、切换上下/左右与拖动比例并验证外部打开兜底；检查20轮常显时间轴、长对话定位与生成中阅读历史不跳底。查看Work主辅对话状态与原Proposal→Task→Run→Artifact入口。当前执行环境页面应显示沙箱执行不可用：`execution_enabled=false`；可验收其失败反馈/禁用边界，但真实Codex Run/Apply闭环暂不能验收。不要分享API Key或完整私有正文。
5. **已知问题**：历史查询仍是全量收集后在内存过滤/分页，大数据性能未知；iframe不保证任意站点可嵌入或阻断所有子请求，外部浏览器兜底可用。全量Playwright曾有1个worker异常退出（退出码`3221226505`），相关用例隔离复测通过，宿主稳定性仍未完全解释；后端Job脱离正向路径未由测试宿主证明。正式服务重启后，状态接口报告`sandbox_ready=false`/`execution_enabled=false`；保存的探针虽为ready（2026-10-15 06:26 UTC），其fingerprint与当前环境不匹配。为遵守本次只读健康检查范围，没有触发会写`RuntimeState`并创建隔离探针文件的重新探测。真实供应商响应、Codex/Coder/Apply、费用和人工页面操作仍未验证；API健康响应版本字段仍为`0.3.0`，不代表该批全量验收。
6. **数据风险与回退**：本轮正式备份及恢复验证见`data/control/v031-formal-sync-20261016/backup-manifest.json`：0014快照55表/12,837行，备份与恢复副本逐表指纹一致，integrity均ok、外键违规0。当前副本迁移和正式迁移见`shadow-migration/migration-manifest.json`与`formal-migration-manifest.json`：迁至0015，54张原有非版本表指纹不变，新资料表为空。旧`web/dist`的66文件快照在`frontend-dist-before-sync/`；候选62文件已哈希匹配同步，入口引用资源已HTTP验证，保留6个旧的未引用文件，没有删除。正式库已继续运行，用户后续可能新增资料/业务/费用；禁止直接downgrade或用0014备份覆盖增量，回退须保留0015并先对账。Git分支和混合脏工作区不变、未stage/commit；人工验收前不建稳定检查点。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`。U2–U6统一产品验收尚未发生；正式API/Worker运行于`http://127.0.0.1:8000`，0015数据库和候选前端已同步并完成只读健康/静态检查。等待用户实际体验。沙箱执行门禁当前关闭；不调用模型/执行器、不直接回滚数据库、不提交/清理混合工作树。

## v0.3.1 修复批 F1：Space领域边界与节点历史恢复（2026-10-16）

1. **本批次完成内容**：Space主页面只在当前Project及Space经验证后渲染内容，默认限定当前Space的原生/明确关联内容；修复切换期间旧内容闪现和迟到Space列表响应覆盖。已确认的personal/project层记忆沿既有父级继承语义保留；Session/node层候选按来源Space过滤，其他Space候选经显式项目选择器打开并显示来源。Learning Proposal转交Work Space和明确关联的独立Work任务保留。历史节点Session恢复精确节点、已确认版本及Tutor，普通Session维持普通会话；旧Focus缺少`node_revision_id`时，仅凭同Space、同一已确认地图版本的成员关系在内存补齐，轮询刷新也沿用只读归一化。导航遵循Projects→Project→Space→Node父级。用户验收尚未发生。
2. **修改范围**：前端`web/src/App.tsx`、`DomainWorkspace.tsx`、`domainTypes.ts`、`types.ts`、`HistoryCenter.tsx`、`historyTypes.ts`；后端`backend/src/history/service.py`扩展既有历史结果的精确节点路由；测试`backend/tests/test_history_api.py`、`web/tests/f1-project-navigation.spec.ts`、`web/tests/f1-space-context.spec.ts`，并将`web/tests/workspace.spec.ts`中S2-B用例改为先用面包屑返回Projects再选择另一Project。同步本文、[活动计划](superpowers/plans/2026-10-15-v0.3.1-implementation-plan.md)和[开发计划](DEVELOPMENT_PLAN.md)。其他混合修改保持原状。无新端点、表或迁移；正式数据库head仍为`20261016_0015_node_resources`。
3. **测试结果**：
   - 后端`tests/test_history_api.py tests/test_contextual_learning.py`：**32 passed**；`ruff check src/history/service.py tests/test_history_api.py`通过。
   - `npm run typecheck`退出0；隔离`npm run build -- --outDir data/control/v031-f1-20261016/frontend-candidate`退出0，340 modules transformed。候选JS 827.64 kB，仍有Vite大于500 kB chunk提示。
   - F1、U1导航、History、Workspace、Work三栏相关浏览器回归组合共54项：首次为**53 passed / 1 failed**；唯一失败是S2-B旧用例在来源Space页直接寻找目标Project卡片。修正用例遵循真实父级面包屑并定向重跑后**1 passed**。因此最终证据分为53项组合通过加修正用例单独通过，不声称一次54项全绿。
   - 另一次包含完整`contextual-learning.spec.ts`的74项组合在U5-A资料用例后遇到隔离Vite端口`5174`拒绝连接，后续浏览器未能运行，故取消且不计作通过。F1旧Focus专用回归单独重跑**1 passed**；其首次失败真实暴露了Tutor定时Session刷新覆盖内存归一化的问题，修正后通过。`git diff --check`退出0（保留Git已有LF/CRLF提醒）。测试使用Playwright隔离数据库/API，没有调用真实模型或执行器。
4. **用户验收指南**：打开`http://127.0.0.1:8000`。从Projects进入Project和多个Space，确认Space正文只出现当前Space的节点、Session、任务/成果和明确关联内容；跨Space候选只在打开项目选择器后出现，并带来源标签。用面包屑从Space返回Projects，再进入其他Project；刷新、浏览器后退/前进均检查当前Project/Space不串位。从Learning Space打开旧节点Session，确认Tutor和原已确认地图版本一致；刷新与再次进入不新建Session、不自动resume、不丢原消息/草稿，普通Session仍停留在普通聊天。打开独立Work任务关联，确认它作为独立Work内容打开并返回来源Space。最后检查Learning/Work独立入口与已确认Work三栏仍正常。只需反馈实际看到的页面与操作结果；不要提供API Key或完整私有消息正文。
5. **已知问题与未验证**：等待用户实际页面验收。74项组合因测试Vite服务连接拒绝未完成；54项相关组合稳定完成，但首次含1条陈旧测试路径，修改后仅定向重跑该用例。旧Focus隔离用例覆盖缺revision响应及刷新后保持，但不代表所有历史数据组合或实时正式用户记录都已人工检查。当前只读`runtime/status`报告`sandbox_ready=true`、`execution_enabled=true`，本批未运行会写运行状态的探针、真实模型/Codex/沙箱请求，不能据此宣称执行链或沙箱已验收。真实页面长对话、外部模型与执行器行为均不在F1自动验证范围。
6. **风险与回退**：无Schema迁移、正式业务测试夹具或节点Focus回写。重启前确认受控实例pending Run为0且Worker无活动Run；通过既有`POST /api/v1/runtime/shutdown`干净停机，并用`.\scripts\start.ps1 -NoBrowser -Detached`受控重启。正式库仍处于当前head，启动时版本检查与head匹配，没有待升级修订。候选静态文件62项先在独立目录构建；旧`web/dist`的68项文件快照位于`data/control/v031-f1-20261016/pre-sync-dist/`，候选文件逐项哈希匹配后叠加同步，未删除旧未引用资源。候选目录位于`data/control/v031-f1-20261016/frontend-candidate/`。如需静态资源回退，对照快照逐文件恢复；服务代码回退必须只撤销F1精确差异并保留混合未提交改动，不能整仓重置。没有建立Git稳定检查点；正式数据如后续新增，不能用旧数据库快照覆盖。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`。正式本机API/Worker已重启、候选前端已同步；健康、历史API、静态入口均HTTP 200，管理实例ready、无活动Run。人工验收后再由用户单独授权F2；当前停止，不开始F2/F3、不提交、不清理工作树。
