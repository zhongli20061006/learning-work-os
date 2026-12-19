# Learning OS v0.3 领域模型真源

## B8 页面图片附件与独立图片预算（2026-11-28）

0026 新增 `material_page_image` 与 `page_image_budget`，并在 `provider_config` 增加 `daily_page_image_token_limit`（默认 `1,000,000`）与 `daily_page_image_call_limit`（默认 `300`）；既有 `budget` 表列与历史行保持不变。`material_page_image` 绑定 Space、Material、Session、Message、`request_id`（`(session_id, request_id)` 唯一），持原件摘要 `source_sha256`、实际发送图像摘要 `image_sha256`、`pixel_provenance`、`detail`、`locator`、MIME、宽高、字节数及受控相对路径 `image_relpath`；像素不进入 `ContextSnapshot`、`UsageRecord`、`RunEvent` 或 `ArtifactVersion`。`page_image_budget` 按日独立追踪图片提问的 `used_tokens`/`reserved_tokens`/`used_calls`/`reserved_calls`，不与普通文字预算混账；降级前检查新增表及 `usage_record(purpose='chat_page_image')`，有数据时拒绝降级（`PAGE_IMAGE_DOWNGRADE_LOSS`）。

## B7 学习交接与路线能力基准（2026-11-27）

0025 新增 `learning_handoff_adoption`。每个交接 Run 最多绑定一个新讨论，每个新讨论最多采用一份小结。生成 Run 持原始小结，采用记录持用户确认版，后续对话的快照仅持交接身份与摘要。冻结选取核对原讨论、节点、来源版本及内容摘要。降级前检查交接 Run 和采用记录，存在数据时拒绝降级。

路线候选按明确基线成员和同基线选定草案的能力语义比较。能力变化时从历史最大值分配编号，保留已有版本和掌握记录。跨版确认沿现有 `LearningActivityRequest` 记录原活动与目标活动，原讨论同一身份继续。此前的 Message 与 Run 快照保留原版本定位，原活动可只读投影其历史。

## B6-C 续学元数据（2026-11-05）

0024 由 0023 接续。`learning_resume_state` 以 space_id 唯一持有 project_id、target、locator、node_target、分角色 sessions、revision 与 updated_at。目标和讨论角色在服务层核准确归属和版本。`learning_resume_request` 以 Space/request_id 唯一持请求签名与结果修订，近 256 条回执有界保留。正文、答案、草稿及 current 指针仍由原领域持有。新增表有事实时拒绝有损降级。

## B6-B 派生索引与消费记录（2026-11-05）

索引记录记忆 ID、Store 修订/代际、摘要、派生范围及词法 token，文件有独立发布代际。覆盖状态和实际纳入的身份在现有 ContextSnapshot 冻结。消费审计沿 `memory_audit_event` 记录 `validated` 与 `outbound_started`，按 Run 和记忆 ID 幂等，保存版本、范围与摘要。请求级覆盖计数在 RunEvent。应用库 schema 仍为 0023。

## B6-A Store 增量（2026-11-04）

`memory_candidate` 增 revision、context_space_id、source_refs。`memory_entry` 复用 revision，新增主题范围、来源元数据、正文摘要、撤销时间/原因及索引脏标记/代际。主题为 project 层的同项目 Space，旧 NULL 保持。新确认正文由 Entry 持有，确认候选安全投影读取其当前值。撤销清当前及旧正文与关联候选残留，保留稳定身份。`memory_audit_event` 为有界只读元数据，`memory_operation_request` 以 Workspace、操作、request_id 唯一保存签名与结果身份。0023 合成迁移保留旧行/费用，新增事实存在时拒绝有损降级。

## DOCX呈现结构增量（2026-11-01）

无新增领域表或迁移。不可变解析结果的document可带reader_structure_version=1、heading_level、段内inlines、表格cells及assets枚举；旧block_id继续表示该parse_result内的原块身份。资产具有asset_id/父block/inline/hash/MIME/尺寸；data_base64仅存在私有结果，普通读取剥字节，正文和引用不含图片字节。旧结果无元信息时保持可读，不覆盖或自动补解析。布局、阅读位置和专注快照是本地呈现状态，不是Session、Activity或B6续学状态。

## v0.3.3 B5 合并领域增量（2026-11-01；原验收库已0022，待用户验收）

LearningActivity 持有 Project/Space 内四类 canonical target 与稳定身份，唯一(space_id,activity_key)。Session.learning_activity_id 可空；一个活动有多个历史 Session，LearningActivityCurrent 以单调 revision 指定唯一当前轮，复合关系保证指针属于该活动。LearningActivityRequest 保留同 Space 操作/request_id 的签名及原结果身份，重放不重新选择。Node 键含图版本/节点/节点修订；Practice 键仍是保存定义不原地变更的 practice_id；Material 键不混页/块 locator；Exploration 的 UUID 由显式创建分配，标题不作身份。旧 NULL 行不自动认领，Planning 沿原规划模型。

SessionReferenceState 保存 suppressed_keys/revision，SessionReferencePolicyReceipt 保存策略幂等事实，不复制正文。引用最终实际集合仍仅在原 source_references，reference_plan 仅记确认/排除/预算元数据；多个定位片段各自保留、核验和计量。Message 仍唯一由 Session 持有，Practice assist 的 Run 固定 session_id/context_snapshot_id，触发 Message ID 在服务端 input_data.message_id，Message.run_id 闭合归属；入队与完成分别单事务。相同 Session 的 chat/practice_assist 由服务检查及部分唯一索引互斥，旧无绑定 Run/费用/建议不迁移成虚构消息。

准确历史名单、material/memory/evidence 及前文依赖闭包用于未来消费有效性核验，不是 B6 Store/Index/Audit 或检索语料。当前旧无身份记忆先剥离再核实际消费；历史 assistant 若无法证明依赖则保守排除未来输入，历史仍可读。新源码及原持久验收库head=0022；0015正式数据保持不动。验收库经另行明确授权、一致性备份与副本恢复/升级/旧列逐行核验后才由0018升级；旧Session仍NULL，旧记忆revision=1，不将技术接入写成用户验收。

## v0.3.3 B5-A 保护增量（2026-11-01；已纳入统一 B5，原验收库已0022）

MemoryEntry 新增单调 `revision`（初始 1，实际改文/首次撤销递增），ID 保留为撤销事实；Scope 沿 personal/project/session/learning 的既有准确归属，不引入 B6 Store/Index/Audit。冻结引用 `memory_refs` 保留 ID、revision、正文 SHA256 及完整 scope，只有原冻结版本仍有效才可消费，执行时新增记忆不混入。

ContextSnapshot 的原 `source_references` 保存本次最终实际材料引用集合（含经选择的有效继承）；`conversation_context` 固定合法历史消息身份/hash及排除原因，`source_dependencies` 记录材料 ID、记忆版本及历史来源快照根。依赖闭包只用于有效性/撤销核验，不是第二份引用正文、记忆库或 RAG 语料。旧无法证明依赖的 assistant 保留历史展示，退出未来输入；失效来源的多来源答案及后续派生亦退出。completed 写权限由现有生命周期 owner 统一限制，paused 合法草稿不变。

