# Learning OS 界面改版与三套主题实施计划

**整版验收（2026-12-19，USER_ACCEPTED）**　用户确认原 18770 上的 v0.3.3 整版通过验收，涵盖四批界面改版与两轮修复。下方为各阶段原始记录，最终结论见[验证记录](VERIFICATION.md)。

> **供后续执行者使用**　逐项勾选任务，获准实施后可按 `executing-plans` 分批推进。审查表保留基线事实，后续进度按批次记录。勾选表示开发完成，产品验收单独记录。

**目标**　先保证历史操作和续学位置可信，再统一页面地址与键盘操作，最后压缩核心学习流首屏并覆盖三套主题和外围页面。

**方案**　沿用现有 URL 导航、受控阅读器、续学队列及工作台。让明确的目标对象贯穿导航和保存，让容器尺寸决定布局，用根元素属性与 CSS 自定义属性切换外观。预计四批均可用现有 HTTP 接口完成，无数据库变更。

**技术栈与基线**　React 19、TypeScript、Vite、PDF.js、CodeMirror、Playwright，FastAPI 提供现有接口。2026-12-12 核对 `codex/v033-learning-experience`，HEAD 与 `82c0968c4c8fd2999c35f75f0653af70fe1ec586` 相同。初始仅见未跟踪的 `.idea/`。下文行号按该提交，从 1 开始，路径相对仓库根目录。

**实施授权**　2026-12-12 整体方案已确认。Batch 1 的 1.1–1.3 已本地实施。类型检查及六文件 55 项自动回归通过，详见[验证记录](VERIFICATION.md)。2026-12-13 用户授权启动 Batch 2，2.1–2.4 已完成本地实施与自动验证，当前为 `WAITING_FOR_USER_ACCEPTANCE`。2026-12-13 用户授权启动 Batch 3，3.0–3.6 已本地实施。主题接入后通过实际快捷按钮渲染矩阵。三张 Windows Chromium 基准分两步建立，概览和地图随 3.5 入库，深色节点阅读随 3.6 入库。详见[验证记录](VERIFICATION.md)。Batch 3 等待用户验收。

**两轮复查修复（2026-12-19）**　设置页支持清空预算再输入，最大输出范围来自网关。学习讨论与 Work 主会话能接收跨轮询周期的响应，草稿恢复前禁止发送。无代码来源的任务显示执行前提，交付可打开原运行。前端生产构建分离 React、Markdown 与 KaTeX。前后端已同步至原 18770，保留原库，详见[验证记录](VERIFICATION.md)。状态为 `WAITING_FOR_USER_ACCEPTANCE`。

**Batch 4 进度**　2026-12-13 获准后完成 4.1–4.3。本地分四次提交功能和测试，另一次提交文档。主回归、关联返回补测和主题截图范围见[验证记录](VERIFICATION.md)。当时状态为 `WAITING_FOR_USER_ACCEPTANCE`，最新同步事实见上。

**初次审查的证据边界**　仅阅读仓库源码、文档、用例和 Git 状态，未启动应用、连接数据库、调用模型、运行测试或生成截图。文中“相符 / 有差异”对照本次需求描述。1055px、0/3 和实际触控框来自待复核现象。静态审查可确认机制，不能还原当时的窗口、内容和缩放偏好。第 5 节为验收目标，实际覆盖以验证记录为准。

**依据**　[产品基线](PRODUCT.md) 3–21、129–140 行，[交互规则](UX_V0_3.md) 3–41、81–91、188–195 行，[接口与页面地址](API_CONTRACT.md) 3–7、29–31、126、157 行。[验证记录](VERIFICATION.md) 3–23、72–92、150–158 行区分了已验收的 B5/B6、B7/B8 和仍待体验的 B9、共创及练习整改。[开发计划](DEVELOPMENT_PLAN.md) 3–9 行的旧验证不作为本次结果。下文 Batch 1–4 是本次任务编号，与旧版 B1–B9 区分。

## 1. 代码审查核实表

### Batch 1 · P0 行为

| 编号与结论 | 代码证据 | 当前机制与影响 | 后端改动 |
| --- | --- | --- | --- |
| 1a 历史入口，**相符** | `web/src/HistoryCenter.tsx:71-79,267-274`，`web/src/LearningRecords.tsx:8-23`，`web/src/DomainWorkspace.tsx:203-208,1633-1638`，`web/src/Settings.tsx:21-26,96`，`web/src/App.tsx:118-131,556-558,653-658,1014-1017` | “查看只读运行详情”只交出 ID。设置传 `openRun(id, {readOnly:true})`，还有 `view === "settings"` 兜底。学习记录原样透传普通 `openRun`，缺选项会清空只读 ID。只读语义在调用处丢失。 | 无。界面可误发真实操作，不能推断后端越权。 |
| 1b 运行状态，**相符，另有重开路径** | `web/src/RunTray.tsx:15-27`，`web/src/RunStatus.tsx:28-32,62-76`，`web/src/useRunMonitor.ts:6-12`，`web/src/RunPanel.tsx:59-75,94-105,197-257,306-354`，`web/src/api.ts:307-311` | 详情已消费 `readOnly`，但 `mutate` 本身未防写。关闭面板会清 ID，托盘或状态通知再次走普通打开。同一 ID 仅存一个临时标志，单改按钮无法覆盖重开。 | 无。保留原工作区审批、取消和应用能力。 |
| 2a 点乙开甲，**相符** | `web/src/LearningOverview.tsx:102-110`，`web/src/DomainWorkspace.tsx:307-311,351-371,511-534,1489-1514,1626-1629,1975-2006`，`web/src/App.tsx:624-653` | 无指定 ID 时异步列表会预选首项甲。概览交出乙，同一事件先排队 `setSelectedPracticeId(乙)` 并写乙，再调用 `selectTab("practice")`。1506 行读取本次渲染的甲，URL 携甲，`initialPracticeId` 变化又在 362–364 行选回甲。若旧值为空则可能漏参数。列表到达时序决定前置值，根因是同步使用旧闭包。列表内切题已显式传 ID。 | 无。`backend/src/spaces/router.py:216-229` 按空间取练习，无排序保证，不能把首项当用户意图。 |
| 2b 草稿取消，**确认顺序风险** | `web/src/DomainWorkspace.tsx:233-235,340-349,362-371,1489-1514,1626-1629`，`web/src/PracticeWorkspace.tsx:54-62,174-181`，`web/src/learning/resumeApi.ts:51-64,69-100,103-116`，`web/src/navigation.ts:159-170` | 练习写意图先于共创、交互练习、节点守卫和旧回答确认。取消也可能已换 ID、重置内容并进入 GET→PUT 队列。`go` 返回 false 同样没有反馈给子组件。概览并非总能同时持有脏草稿，不能据此宣称必然写库。 | 无。保留 `backend/src/learning/activity_router.py:19-31` 的并发版本及请求重放。 |

**三种状态的实际按钮**　以下为普通可写详情。两个历史入口均应只显示状态、只读说明、可读事件与成果，无下列写控件。事件重连、关闭仍可用。

| 运行状态 | 当前渲染条件 | 误操作落点 |
| --- | --- | --- |
| `queued` | 非终态且非只读显示“取消运行”。正在操作或 `cancel_requested` 时禁用。 | `POST /runs/{id}/cancel` |
| `awaiting_approval` | 同样有取消。批准、拒绝由每条 `pending` 审批驱动，不单看 Run 状态。`can_accept=false` 只额外禁批准，没待办时无决策按钮。 | `POST /approvals/{id}/decision`，决定为 `accept` 或 `decline` |
| `awaiting_review` | 属于监控终态集合，不出通用取消。非只读才出核对框、验收并应用、拒绝并取消。验收需成果就绪且已勾选。拒绝另有确认。306–310 行加载提示仍可能向只读用户提“验收”。 | `POST /runs/{id}/accept` 携 `apply:true`，拒绝走 cancel |

### Batch 2 · 导航、阅读和抽屉

