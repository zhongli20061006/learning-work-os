# Learning OS 产品基线 v0.3

2026-10-12 当前状态：S1–S6 的既定技术实施及正式数据库切换已有证据；正式库与源码迁移 head 均为 `20261012_0014_content_lifecycle`。本轮三项缺陷已修复并完成自动回归，进入最终用户产品验收准备；不将技术完成写为产品全面验收。2026-10-13 已按用户授权在正式 8000 启动本轮补丁的 API/Worker 和新构建，保留现有正式数据；用户先验收其它功能，真实执行继续停用。授权、实施和验收分别记录在[活动计划](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)，本轮证据见 [VERIFICATION.md](VERIFICATION.md)。

Learning / Work 独立入口、Projects、Space 内 Tutor/Proposal/Navigator 与历史访问保留。真实 Python/Coder/Apply 维持 `execution_enabled=false`，本轮没有付费模型调用。任意关联 Project 的掌握状态矩阵、跨上下文续聊、永久 GC 和新的 Memory System 仍未交付或延后；公开发布与下一阶段不在本轮授权范围。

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