本节对应冻结迁移 `20261101_0019_memory_revision`，统一 B5 源码 head 已推进 0022；0015正式库未升级，原持久验收库已按针对性授权由0018升至0022；合成验证和本轮接入均不代替产品验收。Activity/current、Practice 持续事务与引用继承 UI 已随 B5-B/C/D 接入，合同见上节。

2026-10-31 修复事实：冻结引用调用前重新验证同一原件与同一不可变结果，current 推进不使仍合法的旧冻结结果失效，也不允许偷偷换成 current。PDF 截断状态是 partial，不代表完整读取；资源限制不可证明为 unsupported。XLSX 数字 0 与布尔 False 是有效内容，只有 None 表示空值；公式缓存缺失仍与空值分别表达。

## v0.3.3 03-B 资料引用与集合版本（2026-10-30；技术完成，待统一验收）

`SourceReference` 是 Session 冻结上下文中的一条**已核验来源事实**，不是新的领域实体：它只存在于 `ContextSnapshot.resolved_context.source_references`（审计副本）和 composer 草稿的保留行里，没有独立表或迁移。字段为 `kind`、`material_id`、`material_title`、`source_sha256`、`parse_result_id`、`locator`、`quote`、`text_verified`、`source_text`。`locator` 区分 `pdf_page`（原始 page_index 从 1 开始，另存 `page_count`／`label` 供显示）、`image_region`（区域、展示尺寸、原图尺寸与 EXIF `orientation`）及下述三种 Office locator；PDF.js 文本偏移不进入领域事实，只有服务端按冻结结果复核过的页级事实与是否核对到原文。

引用的可信度由服务端派生：`material_id`／`source_sha256`／`parse_result_id` 必须与当前原件和可读结果一致，页必须在冻结结果的页数内；`quote` 命中冻结页文字才 `text_verified=true` 且 `source_text` 非空，否则保留页级引用并清空原文（`REFERENCE_CHANGED`／`REFERENCE_UNAVAILABLE` 用于原件、结果或区域不可证明）。图片不伪造解析结果：`parse_result_id` 为空、`text_verified` 恒为 false，区域按原图尺寸与方向核验。

Composer 草稿的引用部分与正文部分是两个独立 CAS 维度，共用既有 `session_draft` 表：保留 `target_id=default.source_references.v1` 保存已核验引用 JSON 与其 `revision`，正文仍是 `default`。发送消息时引用被冻结进快照，正文与引用草稿分别按各自期望版本清空；来源生命周期关闭后，历史投影把引文置空并标 `hidden=true`，受控原文不再返回。

节点资料的 `collection_revision` 是**集合版本**，与链接行 `revision` 分离：集合版本取 `max(现存链接 revision, link／unlink 回执记录) `，链接与解除都推进它。因此解除后旧视图持有的集合版本不再匹配，无法用旧版本重新链接成同一集合（ABA）；链接行版本仍只约束该行自身。

### 03-C Office 事实（2026-10-30）

Office 原件仍是既有 `Material` + `MaterialDocument`，读取结果仍是不可变 `MaterialParseResult`（`schema_version=1`）。DOCX 的正文块（段落／标题／表格）、PPTX 的 slide／shape、XLSX 的 sheet／cell 都是**冻结结果内的定位事实**，不是新实体：`block_id`、`slide`＋`shape_id`、`sheet`＋A1 范围只在对应结果体内唯一，引用必须携带该结果的 `parse_result_id` 才能核验。块内文字没有独立偏移身份，所以引用粒度是整块／整形状／指定范围；单元格的公式文本与缓存值分别记录，`cached` 缺失表示原件没有缓存值，**不表示公式被重新计算**。

包结构校验是登记前的信任边界，不是读取结果：宏、DTD／实体、悬空关系、单部件与压缩比超限在保存原件前拒绝，因此不存在“已上传但读取时才失败”的宏文档。

## v0.3.3 B2 资料库领域增量（2026-10-25；技术完成，待统一验收）

B2 在既有 Material 身份上增加四个独立事实：`MaterialDocument`（单文件/目录、媒体类型、大小、hash、当前结果和 parse status）、`MaterialParseResult`（不可变逐件结果与 diagnostics）、`MaterialRequest`（upload/parse/link/unlink 幂等回执与请求哈希）、`LearningNodeMaterial`（节点精确版本下的资料链接与单调 revision）。上传 Material 仍通过既有 SpaceMaterial 获得 Space 归属，使用 `source_path=upload:<id>` 和独立原件/结果目录，不伪装成旧快照。

`MaterialDocument.current_parse_result_id` 只指向可读的成功结果；新解析失败不覆盖旧当前结果。节点 link 使用硬删除且回执保留，旧 unlink 不能删除后来重建的 link。Material 生命周期复用 ContentLifecycle：active/deleted 只切换正文可用性，原对象、历史结果、链接和回执保留。目录原件以 manifest 中每件相对路径为身份；目录 hash 仅用于审计，不把目录误当单文件。PDF/Office/图片解析能力不在 B2 伪造，B3/B4 另行授权。

2026-10-30（03-A1）补充分阶段归属：一个 Material 的解析阶段（queued／running／终态）在任一时点只属于一个 parse Run。每个 Run 在既有 `input_data` JSON 中冻结自己观察到的 `document_revision` 与阅读上下文；queued→running→终态的每次推进都是对该版本的比较交换，只有 `ready`／`partial` 才把 `current_parse_result_id` 指向本次结果。迟到的失败、取消、Worker 重启收尾或已被后来 Run 接管的发布都不能改写文档状态；旧 queued Run 只从自己唯一的 parse 回执恢复阅读上下文，无法唯一证明时明确失败而不猜 Space。该归属不新增列或迁移。

## v0.3.1 F2/F3 领域适配（2026-10-18；实现不等于验收）

2026-10-19本机已同步F2/F3，产品验收待用户完成；复用现有Practice/Attempt/Assessment/Run/ContextSnapshot和ContentLifecycle，不新增表或迁移，正式head仍0015。节点生成可产生coding/quiz/writing，均可提交文本AI点评；coding题型不代表具备执行器配置。只有原Python PracticeCodingConfig可运行unittest。speaking/experiment仍未适配。每次答案有独立Attempt/Run及未确认tutor_evaluation，原节点目标由出题快照冻结，点评不自动改变掌握度。

Session业务status和ContentLifecycle.state继续分离。归档可把active Session原子暂停，恢复仅恢复生命周期可用性，已完成Session不重新激活；正文隐藏后来源、证据、快照和费用保留。生命周期唯一责任为lifecycle/sessions.py，content_sharing入口委派该owner，不建并行台账。Project/Space删除UI仅进入deleted_pending，终态逻辑删除/永久GC未接入本批。


2026-10-16 当前状态：仓库与正式`data/learning.db`迁移head均为`20261016_0015_node_resources`；U2–U6正式迁移/实现已有独立批次记录，随后F1只修复现有Space内容边界、历史Session路由与前端导航，不新增领域表或迁移。F1候选前端和当前后端代码已同步到本机8000受控服务，F1与U2–U6的产品人工验收仍待用户完成。重启后只读接口报告管理实例ready、Worker在线且无活动Run；`runtime/status`报告执行状态ready，但本轮未运行新探针或真实执行。S1–S6及下方历史迁移记录保留各自日期事实，不覆盖本段当前状态。详见[活动计划](superpowers/plans/2026-10-15-v0.3.1-implementation-plan.md)及[验证记录](VERIFICATION.md)。