| 编号与结论 | 代码证据 | 当前机制与影响 | 后端改动 |
| --- | --- | --- | --- |
| 3a 修订失配，**相符** | `web/src/DomainWorkspace.tsx:827-845,1058-1066,1516-1518,1568`，`web/src/App.tsx:653,708-712,993-994`，`web/src/navigation.ts:87-109,159-170` | 版本须为 confirmed，节点及传入修订须匹配。错误按钮仅清 node/version/session，合并当前地址后遗留 nodeRevision，可能还带 practiceSession、material、path、position。解析拒绝，go 返回 false。App 的返回分支也漏字段，但节点页隐藏面包屑，当前直接故障在 1568 行。正常退出节点清得更全。 | 无。保留修订校验。 |
| 3b 侧栏，**相符** | `web/src/App.tsx:72-75,415-443,486-487,527-542,874-905`，`web/src/domainTypes.ts:47-55`，`backend/src/projects/router.py:112-128,241-244,297-303` | Learning 候选接受 learning **或** reading，来源会话还提前放行。工作空间默认同时具备 work、reading，因此也会列入。真正校验要求 learning，自动进入还检查 active。overview 列出项目各空间。三套条件不一致。 | 无。按 capabilities 判断，保持历史可读性。 |
| 3c Work 建项目，**相符** | `web/src/Work.tsx:453-468,498-503`，`web/src/App.tsx:602-610,843-851,1033-1056`，`web/src/domainApi.ts:201-203`，`backend/src/projects/router.py:118-128` | Work 原“进入”传 work，新建仅打开共用弹窗。成功后除 Projects 外一律找 learning 并跳 Learning。后端已创建学习、工作两个空间并只返回项目，无需改项目阶段。没有匹配空间时界面也无明确出口。 | 无。保留项目创建与查询两步。 |
| 3d Explore，**相符，存在两层互斥** | `web/src/App.tsx:415-426,624-653`，`web/src/DomainWorkspace.tsx:215-232,496-509,782-789,922-928,1489-1536`，`web/src/navigation.ts:47-58,107-116,159-170` | Explore 复用 learning 模式，初始 resources。混合空间展示 Learning 主入口，但 115 行排除 map/records/overview/memory。纯阅读分支显示阅读讨论，115 行虽允许 session，110 行又排除了 Explore。子组件先改 tab 再发局部变更，App 合并旧路由并忽略失败，刷新回退。 | 无。页面 URL 规则需同步到接口文档。 |
| 4a 上传 PDF，**相符** | `web/src/LearningOverview.tsx:87-99`，`web/src/types.ts:118-139,167-180`，`backend/src/spaces/router.py:216-226`，`backend/src/materials/access.py:26-39,60-117,120-132` | 上传对象有 `uploaded:true`、`files[]`、可空 `document`，文件列表由后端清单投影，不公开 manifest。旧快照为序列化对象加 `uploaded:false`。概览能显示文件数，却从清单首键取 path，没路径禁用。99 行仍写“B2 资料批次交付”。 | 无。不要暴露上传清单或拼宿主路径。 |
| 4b 阅读链，**已有接口** | `web/src/DomainWorkspace.tsx:1414-1461,1625,2142-2151,2305-2326`，`web/src/MaterialLibraryPanel.tsx:71-79,112,143-151,161-207,258-268,652-658`，`web/src/api.ts:223-227,348-355,374-377`，`backend/src/materials/b2_router.py:266-302,325-333` | 旧 openMaterial 调文本 file、annotations。上传库能以 initialMaterialId 选中、读取 document 和 original 并挂载 PDF。库只列上传且跳过缺元数据项。当前两条链共享 initialMaterialId，快照传入上传库会误报缺失，切到上传也要防旧 selectedFile 留在右栏。 | 无。继续校验 reading、同项目成员关系、生命周期与来源摘要。 |
| 5 抽屉，**部分相符** | `web/src/App.tsx:158,447-455,663,788-821,858-883,909-915,942-949`，`web/src/DomainWorkspace.tsx:782-789,922-928,1548-1563`，`web/src/styles.css:221-232,1993-2019,2934-2961,2979-2996`，`web/src/ui.tsx:183-244` | 顶层 navigate 成功即关，Work 主会话成功路径也通知关闭。点侧栏空间直接 go，不关。≤640px 仍有 250px 固定栏，已有关闭按钮。桌面折叠有 aria-expanded，移动按钮无展开状态与控制关系，抽屉没有焦点圈定、Esc、背景隔离及焦点归还。通用对话框钩子只在挂载时注册，不能直接绑常驻侧栏。 | 无。 |

### Batch 3 · 首屏与主题

| 编号与结论 | 代码证据 | 当前机制与影响 | 后端改动 |
| --- | --- | --- | --- |
| 6a 共创输入，**机制相符，坐标待测** | `web/src/App.tsx:942-994,1014-1026`，`web/src/conversation.css:1-16`，`web/src/DomainWorkspace.tsx:1575-1605,1684-1690`，`web/src/LearningPlanner.tsx:468-485,521-562`，`web/src/learningPlanner.css:5-22,43,71-82,91-101` | map 模式仍有通用介绍、新建会话、页签、返回按钮和共创标题。双栏按 `max(380px,100dvh - 180px)` 定高，768 高时取 588px。只要栏顶超过 180px，栏底就越界。消息区可滚、输入区不收缩，但都在越界的栏内。≤980px 又改为 auto 和 60dvh。1055 不是写死的坐标。 | 无 |
| 6b 地图，**机制相符，数量待测** | `web/src/styles.css:400-409,439-452,481-499,2226-2256,2750`，`web/src/DomainWorkspace.tsx:1693-1724,1934-1955`，`web/src/LearningMap.tsx:40-85,131-160`，`web/src/learningMap.css:1-15,51-57` | 同一介绍之下还有面板标题、动作行、地图总览和缩放控制。桌面顶栏 76px、main 上填充 43px、介绍下距 34px、主区网格间距 24px、面板内距 26px，旁栏又压缩宽度。画布按 53vh（约 407px）而非剩余高度居中，手机固定 340px。ResizeObserver 只量画布内部，初次 fit 一次，保存的平移缩放优先。SVG 已绘制也可能整组在首屏外。 | 无 |
| 6c 对照和触控，**相符** | `web/src/LearningWorkspace.tsx:98-121,181-191,215-246`，`web/src/LearningNode.tsx:353-371`，`web/src/learningWorkspace.css:1-7,19-21,35-36,48-51,59-60,78-92`，`web/src/styles.css:39-54,3034-3042` | 节点用可视视口高、顶部偏移、实际 top 和 8px 余量，并观察父容器。无激活练习时两按钮控制同一浮层，仅“练习入口”带 ref 和展开语义。有练习时前者切换到步骤辅导，不能一起删。11px 字、上下 4px、1.45 行高和 2px 边框估算约 26px，AI 行 10px 字上下 3px 更小。窄屏仅换行。`web/src/conversation.css:593-602` 的发送键已设 32px。 | 无 |
| 6d 概览，**已有状态，缺主次协调** | `web/src/LearningOverview.tsx:40-85,102-121`，`web/src/learning/LearningResume.tsx:6-42`，`web/src/learningOverview.css:2-17`，`backend/src/learning/resume.py:139-154` | 子卡独立 GET 区分可用、无目标、目标失效和读取失败。父组件只看 active_version，标题恒有地图主按钮，继续路线、最近会话、记录入口重复。无路线与无续学是两个维度，资料续学可能不依赖地图。 | 无 |
| 7a 颜色，**范围比三份 CSS 大** | `web/src/styles.css:2-17,39-78,2746,2855-2902`，`web/src/learningPlanner.css:20-22,46-59`，`web/src/learningWorkspace.css:7-21,51-67`，`web/src/ui.tsx:89-96,160-181,350-351` | 有少量变量和大量字面量。`--line` 等被引用却没有全局定义。ui.tsx 主要输出类和 currentColor，未发现直接色值。真正容易漏的是图形、编辑器、阅读器和后加载的会话样式，见第 4 节。 | 无 |
| 7b 启动与偏好，**尚未接入** | `web/index.html:2-11`，`web/src/main.tsx:1-9`，`web/src/uiPreferences.ts:1-31,36-69`，`web/src/App.tsx:767-782,912-930`，`web/src/Settings.tsx:79-96,485-488`，`web/src/styles.css:2936-2962` | 固定 theme-color，挂载前未选主题。v1 偏好显式挑选字段，简单写入新字段会在下次合并时丢失。侧栏有折叠态，通用偏好是占位。设置页 input 还可能被根级表单守卫误判为未保存。 | 无 |
| 7c PDF，**已有隔离边界** | `web/src/materials/PdfReader.tsx:128-150,170-192,208-230`，`web/src/materials/readers.css:1-15,28-48,82-88`，`docs/VERIFICATION.md:432-436` | 显示 canvas、可选 textLayer、独立离屏提问渲染各有职责。整套 PDF 查看器 CSS 曾覆盖应用侧栏。只能对显示层做局部处理。 | 无 |

### Batch 4 · 外围页面

