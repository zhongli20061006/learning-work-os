# Learning OS 产品基线 v0.3

## v0.3.3 选区快捷发问（2026-10-31）

**当前已实现且获本次局部交付认可：**PDF 选中文字后显示“询问导师”，复用现有资料引用与讨论草稿；节点内只写入精确绑定且可写的当前 Tutor，已有正文保留，空正文可预填提问，由用户主动发送。无目标时显式选择同 Space 已有可写讨论，无会话手动开始；不猜选、不自动建／恢复 Session、不自动解析或调用模型。页面打开、选文与快捷插入不等于消息已发送或模型已读过图片。其他现有文档虽已可读取／引用，尚无相同快捷入口。

**用户已提出的后续方向，尚未实现：**优先把快捷入口扩展到已支持的 DOCX／PPTX／XLSX 等文档，再扩展到普通对话中的可读消息选段。文档引用继续核对原件／不可变解析结果；普通消息须核对 Session／Message 来源与当前可读性，不能伪装 Material。主／辅 Work 讨论各有明确目标，不合并或串写。文本／代码行段、网页／视频正文、图片内容均按实际可证明的来源边界处理；不因快捷按钮增加旧 DOC、OCR、图片外发、自动摘要、自动收费或新的活动状态机。

产品认可范围为本聊天当前局部交付与后续推进指令，不补记 B0／B1／B2、所有真实格式或整个版本验收。实施顺序与结构关联见 [总计划第 8 节](superpowers/plans/2026-10-25-v0.3.3-master-plan.md#8-后续计划与代码结构关联审查2026-10-31)，实际验证与未验证范围见 VERIFICATION。

## v0.3.3 B2 上传资料库（2026-10-25；技术完成，待统一验收）

用户可上传文件或代码文件夹，在未关联节点时从资料库找回；文本/代码可读，PDF/图片/Office保留原件并明确支持边界。可本地解析、查看逐件结果、同一资料关联多节点、逐个解除、标记删除和恢复。删除不物理移除原件/结果/链接/审计；Work不能把上传资料当可写回源码。

## v0.3.3 B1 学习入口与工作台（2026-10-25；技术完成，待统一验收）

Learning 的项目工作区已按四个主入口组织: 学习概览负责 active 路线摘要与真实继续入口; 学习地图负责默认已启用结构与主动路线共创; 学习记录按当前 Project/Space 使用服务端真实投影; 记忆管理独立承接候选、项目/个人记忆及来源。资料和练习保留独立可寻址工作区, 不挤入常驻主导航。

地图保存候选不等于启用, 只有用户明确确认才替换 active; 拒绝和历史候选保留。节点工作台默认展开 Tutor, 统一可见面板不等于合并底层 Session; 无准确 Session 时不猜测恢复。B1 不生成业务 Schema 迁移, 不提前实施 B5 活动讨论或 B6 服务端续学。自动化技术检查完成不表示用户已验收。

## v0.3.1 F2/F3 修复批（2026-10-18—19；已技术交付，统一验收待定）

本批延续已审查的Space语义修复，补齐按节点目标生成问题→保存答案→AI点评→刷新重开的学习闭环，以及Project/Space/Session生命周期管理入口。Python是明确具备执行配置的具体能力，不是普通节点练习默认对象；AI点评是文本评价，不是运行成功或掌握度事实。保留原Python数据和测试能力、Work Proposal/Task/Run/Artifact及三栏，不扩展C++原生执行器。生命周期优先复用既有后端，保留历史和费用；本批不实现永久GC、浏览器Agent、语音或其它v0.3.2新增体验。范围、统一验收授权和证据见活动计划§13与VERIFICATION。


2026-10-15 v0.3.1 U1（用户于2026-10-16确认验收）：根地址及显式 Learning 导航进入通用学习首页，可创建任意主题独立学习条目、继续最近学习，项目学习为可选入口。取消首页默认 Python，不删除或改写 Python 地图、练习、评价和历史；独立条目仍是既有 CRUD，不新增无 Project 的 Tutor/执行能力。Learning / Work / Projects 的逻辑父级、实际浏览器历史和面包屑分别导航，关联内容返回已验证的浏览来源 Space。合法深链及刷新恢复准确对象；地址无效明确报错，不选择首项目替代。历史/刷新不新建或自动恢复暂停 Session，显式继续讨论才走原生命周期；completed 仍只读。最近入口仅本浏览器保存有限合法地址及时间，标题来自当前可读对象，不保存正文或密钥。实施和验证证据见[v0.3.1 活动计划](superpowers/plans/2026-10-15-v0.3.1-implementation-plan.md)与[VERIFICATION.md](VERIFICATION.md)；U1的正式资源同步事实保持为其交付记录所述。

2026-10-16 v0.3.1 U2（已实施，纳入统一人工验收）：设置与用量入口包含历史与运行记录、模型与API、执行环境、通用偏好四类。统一历史按Learning/Work/Session/Task/Run/成果筛选，支持安全元数据搜索、创建/更新时间排序、分页、可读标题、只读详情及返回原会话/来源。Run从设置历史只读查看，不在此触发执行、审批或Apply。保留Learning继续最近与Work局部会话列表；配置继续读取原有来源，Key不明文显示。用户明确将U2–U6合并为完成后的统一验收。

2026-10-16 v0.3.1 U3–U5（已实施，纳入同一统一验收）：桌面左导航可折叠为图标栏，Work辅助讨论栏可收起且保留同一会话、草稿和运行观察；AI状态仅依据真实Run状态/持久化文本增量，不展示没有事件依据的思考或工具状态。节点资料链接持久关联稳定学习节点；资料面板默认折叠，可切换并调整上下/左右布局，iframe受限且始终提供外部打开。主聊天显示离散消息时间轴，使用稳定消息ID跳转，20轮逐条显示、长对话分组压缩。严格技术边界、尚未验证项和正式数据门禁见活动计划及[VERIFICATION.md](VERIFICATION.md)。

2026-10-16 v0.3.1 F1 Space语义修复（技术实现待用户体验验收）：Project组织多个Space；Space是其内部持续学习/工作的上下文容器，只展示当前Project与Space内原生或明确关联的内容，不混入其他Project/Space的Learning、Work、Task或Artifact。已确认的personal/project层记忆沿既有父级继承语义保留；Session/node层候选按来源Space过滤，其他Space候选须显式从本项目选择器打开。跨来源结果保留来源标识。新建/恢复和内容查询使用经验证的Project+Space上下文。节点历史Session回到原已确认地图版本中的节点Tutor；通用Session仍为普通会话。Projects→Project→Space→Node的父级明确，独立Learning/Work入口和工作流继续保留。此修复没有删除、迁移或改写既有Python内容、Focus或Session数据。

2026-10-14 Work 纠偏 R1：Project Work Space 中材料可选，用户可只按目标提交 AI 方案或手工保存 Proposal；实际修改文件的 Coding 仍要求材料快照。AI 方案目标可明确保存到当前 Work Space 的已有会话，或通过“保存到新工作会话”创建一个方案起草会话；后续编辑自动保存，失败/冲突保留输入。保存不调用模型，也不创建 Proposal/Task。代码与 AI 提交显示简短运行状态，详情由用户点击打开，取消、审批、差异与 Apply 审阅门保留。技术证据及人工验收状态见 [VERIFICATION.md](VERIFICATION.md)。

2026-10-15 用户明确授权 R2：项目 Work Space 左侧整合主导航、项目与历史会话；中间默认主会话，输入固定在对话底部，方案与 Task、材料、记忆与成果通过页签操作；右侧可显式新建或恢复独立辅助讨论并收起。主辅使用同一 Project/Space 的不同 Session，互不替换消息和草稿；打开区域不创建会话或调用 AI。窄屏切换主区与辅助区。独立 Learning/Work 与原历史入口保留。技术实施与本轮证据见 VERIFICATION；R1、桌面批次与 C 不因此记为验收通过。

2026-10-15 R1 补修：模型网络调用有单次 180 秒总时限，超时明确失败并保留未知费用，不自动重试。空材料列表说明来源与现有导入路径，导入和按目标起草仍由用户选择。本补修等待实际产品验收，不代表真实供应商恢复健康。

2026-10-14 桌面启动与程序退出批次已获单独授权，实施和验证记录见 [VERIFICATION.md](VERIFICATION.md)。桌面「Learning OS 启动.cmd」启动正式本机应用，重复启动复用实例；左侧底部「退出 Learning OS」取消排队/执行任务、关闭本应用所属服务与执行子进程，保留历史、已完成/待验收成果及费用。未保存编辑和待停止任务先提醒；原 Learning / Work、Project / Space 和 Session 访问路径保留。关闭浏览器标签仍不等同于退出服务。C 产品验收继续 pending，不补写为通过。

2026-10-13 最新运行状态：S1–S6 的既定技术实施及正式数据库切换已有证据，正式库与源码迁移 head 均为 `20261012_0014_content_lifecycle`。B-W 沙箱接入及练习显示/提交修复获用户认可后，C 按单独授权同步正式 8000 启动链和前端；正式原生探测与手工 Python 页面链已通过，历史数据和用量对账保留，C 待用户验收。不将技术完成写为整个产品全面验收。授权、实施和验收分别记录在[活动计划](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)，本轮证据见 [VERIFICATION.md](VERIFICATION.md)。

Learning / Work 独立入口、Projects、Space 内 Tutor/Proposal/Navigator 与历史访问保留。正式 `execution_enabled=true`，真实手工 Python 已验证；完整真实收费 Coder/Apply 仍未验证，本批没有付费模型调用。任意关联 Project 的掌握状态矩阵、跨上下文续聊、永久 GC 和新的 Memory System 仍未交付或延后；公开发布与下一阶段不在本轮授权范围。

内容关闭依对象语义生效：删除 Material 后旧文件/标注/新引用入口均关闭；Session 归档保留只读历史，正文隐藏关闭原消息和可信来源关联的派生正文。撤销 Evidence 保留历史、阻止未来使用；撤回 Artifact 撤下当前展示、保留原版本审计。冻结快照不追写，在响应副本中保护隐藏来源；归档 Origin 不会使独立确认的 Task/Evidence 失效。具体状态与 HTTP 行为由 [DOMAIN_MODEL.md](DOMAIN_MODEL.md)、[API_CONTRACT.md](API_CONTRACT.md) 管理。

Learning OS 是以 AI 为核心的个人学习与工作操作系统，服务长期能力成长和真实成果交付。

核心闭环：学习 → 理解 → 探索 → 方案 → 执行 → 成果 → 新的学习。

## 原则与对象

- Learning、Work、Projects 保持三个独立顶层体验。Learning 支持分支、试错、理解与成长；Work 管理任务、执行与验收。使用二者不要求创建、选择或归属于 Project Space；“学习项目”不自动等同于综合目标 Project。
- Project 面向复杂长期目标，通过关联组织学习、材料、任务、讨论和成果；不是内容的排他所有者，也不是 Learning / Work 的前置门禁。既有阶段 learning、exploration、prototype、work、completed 保留为当前实现记录，打开 Project 或 Space 不授权执行。
- Space 是 Project 内部可自由命名的工作区域，允许 learning/reading/work 组合及多种内容。采用已确认方案 B：可在 Space 内直接创建学习节点、任务、材料、Session 和已明确范围的 AI 工作流，不要求先离开再回来关联。该方向不自动授权自定义 Agent、Autonomous 或后续实现批次。
- 学习内容、Work Task、Material、Session、Artifact、Evidence 保持独立身份与来源，可关联多个工作流、Project 或 Space；关联不搬迁或复制内容。移除关联、删除 Project 或 Space 不自动删除独立内容、学习历史、证据或 Session；显式删除内容前展示受影响关联并确认后果。详细生命周期见领域模型 S0 合同。
- LearningGraph 是版本化能力地图；LearningNode 代表目标能力，提供层级和前置提示。Research Map 是未来科研探索空间。AI 发现问题和提出草案，用户确认后改变地图。
- Session 是具有独立身份的长期互动过程，保留历史、决策、成果、证据与来源，可有多个关联。Origin 是创建来源的历史事实；Context 表示本次为何继续，可改变；Association 表示在哪些地方有用。新上下文继续必须显式记录，切换页面不改写历史消息、来源或快照，也不自动调用模型。
- 同一 Learning 条目的多个 Project/Space 关联仍指向同一内容和共享的当前版本流；Space 关联在所属 Project 汇总视图中去重。S2-A 已实现独立 Learning 条目与手工 Work Task 的组织关联，以及通用与节点原 Project 两类掌握状态；同 Project 各 Space 共用，任意关联 Project 的状态矩阵与完整进度隔离仍未交付。B/C 已实现四类原身份共享、只读 Session 历史和 Space 内基本创建；已有 AI 入口仅在原上下文显式点击后使用，不开放跨项目续聊。S5 已实现组织和内容软生命周期，保留来源外键与审计；完整物理来源解绑、永久清理不在当前实现。通用学习与各项目状态不能因关联、引用证据或测试通过自动同步。跨项目证据由用户显式选入并验证许可；Navigator 只在用户点击后生成建议。百分比示例不授权新增掌握百分比指标。
- Proposal 包含目标、背景、假设、方法、风险、验收标准，连接 Idea → Proposal → Task → Execution。
- Task 可作为独立手工任务管理；权限、Agent、运行和执行验收属于另行获批的执行扩展，不能成为创建基本 Task 的前置要求。执行结束与用户验收继续分开记录；手工标记 Completed 不代表 Run 成功或执行验收通过。
- 既有 Memory 四层及候选确认、修改、删除、失效规则保留为历史能力记录；新的 Memory System 为 Deferred，不属于当前 v0.3 Stabilization。待内容身份、上下文与 Session 生命周期稳定后再评估，不在 S0 设计或实现 RAG、向量库、Embedding 或长期记忆架构。

## S1：独立入口恢复（L/W/P 基础流程已验收）

S1 的目标是恢复基本用户工作流和生命周期。按 S1-L → S1-W → S1-P 分三批实施，每批独立批准和用户验收；批准文档或整条路线不允许连续实施三批。

2026-10-10：S1-L、S1-W、S1-P 的基本产品流程均已分别获用户验收。此状态不代表关联共享、Space 内直接创建、AI/执行、完整删除生命周期或正式数据切换完成；下一批范围与授权见活动计划。

| 批次 | 基本使用路径 | 完成边界 |
| --- | --- | --- |
| S1-L Learning Recovery | Learning → 创建 Python Fundamentals → 保存 → 列表 → 重开/编辑 → 再次保存 | 内容身份与保存/读取/编辑可独立使用，无 Project Space 前置；“继续”是继续基本操作，不是 AI Session |
| S1-W Work Recovery | Work → 创建 Prepare protein dataset → 保存 → 列表 → 重开/编辑 → Todo / In Progress / Completed | 可独立管理手工 Task；用户改变状态不调用 Agent 或执行系统 |
| S1-P Projects Recovery | Projects → 创建 Project → 创建 Space → 查看结构 → 进入/返回 Space | 可独立组织复杂目标；不能成为 Learning / Work 的必经入口 |

S1 不包含 AI Tutor、Practice、Assessment、自动掌握更新、Codex/Worker/沙箱执行、Run 管理、预算跟踪、自动 Agent、Memory 或重大架构重设计。RAG、向量库、Embedding、长期记忆重设计继续不进入 S0–S6。既有功能与历史访问保留，本轮不删除它们，也不把旧能力记作新恢复成果。

Project Space 继续是可选的上下文/组织层，内容可从 Learning 或 Work 独立创建。关联不搬迁、不复制、不重定义身份；完整多处关联、Space 内多类内容/AI 工作流及 Session 上下文恢复按后续批次审阅，不能计入 S1 的基本恢复。

S1-L 的主导航 Learning 打开“我的学习”，可直接新建、保存、列表、编辑与重开名称/目标；目标可以留空。Project/Runtime 请求失败不阻断它，保存失败或版本冲突保留输入。S2-LA 为独立条目增加 Project/Space 关联管理；组织入口打开同一条目，项目总览去重显示，移除关联不删除内容。组织自动初始化的旧图不混入个人独立列表。S1 本身不含条目删除、AI 或新 Session 流程；组织软生命周期随后在 S5 实施。

## 长期目标路径（不作为 S1 验收条件）

- Learning → Python Fundamentals → 继续 Session；没有 Project Space 关联时也可使用。
- Work → Data Processing Task → 执行、审阅、验收；不要求属于 Project Space。
- Projects → Protein Design Research → Model Experiment Space → 使用多类内容或直接创建；也可以关联同一个 Python Fundamentals，原 Learning 入口、内容身份及历史保持可用。

这些独立入口的完整 AI/执行路径保留为长期目标，不是 S1 完成条件；Space 中已实施的 AI 工作流见 API 合同。S2-A 的掌握作用域目前限于通用与节点原 Project，Space 不另建状态；S2-B/C 共享与创建已实施，S5 软生命周期已实施。未交付目标和历史验收依据见活动计划，不能由本轮修复补写为已验收。

## 完整产品版图

编程与 AI 开发学习包含知识学习、代码练习、项目阅读、项目实践，支持 Learn → Project 和 Project → Learn；提供结构分析、技术栈、模块解释、调用链和练习。

英语流程：Goal → Roadmap → Vocabulary → Reading → Listening → Speaking → Writing → Assessment。个人词库由阶段、目标和能力过滤，状态为陌生、见过、理解、阅读掌握、主动使用。

Reading Engine 统一文章、新闻、论文、教材、技术文档的标注、解释、句子分析、笔记、讨论。听力结合音频、Transcript、逐句分析、听写、总结、观点讨论，支持有题干和无题干考试；口语先提供基础语音交流、主题讨论和考试模拟。

科研流程：研究目标 → Research Map → 论文阅读 → 知识网络 → 假设 → Proposal → Work。Paper Reader 左侧 Paper Map，中间正文，右侧 Research Assistant；地图包含章节目录、主要内容、概念、阅读状态；助手提供解释、研究分析、批判模式。知识图谱节点为论文、方法、模型、数据集，关系为提出、改进、竞争、使用。

Work 模式：Assist 逐步确认；Collaborative 默认协作；Autonomous 已授权低风险自动执行。权限：L0 只读，L1 项目内修改，L2 网络与依赖安装，L3 高风险操作必须确认。

Execution Manager 可接 Codex、DeepSeek Harness、OpenHands；Model Gateway 可接 DeepSeek、OpenAI、Anthropic。产品、模型、执行器分离，集中管理 Prompt、上下文、Token、预算和成本。

首版为本地单人中文 Web 应用，默认 DeepSeek BYOK、Python 练习、Codex 执行器和原生沙箱，无 Docker 依赖。英语、完整科研、语音、知识图谱、多用户、支付、Assist、Autonomous 留在后续版本。ChatGPT 订阅不等同于模型 API 额度。

Learning、Work、Projects 是三个独立顶层体验；现有 Explore 等辅助入口不因本轮文档更新而删除。原“项目 → 分区 → 对话”侧边栏属于历史界面组织方式，不能继续作为所有内容和 Session 的唯一入口或归属关系。
## v0.3.2本轮已批准产品增量（2026-10-24；已实施，待统一人工验收）

按活动计划V1–V5合并开发，最终人工验收。节点独占工作台，资料/视频与动手操作为中央区，AI可调侧栏；目标/笔记按需展开，保留原学习/Work独立入口和全部历史。地图使用真实版本关系提供SVG总览，保留列表；路线以原Session多轮讨论、不可变候选编辑/对比/确认，共创草案不覆盖active。练习增加选择预测、固定分步操作、代码编辑和先审阅再接受的AI建议；默认按节点选择语言，不增加C++编译执行器。原Python执行、旧文本练习和人工审阅门保持。运行成功短提示收起，审批/失败/待审阅持续可达；历史从真实来源恢复。视频受站点嵌入策略约束并保留外部出口，不承诺登录课程/跨域进度。正式切换另行授权，当前实现与验收事实仅看活动计划/VERIFICATION。

## v0.3.2 验收反馈：移除Python创建入口（2026-10-24）

用户明确要求清理残留入口，现已从Learning节点移除“Python测试工具”，并从练习页移除手工Python创建表单、默认模板及相应创建状态。新练习从节点目标生成；已有Python练习/尝试/点评/历史与执行门禁保持。此前保留显式手工入口的描述属于历史设计，由本条覆盖；本条不授权删除历史数据或放宽执行权限。技术验证与待人工验收状态见VERIFICATION首节。

## v0.3.3 Learning 体验设计（2026-10-24；设计定稿待审阅，未授权开发）

Learning 整体体验与信息架构设计已按讨论定稿为 v1.0：[Learning 模块整体体验与信息架构设计](superpowers/specs/2026-10-24-learning-experience-design.md)。方向为：上一级负责继续学习、地图与路线、资料库、练习库与学习记录；工作台聚焦资料／视频、练习与 Tutor；资料承诺线为 T1＋T2a（文本/代码/网址/视频、PDF 原页与文本抽取、Word/PPT/Excel 文本与结构视图、图片预览、按页看图），Office 原样版式与本地 OCR 不承诺；讨论按“每个活动一个 Session”隔离；独立 Learning 条目只保留条目主页与关联引导，不新增无 Space 的个人学习能力。

本条只是设计记录，`WAITING_FOR_USER_ACCEPTANCE`；不构成本条产品增量的实施授权，业务开发、数据库迁移、正式切换与付费验证仍须按项目宪法另行批准。承诺线与能力边界在实施前同步为正式产品条款，届时本条将被替换或细化，而不是叠加第二套口径。