## v0.3 内容软生命周期的当前实现

Project/Space 使用独立 `lifecycle_state` 和 `lifecycle_revision`，active → archived → deleted_pending → deleted。它们与业务 status/stage 分开，保留数据和来源外键；没有实施物理永久 GC。最终确认使用 finalize_delete，而进入待删除使用 request_delete；operation、revision、状态及依赖变化均受摘要保护。

| 对象状态 | 原始正文/历史 | 新写入、执行或引用 | 当前共享/组织展示 |
| --- | --- | --- | --- |
| active / 无 ContentLifecycle 行 | 按原权限读取 | 按原领域合同 | 按许可/accepted 等原资格 |
| Material deleted | 410；旧文件和 Annotation 入口均关闭 | 410；不新增标注、解释/生成或引用 Run | 撤下，直接共享读取 410 |
| Session archived | 200，只读消息/快照历史 | 409，不 resume、修改、发消息或作为新活动 Context | 允许只读共享 |
| Session redacted | 410；正文与可信来源关系中的派生正文隐藏 | 410，不新增 Message/Run 等 | 撤下，直接共享读取 410 |
| Evidence revoked | 原评价审计可读 | 409，不重新确认或选入未来上下文 | 撤下，直接共享读取 410 |
| Artifact withdrawn | 原版本审计可读 | 409，不新建版本或关联 | 撤下，直接共享读取 410 |

来源正文隐藏优先于上表其他可读历史。源 Session 归档不改变已独立确认的 Evidence/Task 的合法性；新 Run 直接使用 archived Session 作为 Context 仍被拒绝。消息响应中的已隐藏 Evidence 只保留来源元信息，去掉 findings 并标记 body_hidden；引用它生成的 assistant 正文隐藏，独立的用户问题保留，数据库冻结快照不改写。Artifact、Proposal、Task、Run、掌握建议和聚合视图核对持久化来源，不能从模型正文猜测关联。

内容生命周期确认阻止其活动 Session、依赖活动 Run 和未处理审批；依赖包括同 Workspace 跨项目冻结 Evidence，以及没有直接 session_id、通过源 Run/快照保留 Origin 的历史评价。只处理选中内容的依赖，不要求无关 Project 活动全部停止。正式库保留现有内容和未知用量，不执行历史数据清理。

## S0：内容身份与 Session 产品合同（2026-10-10）

### 内容身份与关联

- **C01 独立身份**：Learning content、Work Task、Material、Session、Artifact、Evidence 均视为独立内容实体。它们可以关联 Learning、Work、Project 或 Space，关联不能重定义其身份、来源或历史。这里的 Content 是产品概念，不是新表或基类设计。
- **C02 非强制组织层**：Project 面向复杂长期目标；Space 是其中可混合学习、阅读、任务、讨论与规划的工作区域。Learning / Work 可独立使用，不能要求先创建或选择 Project Space，也不能用隐式默认 Space 掩盖强制归属。
- **C03 多处关联**：同一个 Python Fundamentals 可以关联 Protein Research 与 AI Development，仍是同一实体。使用关联模型，不将已有内容搬进项目，不为每个项目创建内容副本；相同标题也不能被 AI 自动合并为同一内容。
- **C03a 共享版本流**：同一个 Learning 条目的所有关联入口使用同一身份和共享的当前版本流；从 Project/Space 打开的是原条目，不产生按上下文隐藏分叉。S2-LA 当前实现复用原 Learning ID、元信息与版本流；不涉及掌握度或其他项目状态共享。
- **C03b 关联展示去重**：同一 Learning 条目可关联多个 Project/Space。Space 关联在其所属 Project 的汇总视图中去重，具体 Space 仍显示该关联；各入口均指向同一内容身份。S2-LA 已为独立 Learning 条目实现关联记录、Workspace 校验及对应组织只读展示；旧项目 Graph 关联仍不在本批范围。
- **C04 Space 内创建**：已确认方案 B；用户可在 Space 内直接创建节点、任务、材料、Session 和明确范围的 AI 工作流。创建位置记录为来源或组织关联，不能变成排他所有权或改变原有独立入口。完整工作流及支持的 Agent 动作须另获批次批准，不自动授权执行。
- **C05 内容与状态分离**：内容、材料、Session、学习证据、生成成果可共享；通用学习与各项目的掌握度/进度可以不同。AI 可引用获准证据，但不得自动同步状态。五级掌握度、用户确认、版本化内容及证据许可规则保留；示例百分比不是新增指标授权。

```mermaid
flowchart LR
    L[Learning：独立使用] --- C[独立内容身份]
    W[Work：独立使用] --- C
    C --- A[Context / Association]
    A --- P[Project：复杂目标]
    A --- S[Space：多类内容工作区]
    P --> S
```

此图表达产品关系，不决定数据库字段、API 路径或授权策略。关联可用性仍须由后端验证，不自动授予原文件、网络或执行权限。

### 关联与内容生命周期

| 操作 | 已确认的产品结果 | 不允许的隐含后果 |
| --- | --- | --- |
| 移除内容与 Project / Space 的关联 | 内容、学习历史、证据、来源及其他关联保留；例如从 Protein Research 移除 Python Fundamentals 后仍可从 Learning 使用 | 搬迁、复制、删除内容，或重置其他上下文的掌握状态 |
| 删除 Project | 删除该组织上下文及对应关联；独立内容、共享学习记录、Session 及其历史仍保留 | 把项目删除解释为内容删除许可，级联清除共享记录或关联材料文件 |
| 删除 Space | 移除该工作区域的关联；内容、其他关联与历史 Session 保留 | 静默删除 Session 或把旧讨论重绑到别的 Space |
| 显式删除 Content | 独立操作；先展示受影响的工作流、Project / Space、Session、证据与成果引用，再确认影响 | 借移除关联或删除组织上下文绕过确认；把历史事实追写成未发生 |

删除组织上下文后，历史消息仍展示当时的来源事实。若当前 Context 已不可用，应明确提示并由用户选择有效上下文后继续；不能静默改绑、自动调用模型或启动任务。显式删除内容后的正文清理、审计留痕及相关引用失效边界尚待确认，本合同不预设保留已删除正文。

### Session 身份、Origin、Context 与 Association

Session 是长期互动过程，保留独立身份、对话历史、决策、生成成果、证据与 origin，不只是 Project / Space 的子对象。

| 概念 | 含义与示例 | 连续性要求 |
| --- | --- | --- |
| Origin | 创建来源，例如 Learning / Python Fundamentals | 保留为历史事实，不因关联、继续或项目删除改写；旧来源缺失时标记未知，不按当前 Context 猜测 |
| Context | 用户当前为何继续，例如 Protein Research / Model Experiment Space；也可为独立 Learning 或 Work 场景 | 可变；在新上下文继续前显式展示并记录所采用上下文，不能与当前屏幕所在页混为一谈 |
| Association | Session 在哪里有用，例如 Python Learning、Protein Research、AI Development | 可有多个；新增或移除关联不改变 Session 身份、Origin 或既有历史 |
| Focus | 本次讨论或动作具体面对的节点、材料、练习或任务 | 与当前使用上下文共同校验；不替代 Origin，也不把其他关联一并加载成当前事实 |