| 编号与结论 | 代码证据 | 当前机制与影响 | 后端改动 |
| --- | --- | --- | --- |
| 8a 学习首页与最近，**相符** | `web/src/Learning.tsx:403-442`，`web/src/RecentLearning.tsx:40-79,104-137`，`web/src/styles.css:453-459,551-562,632-635,934-960,2356-2359` | 最近记录、独立学习、可选项目依次呈现。眉题、徽标、tiny 和记录副标题多为 9px。最近入口按原地址验证归属，不能改为取列表第一条。fine-print 存在后置覆盖。 | 无 |
| 8b Work，**现象相符，名称有差异** | `web/src/Work.tsx:74-82,200-216,265-285,469-508`，`web/src/styles.css:934-960` | 项目列表无上限，表单按钮在列表末尾，其后才是默认展开的“独立任务历史”和 IndependentWork。真实按钮名“新建任务”，仅非编辑时出现。每个项目都把入口继续往下推。 | 无 |
| 8c 项目与 Explore，**相符** | `web/src/App.tsx:416-433,622-671,899-904,1298-1323,1384-1424`，`web/src/SpaceCreationPanel.tsx:136-146`，`web/src/styles.css:835-858,2216-2222` | Projects 内嵌在 App。面板和预设标签两次写“Project Space”，属性解释、能力标签为 9–11px。Explore 未取到 currentOverview + selectedSpace 就用同一“先创建项目”提示，未区分项目已有、未选空间和无阅读能力。 | 无 |
| 8d 记录与记忆，**相符** | `web/src/LearningRecords.tsx:15-24`，`web/src/HistoryCenter.tsx:100-117,247-274`，`backend/src/history/service.py:779-811`，`web/src/DomainWorkspace.tsx:2911-2935,2998-3037`，`web/src/styles.css:2356-2359,2894-2903` | “真实来源”“在服务端分页前筛选”“独立作用域”暴露内部表述。服务端确实先筛范围再切页。记忆来源直接显示 item.source，范围、来源是否可用和编辑修订必须保留。记录 ID 的 0.75rem 在当前根字号下仅 10.5px。 | 无 |
| 8e 设置，**另有 8px** | `web/src/Settings.tsx:77-96,322-364,387-410,464-488,494-514`，`web/src/styles.css:701-710,1553-1557,1584-1588,1599-1603,1614-1635,2024-2035,2054-2057,2089-2092` | 预算标签 9px，用量、表格、运行说明 10px，表内 small 和窄屏个别标签仅 8px。模型配置、独立图片额度和执行状态有实际含义，不能统一删除技术名词。 | 无 |

## 2. 高风险文件与边界约束

| 文件与所有权 | 适合抽取 | 不随本次改版改写 |
| --- | --- | --- |
| `web/src/DomainWorkspace.tsx`（3125 行） | 目标地址纯函数、练习选择动作、资料分流、展示用页头。改动限定在事件及其调用点。 | 340–395 行离开与退出守卫、590–670 行自动保存、725–889 行加载顺序与中止、964–1104 行节点绑定与版本身份、1659–1672 行双讨论及返回契约。切布局不能改 key。 |
| `web/src/App.tsx`（1688 行）与 `web/src/navigation.ts` | 空间谓词、创建来源、目标路由、移动抽屉行为、独立主题控件。 | 只保留一个 history owner。保留 popstate 撤销、入口守卫、异步归属校验、独立条目父路径、Run 监控上限和退出检查。不要把 tab、皮肤或视口放进工作区 key。 |
| `web/src/styles.css`（3042 行）及组件 CSS | 只抽语义变量和有范围的容器规则，按选择器族迁移。 | 不全局重置字号、滚动、z-index、`[hidden]` 或 SVG。保留 Work 三栏、节点专注、键盘分隔条、懒加载阅读器隔离、弹窗层级。 |
| `web/src/learning/resumeApi.ts`、`web/src/PracticeWorkspace.tsx`、`web/src/PracticeCodeEditor.tsx` | 仅复用现有写入和展示接口。 | 保留 expected_revision、request_id、未知回执确认、原练习的独立草稿和每文件撤销状态。不得靠重挂载、强制重载或复制状态掩盖竞态。 |

**各批共同通过条件**

- 旧会话、原图版本、原练习、原解析结果和共享来源在现有权限内可读。缺失、已关闭、归属不符、失效时保留解释，不猜测最近一项。普通打开不选 current、不建会话、不自动恢复 paused，completed 保持只读。保留显式继续、审批与验收。
- 额外风险见 `web/src/DomainWorkspace.tsx:725-728,762-764,1554-1561,1624,1943-1951,2333-2348,2367-2374,2398-2406`。概览传 false，工作主会话、地图最近会话和阅读等历史列表走默认 true，旧的非活动绑定、非节点、未归档暂停会话仍可能触发 resume。按调用意图区分“查看”和“恢复”，不改变活动轮次状态机。
- 打开历史、刷新、切布局、切主题、开关抽屉、选文不新增模型请求或续学写入。允许必要只读查询和已存在的独立保存完成。测试先排空已有保存或按请求 ID 区分。显式阅读、选择练习等才沿原合同更新位置。
- 节点导师与步骤辅导、Work 主辅讨论各保留自己的会话、输入、滚动与版本。保留 IME、Enter 发送、Shift+Enter 换行、生成时继续输入、规划草案与显式启用。练习不自动运行、应用或变更掌握度。
- 本计划不改变顶层入口、数据归属、授权校验、数据库、持久环境和模型预算。回退只撤对应前端及同批测试，保全新增数据。后续各批按既有里程碑记录实际验证与未验证范围，当前文档不代替产品验收。

## 3. 分批实施计划

**执行方式**　每个勾选项对应一个独立本地提交，包含对应测试。先用第 5 节的定向用例证明旧行为，再做最小修改，回跑同组并核对差异。组内有依赖时按编号正序实施、逆序撤回。回退不重置分支、不改业务数据、不复位用户偏好。若撤回会重新暴露 P0，应停用该候选版本并保留前一个安全版本。提交粒度不增加人工验收关卡。

**分工**　Codex 负责地址、事件顺序、业务隔离、无障碍行为和自动化。Antigravity 负责排版、颜色、控件样式和三主题目检。`App.tsx`、`DomainWorkspace.tsx`、`uiPreferences.ts` 和含业务事件的 JSX 由 Codex 单写，Antigravity 以约定类名和组件提交展示层，集中管理 CSS。先对齐 props、区域名称、data 属性和验收视口，再串行合入共享文件。各批结束只把已验证事实同步到 `docs/DEVELOPMENT_PLAN.md`、`docs/VERIFICATION.md` 及适用的合同文档。

### Batch 1 · 保证查看只读、点击与续学一致

- [x] **1.1　历史专用回调与写保护**　Codex 修改 `web/src/App.tsx`、`web/src/DomainWorkspace.tsx`、`web/src/RunPanel.tsx`，复用 `web/src/LearningRecords.tsx` 现有回调签名。从 App 提供 `openHistoryRun(id: string): void`，内部走 `openRun(id,{readOnly:true})`，设置和记录共用。保留 HistoryCenter 的单 ID 接口。详情只读时在 mutate 入口直接返回，成果加载文案改为“正在读取运行成果”。Antigravity 只核对只读提示与空态。
  - 仅从历史加入监控的 ID 随 watchedRuns 条目保留来源。托盘和通知重开时使用该来源。在设置或学习记录页，托盘一律只读。在其他页面，明确从原工作区操作的入口仍按原权限打开。既有工作监控与历史同 ID 时以当前打开意图为先，历史打开不永久锁死原入口。关闭清临时意图，条目淘汰清关联状态。不要再按 ID 建第二套监控。
  - `web/tests/history-center.spec.ts` 补两入口三状态和托盘重开，`web/tests/run-details.spec.ts` 保留真实工作区正向对照。撤回单元为回调、来源和面板守卫一起回退。
- [x] **1.2　概览按目标原子切题**　Codex 修改 `web/src/DomainWorkspace.tsx`、`web/src/App.tsx`。把已有 `onLocationChange` 的返回类型从 void 改为 boolean，显式返回 go 结果。抽出 `openOverviewPractice(practice?: Practice)`。保留 `web/src/LearningOverview.tsx` 传对象与无参两种意图，列表内切题复用同一选择流程。用 `web/tests/v033-learning-navigation.spec.ts` 整页覆盖，`web/tests/v033-b6-resume.spec.ts` 保留队列验证。
  1. 在函数入口冻结点击 ID。明确 ID 必须在本空间列表中。无参只进入工作区，可沿用仍有效的选择，不产生题目点击写入。无效明确 ID 显式报错。
  2. 将 `selectTab` 拆成无副作用的目标构造、一次离开确认和导航成功后的状态提交。事件传入目标 ID，禁止 setter 后回读。确认需含 planningDirty、interactionDirty、nodeLeaveGuard 及放弃当前练习时的 practiceDraftDirty。同页换题也检查。App 仅在调用方已完成等价守卫时沿用 alreadyGuarded。取消或 go=false 时不清旧题、不换 key、不开始续学读写、不递增加载代次。
  3. 接受后沿用现有取消过期读取、清答案揭示和切换 tab 的流程，选中与地址同 ID。仅显式选题时调用一次 `resumeWriter.write({kind:"practice",practice_id:id})`。保持节点内练习的 node_target 和两条 Session 不动。URL 恢复 effect 只同步，不另发 PUT。撤回整条事件链，保留 1.1。
- [x] **1.3　暂停历史调用点兜底**　Codex 按第 2 节列出的历史按钮显式传 `loadSession(id,false)`，仅“恢复”及既有明确继续动作传 true。保留显式创建、节点活动、Work 辅助讨论的原有处理。以 `web/tests/f1-space-context.spec.ts` 和 `web/tests/work-layout.spec.ts` 补普通旧会话与节点会话对照。单独撤回调用点，不动服务端状态转换。

