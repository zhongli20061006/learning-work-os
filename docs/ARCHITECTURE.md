# Learning OS Technical Architecture v0.3

2026-10-12 当前状态：S1–S6 技术实施与正式切换已有记录，源码和正式库 head 为 `20261012_0014_content_lifecycle`。本轮生命周期访问、错误脱敏、最终删除摘要缺陷已修复并自动验证，待最终用户产品验收；2026-10-13 用户授权重启正式 8000 的 API/Worker，当前已加载本轮补丁与新前端构建；实际启动证据见验证记录。模型事实见 [DOMAIN_MODEL.md](DOMAIN_MODEL.md)，接口见 [API_CONTRACT.md](API_CONTRACT.md)，运行证据见 [VERIFICATION.md](VERIFICATION.md)，授权/停止点见[活动计划](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。

## 当前访问与错误责任边界

`lifecycle/access.py` 在已有对象身份上集中判定 read/write/reference/share，Router 继续负责 Workspace/对象归属。原始接口、共享接口、聚合视图、Context 冻结、Run 入队和模型输入复用该规则。来源解析使用 Session、Proposal、source_run、ContextSnapshot 与冻结 Evidence；Proposal 没有 source_run 外键，仅使用同 Project、proposal 类型 Run 由服务端写入的 `result.proposal_id` 精确关系，不推断任意模型正文。归档 Origin 保留独立对象可用性；隐藏来源关闭派生正文，响应副本不会改写历史快照。

`lifecycle/graph.py` 核对内容的活动 Session、同 Workspace 来源依赖 Run 及审批；`state.py` 使用匹配的 archive/request_delete/finalize_delete 操作、revision 和依赖摘要。写操作与生命周期确认复用项目写锁，保护并发关闭边界。没有新增数据表、状态机或迁移。

Worker 在保存 Run.error 前使用现有 `security.py` 脱敏，保留异常类型和诊断；`serialization.py` 对旧 Run.error/RunEvent 的响应副本再保护。AppError 和校验错误响应也脱敏。历史数据库不会因读取而改写。

真实 Python/Coder/Apply 继续禁用；三缺陷修复批次没有付费模型调用或 Gateway 预算实现变更。2026-10-13 按用户授权重启正式 API/Worker 供验收，启动检查未触发模型调用。原隔离验收示例没有 Worker 和密钥；公开发布、永久 GC、完整跨关联 Project 掌握矩阵及 Memory 重设计仍属后续范围。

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

Windows 默认显式使用 MXC，保留严格读取隔离；受保护的工作区外文件不因网络授权而可读。工具所需的 Python、PowerShell 和 Windows 运行目录仅给予读取权限。启动环境保留 Windows 平台目录变量，排除模型密钥；PowerShell 使用只根植于任务副本的进程内 PSDrive，避免读取父目录。执行器关闭额外 Agent、Apps 和搜索工具。程序不会自动设置系统用户、防火墙规则或退回无隔离执行。

原生探测分别验证离线和联网策略，包含 Python、PowerShell、工作区正向读写及越界拒绝；联网额外验证 localhost 与 HTTPS。联网检查失败不会关闭已通过的离线模式。探测与执行器、运行目录及策略指纹绑定并限制 24 小时有效期。权限不能靠 Prompt 保证，未验证的模式停用。

同一项目最多一个活动写 Run，SSE 事件持久化；Worker 崩溃后活动 Run 标为 interrupted，不自动重放副作用。执行成功 → awaiting_review，用户验收后 Task → done。验收应用文件前校验原始哈希，冲突拒绝覆盖；修改文件备份并可回滚。

导入只读取用户指定本地目录，跳过密钥文件、依赖、构建文件、二进制、符号链接与 Windows reparse points。代码解释引用快照的文件和行号。静态调用链与推断关系分开显示。

## 验证

使用真实临时 SQLite 测业务规则，仅在服务边界替换模型和 Codex。真实 DeepSeek 与 Windows 沙箱另外运行集成检查，未通过不得以模拟测试宣称通过。原生沙箱不提供容器级 CPU/内存隔离。