- **S01 历史不可追写**：切换 Project / Space 不改写旧消息、决策、成果来源、证据或执行快照；先前讨论保持当时含义。
- **S02 显式继续**：继续同一 Session 时保留身份；采用新 Context 必须显式记录该变化，让后续讨论可追溯到当次使用场景。切换页面或增加关联不等于批准上下文切换、推理或执行。
- **S03 请求边界**：消息与执行仍冻结提交时的有效上下文；迟到结果属于原请求快照，不能覆盖新 Context 或移动旧回答。前端展示、模型输出和任意 ID 都不能代替后端验证。
- **S04 生命周期独立**：删除 Project / Space 不静默删除历史 Session；Origin 与历史快照继续可追溯，失效 Context 显示为不可用而非自动重绑定。
- **S05 状态分离**：Session 保存互动连续性，ExecutionRun 保存执行事实；继续、切换或分享 Session 不代表测试通过、产品验收、掌握状态改变或任务已完成。
- **S06 已有保护保留**：并发版本校验、请求去重、草稿冲突保护、证据引用许可、答案隔离、预算以及文件/网络/执行授权仍有效。新关联模型需要相应合同调整，不能直接删除现有归属检查。

目标的 Origin / Context / Association 是产品概念，当前未据此增加字段、表、端点或自动记忆流程。上下文记录如何持久化、多标签页如何协调及执行并发锁如何重新定位，列为未来实施调查，不能在 S0 假定已经解决。

### S0 时的模型差距与未决事项（历史调查）

| 分类 | 当前证据 / 差距 | 后续责任范围 |
| --- | --- | --- |
| 可复用 | 既有 UUID、不可变内容/成果版本、消息快照、来源记录、证据许可、Space 组合能力及同项目 space_material/space_artifact 关联 | 保留并复核覆盖；已有局部关联不等于支持跨项目独立内容，不重复造对象或状态机 |
| 冲突 | Learning / Work 页面依赖 selectedSpace；Session、Task、LearningGraph 强 Space 绑定 | 导航、Session、学习与 Work 的责任模块；恢复独立路径需先批准最小合同 |
| 冲突 | ProjectEntity 的项目外键和删除清理；Material / Artifact 的同项目关联限制 | 归属与关联服务、删除事务和关联文件清理；组织删除不得成为内容删除 |
| 冲突 | MasteryState 对 user / node / competency 唯一，复用同一节点时不能存多个上下文状态 | 学习状态合同与未来迁移；保留共享身份、分别保存状态 |
| 冲突 | 0005 把旧 Conversation、Practice、Task 绑定到默认 Space；旧 Spec 将固定 Space 当 Session 身份边界 | 冻结迁移及历史映射必须重审；现有 0006 head 不自动成为正式目标 |
| 待调查 | 独立创建、跨上下文继续、版本与并发、删除失败补偿、旧记录精确映射及恢复 | 当前只是静态差距识别，须在获批批次用隔离数据和运行证据验证 |

该调查后的当前边界：同 Project 各 Space 共用掌握状态；跨关联 Project 的状态矩阵仍未交付。正文与派生历史的访问由上方软生命周期规则执行；物理清理、来源外键解绑和跨上下文续聊没有在本轮实现，不能补写为已交付。

### Future Consideration：Memory System

- Status: Deferred
- Reason: Requires stable Content Identity, Context Model and Session Lifecycle.
- Future evaluation: User Memory、Project Memory、Session-derived Memory、Retrieval Strategy、RAG。

Memory System 不属于当前 v0.3 Stabilization。S0 不设计或实现 RAG、Vector database、Embedding pipeline 或 Long-term memory architecture；不把 Session 来源、上下文或证据关联自动转成 Memory。后文既有 Memory 规则仅保留为现有能力与历史合同记录，不授权扩展、重构或删除它们。

## S1：独立入口与基本生命周期（L/W/P 基本流程均已验收）

| 对象 | S1 基本生命周期 | 领域边界 |
| --- | --- | --- |
| Learning item | 创建 → 保存 → 列表/读取 → 重开 → 编辑/保存；始终保留同一身份 | 不要求 Project/Space；优先演进现有 LearningGraph，不新增重复主题模型。基本“继续”不是创建/继续 Session、Tutor 或练习 |
| 手工 Work Task | 创建 → 保存 → 列表/读取 → 重开/编辑 → 用户选择 Todo / In Progress / Completed | 不要求 Project/Space/Proposal；手工状态表达组织进度，不代表执行事实、测试、成果应用或执行验收 |
| Project / Space | 创建组织 → 创建工作区 → 浏览结构 → 进入/返回 Space | 组织层不拥有独立 Learning/Task 的排他身份，不强迫两者从 Projects 创建；普通无能力 Space 也可导航 |

手工 Task 可由用户重新改变进度状态，保留身份；旧 Proposal/执行 Task 的 running、waiting_review 等状态不自动映射成用户手工进度，也不能通过手工编辑接口覆盖旧执行事实。执行授权、Run 状态、成果验收与手工 Completed 分开记录；创建/编辑/改状态不创建 Run、不调用模型、不写预算或成果。

S1-L/W/P 依次独立审批与验收。S1 排除 Tutor、Practice、Assessment、自动掌握更新、执行系统、Memory 和重大架构重设计；不新增全局 Session 发现、resume、Context 写入或跨项目共享实现。S0 的 Content Identity / Association、Session 独立 Origin / Context / Association、历史不可追写及 Deferred 规则原样继续有效；后续能力不是 S1 基本流程的前置要求。

本节的完整生命周期方向不自动批准后续表/字段/API 或正式数据迁移。S1-L/W 的已批准最小字段见下节；S1-P 仅验收组织结构浏览，不含后续内容关联/生命周期。S2-LA 已增加独立 Learning 关联；旧项目 Graph 的多处关联、其他内容类型、状态隔离、旧数据映射及完整组织删除安全仍待各自批次审查，不能宣称已经修复。

### S1-L 当前持久化模型（2026-10-10）

复用现有 LearningGraph UUID，不新建 Topic/Content 表；新增冻结 revision 为 `20261010_0007_learning_identity`，0004–0006 原迁移不变。

| 字段 | 当前事实与约束 |
| --- | --- |
| id / created_at / updated_at | 稳定身份；迁移保留旧值，元信息保存只更新 updated_at |
| workspace_id | 必填合法 Workspace FK，供访问归属；浏览器不能指定或修改 |
| space_id | 可空；新独立条目为 NULL，旧组织图仍保留原 Space FK 与单 Space 唯一关系 |
| title | 必填、去首尾空白，1–200 字；旧图以当前 Project 名称作显示，不把它当历史原名或 Origin |
| goal | 新 API 可空字符串，最多 20,000 字；旧 goal 原文不因迁移截断 |
| revision | 元信息版本，初始 1，PATCH 原子比较/递增；与 GraphVersion 的地图版本分别维护 |
| origin | 服务端维护：独立 Learning 新建为 learning，缺少创建时不可变证据的旧图为 unknown；不从当前关系猜测 |
| active_version_id | 独立新建为空；旧图保留原值、地图版本/节点及引用 |