### Batch 2 · 一次收口导航，复用阅读器，补移动交互

- [x] **2.1　定义地址与能力合同**　Codex 在 `web/src/navigation.ts` 扩展现有纯函数，在 `web/src/App.tsx` 接入选择、校验和新建分支。`web/src/Work.tsx` 仍只发创建意图。沿用 `web/src/domainTypes.ts` 的 Space、Capability。`web/tests/v033-learning-navigation.spec.ts` 覆盖候选与直达。独立撤回筛选和创建接线，2.2 后撤回时先撤 2.2。

```ts
import type { Space } from "./domainTypes";

type Entry = Extract<View, "learning" | "work" | "explore">;
const requirement = { learning: "learning", work: "work", explore: "reading" } as const;
function supportsEntry(space: Space, view: Entry): boolean {
  return space.capabilities.includes(requirement[view]);
}
function canEnter(space: Space, view: Entry): boolean {
  return supportsEntry(space, view) && space.status === "active"
    && (space.lifecycle_state == null || space.lifecycle_state === "active");
}
function mapHome(project: string, space: string): PageRoute {
  return {view: "learning", project, space, tab: "map"};
}
```

  - 侧栏新入口、默认进入和创建成功查找用 canEnter。地址恢复先核对 project、space 归属和 supportsEntry，再沿旧生命周期规则区分可读与可交互。历史源没有能力时保留索引及项目结构回路。去掉来源提前放行对普通候选的污染。Projects、Settings、独立条目和 `fromProject/fromSpace` 不进空间筛选器。
  - 在打开新建弹窗时捕获来源，先经过已有离开保护，勿在异步完成后从当前视图猜来源。Work 找 work，Learning 找 learning，Projects 留项目结构。无匹配或列表读取失败显示“项目已创建，选择工作空间”及进入项目结构的按钮，避免二次 POST。过期返回不得抢走新页面。Explore 和设置沿用创建后进入 Learning 的行为，不增加选择弹窗。

- [x] **2.2　让地址与页签一致**　Codex 修改 `web/src/navigation.ts`、`web/src/App.tsx`、`web/src/DomainWorkspace.tsx`，同步 `docs/API_CONTRACT.md` 页面地址段。新增完整目标回调 `navigatePage(target: PageRoute, replace?: boolean): boolean`，接现有 go。用户主动切页走一次守卫，1.2 已检查的目标沿等价路径接入。历史来源和续学返回的完整目标也走完整回调，避免把当前 project/space 合并进独立 item。旧局部回调仅保留用于同一对象的 session/position 等精确更新。`web/tests/u1-navigation.spec.ts`、`web/tests/v033-learning-navigation.spec.ts` 同步验证。撤回时解析和生产目标一起撤，避免只放行一端。

| 意图 | 构造方式及允许字段 |
| --- | --- |
| 失配返回 / 正常退出节点 | 错误页、App 返回、closeNodeLearning 共用 mapHome，仅带 view/project/space/tab。错误恢复用 replace，普通返回遵循原历史语义。无学习能力时返回原阅读或工作首页。接受后清过期恢复错误和绑定。 |
| 普通页签 / 路线共创 | 新建同空间根地址，再为特定目标增加字段。简单页签不继承内容 ID。共创只在 learning + map 加 mode=planning 和可选已校验 version、规划 session。保留旧 planning/reading 规范化。 |
| 节点、练习、资料 | node 必须配 version，nodeRevision 只能依附 node。practiceSession 仅随 practice。path 仅随 material。position 与目标种类一致。精确恢复保留双会话，不能用清空式返回函数构造恢复地址。 |
| Explore | 向 DomainWorkspace 显式传 entryView，保留现有 Mode 两值。reading 空间的 resources、阅读讨论 session 留在 Explore，调整 110 和 115 行并要求 project + space。混合空间保留阅读和讨论，主动去地图、记录、概览时切到 learning 对应 tab。纯阅读不展示学习动作，现有记忆入口允许 explore + memory，保留原访问范围。不要放宽节点、练习、规划的 view 限制。 |
| 进入会话或开新讨论 | 处理 788、928 行同类旧字段继承，普通 session 清 material/path/position 等冲突参数。节点会话保留确认版本及准确焦点。`App.tsx:457-484` 的来源分支也要检查纯阅读空间。先验证目标再允许显式继续，不能为使地址有效而恢复会话。 |

  地址通过 `readPageRoute(new URL(pageAddress(target), location.origin).search)` 往返检查，失败保持原 UI 并给出原因。`go=true` 只证明路由接受，不证明后端已准入。跨 view 会触发 `App.tsx:486-542,719-723` 的异步校验和暂时卸载，先保护草稿，勿在新页面挂载时补写位置。

- [x] **2.3　资料按来源分流**　Codex 修改 `web/src/LearningOverview.tsx`、`web/src/DomainWorkspace.tsx`，在 `web/src/MaterialLibraryPanel.tsx` 和 `web/src/materials/PdfReader.tsx` 回传读取结果。PDF 以画布首次成功渲染为准，父层只消费一次对应的点击。Antigravity 将空态改为“还没有资料”，提供进入资料库的入口，缺阅读能力时解释原因。`web/tests/v033-b2-material-library.spec.ts`、`web/tests/v033-b3-pdf-reader.spec.ts`、`web/tests/v033-b6-reading.spec.ts` 覆盖。回退仅涉及概览分流、库接线与对应测试。
  - `onOpenMaterial(material: Material, path?: string)` 先按 uploaded 分流。上传用 `{view:"learning",project,space,tab:"resources",material:id}`，不带 path、旧 locator、节点、练习或会话。校验当前空间与 reading。选中 ID 在上传库中严格匹配，缺失、关闭、摘要错误显示原因，绝不改开第一项。无解析但原件允许时仍能看 PDF，不自动解析。
  - 快照使用原 manifest 校验及 file 路径，空清单给出原因。等待空间数据明确来源后再给上传库传 ID。清理跨来源残留的 selectedFile、批注及右栏讨论上下文。快照慢响应加目标序号，不能覆盖后选资料。检查 `restoredMaterial` 缓存对 A→离开→A 和更换 path 的影响。
  - 明确点击与地址恢复分开。按既有“主动选择资料”规则，在导航成功且匹配资料读取成功后消费一次用户选择意图，复用现有 writer，以 material_id 保存一次。若需等待阅读器，按 space + ID + 点击序号去重，取消、换目标、失败即失效。不要触发第二个 selectMaterial 写入。历史、刷新、后退、普通 initialMaterialId 均零写。`backend/src/learning/resume.py:49-77` 会为上传补 source 定位，不伪造页码。旧快照恢复另核对 `web/src/learning/LearningResume.tsx:9-17` 和 `web/src/DomainWorkspace.tsx:1609-1614`，当前 locator 存在 position 内而顶层 path 被清空。只在确认是旧快照后从 text locator 提取路径，验证清单、摘要和行号后只读恢复，不能把上传目录的内部路径当成快照。
- [x] **2.4　移动抽屉**　Codex 在 `web/src/App.tsx` 接入移动端开关，焦点与滚动管理位于 `web/src/useMobileDrawer.ts`。Antigravity 负责 `web/src/styles.css` 内 ≤640px 遮罩、层级和焦点环。用 `web/tests/work-layout.spec.ts`、`web/tests/u1-navigation.spec.ts` 验证。整组撤回，不改桌面折叠偏好。
  - 使用稳定 aside ID，按钮设置 aria-controls 与 aria-expanded。移动开启时标为具名模态对话框，先聚焦可见关闭键，背景主区和跳转链接不可交互。Tab / Shift+Tab 在可见可用元素循环。Esc、遮罩和关闭键归还原按钮。只让最上层处理 Esc，打开创建弹窗时暂停抽屉键盘处理，避免双关。
  - 主导航、空间按钮和 Work 历史仅在对应动作成功时收起，定位新主区 `#main-content`，拒绝离开、地址被拒、会话加载失败则保留焦点。项目下拉仅选项目时可留在抽屉继续选空间。浏览器成功前进后退也同步关闭。跨过 641px、卸载或关闭时解除监听、滚动锁和背景隔离。保留原侧栏 DOM 及 Work 历史 portal。

### Batch 3 · 首屏和三套皮肤

