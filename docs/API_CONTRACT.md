# Learning OS v0.3 API 契约

2026-10-12 当前合同：S1–S6 技术实施与正式切换已有证据，源码与正式库 head 为 `20261012_0014_content_lifecycle`。本轮三项缺陷已修复并自动验证，待最终用户产品验收。2026-10-13 已按用户授权重启正式 8000 的 API/Worker，新合同现在也在正式验收进程生效；保留现有正式数据。证据见 [VERIFICATION.md](VERIFICATION.md)，授权/验收记录见[活动计划](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。真实 Python/Coder/Apply 仍禁用，本轮无付费模型调用。

0009–0012 的初次验证使用隔离数据库，随后经 S6 受控升级正式库至 0014；普通启动仍拒绝隐式升级已有库。下方历史批次描述不能替代本轮运行证据。

## S2-B：材料、Session、证据、成果关联（2026-10-11）

| 方法与路径 | 请求与语义 |
| --- | --- |
| `GET /shared-content?kind=material\|session\|evidence\|artifact` | 默认 Workspace 的可共享候选；证据必须 confirmed_by_user，成果必须 accepted 且 visibility=project。关联不能扩大文件、网络或执行授权。 |
| `GET /shared-content/{kind}/{id}` | `{kind,title,content,origin,associations,read_only:true}`；Material 增加 files，Session 增加原 messages/snapshots/evidence/artifacts，Artifact 增加 versions/current_version。读取不 resume、不创建快照、不生成 Run、不改历史。来源 Project/Space 信息来自原记录，浏览 Context 由当前入口说明。 |
| `GET /shared-content/material/{id}/file?path=...` | 校验默认 Workspace 后复用安全快照读取，拒绝越界路径；不读取或应用原文件。 |
| `GET/POST /materials/{id}/associations` | 读取或新增 Material 关联。POST 请求只有 `{project_id}` 或 `{space_id}` 恰一种，201；不移动文件或复制材料。 |
| `GET/POST /sessions/{id}/associations` | 关联原 Session，不更改 Origin、current_focus、revision、消息或旧快照；跨上下文续聊未包含。 |
| `GET/POST /assessments/{id}/associations` | 显式关联获准证据，不改变掌握状态。撤销后不允许新关联或新选入，原历史审计保留。 |
| `GET/POST /artifacts/{id}/associations` | 只允许 accepted/project；所有入口使用同一成果 ID/版本/hash；不提供执行或 Apply 权限。 |
| `DELETE /{materials\|sessions\|assessments\|artifacts}/{id}/associations/{association_id}` | 204，只移除属于该内容的关系；其他内容、关联、历史和保留标识不变。内容不存在、跨 Workspace、关系不属于此内容返回 404。 |

新增关联及创建要求目标 Project/Space 为 active、处于默认 Workspace；跨 Workspace 返回 404，空/双目标返回 422，重复关联返回 `409 ASSOCIATION_EXISTS`，并发关系/目标变化返回 `409 ASSOCIATION_CONFLICT`。不可共享证据/成果返回 `409 CONTENT_NOT_SHAREABLE`；许可撤销后关联列表仍可读取和移除，组织候选/汇总排除不可新引用的对象。

Project/Space overview 新增 `material_items`、`session_items`、`evidence_items`、`artifact_items`；每项为上述 kind/title/content/origin/associations 包装。Project 合并直接关联与下属 Space 关联后按原 ID 去重；Space 只返回自己的关联，保留旧材料/会话/成果字段与旧流程。

**来源保留保护**：`content_retention` 防止来源和历史依赖 Project 被物理级联删除，不授予访问权限。曾共享或新建保留内容，即使移除全部关联仍受保护；`DELETE /projects/{id}` 在清理正文/文件前核对依赖并返回 `409 CONTENT_RETAINED`。S5 已新增下方软生命周期确认接口；物理来源解绑/永久 GC 尚未实现，不使用原 DELETE 绕过保留保护。没有新增 Space DELETE。

## S2-C：Space 内基本创建与原上下文入口（2026-10-11）

| 方法与路径 | 请求与语义 |
| --- | --- |
| `POST /spaces/{id}/tasks` | 复用 WorkItemCreate `{title,instructions?,acceptance_criteria?,status?}`；manual，Origin=work，四个归属字段为空，同事务写当前 Space 的 TaskAssociation，201。独立 Work 可继续管理；无 Run/执行。 |
| `POST /spaces/{id}/materials/import` | `{path}`；安全快照只写当前 Space 的 SpaceMaterial/MaterialAssociation 和来源保留标识，201。提交失败回滚数据并清理本次生成的快照，不修改原文件。 |
| `POST /spaces/{id}/sessions` | 复用 `{title?,focus?}`；同 Workspace/active 校验，同事务写原 Session、当前 Space 关联和保留标识。新建不自动发消息。原 GET/列表/resume/patch 增加 Workspace 校验；继续/修改还需组织 active。 |
| `POST /graphs/{id}/versions`；`POST /graph-versions/{id}/decision` | 手工节点沿原地图草案/确认/CAS 流程；前端追加节点时保留原节点、边和稳定 ID，确认后生效。公开提交固定 manual，不能以 `?source=model` 选择可信后台分支。手工非空候选及用户确认写来源保留标识；不改 Node 归属、掌握状态或 Worker 内部合同。 |

原 Space 的 Session 对话和 Graph 生成入口仍使用既有请求/权限/幂等与候选确认合同；只有用户点击才调用。共享视图只读，继续必须明确回到 active 来源组织；无交互能力的 Space 保留只读查看并提示限制。未扩展跨项目续聊/材料 AI、Practice、自动掌握更新、Run 类型、Worker、预算、执行或 Memory；真实模型与沙箱本轮未运行。

## 通用规则

- 前缀为 `/api/v1`；字段使用 `snake_case`；ID 为字符串。列表返回 JSON 数组，单对象返回 JSON 对象。
- 除 `GET /health` 和独立认证的 `POST /gateway/responses` 外，所有 `/api/*` 请求必须携带 `X-Learning-OS-Control`。缺失或错误返回 `401 CONTROL_AUTH_REQUIRED`。本机 Origin 不构成认证；模型 Run Bearer 只能访问其绑定的 Gateway 调用。
- 错误统一为 `{"error":{"code":"...","message":"..."}}`；字段验证错误可带 `details`。SSE 通过带控制请求头的 fetch 订阅。
- `expected_revision`、`expected_version`、`expected_active_version_id` 和 `expected_session_revision` 是并发控制条件。冲突返回 409，客户端保留编辑缓冲，不自动覆盖。
- 新写入须由后端解析并验证对象归属。浏览器提交的标题、掌握状态、上下文摘要和权限不得替代数据库事实。

## 身份、项目与 Space

| 方法与路径（省略 `/api/v1`） | 语义 |
| --- | --- |
| `GET /profile`；`PATCH /profile` | 返回本地用户资料；只接受名称修改。学习偏好由 Memory 管理。 |
| `GET /workspaces` | 返回唯一默认 Workspace；不提供创建接口。 |
| `GET /agents` | 返回已实现角色及公开版本描述，不暴露私有工具策略。 |
| `GET /projects`；`POST /projects` | 创建可带 `workspace_id`、`description`、`goal` 的项目；省略 Workspace 时使用默认值。新项目建立 Learning 与 Work 两个默认 Space。 |
| `GET/PATCH/DELETE /projects/{id}` | 项目资料、阶段和状态；删除前拒绝仍有活动 Run 或未审成果的项目。 |
| `GET /projects/{id}/overview` | 返回 `project`、`spaces`、`recent_sessions`、旧组织 `graphs`、关联去重后的独立 `learning_items`、`materials`、`practices`、`proposals`、`tasks`、`artifacts`、`runs`、Memory、待处理评价和待处理事项。 |
| `GET/POST /projects/{id}/spaces` | 创建分区；`capabilities` 是 `learning`、`reading`、`work` 的组合。Learning 分区建立空 LearningGraph。 |
| `GET/PATCH /spaces/{id}`；`GET /spaces/{id}/overview` | 读取和更新分区。overview 在旧组织 `graph` 之外返回该 Space 关联的独立 `learning_items`。名称、能力和 active/archived 状态修改必须携带当前 `expected_revision`；被业务对象使用的能力不能关闭。 |

项目 `stage`（learning、exploration、prototype、work、completed）与 `status`（active、paused、completed）分别保存。Learning/Work 是视图和 Space 能力，不是互斥项目状态。

## 独立 Learning 条目（S1-L）

| 方法与路径 | 请求与语义 |
| --- | --- |
| `GET /learning-items` | 当前默认 Workspace 中 space_id=NULL 的独立条目列表，按更新时间降序/ID 排序；不混入组织自动初始化的图 |
| `POST /learning-items` | `{title, goal?}`，201；title 去首尾空白后 1–200 字，goal 省略时为空字符串、最多 20,000 字 |
| `GET /learning-items/{id}` | 读取同一归属且 Space 为空的原条目；不存在、跨 Workspace 或组织图均 404 NOT_FOUND |
| `PATCH /learning-items/{id}` | `{title?, goal?, expected_revision}`；expected_revision 为严格整数且 >=1，原子比较并递增，过期 409 REVISION_CONFLICT；title/goal 显式 null 拒绝，目标空字符串合法 |

返回 DTO 为 `id,title,goal,workspace_id,space_id,revision,origin,active_version_id,created_at,updated_at`。新条目 space_id/active_version_id=NULL、revision=1、origin=learning；Workspace、来源、身份、地图状态及时间由服务端负责。创建/修改拒绝任何额外字段（含归属、来源、审计和状态字段），不创建 Project/Space/Session/Run/Usage。关联操作由下方独立端点负责；本批仍不提供内容删除。PATCH 不能修改组织图，不调用模型；GET/列表只确保既有本机身份，不启动 AI。

客户端遇到保存失败/409 保留编辑缓冲；确认重读后再编辑。创建、保存、列表和重开不要求先访问项目概览或 Runtime。旧组织图仍使用下方 Space/Graph 接口，不能据此认为它们已经支持独立条目的 AI/节点生命周期。

### Learning 条目与 Project / Space 关联（S2-LA）

| 方法与路径 | 请求与语义 |
| --- | --- |
| `GET /learning-items/{id}/associations` | 返回该独立 Learning 条目的关联数组；每项含 `id,graph_id,project_id,space_id,project_title,space_name,created_at,updated_at`。Space 关联的 `project_id` 与 `project_title` 指向其所属 Project。 |
| `POST /learning-items/{id}/associations` | `{project_id}` 或 `{space_id}`，必须且只能提供一个目标；成功为 201。目标与条目必须属于当前 Workspace。重复目标返回 409 `LEARNING_ASSOCIATION_EXISTS`；目标变化冲突返回 409。 |
| `DELETE /learning-items/{id}/associations/{association_id}` | 仅移除该条目下指定关系，成功为 204；不删除或搬迁 Learning 条目、版本或学习历史。 |

数据库使用 `learning_graph_association`，以唯一约束避免同一条目重复关联同一 Project 或 Space，并以 CHECK 约束确保目标恰为一种。一个条目可同时关联某 Project 与其多个 Space；Project overview 的 `learning_items` 汇总并去重，Space overview 只显示自身关联。旧 Space 图仍通过 `graphs` / `graph` 返回，不与独立条目混淆。关联入口返回同一 Learning ID 和共享版本流；移除关联不删除原 Learning 条目。正式库已在 S6 受控切换。

## 独立 Work 手工任务（S1-W）

| 方法与路径 | 请求与语义 |
| --- | --- |
| `GET /work-items` | 当前默认 Workspace 的 manual Task，组织/Proposal/Session 关联均为空，按更新时间降序/ID 排序 |
| `POST /work-items` | `{title, instructions?, acceptance_criteria?, status?}`；201。名称去首尾空白后 1–200 字，两个正文字段默认空字符串、各最多 100,000 字；状态默认 planned |
| `GET /work-items/{id}` | 读取当前 Workspace 手工任务，不存在、其他 Workspace 或旧 Proposal Task 返回 404 NOT_FOUND |
| `PATCH /work-items/{id}` | `{title?, instructions?, acceptance_criteria?, status?, expected_revision}`；revision 严格整数 >=1，原子比较递增；过期 409 REVISION_CONFLICT，不覆盖；显式 null 拒绝 |
| `GET /work-items/{id}/associations` | 返回该独立手工 Work 条目的关联数组；每项含 `id,task_id,project_id,space_id,project_title,space_name,created_at,updated_at`。Space 关联的 `project_id`/`project_title` 指向其所属 Project。非手工任务或不存在的条目返回 404。 |
| `POST /work-items/{id}/associations` | `{project_id}` 或 `{space_id}`，必须且只能提供一个目标；成功为 201。目标与条目必须属于当前 Workspace，否则 404；重复目标 409 `WORK_ASSOCIATION_EXISTS`；目标变化冲突 409 `WORK_ASSOCIATION_CONFLICT`。不接受客户端写 Task 归属、状态、来源或执行字段。 |
| `DELETE /work-items/{id}/associations/{association_id}` | 仅移除该条目下指定关系，成功为 204；不删除或搬迁 Task、其手工状态或其他关联。 |

数据库使用 `task_association`（追加迁移 `20261010_0010_task_associations`，不重建 Task 表、不改既有约束）：唯一约束避免同一 Task 重复关联同一 Project 或 Space，CHECK 约束保证目标恰为一种，`task_id`/`project_id`/`space_id` 外键级联删除。Project overview 的 `task_items` 将直接 Project 关联与其 Space 关联合并去重，Space overview 的 `task_items` 只显示关联到该 Space 的手工任务；两者都只返回 `creation_kind=manual` 且四个归属字段为空的独立任务。删除 Project 只级联清理关联记录，不删除 Task。

DTO 为 `id,title,instructions,acceptance_criteria,status,workspace_id,project_id,space_id,proposal_id,session_id,revision,creation_kind,origin,created_at,updated_at`。新对象关联均为 NULL、creation_kind=manual、origin=work、revision=1；手工状态仅 planned/in_progress/completed（显示 Todo/In Progress/Completed），可由用户来回修改，不代表执行验收。服务端负责身份、归属、来源、模式、版本与时间，额外输入字段全部拒绝。

旧 `GET /tasks/{id}` 对 manual 同样校验当前 Workspace 和手工关联形态；旧 proposal 任务读取路径保留。manual 请求 `POST /tasks/{id}/runs` 在锁项目、冻结上下文、解析 Agent 或建 Run 前返回 `409 MANUAL_TASK_NOT_EXECUTABLE`。手工 CRUD/状态不创建 Project/Space/Proposal/Session/快照/Run/费用/成果，不执行模型、Worker、沙箱或原文件操作；不提供删除或转换为执行任务的 API，组织关联仅通过上述关联接口进行，且不改写 Task 的归属字段与 `creation_kind`。旧 Proposal Task 不能从手工接口编辑或标记完成。

客户端保存失败或 409 保留草稿；旧版本须经用户确认重读后再编辑。Work 自己负责加载/空状态/错误/刷新；Project/Runtime 请求失败不阻断独立入口。

## Session 与冻结上下文

| 方法与路径 | 语义 |
| --- | --- |
| `GET/POST /spaces/{id}/sessions` | 列出或创建主题 Session。新建可带 `title`、`focus`；省略焦点时绑定当前 Space，不调用模型。 |
| `GET /sessions/{id}`；`POST /sessions/{id}/resume` | 返回 Session、焦点、草稿、最近 Run 和已选证据；恢复携带 `expected_revision`，不会自动调用模型。 |
| `PATCH /sessions/{id}` | 更新 `title`、`status`、`focus`、用户编辑的 `summary`；必须携带 `expected_revision`。 |
| `GET/POST /sessions/{id}/messages` | 消息提交包含 `content`、`request_id`、`expected_session_revision`，可带 `expected_draft_revision`；服务端校验焦点和当前已选证据许可并冻结上下文，再返回 `message`、`run`、`draft_cleared` 与 `draft_state`。仅当草稿 revision 匹配时，同一事务清空草稿并递增 revision；不匹配时仍提交消息但保留较新的草稿。相同请求 ID 重试返回原消息／Run，不会清空之后的草稿。 |
| `GET/PUT /sessions/{id}/drafts/{kind}/{target_id}` | 目前草稿种类为 `message_composer`、`practice_code`。PUT 携带 `content` 与 `expected_revision`；不存在的草稿版本为 0。 |
| `PATCH /sessions/{id}/evidence` | 完整替换 `assessment_ids`，携带 `expected_revision`；仅允许同一 Workspace 中已获引用许可的评价。 |

focus 是由服务端验证并规范化的 `space`、`node`、`material`、`practice` 或 `task`。消息和执行快照不可变，迟到回答仍属于提交时的 Session 焦点。一个 Session 同时最多一个活动聊天 Run；浏览器退出不结束 Session。

## Learning Graph、能力与证据

| 方法与路径 | 语义 |
| --- | --- |
| `GET /spaces/{id}/graph`；`GET /graphs/{id}/versions` | 读取地图主体、生效版本和历史候选。 |
| `POST /graphs/{id}/versions` | 保存手工草案。nodes 含唯一 `client_key`、可空 `node_id`、`title`、`objective`、`knowledge_points`；edges 用 `source_key`/`target_key`/`kind` 引用本次 nodes。 |
| `POST /graphs/{id}/generate` | 提交 `goal`、`base_version_id` 和可选 `session_id`，返回生成 Run。Worker 保存仍待用户确认的候选版本。 |
| `POST /graph-versions/{id}/decision` | `confirm`/`reject` 决策携带 `expected_active_version_id`；确认时可提交用户确认的 `goal`。同一决策重试幂等，基准变更返回 409。 |
| `GET/PATCH /nodes/{id}/mastery` | GET 使用 `node_revision_id` 查询参数及可选 `scope`；PATCH 提交 `node_revision_id`、`level`、`notes`、`expected_revision` 及可选 `scope`。响应顶层返回解析后的 `scope`，等级为 unknown/learning/understood/applied/mastered。 |
| `POST /nodes/{id}/assessments` | 用户主动请求 Tutor 评价，提交 `session_id`、`node_revision_id`、`attempt_ids`；返回 `mastery_assess` Run。 |
| `POST /assessments/{id}/decision` | `confirm`/`revoke` 只调整该评价未来是否可引用，不会改变掌握度。携带 `expected_revision`。 |
| `POST /mastery-proposals/{id}/decision` | 请求含 `decision`、`expected_revision` 及可选 `scope`；确认时同事务校验所选作用域的基础状态版本。响应仍为建议对象，不新增顶层 `scope`；相同决定重试幂等。 |
| `GET /assessments?confirmed_only=true` | 提供已允许引用的证据供 Session 选择。 |

nodes 的 `client_key` 只在单次传输中有效，GET 返回 `client_key = node_id`。两类图关系各自必须无环。模型输出、测试通过和查看节点都不能直接提升掌握度；能力变化由用户确认地图、掌握状态或评价建议后产生。

S2-A 当前作用域：`general` 或 `project:<UUID>`；省略、null 或空字符串时使用节点原所属 Project。非法格式返回 `422 INPUT_INVALID`；其他 Project（包括同 Workspace 的其他 Project）返回 `404 NOT_FOUND`。同 Project 各 Space 共用状态。图版本响应的节点掌握摘要返回节点原 Project 的 `scope`；自评审计的 `findings.scope` 记录所写作用域。当前实现支持通用与节点原 Project 分离，尚不支持任意关联 Project 的状态矩阵；不能把其他 Project 的 404 当作该产品目标已交付。

模型生成使用同一候选 DTO；不能指定 `competency_version`。每个候选保存实际生成时的 `base_version_id`，完成后不自动确认。新目标能力版本默认 unknown。

## Practice 与 Reading

| 方法与路径 | 语义 |
| --- | --- |
| `POST /spaces/{id}/practices` | 当前仅支持 `type=coding`。提交题目、可选节点版本和编码配置；其他类型返回 `PRACTICE_UNSUPPORTED`。 |
| `GET /practices/{id}`；`GET /practices/{id}/solution` | 默认对象不含参考答案或测试源码；答案只通过独立显式接口返回。 |
| `POST/GET /practices/{id}/attempts` | POST 提交 `submission`、可选 `session_id` 及严格布尔值 `network_enabled`（默认 false）；保存真实输出、测试状态、Run 和冻结快照。GET 返回该练习的历史提交，客户端可重开原 Run 与报告，不会再次执行。 |
| `POST /practices/{id}/hint` | 提交 `session_id`、代码与 `level=1..3`，返回 Tutor Run。 |
| `POST /materials/{id}/practices/generate` | 从不可变材料快照生成 coding Practice，要求 `space_id`；可带 `node_revision_id`、`path`、`goal`、`session_id`。 |
| `POST /projects/{id}/materials/import` | 以本机允许目录创建新快照；材料关联至项目中启用 reading 的 Space。 |
| `GET /materials/{id}/files`；`GET /materials/{id}/file?path=...` | 列出快照及只读文件内容/静态结构分析。引用基于导入快照，不读取宿主机任意路径。 |
| `GET/POST /materials/{id}/annotations` | 列出或新增行号标注；行范围按对应快照验证。 |
| `POST /materials/{id}/explain` | 解释选中行并返回 Run。必须解析到与材料同项目、启用 reading 的 Space；无 Session 时显式传 `space_id`。 |

材料讲解、练习、消息和 Task Run 入队时均由后端冻结上下文。Session 若存在，必须属于请求对象对应的 Space；禁止仅借用其他项目或主题的 ID。

## Memory、Proposal、Task 与 Run

| 方法与路径 | 语义 |
| --- | --- |
| `GET/POST /projects/{id}/memory-candidates` | 列出或创建待确认候选；作用层为 personal/project/session/learning，候选不进入长期上下文。 |
| `POST /memory-candidates/{id}/decision` | 用户确认或拒绝。个人记忆归属用户，可跨项目共享。 |
| `GET /projects/{id}/memory`；`PATCH/DELETE /memory/{id}` | 列出可见的已确认记忆、编辑或删除；保留来源和修改历史。 |
| `POST /projects/{id}/proposals`；`POST /projects/{id}/proposals/generate` | 手工保存或按 `{goal,space_id,material_id}` 排队生成 Proposal；生成 Run 成功后只保存 draft，仍须用户审阅并确认才创建 Task。 |
| `PATCH /proposals/{id}` | 仅编辑草案，可传 `expected_version`；确认后锁定内容版本。 |
| `POST /proposals/{id}/decision` | 决策带 `expected_version`；confirm 必须选同项目 active Work Space 作为 `delivery_space_id`。同版本/同分区重试返回原 Task，其他变更返回冲突。reject 不需要分区。 |
| `GET /tasks/{id}`；`POST /tasks/{id}/runs` | 当前 Workspace 可查询或启动 Proposal 交付任务。Run 绑定 Task、Coder Agent、冻结上下文和可选 Session；执行状态不等同于 Task 已完成。manual Task 仍返回 `409 MANUAL_TASK_NOT_EXECUTABLE`。 |
| `GET /runs/{id}`；`GET /runs/{id}/events?after=seq`；`POST /runs/{id}/cancel` | 查看运行、按递增事件序号补读或取消。SSE 同时支持 `Last-Event-ID` 和 `after`。 |
| `GET /runs/{id}/artifacts`；`POST /approvals/{id}/decision`；`POST /runs/{id}/accept` | 查看输出、处理明确审批、验收交付。仅已审阅的 Coding Run 可应用；冲突时停止覆盖。 |
| `GET/POST /projects/{id}/artifacts` | 列出或新增项目文本笔记；创建不接受宿主路径。 |
| `GET /artifacts/{id}/versions`；`POST /artifacts/{id}/versions` | 版本只追加；新文本版本提交 `content` 与 `expected_version`。旧版本不覆盖。 |

Proposal、Proposal Task、对应 Run、审批、运行成果及 Artifact 版本均按当前 Workspace 校验；其他 Workspace 的读取和动作返回 404，且在授权检查之前不冻结上下文、不创建 Run/Task/成果或写用量。Work 页面可从学习/阅读 Space 发起 AI Proposal；Coder Run 只在隔离副本执行。成果必须在运行详情中查看差异与测试报告、明确勾选已审阅后才能应用。原生沙箱未通过时执行入口保持停用，历史 Run 仍可读取。

练习 `network_enabled` 默认 false；新 Task Run 默认 true；两者只接受严格 JSON 布尔值。网络授权与文件权限独立。历史 Run 若无该字段按离线解释。Run.kind 包括历史类型及 `graph_generate`、`mastery_assess`、`navigator`；旧 `input_data`/`result` 保留审计事实。

## Navigator、模型设置和用量

| 方法与路径 | 语义 |
| --- | --- |
| `POST /projects/{id}/navigator` | 用户主动提交 `space_id`、`assessment_ids`、`request_id` 请求只读建议，返回 Navigator Run；建议不得自动改图、建 Task 或执行代码。 |
| `GET /projects/{id}/navigator` | 返回最近成功建议、对象指纹与 `is_stale`；无结果返回空状态。 |
| `GET /settings`；`PUT /settings` | 读取或更新 Provider、模型、预算和价格配置；密钥结果脱敏，不保存到普通业务对象。 |
| `GET /usage` | 按项目、任务和用途返回输入、缓存、输出用量与预算。未知成本显示 null，不当作零。 |
| `GET /runtime/status`；`POST /runtime/probe`；`GET /health` | 查看/探测本机原生执行能力，或检查服务状态。离线与联网 readiness 分开，执行时重新验证授权。 |
| `POST /gateway/responses` | 独立 Run Bearer 认证的模型接口；绑定单个 Run/purpose，无通用管理权限。 |

供应商限流、模型超时、预算耗尽和取消沿用 Run 状态与 Gateway 用量记账机制；失败请求不得重复计费，未知用量不得释放保留预算。

## 冲突与旧 API 退役

| HTTP | 错误码 | 行为 |
| --- | --- | --- |
| 401 | `CONTROL_AUTH_REQUIRED` | 返回本机启动入口提示，不暴露私有项目数据。 |
| 404 | `NOT_FOUND` / `CONTEXT_UNAVAILABLE` | 不猜测丢失对象，也不自动重绑到其他项目。 |
| 409 | `REVISION_CONFLICT` / `VERSION_CONFLICT` / `MASTERY_CONFLICT` / `DRAFT_CONFLICT` | 返回可重载的版本冲突；保留用户编辑缓冲。 |
| 409 | `SESSION_BUSY` / `PROJECT_BUSY` / `SPACE_CAPABILITY_IN_USE` | 说明活动工作或仍被业务对象使用的能力。 |
| 422 | `INPUT_INVALID` / `GRAPH_INVALID` / `PRACTICE_UNSUPPORTED` | 指出字段或边错误；不保存半份对象。 |
| 502 | `MODEL_OUTPUT_INVALID` | Run 失败，保留错误类型及实际用量。 |

旧 `conversations`、`roadmaps`、`learning-states`、`exercises` 写接口的目标退役响应为 `410 DOMAIN_API_RETIRED`。源码仍未提供该 410 适配，保留为已知接口债务，不把它写为已实现；正式库已经切换至 0014。旧数据通过迁移后的对象和历史 Run 读取，不提供长期双写或透明转换写入。本轮三个缺陷修复不扩展到该适配。

## S3 安全合同（2026-10-11）

当前 Project、Space、Material、Practice、Memory 和 Navigator 动作在默认 Workspace 下授权；跨 Workspace 的读取与写入返回 404，并在授权检查前不创建 ContextSnapshot、Run、Task、Artifact 或 UsageRecord。浏览器 capability 只用于本机管理入口，Run Bearer 只绑定单个 Run，二者不互相替代。

Gateway 持久化的请求、响应、Run 事件和诊断副本必须脱敏；供应商调用仍使用内存中的原始输入，避免把用户内容静默改写。单次供应商请求体和响应体均不得超过 2,000,000 字节；现有单 Run、每日预算、未知用量保留和失败结算合同继续有效。原生沙箱 readiness 未通过时，Python/Coder 执行接口保持停用，历史 Run 仍可读取。

## S4 执行终态与成果应用补偿合同（2026-10-11）

- **取消**：Run 为 `queued`、`awaiting_approval` 或 `awaiting_review` 时，取消请求直接收敛为 `cancelled`；`awaiting_approval` 的未处理审批同时失效。`running` 取消继续使用 `cancel_requested`，由 Worker 在安全边界收敛为 `cancelled`。进程恢复时，已请求取消的活动 Run 为 `cancelled`，其余活动 Run 为 `interrupted`。
- **成果应用 journal**：应用前建立与 manifest 同目录的原子 journal，记录原文件哈希、替版哈希、已应用路径和阶段。数据库提交失败且能证明未提交时回滚文件；提交结果不明确时保留 journal，由下次 Worker 启动恢复，禁止猜测性覆盖。
- **恢复**：Worker 对 `applying/applied` journal 仅在每个目标可明确归类为原版或替版时自动恢复到原版；检测到第三种哈希、丢失备份或恢复异常时标记 `needs_review`，Run 进入 `interrupted` 并保留人工复核入口。
- **幂等与历史**：恢复不会创建第二个 Run、Attempt、Artifact 或 Usage；恢复事件写入既有 Run 事件流，终态和 `worker_id` 可重开查询。成功提交后的终态 journal 不再被恢复流程改写。

## S4.5 API/领域兼容说明

本轮只调整前端入口与工作区组合方式，复用现有 Project、Space、Session、Proposal、Task、Run、Artifact API。未新增无归属 Session，未改变 Session 的 Project/Space 非空归属、Task/LearningNode 归属约束、mastery `scope_key` 或 S3 授权门。Work 的阅读与讨论由现有 Space overview、Session 和材料接口提供；Proposal/Task/Run/Artifact 的原有确认、审批、审阅与 Apply 合同保持有效。

## S5 生命周期与迁移实施合同（2026-10-12）

S5 已实现只读 Lifecycle Dependency Graph 预览、独立 Project/Space `lifecycle_state`（active/archived/deleted_pending/deleted）与 revision 校验，以及按对象语义的 `content_lifecycle` 软删除台账。Project/Space 生命周期与业务 `status/stage` 分离；归档/删除状态阻止新的 Session、Task、Run、审批和 Apply，但历史读取保留。

生命周期预览输出稳定节点、关系、文件指纹、Run/Approval、UsageRecord 账务字段和 `dependency_digest`。确认请求携带摘要与 expected_revision，服务端重读状态及依赖并计算同 operation 的摘要；发生变化返回 `409 PREVIEW_STALE`，revision 冲突返回 409，活动依赖返回 `409 LIFECYCLE_BUSY`。不允许使用过期预览删除。

Material、Session、Assessment、Artifact 分别使用 deleted、archived/redacted、revoked、withdrawn 语义；不执行物理永久删除。UsageRecord 保留 request_id、project_id、run_id、token、cost 和 price snapshot；任意历史 payload 或模型正文不作为依赖推断依据。源码和正式库 head 已为 `20261012_0014_content_lifecycle`，本轮不新增迁移。

### 本轮修复后的访问与确认规则（2026-10-12）

- `GET /projects/{id}/lifecycle-impact`、`GET /spaces/{id}/lifecycle-impact` 的 operation 与确认分别使用 archive（archived）、request_delete（deleted_pending）、finalize_delete（deleted）；非法转换、错误 operation、真正状态/依赖变化均继续拒绝。生命周期状态与 revision 纳入 dependency_digest。
- Material deleted：原 files/file/annotations 读取、新增 Annotation、解释/练习生成及新 Context 引用返回 `410 CONTENT_LIFECYCLE_CLOSED`；聚合列表撤下内容。
- Session archived：原 detail/messages/draft 和共享历史可读；resume/patch/messages/draft/evidence 写入及新活动 Context 返回 `409 CONTENT_LIFECYCLE_READ_ONLY`。Session redacted：正文读取及写入返回 410，相关 Run、Artifact、Proposal/Task 等可信派生正文不能绕过；取消旧 Run 仍可用，但响应只保留控制元信息。
- Evidence revoked：原评价历史保留，未来选择、重新确认及模型输入使用返回 409；Artifact withdrawn：历史 versions 可读，新增版本/关联返回 409，当前共享读取返回 410。两者原资格与 Workspace 规则继续独立校验。
- 消息快照响应对隐藏来源移除 Evidence findings、标记 body_hidden；派生 assistant 正文隐藏，独立用户问题保留。数据库历史不重写。来源归档不禁用独立确认的 Evidence/Task；来源隐藏则保护其派生正文。Proposal 来源只认同 Project 的 proposal Run 服务端结果 ID。
- 内容确认阻止相关 active Session、queued/running/awaiting_approval/awaiting_review Run 和 pending Approval，包括跨项目冻结 Evidence 与历史 Origin Run/快照；无关活动不阻断。
- Run.error 在 Worker 持久化前脱敏并保留异常类型，GET Run 与 RunEvent/SSE 响应再次保护历史值；AppError 诊断信息保留且脱敏。不会因读取修复正式历史数据库。

状态矩阵由 [DOMAIN_MODEL.md](DOMAIN_MODEL.md) 管理；入口实测范围与真实模型/原生沙箱未验证边界见 [VERIFICATION.md](VERIFICATION.md)。