独立条目 API 仅访问当前 Workspace 且 space_id 为 NULL 的条目；不把组织空地图列成个人学习条目，不经此 API 修改组织图。旧 Graph 创建责任点补齐新必填事实，其地图/能力/Session 路径保持原合同。S1-L 当时不提供关联或删除；S2-LA 为独立条目增加关联，仍不提供内容删除。旧 Space → Graph 级联仍存在；只有新独立条目脱离组织 FK，不能把这项局部改动宣称为完整内容生命周期已安全。

### S1-W 当前持久化模型（2026-10-10）

复用 Task 身份和现有表，冻结 revision `20261010_0008_work_identity` 接在 0007 后；只在 Task 覆盖可空 Project 字段，不修改 ProjectEntity 或 Session/Run。旧 UUID、全部原 Task 列、执行状态、时间与 Run 引用保留；旧合法 Proposal 任务分类为 proposal，历史 origin=unknown，不把当前关系冒充创建来源。

| 字段/模式 | 当前事实与约束 |
| --- | --- |
| workspace_id / revision | 合法 Workspace FK 与 >=1 元信息版本；当前 Workspace 访问、原子 CAS；客户端不能指定归属 |
| creation_kind / origin | manual 新建 origin=work；当前确认 Proposal 新建 origin=proposal；历史无不可变创建证据时 unknown；由服务端维护 |
| manual 关联 | project_id / space_id / proposal_id / session_id 全为空；独立任务不附加默认组织，不复制身份 |
| manual 正文与状态 | title 1–200 字且非空白；说明与完成标准空字符串合法、各 <=100,000；planned / in_progress / completed 表达手工组织进度，可反向修改 |
| proposal 关联与状态 | Project/Space/Proposal 必填，Proposal 唯一性保留；planned / running / waiting_review / completed 为旧执行语义，不能用手工编辑改写 |

模式、关联形态和允许状态同时由数据库约束保护；manual 执行请求在任何执行准备前拒绝。新 API 与旧 Task 读取对手工任务都校验 Workspace；独立 CRUD 没有 Session、执行、预算或成果副作用。0008 只在隔离数据验证；从已验收的 L 数据副本升级后，全表行摘要一致，旧 Task/Run 数据另由合成真实 SQLite 夹具验证。原 Learning 验收库和正式库未迁移，不提供破坏性 downgrade。

### S2-LA 持久化模型与当时验证范围（2026-10-10）

追加冻结 revision `20261010_0009_learning_associations`，接在 `20261010_0008_work_identity` 后。新增 `learning_graph_association`，只为既有独立条目保存 Project 或 Space 的组织关联；不改变 `learning_graph` 的 ID、Workspace、正文、元信息 revision、地图版本、来源或掌握状态。

| 字段/约束 | 当前事实 |
| --- | --- |
| graph_id | 必填 LearningGraph 外键；删除条目时关联记录随之删除，但本批没有内容删除 API |
| project_id / space_id | 恰有一个非空；分别外键到 Project / Space，组织删除只清理关系记录 |
| 去重 | `(graph_id, project_id)` 与 `(graph_id, space_id)` 唯一；同一条目可同时直接关联 Project 和其多个 Space，Project 汇总视图按条目去重 |
| 访问边界 | API 只接受当前 Workspace 的独立 Learning 条目及目标 Project/Space；跨 Workspace 返回 NOT_FOUND；不能通过关联 API 改写内容身份或 Workspace |
| 展示 | Project overview 的 `learning_items` 汇总直接 Project 与其 Space 关联并去重；Space overview 仅显示其自身关联；入口读取与编辑原 Learning ID |

0009 初次仅在隔离迁移测试验证，后来随 S6 正式切换。迁移添加表、外键、CHECK、唯一约束和索引；downgrade 拒绝删除可能含用户关联数据的表。掌握度/进度作用域、旧组织 Graph 关联、Session、AI/练习及内容删除不属于当时 S2-LA 批次。

## 关系与唯一职责

以下关系图保留 2026-10-09 强 Project / Space 归属设计，用于对照旧组织内容的源码与迁移，不是新的目标关系图，也未画出 S2-LA 新增的独立 Learning 关联表。与 S0 合同冲突的边只作差距证据，不得用于执行授权；非冲突的职责与安全规则继续保留。

```mermaid
flowchart TD
    U[本地 User] --> W[默认 Workspace]
    W --> P[Project]
    P --> S[Space：名称与功能组合]
    P --> MAT[Material：不可变导入快照]
    P --> ART[Artifact]
    ART --> AV[ArtifactVersion]
    S --> SES[主题 Session]
    SES --> MSG[Message]
    P --> CTX[ContextSnapshot：项目 / 分区 / 会话作用域]
    SES --> CTX
    SES --> DRAFT[SessionDraft]
    S --> G[LearningGraph]
    G --> GV[GraphVersion]
    GV --> NR[节点版本与关系]
    N[LearningNode：稳定身份] --> NR
    N --> PR[Practice]
    PR --> PA[PracticeAttempt]
    PA --> AS[Assessment：评价证据]
    AS --> MP[掌握度建议]
    MP -->|用户确认| MS[项目内掌握状态]
    S --> PROP[Proposal]
    PROP --> T[Task]
    T --> RUN[ExecutionRun]
    AG[AgentDefinition：角色与策略版本] --> RUN
    SES --> RUN
    RUN --> EV[RunEvent / Approval]
    RUN --> ART
    U --> MEM[已确认个人 Memory]
    P --> PMEM[项目 / 学习 / Session Memory]
```

职责约束：

1. Project 管复杂目标，Space 管项目内组织；内容身份与使用关联分开，两者不赋予文件或网络权限。旧“项目资产归属”不能继续解释为内容的排他所有权。
2. Session 管长期互动及其可追溯上下文；ExecutionRun 管一次执行的事实、状态和副作用。
3. LearningNode 管能力身份；节点版本管描述；MasteryState 管用户已确认的掌握情况。
4. Assessment 管证据；候选评价和测试通过均不能直接成为掌握状态。
5. AgentDefinition 管角色策略；Model Gateway 管推理、Prompt 和费用；Execution Manager 管执行器与原生权限。
6. Material 管输入材料和来源；Artifact 管输出成果与版本，两者不合并。
7. 已确认个人 Memory 是学习偏好、沟通偏好的真源；ProviderConfig/Budget 是模型设置与用量限制的真源，不复制到 User JSON。

## 当前持久化实现记录（非 S0 目标 Schema）

### S2-B/C 有限实现：关联与保留标识（2026-10-11）

0012 在 0011 后冻结追加五张表，不重建既有内容表，不改变 LearningNode/Task 归属或 CHECK，不改变 mastery_state.scope_key。四张关系表为 `material_association`、`session_association`、`assessment_association`、`artifact_association`：原对象 ID 外键、project_id/space_id 恰一种目标 CHECK、对象/目标唯一约束、关系目标删除级联、必要索引。Project 汇总去重，Space 只显示自己的关系；同一 Workspace 内原内容/版本流不搬迁、不复制。