- [x] **3.0　主题变量底座**　从原 3.5 提前单独提交。Antigravity 建立 `web/src/tokens.css` 的 paper 默认值与兼容别名，Codex 从 `web/src/main.tsx` 优先导入并清除同名冲突。核对默认页面与变量解析，不开放切换入口。3.1–3.4 直接消费语义变量。回退时先撤依赖它的消费端。
- [x] **3.1　共创首屏**　Codex 在 `web/src/LearningPlanner.tsx` 对 .planner-columns 量高，提取 `web/src/useAvailableHeight.ts`，参考 LearningWorkspace，不改其偏好状态。Antigravity 在 `web/src/DomainWorkspace.tsx` 的展示插槽、`web/src/learningPlanner.css`、`web/src/styles.css`、`web/src/conversation.css` 将地图/共创的通用大介绍压成一行，合并返回与标题。保留“新建 Session”在可发现的次级操作中。主导航四入口、取消、版本切换、手工调整和确认启用保留。`web/tests/v033-planner-ai-first.spec.ts` 验证。撤回测量与本页容器，其他页不受影响。
  - 以 `max(0, (visualViewport.height 或 innerHeight) + offsetTop - rect.top - 8)` 得可用高，写局部 `--available-height`。首次布局同步测，父容器、上方标题、通知、托盘尺寸变化及 visualViewport resize 后合并到下一帧重测，仅值变化时写入并清理监听。单看自身 ResizeObserver 会漏纯位置变化。
  - 桌面取消 380px 硬下限，列内 flex/grid 子项 min-height:0，消息和候选正文各自滚动，输入与发送留在可视底部。按实际可用宽度决定双栏，最低轨宽 300+380+间距，1024 宽含侧栏需验算。单栏先讨论后预览，保留抵达预览的操作。软键盘极短高度允许外层滚动，避免压成零高或裁掉输入。
- [x] **3.2　地图首屏**　Codex 在 `web/src/LearningMap.tsx` 测量实际画布起点，Antigravity 改 `web/src/learningMap.css` 和 `web/src/DomainWorkspace.tsx` 的地图容器。标题、版本、刷新和缩放工具分两行以内，说明与最近会话移到画布下方或折叠区。保留列表、键盘、选中详情和掌握度入口。保证可用高与观察器 260px 下限一致。先完成首屏测量再 fit，无手动操作时随尺寸调整，有保存视口时保留缩放、拖动、选择和“适应全图”。不改 `web/src/learningMapLayout.ts` 排图算法。`web/tests/v032-learning-map.spec.ts` 验证。单独撤回画布布局，保留 3.1。
- [x] **3.3　概览主卡**　Codex 让 `web/src/LearningOverview.tsx` 与 `web/src/learning/LearningResume.tsx` 共享一份可取消的 GET 和既有 resumeRoute。Antigravity 在 `web/src/learningOverview.css` 令主卡跨栏、次区展示最近会话、资料与练习，去掉重复职责说明。`web/tests/v033-learning-navigation.spec.ts` 与旧续学 harness 同验。撤回父子状态接线及布局，不改 writer。

| 判定顺序 | 唯一主操作 | 次级入口及禁止行为 |
| --- | --- | --- |
| available 且有合法目标，即使没有路线 | 打开上次学习位置，展示标题和时间 | 地图或路线共创为次级。沿原定位恢复，暂停仍需显式继续。 |
| 有 target 但失效 | 查看学习记录 | 显示可读原因和兼容的资料入口，不回填伪目标。 |
| 无 target，有已启用路线 | 打开学习地图 | 可调整路线，最近会话保留原身份。 |
| 无 target，确无已启用路线 | 路线共创 | 明示确认才启用，保留导入资料与旧记录。 |

加载中预留主卡。GET 失败显示重试。图数据未取回不等于没有路线，不能自动发起规划。失效原因代码映射为用户可处理的说明，未知码放详情。

- [x] **3.4　节点练习与触控**　Codex 改 `web/src/LearningWorkspace.tsx`，保留 `web/src/LearningNode.tsx` 单个 practiceEntry 和 `web/src/ui.tsx` 的焦点回退约定。无题只显示“生成 / 选择练习”，有题显示“动手练习”和功能不同的“更换练习”。统一触发 ref、aria-controls、aria-expanded、Esc、与布局浮层互斥及打开 Run 前关闭。Antigravity 在 `web/src/learningWorkspace.css`、`web/src/practiceWorkspace.css`、`web/src/conversation.css` 放大窄屏按钮，优先 40–44px，最小 32×32px。`web/tests/v032-learning-workspace.spec.ts:52-56,508-520` 旧“练习入口”改为同一触发器，保留隐藏与焦点断言。和 `web/tests/v033-learning-workspace-layout.spec.ts` 一起回归。整组撤回。
- [x] **3.5　多主题适配与控件**　基于 3.0 分两次提交。Antigravity 补齐 `web/src/tokens.css` 另两套主题与组件、媒体适配，新增 `web/tests/ui-themes.spec.ts`，先注入 data-theme 验证。通过后 Codex 接 `web/index.html`、`web/src/main.tsx`、`web/src/uiPreferences.ts`，新增 `web/src/ThemePicker.tsx`，在 `web/src/App.tsx`、`web/src/Settings.tsx` 共享。回退先撤入口和启动，再撤多主题适配，保留 3.0。
- [x] **3.6　PDF 显示偏好**　Codex 改 `web/src/materials/PdfReader.tsx` 和本地偏好，Antigravity 改 `web/src/materials/readers.css`，用 `web/tests/v033-b3-pdf-reader.spec.ts`、`web/tests/v033-b8-page-image.spec.ts` 检查第 4 节对照。可单独回退为全部原稿显示，不动原件和上传流程。

### Batch 4 · 外围统一和文案

**2026-12-19 设置页跟进**　4.3 的五项预算支持清空重填，保存时提交数值。单次总预算和本应用最大输出限制在表单中说明。定向回归及学习板块审查结果见[验证记录](VERIFICATION.md)。本地修复待验收，未更新 18770。

实际落地沿用现有服务接口。本批提交依次为 Work、Explore 与学习首页、记录和记忆文案、字号与截图检查。回退时从末项逆序撤回对应代码及测试，保留已有业务数据。下列分工沿用规划时的建议。

- [x] **4.1　Work 首屏**　Codex 在 `web/src/Work.tsx` 为首页保留一份 IndependentWork 实例，通过 projectPanel 插槽将项目列表放在顶部动作和编辑器之后，保留 canLeave、loading、busy 和编辑中行为。新建时展开并聚焦原任务表单，编辑或深链重开时表单先于长项目列表。Antigravity 给列表加局部限高、滚动及选中可见，保留“进入 Work Space”“新建项目”、独立任务历史和无项目路径。`web/tests/work-layout.spec.ts`、`web/tests/u1-home.spec.ts` 验证。单独回退 DOM 排序及相应样式。
- [x] **4.2　项目、Explore 与学习首页**　Codex 在 `web/src/App.tsx` 先分加载与错误，再分无项目、已有项目待选、无可读空间、已有可读空间四态。分别提供创建、选择项目、管理空间、选择阅读空间，不擅自进入第一项。Antigravity 调整 `web/src/Learning.tsx`、`web/src/RecentLearning.tsx` 和 `web/src/SpaceCreationPanel.tsx`。将“Project Space”改为“项目空间”，保留自定义名称及项目层级。`web/tests/f1-project-navigation.spec.ts`、`web/tests/u1-navigation.spec.ts` 验证。撤回展示分支，不撤 2.1 的能力校验。
- [x] **4.3　记录、记忆、设置和字号**　Antigravity 修改 `web/src/LearningRecords.tsx`、`web/src/HistoryCenter.tsx`、`web/src/Settings.tsx` 和第 1 节列出的 CSS，Codex 接 `web/src/DomainWorkspace.tsx` 的记忆文案。记录提示改为“这里只显示当前空间的学习记录。打开历史不会继续已暂停的讨论。”记忆提示改为“确认、修改或删除记忆，查看每条记忆的来源和使用范围。”保留必要的计费单位、修订冲突、删除后果和执行限制。保留“新建任务”等既有可访问名称。`web/tests/history-center.spec.ts`、`web/tests/v033-b6-memory.spec.ts`、`web/tests/workspace.spec.ts` 验证。字号与文字可分别撤回，保持真实筛选和存储逻辑。

## 4. 三套皮肤 Design Token 映射规范

### 4.1 扫描口径与工作量

在 `web/src` 递归扫描全部 10 份自有 CSS。排除注释，逐次统计十六进制、rgb/rgba 等颜色函数和命名色 white/black，计入阴影、渐变、变量声明和 fallback，不计 transparent、currentColor、变量引用、依赖包和 dist。同值不同写法分别计种类，重复出现计次数。字号列只计显式 `font-size:9px/10px/11px`，另有 6 处 8px 及 rem、font 简写。次数是迁移盘点，不代表可见控件数量。

