# Learning OS 验证与验收记录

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
| AI Proposal | POST proposals/generate → proposal → draft → 用户确认 Task | 入队/手工 Proposal 确认有回归；当前可达 DomainWorkspace 无 AI Proposal 生成入口，旧 Work.tsx 表单未由 App 渲染 |
| Codex Task 执行 / 验收 | Proposal Task runs → coding → 沙箱/隔离副本/Codex/Run Bearer 网关 → awaiting_review → 用户 Apply | 基本入队/审阅应用/冲突与隔离拒绝有模拟回归；当前 Worker/沙箱未就绪，真实 Codex 没有运行 |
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
7. **P2 / 前端 AI 流程缺口。** 当前 UI 不调用 domainApi.assess/assessmentDecision/masteryDecision/sessionEvidence、不展示 pending 评价与掌握候选；Navigator 没有证据选择、AI Proposal 没有可达按钮；材料解释的直接 async 不进入现有错误提示。都是静态核实的入口/交互缺口，不能要求用户用 API 代替已承诺的产品路径。Session role 只按包含 work 就选 Coder，与组合 Space 普通聊天 Tutor 合同有差距，尚未验证模型行为后果。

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