第五张 `content_retention` 保存 `(kind,content_id,source_project_id)` 唯一保留标识（kind 包含上述四类及 graph），来源 Project 外键 RESTRICT。这是用户已批准的临时删除保护，不能作为内容身份、可见性或权限真源；移除关联不移除标识。来源组织及真实 FK/冻结历史/证据/Run 文件依赖暂不能删除，返回明确 409；完整解绑和旧内容生命周期留 S5。只识别实际 FK、有效 kind 的快照焦点、冻结证据 ID 与历史关联；不从模型正文、findings、manifest、Run payload 等任意 JSON 制造删除限制。

Material/Session/Assessment/Artifact 仍保留原 Project 字段与级联定义，通过上述保护阻止受保留内容被来源删除破坏；这不是独立生命周期迁移完成。Material 的历史来源粒度仍是原 Project，不推断或伪造缺失的 Origin Space。Space 内新导入的当前 Space 组织关系独立保存。Session 的 Origin 是原 project_id/space_id，共享只读入口保持消息/快照不变；跨 Context 继续未实现，明确回到仍可用的原 Space 后才继续。

C manual Task 复用 S1-W 模式：四个归属字段为空、Origin=work，创建位置只写 TaskAssociation。C 手工节点仍属于原 Space Graph，以草案→用户确认生效，保留旧节点/边；Node 自身独立身份/跨项目掌握矩阵仍是未交付边界。证据需用户确认许可，成果需 accepted/project；共享不改变掌握度、运行或文件应用权限。该批迁移保真与降级拒绝使用隔离库，正式库随后在 S6 切换。

以下表和流程记录持久化实现，便于识别改动范围；必填 project_id/space_id、同项目限制、固定 Session Space 及历史回填语义仍需按上方合同重新评估。S2-A 的 scope_key 有限实现已在 4.3 节同步，对应 API 请求/响应见 API_CONTRACT.md；不能单凭文档同步认定目标产品合同全部落地。尚未实施的目标字段、接口与迁移须在获批范围内审阅，不能照抄本节直接切换正式库。

所有新增实体采用 UUID 字符串主键、UTC ISO 8601 时间；日预算继续按 Asia/Shanghai。业务枚举用命名 CHECK 约束；外键、唯一约束和索引显式命名。JSON 仅用于知识点、受校验的内容与不可变上下文，不用于替代核心对象身份及关系。

### 4.1 身份、项目与分区

| 表 | 字段与规则 |
| --- | --- |
| local_user | id、name；本轮仅一位本地用户，不包含密码或云端认证 |
| workspace | id、owner_user_id、name；初始化一个默认工作区；本轮不提供新增工作区入口 |
| project | 保留 title/goal/stage；增加 workspace_id、description、status；status 为 active/paused/completed |
| space | project_id、name、preset、capabilities、status、revision；capabilities 为 learning/reading/work 的去重组合；status 为 active/archived；revision 初始为 1 |
| space_material | (space_id, material_id) 唯一；双方必须属于同一 Project |
| space_artifact | (space_id, artifact_id) 唯一；双方必须属于同一 Project |

新 Project 默认创建 Learning（learning+reading）与 Work（work+reading）两个 Space。允许新建、改名、调整功能和多个同模板分区。名称在同一项目内精确去重，先去除首尾空白。preset 只记录创建来源，之后不驱动权限。

有地图、会话或任务的分区采用归档；归档后历史可读，新建工作需先恢复分区。关闭某项功能前，若仍存在该功能的业务对象，返回 `SPACE_CAPABILITY_IN_USE`，不通过隐藏入口丢失访问路径。

改名、功能调整、归档和恢复均要求 expected_revision，同一事务比较并递增 Space.revision。尚无版本、节点或练习的空图主体不阻止关闭 learning；可在该事务中删除空主体，重新开启时重新初始化。

Project.stage 继续使用 learning/exploration/prototype/work/completed。新 status 与 stage 分别展示；status 不替代 Task/Run 的执行校验。历史 stage=completed 的项目初始化 status=completed，其余为 active。

### 4.2 地图、节点与版本

| 表 | 字段与规则 |
| --- | --- |
| learning_graph | space_id 唯一、goal、active_version_id；一个启用 learning 的 Space 对应一张图 |
| learning_graph_version | graph_id、version、status、source、base_version_id；(graph_id,version) 唯一；draft/confirmed/rejected |
| learning_node | graph_id、project_id；节点的稳定身份；不以标题或语言名称做全局主键 |
| learning_node_revision | node_id、revision、competency_version、title、objective、knowledge_points；(node_id,revision) 唯一，不可变 |
| graph_version_node | graph_version_id、node_id、node_revision_id、position；一个图版本内 node_id 唯一 |
| graph_edge | graph_version_id、source_node_id、target_node_id、kind；kind 为 contains/prerequisite，同一边去重 |

边方向：contains 从父节点指向子节点；prerequisite 从前置能力指向后续能力。边两端必须属于该版本；禁止自环；两类关系分别无环；contains 中一个节点至多一个父节点，允许多个根。

前置关系提供提示，不禁止用户跳学。没有结构信息的旧路线迁为有顺序的平级节点，不能从数组顺序编造前置关系。

能力目标 objective 或 knowledge_points 改变时，新增 competency_version；只有标题或显示位置改变时沿用该能力版本。所有变更通过新图草案展示差异，用户确认后才改变生效版本。确认请求包含 expected_active_version_id；已确认同一版本的重试返回同一结果，基准版本变化返回 409。

旧已确认版本保留 confirmed 状态且可继续阅读。新版本未采用的节点仍保留历史引用。进度只展示状态分布及“已评估/能够应用”的节点数量，不把节点完成数当理解百分比。

### 4.3 掌握度和证据

| 表 | 字段与规则 |
| --- | --- |
| mastery_state | user_id、project_id、node_id、competency_version、scope_key、level、revision、source、confirmed_at；(user_id,node_id,competency_version,scope_key) 唯一；scope_key 非空 |
| assessment | project_id、node_id 可空、node_revision_id 可空、session_id 可空、attempt_id 可空、context_snapshot_id 可空、kind、findings、source_run_id 可空、confirmed_by_user、confirmation_revision、confirmed_at 可空 |
| mastery_proposal | node_id、competency_version、assessment_id、base_mastery_revision、suggested_level、reason、status；pending/confirmed/rejected |

level 为 unknown/learning/understood/applied/mastered。界面依次显示“未评估、正在学习、基本理解、能够应用、熟练掌握”；unknown 不表示用户没有能力。

S2-A 源码已实现通用 `general` 与 `project:<id>` 两类作用域，同 Project 各 Space 共用；没有新增 Space 独立掌握状态。0011 将既有行回填为 `project:<原 project_id>`，保留原列与行，不制造通用状态；副本对账使用双向 EXCEPT、外键与完整性检查，downgrade 拒绝。API 默认节点原 Project，目前只允许通用或该 Project；跨关联 Project 的独立状态矩阵仍未交付，不能据此宣布 C05 全部实现。LearningNode 的归属字段与约束保持原样；正式库已在 S6 升级到 0014。