| 文件（均在 `web/src/`） | 行数 | 颜色次数 / 不同写法 | 小字号次数 | 迁移重点 |
| --- | ---: | ---: | ---: | --- |
| styles.css | 3042 | 242 / 197 | 91 | 根、按钮、状态、导航、表单、浮层和断点 |
| conversation.css | 608 | 46 / 42 | 12 | 消息、时间轴、输入胶囊、引用 |
| materials/readers.css | 134 | 37 / 18 | 0 | PDF、Word、选区、图片预览 |
| materialLibrary.css | 58 | 13 / 7 | 0 | 列表、选中、资料抽屉 |
| learningWorkspace.css | 92 | 12 / 11 | 11 | 分栏、工具、笔记、练习浮层 |
| learningMap.css | 58 | 12 / 10 | 2 | SVG、边、点阵、键盘环 |
| practiceWorkspace.css | 92 | 9 / 8 | 8 | 编辑、步骤、建议、辅导 |
| learningPlanner.css | 101 | 7 / 7 | 0 | 卡片、前置、候选标签 |
| learningOverview.css、learning/learningHandoff.css | 18、9 | 各 0 | 各 0 | 验证继承 |
| **合计** | **4212** | **378 / 277** | **124** | 三个最大来源合计 325 次，约 86% |

全局 `#fff` 31 次、`white` 9 次、`#f4f5f1` 8 次、`#fbfcf8` 6 次。另有 TS/TSX 三个文件共 7 次色值，8 行 JSX style 属性主要是比例、定位和字号。工作量集中于语义拆分及回归，不能整库替换白色。建议先解决变量缺口，再逐个处理全局控件、学习组件、阅读编辑三组，最后用同一口径复扫，逐条解释保留的原稿或媒体色。

### 4.2 拟新增的完整语义表

`web/src/tokens.css` 以 `:root, html[data-theme="paper"]` 提供默认值，其余用 `html[data-theme="tech-light"]`、`html[data-theme="tech-dark"]` 覆盖。`web/src/main.tsx` 首个样式副作用导入放到 App 导入前，删除 styles.css 同名调色定义。paper 用中性暖灰底与文字，深绿主操作约 5%、铁锈橙约 3% 作为视觉面积指引。科技主题用轻网格和局部微光，避免大面积高饱和。下表用户指定色保留，其余为建议配套值。

| 变量 | paper 书卷暖纸 | tech-light 轻科技蓝 | tech-dark 深色极客 | 用途 |
| --- | --- | --- | --- | --- |
| `--canvas` | #FAF9F6 | #F6F8FB | #0D1117 | 页面底 |
| `--surface-subtle` | #F2F1EC | #F0F3F8 | #11161F | 侧栏、分段底 |
| `--surface` | #FFFFFF | #FFFFFF | #161B22 | 实心面板、输入 |
| `--surface-raised` | #FFFFFF | #FFFFFF | #212833 | 浮层、菜单 |
| `--surface-hover` | #F0EFEA | #EBF1FC | #222D3C | 普通悬停 |
| `--surface-selected` | #EDEBE4 | #E2ECFF | #163458 | 选中底 |
| `--text` | #1F201E | #182335 | #E6EDF3 | 正文、标题 |
| `--muted` | #62635E | #526176 | #A8B5C5 | 次文、提示、占位 |
| `--border` | #DEDDD6 | #DBE2EC | #303947 | 分隔线 |
| `--control-border` | #83847D | #77859A | #65778D | 表单与可操作边界 |
| `--primary` | #16614F | #2563EB | #2563EB | 主按钮底 |
| `--primary-hover` | #104E40 | #1D4ED8 | #1D4ED8 | 主按钮悬停 |
| `--on-primary` | #FFFFFF | #FFFFFF | #FFFFFF | 按钮字与图标 |
| `--link` | #145846 | #1749BB | #70C9FF | 链接、选中文字 |
| `--focus` | #16614F | #1D4ED8 | #38BDF8 | 外焦点环、定位 |
| `--highlight` | #B2532B | #C25E28 | #F0885B | 高亮图形、短标线 |
| `--highlight-soft` | #F9ECE6 | #FFF0E6 | #3F271E | 高亮底 |
| `--on-highlight` | #893A1D | #913E15 | #FFB489 | 高亮小字 |
| `--success` | #22604D | #14634E | #7EE2AE | 完成、可用 |
| `--success-soft` | #E8F2EC | #E6F6EF | #133729 | 完成底 |
| `--warning` | #824017 | #913E15 | #FFBA89 | 待审批、待验收 |
| `--warning-soft` | #F9ECE6 | #FFF0E6 | #402819 | 待处理底 |
| `--danger` | #A03632 | #B12A36 | #FFA19B | 错误、危险动作 |
| `--danger-soft` | #FCECEA | #FFEDEE | #461F24 | 错误底 |
| `--info` | #34516B | #194CAB | #9FCAFF | 运行、一般通知 |
| `--info-soft` | #EAF0F5 | #EBF3FF | #1A314C | 一般通知底 |
| `--disabled-text` | #696963 | #586779 | #A4AEBB | 禁用说明 |
| `--disabled-bg` | #EDECE7 | #E9EEF4 | #222A34 | 禁用底 |
| `--selection` | #F3D8C9 | #CFE1FF | #1A466D | 原生选区底 |
| `--code-bg` | #F5F4F0 | #F1F5FB | #101720 | 代码、差异底 |
| `--code-text` | #262724 | #17263B | #DBE7F3 | 代码正文 |
| `--code-keyword` | #883B25 | #663CB7 | #C9AEFF | 关键字 |
| `--code-string` | #27594B | #056452 | #83E2BB | 字符串 |
| `--code-number` | #6D4914 | #934314 | #FFB681 | 数字 |
| `--map-dot` | #DAD8D0 | #C4D3EA | #334557 | 地图定位点 |
| `--map-group` | #F4F3EF | #EDF3FF | #17283D | 包含分组底 |
| `--map-edge` | #686962 | #506783 | #9CB2CD | 包含虚线 |
| `--map-prerequisite` | #16614F | #2358C8 | #38BDF8 | 前置边及箭头 |
| `--mark-bg` | #F9ECE6 | #FFE5C8 | #593419 | 文档命中 |
| `--pdf-paper` | #FFFFFF | #FFFFFF | #FFFFFF | 原稿纸面 |
| `--image-mat` | #EAE9E4 | #E4EBF5 | #222C39 | 图片棋盘暗格 |
| `--media-stroke` | #16614F | #2563EB | #38BDF8 | 框选、来源预览轮廓 |
| `--scheme` | light | light | dark | 根 color-scheme |
| `--grid-line` | transparent | #2563EB0A | #38BDF80C | 两向 1px 线，每 24px |
| `--glass` | #FFFFFF | #FFFFFFE8 | #161B22F2 | 支持背景模糊时的卡片 |
| `--blur` | 0px | 12px | 8px | 模糊半径 |
| `--scrim` | #1F201E47 | #0F172A47 | #00000099 | 遮罩 |
| `--shadow` | 0 8px 24px #1F201E12 | 0 8px 24px #1E40AF12 | 0 8px 24px #00000055 | 浮层投影 |
| `--glow` | none | 0 0 14px #2563EB26 | 0 0 16px #38BDF833 | 有焦点主操作 |
| `--media-fill` | #16614F26 | #2563EB26 | #38BDF82E | SVG 与绘图选区 |
| `--pdf-selection` | #16614F59 | #2563EB59 | #38BDF866 | 透明文字选区 |
| `--pdf-filter` | none | none | invert(.88) hue-rotate(180deg) | 仅柔和模式的显示画布 |

**共用尺度**　`--font-body:14px`、`--font-label:13px`、`--font-meta:12px`、`--font-title:20px`、`--leading:1.55`、`--touch-min:32px`、`--touch-comfort:40px`、`--focus-width:2px`、`--grid-size:24px`、`--radius:8px`。保留原字体族与 `--mono`。尺寸不随主题改变。玻璃卡片先设实色 surface，不支持模糊时保留实色。正文、阅读区和编辑区保持实底。

**对比度预算**　按 sRGB 线性化相对亮度与 `(L亮+0.05)/(L暗+0.05)` 复算。三套 on-primary/primary 约 7.35、5.17、5.17。前两套 highlight/highlight-soft 约 4.36、3.83，故小字用 on-highlight，约 6.76、6.49。深色蓝底按钮用白字，正文链接用更亮的 link。验收目标为普通文字 ≥4.5、关键边界与焦点 ≥3。透明叠加取最终背景实测。状态同时有文字或图标。

### 4.3 迁移清单与冲突处理

| 位置 | 旧值与目标 |
| --- | --- |
| `styles.css:2-17,39-85,221-231,269-284,400-408,481-488` | #303732、#f7f6f2、#f0f0e9 → text、canvas、surface-subtle。button、.panel 的白底 → surface，.primary 白字 → on-primary，#345540 → primary-hover。.sidebar、.primary-nav、.section-nav、.topbar 用层级底、muted、surface-selected。 |
| `styles.css:551-591,770-800,864-883,938-959,1637-1647,2746,2855-2902` | .badge-*、.alert、.error 用四组状态前景/底色。#edf3e9、#f7f1df、#faf0ed、#edf1f4 分别为成功、待处理、失败、进行中。.modal、.run-panel、.history-detail → surface-raised，遮罩 → scrim。.record-button.active 补边界和选中底。.settings-tabs 与 .history-filters 的 active 同时改底与字，防止浅色 ink 配白字。 |
| `learningPlanner.css:22,46-59`，`learningWorkspace.css:7-21,38-51,63-69`，`conversation.css:559-602` | .planner-goal、.planner-change-badge、.planner-node-tags 的 #f1f5ee、#edf3e8、#3c5834 按中性层或改动提示拆分。.learning-workspace-notes、.learning-workspace-entry-popover、.learning-assistance-tabs、.run-tray、.discussion-capsule 的白底和 #405b35 迁到面板、选中、主操作。 |
| `learningMap.css:15-35`，`practiceWorkspace.css:14-29,55`，`materialLibrary.css:6-12,27-30,46-58`，`web/src/materials/readers.css:4-8,48-50,87-92,124-133` | 点阵 #d8ddd5、包含边 #aab8aa、前置 #41634f → map 系列。显式设置 SVG marker 的 currentColor，节点和文字分开迁移。练习头尾、资料管理、引用预览使用表面色，框选和 PDF 用媒体变量。 |
| `web/src/PracticeCodeEditor.tsx:42-68`，`web/src/materials/ImageReader.tsx:108-127`，`web/src/materials/SourceReferencePreview.tsx:64-76` | CodeMirror #f4f5ef、#7b8379、#658875 → code-bg、muted、focus。另验默认高亮、光标、选区与行号，使用变量或已有 Compartment，不能清空 EditorState。Canvas 用 getComputedStyle 读取 media-stroke/fill 并只重画显示层，SVG 改用 var，撤下 #2f6f4f 与固定 rgba。 |

**兼容别名**　原 `--border` 74 次、`--muted` 41 次、`--surface` 9 次、`--canvas` 和 `--danger` 沿用。`--green` 47 次、`--green-soft` 9 次暂指 primary、surface-selected，作为文字时改用 link。补齐目前缺定义的 `--line`（30 次）→ border、`--surface-2` → surface-subtle、`--accent` → link、`--accent-soft` → surface-selected、`--ink` → text、`--panel` → surface，直接定义 surface-raised。别名使用 var 引用。最终只保留还有消费者的别名，勿覆盖 PDF 缩放、分栏比例等非颜色变量。

### 4.4 启动、切换与原稿

- 在 `web/index.html` 的 html 上给出默认 `data-theme="paper"`，meta theme-color 初值改为 #FAF9F6。在 head 的 meta 后、样式和主模块执行前放同步白名单脚本。给根设置匹配的启动底色或内联三条仅覆盖首帧的背景规则，避免暗色先白闪。正式 CSS 接管后在主模块中移除临时底色，并将根 color-scheme 设为 var(--scheme)。检查 Vite 构建后的 head 顺序。资料响应上的 CSP 不应被改动。
- 扩展 `web/src/uiPreferences.ts` 的 v1 类型、默认值和读取白名单，`theme` 三选一，`pdfTone` 为 `soft` 或 `original`。保持旧 navigationCollapsed、workDiscussionOpen 及迁移逻辑。启动只读，禁止覆盖损坏存储。运行态从根属性初始化，同一个 `applyTheme` 更新根属性、meta 与内存，再最佳努力持久化。存储被禁时当前页照常切换，不以主题作为 React key。

```html
<script>
(() => {
  const colors = {paper:"#FAF9F6","tech-light":"#F6F8FB","tech-dark":"#0D1117"};
  let theme = "paper";
  try {
    const pref = JSON.parse(localStorage.getItem("learning-os-ui-preferences-v1") || "null");
    if (pref?.version === 1 && typeof pref.theme === "string"
        && Object.prototype.hasOwnProperty.call(colors, pref.theme)) theme = pref.theme;
  } catch {}
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.backgroundColor = colors[theme];
  document.querySelector('meta[name="theme-color"]').content = colors[theme];
})();
</script>
```

- 侧栏底部设置上方放具名快捷选择器，折叠栏保留图标与可访问名称。设置“通用偏好”内三张静态色板卡使用同一选择值，标注当前项，按键可选。预览仅用局部样本，不挂第二套页面。建议使用 `type="button"`、`aria-pressed`，不触发表单脏标记，不调用设置保存 API。切换后焦点停在触发项。
- 深色默认柔和，提供“原稿白底 / 柔和反色”一键切换，图表和扫描件可随时看原色。浅色始终原稿，保留深色选择。固定工具栏槽位，避免换肤因高度变化重绘阅读内容。`.pdf-page-content` 的原稿纸面始终白色，柔和模式下画布外的背景用相邻表面色。只处理显示画布，保留 textLayer 透明、原生选区、工具栏、缩略图、Word 和其他图片的原色或各自主题。不得重引第三方整包样式 `pdfjs-dist/web/pdf_viewer.css`。

```css
html[data-theme="tech-dark"] .pdf-reader[data-pdf-tone="soft"] .pdf-page-content > canvas {
  filter: var(--pdf-filter);
}
```

- 主题和 pdfTone 不传给 PDF 加载、页码、缩放或续学 effect。`web/src/materials/PdfReader.tsx:175-192` 的离屏导出继续从原页渲染，确认卡展示实际发送的原图，未确认不能发图。不得改文件、SHA、解析结果、页图预算或原稿下载。

## 5. 自动化验证与验收矩阵

### 5.1 现有资产与运行方式

`web/package.json:6-12,30-32`、`web/tests/run-playwright.mjs:8-17,58-93`、`web/playwright.config.ts:12-62`、`web/tests/test_backend_server.py:21-29`、`web/tests/helpers.ts:3-32` 共同定义运行方式。由 npm 包装器创建唯一测试目录、临时控制凭据和浏览器配置，启动 18765 隔离 API 与 5174 Vite，不复用已有服务。`controlledApi()` 和 request 可准备真实隔离数据，`openApp(page,projectId)` 会主动选 Learning 空间，测试 Work/Explore 要走实际入口或明确深链。禁止借用 18770、正式资料或真实密钥。测试输出和 trace 不进入文档或截图基准。

| 用例位置 | 实际覆盖 | 仍缺 |
| --- | --- | --- |
| `web/tests/history-center.spec.ts:4-60,62-77` | 隔离项目和暂停 Work 会话，监听 resume，拦截运行环境 503 | 两个历史入口的非结束 Run，实际写控件及托盘 |
| `web/tests/v033-b6-resume.spec.ts:5-45,47-71,73-130` | harness 加 page.route，固定双讨论、草稿与失效原轮，延迟 PUT、断网重放和换空间 | 整页概览点击到真实 URL、选中项和 PUT 的一致性 |
| `web/tests/v033-learning-navigation.spec.ts:4-52,54-78,80-125` | 隔离 API 建项目、Graph，四入口、旧规划地址、无 Session 节点深链 | 错修订返回、混合能力、建项目来源、Explore 及阅读讨论 |
| `web/tests/v033-planner-ai-first.spec.ts:8-21,47-82,165-179` | 打开刷新零写、输入升到 160px、生成修订与失败取消。`web/tests/f2_model_fixture.py:56-75,103-140` 模拟供应商响应 | 验了高度，没验首屏底边、通知和小屏遮挡 |
| `web/tests/v033-learning-workspace-layout.spec.ts:4-47,78-103` | 隔离建单节点和会话，1440×900、1024×768、390×844 的分栏、宽度、截图与写请求 | 1366×768、实际触控框、第一屏输入、浮层焦点、皮肤 |
| `web/tests/work-layout.spec.ts:6-43,106-167,177-235,305-375,427-475` | 隔离数据及延迟拦截，主辅草稿、CAS、移动历史、三栏几何、折叠偏好 | 侧栏空间、键盘闭环、首页长列表。43、235 行截图已在 Batch 1 首次重跑该文件前改用 `testInfo.outputPath`，避免覆盖旧证据。 |

**后续命令**　仓库根目录用 PowerShell 进入 web，按当前批选择命令，各行串行执行。`web/tests/ui-themes.spec.ts` 为拟新增，待 3.5 后运行。跨批共享 CSS 完成后回跑前面受影响的组。预期每组命中预定用例、退出码 0，失败检查 trace 和请求，不把零用例计为通过。