B/C 当时发现的生命周期缺口来自来源 Project/Space 的 CASCADE 外键，故先实现来源物理删除的 409 保留保护。S5 随后追加组织与内容软生命周期，保留来源、审计及账务；并未物理解绑这些外键。不能把“移除关联后内容仍在”外推为“任意物理删除来源组织安全”。本轮只封闭软生命周期访问绕过，实际实施与证据见活动计划。

Assessment.kind 为 practice_test/tutor_evaluation/self_report/legacy_import。测试报告如实保存测试数、错误及输出；AI 评价保存实际证据及局限；自评注明用户来源。没有足够证据时 AI 可以输出“不足以判断”，不生成强制等级。

practice_test、tutor_evaluation、legacy_import 默认 confirmed_by_user=false；用户主动提交的 self_report 为 true。该标记表示用户允许把此评价作为学习证据引用，不能证明测试覆盖全面或 AI 判断正确。评价正文不可变，用户可单独确认或撤销引用许可；confirmation_revision 初始为 1，更新用 CAS 并递增，相同决定重试不重复写入。撤销不删除原评价或历史调用快照，只排除未来选入，并令已保存的相关 Navigator 建议过期。

“评估掌握情况”由用户主动请求 Tutor，生成 assessment 与可选 mastery_proposal。确认建议时，在同一事务中校验节点能力版本与 base_mastery_revision；过期返回 `MASTERY_CONFLICT`，不覆盖状态。人工调整走同一状态服务，生成 self_report 和审计记录。查看节点、测试通过或恢复 Session 均不自动提升等级。

确认掌握建议同时确认其关联 Assessment 的引用许可；拒绝掌握建议不改变该许可。即使评价为“不足以判断”且没有掌握建议，也可单独确认其引用许可。单独确认评价不能更新 MasteryState。

新的能力版本默认 unknown；此前能力版本的状态继续可查。旧目标的评价可以作为历史证据，但不能直接确认成新目标的等级。

### 4.4 Session、消息、上下文和草稿

| 表 | 字段与规则 |
| --- | --- |
| session | project_id、space_id、title、status、revision、current_focus、summary 可空；active/paused/completed；revision 初始为 1 |
| message | 保留正文/role/run_id/时间；增加 session_id、seq、context_snapshot_id、request_id 可空；(session_id,seq) 唯一，用户消息 (session_id,request_id) 去重 |
| context_snapshot | scope、project_id 必填、space_id 可空、session_id 可空、focus、resolved_context、evidence_refs、source；内容不可变 |
| session_evidence | (session_id,assessment_id) 唯一；保存用户选入的证据，不复制评价正文 |
| session_draft | session_id、kind、target_id、content、revision；(session_id,kind,target_id) 唯一 |

focus 使用判别类型：space、node、material、practice、task。node 包含 graph_version_id/node_id/node_revision_id；material 包含 material_id/path/start_line/end_line；practice 与 task 包含其 ID。引用均需属于当前项目及分区的地图、任务或已关联资料。

每次消息、评价、练习和 Task Run 入队前，由后端解析 focus 并冻结快照。不能把浏览器提交的节点标题、状态或工具权限当事实。读取当前焦点用 current_focus；还原历史用该记录的 snapshot。迟到的回答仍归属于原请求和快照，不移动当前焦点。

快照 scope 为 project/space/session：project 不带 space_id/session_id；space 必须带 space_id 且不带 session_id；session 必须带二者并校验归属。Navigator 无 Session 时冻结项目或指定分区上下文；图生成与练习在无 Session 时冻结其所属分区上下文。有明确 Session 的请求使用 session 作用域。任何服务都不能为满足快照约束隐式创建 Session。

Session 的证据选择通过完整替换 assessment_ids 更新 session_evidence；要求 expected_revision，和 Session.revision 在同一事务比较并递增。只允许同 Workspace 内已获引用许可的证据；每次调用再检查许可，并在快照保存当时的摘要及确认版本。撤销许可、显式删除内容或版本冲突时提示用户重新选择；历史快照不追写。来源 Project / Space 删除不等于独立证据或 Session 的删除授权，旧项目级正文清理预期须按 S0 生命周期重审；显式内容删除的清理边界尚待确认。

Session 保留一条主题消息流，消息显示当时的节点/任务及角色。完成的 Session 历史可读，继续工作由用户显式恢复为 active。退出页面不自动结束会话。服务重启保持 Session 数据，并按现有规则把遗留 Run 标为 interrupted。

summary 本轮为用户编辑的主题摘要，通过 Session PATCH 保存，不后台调用摘要模型。消息提交携带 expected_session_revision；如果其它标签页已改变焦点或证据选择，返回 VERSION_CONFLICT，刷新上下文后由用户重发，不能把屏幕上节点 A 的问题发送给节点 B。

草稿首轮支持 message_composer 与 practice_code。前端编辑后 750ms 自动保存，并在失焦或应用内切换前尝试保存；显示“未保存/保存中/已保存”。恢复加载最后成功保存的版本。更新包含 expected_revision；冲突返回 `DRAFT_CONFLICT`，保留当前编辑缓冲供比较，不静默覆盖。断网或强制关闭前尚未成功保存的内容不承诺恢复。

2026-10-14 R1 的 AI 方案目标复用 message_composer 的 proposal_request target，与普通对话 default target 分开；不新增 Schema 或修改 Session 身份/焦点。用户明确选择当前 Work Space 的会话，或保存时显式创建“方案起草”会话；已完成会话只读。首次选择保存位置后，目标编辑延迟 750ms 自动保存，离开时仍有未保存内容则提示放弃。浏览器只记选择的会话 ID，目标正文和 revision 以现有 session_draft 为准；保存目标不形成 Proposal、Task 或模型费用。

同一 Session 同时最多一个 active chat Run；用户提交有 request_id，重复请求返回原 message/run。编程任务与阅读会话可并行，但仍受同项目写 Run 限制。

### 4.5 练习、资料、任务与成果

| 表 | 字段与规则 |
| --- | --- |
| practice | project_id、space_id、node_id 可空、node_revision_id 可空、title、instructions、type、difficulty 可空、source、source_run_id 可空；实际支持 type=coding |
| practice_coding_config | practice_id 主键、language=python、runner=python-unittest、starter_code、solution、test_code |
| practice_attempt | practice_id、session_id 可空、context_snapshot_id 可空、submission、run_id、status、stdout、stderr、exit_code；Python submission 为 language/code |
| material / annotation | 保留现有字段；Material 的一次导入对应一个不可变快照，重新导入创建新 Material；标注不改指向新文件 |
| proposal | 保留已有字段；增加来源 space_id、delivery_space_id 可空、session_id 可空；确认后仍锁定，重复确认不产生重复任务 |
| task | 当前字段与模式见 S1-W 小节：manual 独立且无组织关联；proposal 保留旧来源/交付约束及一个确认 Proposal 对应一个 Task。共享/组织删除安全仍待后续阶段 |
| artifact | project_id、origin_space_id 可空、session_id 可空、task_id 可空、node_id 可空、source_run_id 可空、creator_kind、creator_user_id 可空、kind、title、status、visibility、current_version_id |
| artifact_version | artifact_id、version、content 可空、file_relpath 可空、content_hash、source_run_id 可空；(artifact_id,version) 唯一，不可变 |