```powershell
Set-Location -LiteralPath 'E:\learning work\web'
# Batch 1
npm run typecheck
npm run test:e2e -- --workers=1 history-center.spec.ts run-details.spec.ts v033-b6-resume.spec.ts v033-learning-navigation.spec.ts f1-space-context.spec.ts work-layout.spec.ts
# Batch 2
npm run test:e2e -- --workers=1 u1-navigation.spec.ts v033-learning-navigation.spec.ts work-layout.spec.ts f1-project-navigation.spec.ts
npm run test:e2e -- --workers=1 v033-b2-material-library.spec.ts v033-b3-pdf-reader.spec.ts v033-b6-reading.spec.ts
# Batch 3
npm run test:e2e -- --workers=1 v033-planner-ai-first.spec.ts v032-learning-map.spec.ts v033-learning-workspace-layout.spec.ts v032-learning-workspace.spec.ts v033-learning-navigation.spec.ts
npm run test:e2e -- --workers=1 ui-themes.spec.ts v033-b3-pdf-reader.spec.ts v033-b4-office-reader.spec.ts v033-b8-page-image.spec.ts v033-b5-discussion-regressions.spec.ts
# Batch 4
npm run test:e2e -- --workers=1 u1-home.spec.ts u1-navigation.spec.ts work-layout.spec.ts f1-project-navigation.spec.ts history-center.spec.ts v033-b6-memory.spec.ts ui-themes.spec.ts
npm run test:e2e -- --workers=1 workspace.spec.ts -g "S1-W independent Work|settings keep the provider key"
npm run test:e2e -- --workers=1 workspace.spec.ts -g "S2-WT opens|S2-LA opens|S1-W save failure|S1-P Projects|S1-L independent Learning|project creation and Learning"
npm run test:e2e -- --workers=1 f3-lifecycle.spec.ts v033-b2-material-library.spec.ts
# 各批涉及 TS 时
npm run typecheck
```

### 5.2 按行为判断通过与否

- [ ] **Batch 1**　用 `web/tests/run-details.spec.ts:96-109,362-391` 的详情、成果、事件拦截模式，伪造一致的历史 ID 与三类状态，覆盖有/无 pending、can_accept=false、成果未就绪。等状态正文加载后再断言两入口均有只读说明、表中写控件数量为 0、事件能读。关闭重开、同 ID 切来源和切到另一 Run，监听 cancel/decision/accept 均为零。工作区可写对照保留确认框且不能跨 Run 继承同意。
- [ ] **Batch 1**　同一空间给有明确顺序的甲乙两题，确认甲已加载后点乙，断言标题、选中按钮、URL practice、交互请求、唯一正常 PUT 的 target.practice_id 全为乙。延迟列表及回执，刷新和前进后退不再 PUT。无参、无效 ID、go=false、取消换题均无误写。整页从有脏内容的实际切题路径触发取消，另对共享动作注入守卫 false，验证连 writer 都未调用。普通暂停会话不发 resume，显式恢复仅一次，completed 不可继续。
- [ ] **Batch 2**　错修订用合法但不匹配的 UUID，先见错误再返回，查询键精确等于 view/project/space/tab，刷新可用。额外测过期 practiceSession、position、material 及非法组合直接拒绝。按 learning+reading、work+reading、reading-only、learning-only、混合及归档空间核对入口、直达与历史。Work 新建定位 work，Learning 新建定位 learning，Projects 留结构。Explore 每次切页后核对地址、当前标题、刷新、前进后退。保留旧 planning/reading 和跨空间拒绝。
- [ ] **Batch 2**　上传两份 PDF，点击非首份，核对 material ID、无 path、目标 document/original、非零 canvas 与题名，无旧 file 请求和自动解析。明确选择仅一次续学，刷新为零。再测原件未解析、已删除、缺 document、跨空间、旧摘要失配、旧快照有效与无效路径。抽屉验键盘打开、首焦点、循环、Esc、遮罩、导航成功、拒绝离开、加载失败、640→641px 和嵌套弹窗。

- [ ] **Batch 3**　四种概览状态加读取中、失败与重试。共创测空白、长输入至 160px、换行通知、已有候选、生成中及失败。地图用固定三节点、真前置边和新版本空偏好，另测旧缩放与大量节点列表。练习弹层一次只开一个，运行详情覆盖后关闭不落焦到隐藏元素。节点导师、步骤辅导各填不同文本，切布局和主题后保留两份、会话 ID、步骤、文件、撤销栈与阅读位置，无新业务写。
- [x] **Batch 4**　项目数 0、1、30 和长标题，独立任务新建、冲突保稿、重开、关联返回与项目选择可达。Explore 四态互斥。核对记忆主题、项目、个人范围及来源失效、删除确认。设置运行环境 503 时历史与主题仍可用。对照角色名更新文案断言，禁止旧批次术语再次出现在产品界面。

### 5.3 视口与皮肤对照

每个视口先设置尺寸，再进入目标页。等确定的文本、字体、加载状态、地图 fit 稳定，首屏检查在 click、focus、scrollIntoView 或整页截图前进行。测试手动调整后的恢复时不清除地图偏好。几何目标是本方案建议值。

| 首屏检查 | 1366×768 | 1024×768 | 390×844 |
| --- | --- | --- | --- |
| 概览、共创 | 主卡与唯一主操作完整，双栏输入和发送完整 | 按容器选择分栏，输入和发送完整 | 主操作和讨论输入可见，预览可抵达，无页面横滚 |
| 地图 | 新三节点夹具 3/3 完整入屏，控制可用 | 同一夹具 3/3 在画布与可视区交集中 | 至少一个可辨认、可点的完整节点，列表能到全部。大图可平移 |
| 节点和弹层 | 主区、导师及分隔条可用 | 窄容器切换 Tutor 不丢主区 | 可见触控按钮宽高均 ≥32px，浮层左右不裁切，焦点可见 |
| 抽屉和 Work | 主辅区、历史三栏，折叠前后正文不遮挡 | 默认辅助区按现有偏好收起，可恢复 | 抽屉关闭后主内容能点，打开后背景不能点或聚焦 |
| 外围 | 30 项目时“新建任务”完整在首屏 | 同左，费用表局部滚动 | 同左，长标题换行。正文、提示、徽标达到约定字号 |

**建议复用的几何断言**　放在 `web/tests/helpers.ts`，补入 expect 和 Locator 类型。目标为真实可操作按钮或节点的 rect，非外层空容器。示例采用允许 1px 舍入误差的完整边界检查。

```ts
async function expectInFrame(page: Page, target: Locator, clip?: Locator) {
  const v = page.viewportSize();
  if (!v) throw new Error("需要固定测试视口");
  await expect.poll(async () => {
    const b = await target.boundingBox();
    const c = clip ? await clip.boundingBox() : {x:0,y:0,...v};
    if (!b || !c || b.width <= 0 || b.height <= 0) return false;
    return b.x >= Math.max(0,c.x)-1 && b.y >= Math.max(0,c.y)-1
      && b.x+b.width <= Math.min(v.width,c.x+c.width)+1
      && b.y+b.height <= Math.min(v.height,c.y+c.height)+1;
  }).toBe(true);
}
```

先断言 `[data-map-node] > rect` 数量为 3，再逐项传 `.learning-map-canvas` 作为 clip。`.planner-composer textarea` 和 `.discussion-send` 以 `.planner-discussion` 为 clip。对按钮和节点中心另用 elementFromPoint 验证命中自身或其所属可交互祖先，避免遮罩造成假通过。检查 `document.documentElement.scrollWidth <= innerWidth + 1`、首次测量 scrollY=0 和触控框双边尺寸。保留 1440×900、760px 及小高度旧回归。

**主题截图与门禁**　`web/tests/ui-themes.spec.ts` 全量渲染三视口 × 三主题 × 概览、共创、地图、节点含 PDF、Work 首页、记录详情和设置预览。每格用 page.screenshot 输出到 `testInfo.outputPath("页面-状态-主题-宽x高.png")` 供人工目检，另留暗色 PDF 两态、抽屉、运行详情、练习弹层和编辑器局部图。自动化门禁以 `expectInFrame` 几何边界和 `getComputedStyle` 的主题变量、实际前景背景及对比度校验为主。仅对 1366×768 的 paper 概览、tech-light 地图、tech-dark 节点阅读三张执行 `toHaveScreenshot`。固定 Chromium、字体、时区、数据与 DPR=1，禁动画、隐藏光标，fullPage=false。目检后定向生成缺失基准，复核后不带更新参数重跑。像素差异比例上限建议 0.002，不放宽几何和交互要求。

- 冷启动预置每个合法主题、错误 JSON、未知值及存储拒绝。用 addInitScript 在首帧采样 data-theme、根底色、meta 与 color-scheme，再查挂载值与刷新一致。切换两入口、折叠栏、禁用存储，核对旧偏好不丢、无业务表单离开提示、无新增模型/续学/设置写入。
- 检查 paper 中性文字、两科技主题网格和主次对比、悬停、焦点、禁用、成功/待审批/失败、门户及后加载阅读器。PDF 切换前后页码、缩放、选区坐标和草稿保持，显示滤镜切换且 canvas 原像素不变，原稿下载与离屏确认图不染色。真实键盘、移动软键盘、手指操作及首帧观感另做体验验收，模拟响应不证明真实模型效果。

## 6. 已确认的产品规则

1. 同时具备 reading 和 learning 的混合空间，从 Explore 点击地图或学习记录时，顶层切换到 Learning，保留原项目和空间。阅读讨论留在 Explore，纯阅读空间的记忆页保留原入口。
2. 本次仅把 Work 新建项目的落点改为 Work。Explore 与设置侧栏新建项目仍进入 Learning，不增加空间选择弹窗。