difficulty 为可空的 1–5 整数，旧数据缺失时保持未知。F2新增coding/quiz/writing文本点评适配；speaking/experiment仍拒绝无适配器提交，不展示伪运行入口。

代码练习继续通过固定 Python/unittest 命令运行，默认离线，HTTP/API 练习可明确授权联网；默认时长 15 秒、输出 64KiB。测试实际为零项时不能报告“练习通过”。默认题目 DTO 不含 solution；Tutor 上下文不含 solution/test_code。

Proposal.space_id 表示讨论来源，不要求 work 功能。draft 可以不选择交付分区；确认时必须指定同项目内业务状态和生命周期均为 active、启用 work 的 delivery_space_id，Task.space_id 使用该交付分区。组合功能分区可以同时作为来源和交付分区。确认不会移动来源 Session；Task.session_id 只在该 Session 与交付分区相同且用户明确选择时关联。

Proposal/执行 Task 状态为 planned/running/waiting_review/completed；manual 手工状态按 S1-W 小节单独校验。queued 对应 planned，执行/审批中对应 running，awaiting_review 对应 waiting_review；失败、取消或中断回 planned，详细失败继续留在 Run。只有验收通过才 completed。状态更新由 runtime/work 服务负责，不能由 Agent 输出任意写入。

Artifact.status 为 draft/accepted；visibility 为 run_only/project。历史回答、差异和报告默认保留 run_only 来源；用户保存笔记或任务产生正式成果后进入 project 列表。任务代码先注册 draft，验收事务完成后才 accepted。用户直接保存的文档标明 user 来源，不伪造 Task 验收。

文件版本只能由后端从已验证的任务副本或成果目录登记；浏览器和模型不能提供任意宿主绝对路径。新增文件成果保存到应用 data/artifacts 下并校验相对路径、哈希和 reparse point。现有原项目应用仍执行原始哈希校验与文件回滚。

### 4.6 Agent 与 Memory

本节记录既有 Agent / Memory 能力。新 Memory System 的 Deferred 状态由上方 S0 合同管理，本节不属于新的 Memory 架构方案或当前稳定化实现范围。

AgentDefinition 包含 role、version、context_policy、tool_policy、prompt_purposes、status；(role,version) 唯一。初始化 Tutor/Coder/Navigator 的第一版，定义不可变，新策略创建新版本。本轮没有用户自定义策略入口。

ExecutionRun 增加 session_id/context_snapshot_id/agent_definition_id，可空以承载没有可靠绑定的历史记录。新 AI Run 必须具备 Agent 和 context_snapshot，session_id 根据快照作用域可空；原生 practice Run 同样冻结题目/提交上下文，不消耗模型 Token，agent_definition_id 可空。Prompt 的实际版本继续以 UsageRecord.prompt_version_id 核对。UsageRecord 的字段及核账语义保持不变，新增角色/Session 归属通过 Run 关联查询。

| Agent | 可用输入 | 允许结果 | 执行边界 |
| --- | --- | --- | --- |
| Tutor | 当前 Session、节点版本、题目、真实尝试、已确认记忆及用户选入的学习证据 | 回答、分级提示、地图/练习/方案草案、评价建议 | 不使用原生命令，不确认路线或掌握度，不提前读取参考答案 |
| Coder | 已确认 Task/Proposal、明确材料快照、项目记忆和实际授权 | 开发讨论、任务副本修改、差异与测试成果 | 原生 L0/L1 与联网授权独立；验收前不应用到原项目 |
| Navigator | 项目结构、当前地图/掌握度、最近 Session、任务、待确认事项与选入证据 | 至多三条下一步建议 | 没有原生工具，不修改路线、记忆、掌握度，不启动任务 |

角色由后端 action 注册表选择：图/练习生成、提示、材料讲解、掌握评价和 Proposal 草案使用 Tutor；Task 原生执行与 Task 焦点中的开发讨论使用 Coder；下一步建议使用 Navigator。普通 Session 对话在启用 work 且未启用 learning 的分区使用 Coder，其余使用 Tutor；所有聊天均无原生工具，只有明确创建 Task Run 才进入执行器。角色名称不能授予权限，组合分区也不能通过聊天直接执行代码。

MemoryCandidate/MemoryEntry 继续作为统一 Memory 领域的两类记录。新增 user_id/workspace_id/session_id/node_id 可空及结构化 origin；Entry 增加 confirmed/expired 状态。候选仍使用 pending/confirmed/rejected，历史 conversation layer 映射为 session layer。无法识别旧来源时保留 source 文本，不猜测 Session 引用。

已确认个人记忆跨项目可用；其他层按项目及相关 Session/节点过滤。候选、expired 和 deleted 记忆不进入长期上下文。confidence 可空且仅表示建议置信信息，不能控制权限或替代确认。

跨项目学习证据首版采用用户显式选入：Session 或 Navigator 请求携带 assessment_ids；后端仅接受同一工作区中用户确认的评价摘要。AI 可以引用其目标、结论和来源，但不能自动写入当前状态。本轮不做全工作区对话扫描、向量检索或自动能力同名合并。

## v0.3.1 U5-A 节点网页资料（2026-10-16）

`LearningNodeResource`是用户保存的网页引用，使用独立`learning_node_resource`表，通过外键关联稳定`LearningNode.id`，不依赖Session或`LearningNodeRevision`。字段为`id,node_id,title,url,revision,created_at,updated_at`；同节点规范URL唯一，标题/URL长度和revision由Schema约束。节点删除按外键级联移除其资料引用；修改节点标题、地图版本、掌握度或学习笔记不会隐式改链接。

资料URL由用户明确提交，后端只校验/规范化并持久化，不抓取页面、不生成Material/Session/Run/Usage、不注入Tutor上下文。前端选中的网页在受限iframe中打开；外部打开保持显式路径。该表是v0.3.1唯一新增业务表，迁移为`20261016_0015_node_resources`。旧节点没有自动提取或回填资料。U5-A开发时0014→0015仅在一致性副本验证；随后经独立授权已完成正式切换至0015，不能将此历史开发记录理解为当前库仍在0014。

## v0.3.2领域增量合同（2026-10-24；合成环境已实施，待统一人工验收）

本轮获批V1–V5，详见活动计划§4.2/4.4。规划内容仍唯一存GraphVersion/节点修订/边，新增LearningPlanWorkspace协调当前Session与候选，LearningPlanSession保存历史归属，LearningPlanRequest保存幂等；候选目标新增可空version.goal，不回填旧版本。工作区revision采用CAS，AI输入冻结候选/active/revision，迟到结果保留历史但不覆盖当前指针。

交互练习保留Practice与有真实Run来源的Attempt/Assessment，新增只含公开definition及私有grading的不可变InteractionConfig、CAS Workspace、EditProposal和幂等StepCheck。定义上限20步骤/20选项/10文件、单文件32000/合计100000字符，标签路径拒绝绝对/驱动器/UNC/上级路径；不据此写本机文件。grading不进入公开详情、Run结果、事件或普通协作上下文。步骤检查只记录确定性反馈，不创建虚假Attempt或掌握度；AI仍走原Run/预算/用量。所有新记录经父Practice/Graph/Session的归属、生命周期与来源校验。0016/0017迁移限隔离数据，旧Python与text-only练习不转换；正式0015保持。
