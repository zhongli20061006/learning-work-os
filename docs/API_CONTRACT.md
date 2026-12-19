# Learning OS v0.3 API 契约

## B9 历史 Run 与只读查看（2026-12-01）

材料删除后，材料专属 `explain`、`material_parse` 和由该材料触发的 `exercise_generate` Run 的正文读取返回 `410 CONTENT_LIFECYCLE_CLOSED`。该边界覆盖 Run 详情、事件、成果和版本正文。Session 与项目详情不展开该 Run 正文，历史仍保留安全索引，用量记录继续保留。已留存的 `chat` / `practice_assist` 历史回答按原有 Session 和来源规则展示，失效材料不会再次送入模型。Session 正文隐藏与跨 Workspace 归属规则继续适用。

历史、共享详情和项目结构中的普通打开仅定位原会话。恢复暂停会话须由用户明确选择继续，沿现有版本检查和只读限制执行。续学写入按当前 Space 和 revision 保存，网络结果不确定时使用原请求参数确认后再保存较新的位置。

## B8 受控页面图片提问（2026-11-28）

`GET /spaces/{id}/materials/{material_id}/page-image/preflight` 纯读校验资料归属、活跃状态、PDF 页范围（支持冻结解析结果与未解析原件页数核验），返回当前配置模型、视觉白名单支持状态（`vision_supported`）、单图/整请求限制（`1,024 KiB` / `4,000,000` px / `2,000,000` 字节）及今日独立图片预算（`page_image_budget`）。

`POST /spaces/{id}/materials/{material_id}/page-image/question` 接收受限 `multipart/form-data`（单请求 ≤ 2 MiB，含 `session_id`、`expected_session_revision`、可选 `expected_activity_revision`、`request_id`、`question`、`source_sha256`、`source_kind=pdf_page|image_full|image_region`、`locator`、`detail=high|low` 及图片字节；`image_full` 省略上传时直接使用已核验原件字节）。服务端核验文件头（PNG/JPEG/WebP）、尺寸/体积、来源哈希与页/区域边界，检查视觉模型支持（不支持返回 `409 MODEL_VISION_UNSUPPORTED`）及独立图片预算（不足返回 `429`），同 `request_id` 幂等重放（异载荷 `409`），单事务写入用户消息、受控附件记录与 `ExecutionRun(kind="chat", input_data.gateway_purpose="chat_page_image")`。

`GET /spaces/{id}/materials/{material_id}/page-images/{attachment_id}` 沿管理认证、资料与所属讨论的生命周期边界提供受控图像读取（`no-store`/`nosniff`）。资料删除或讨论正文隐藏后返回 `410`。资料关闭时消息投影标记 `hidden=true`，已排队 Run 在出站前被 `410 CONTENT_LIFECYCLE_CLOSED` 阻断。`PUT /settings` 新增 `daily_page_image_token_limit`（默认 `1,000,000`）与 `daily_page_image_call_limit`（默认 `300`）；`GET /settings` 新增 `vision_supported`；`GET /usage` 新增 `page_image_budget`。

发图表单可附确认卡展示的 `expected_model`。模型变化时要求重新确认，已排队请求也会对照提交时的模型。发图用户消息的 `page_image.delivery_status` 可为 `pending`、`sent`、`not_sent` 或 `unknown`，依据 Run 及供应商回执投影。未解析 PDF 允许绑定原件摘要与已核对页码的空文本引用。历史回查与后续引用规划复用该定位信息，后续文字轮不重复附送图片像素。

## B7 学习交接与跨版继续（2026-11-27）

`GET /spaces/{id}/learning-handoffs/sources?target=<NodeTarget JSON>` 返回同 Space 可选原讨论及该准确新目标的未采用 Run 元数据。可附 `source_session_id` 查看来源选项，包括消息、笔记、已完成提交记录、步骤检查、已确认评阅及公开工作区的已保存文件。`POST /spaces/{id}/learning-handoffs/preview` 接收目标、原讨论及其修订和所选来源标识，返回本次内容、目标及预览凭据。预览不入队。最多 100 条消息、120 个来源、48,000 字节。

`POST /spaces/{id}/learning-handoffs` 在同一选择上携带 `preview_token`、`request_id`，复核边界和预算后建立 `learning_handoff` Run。`GET /spaces/{id}/learning-handoffs/{run_id}` 复核来源后返回结果。`POST /spaces/{id}/learning-activities/sessions` 的节点 `new_round` 可携带 `handoff={run_id,sections}`。确认前可编辑小结文字并引用所选来源。只允许采用一次，原请求重放返回原讨论。旧目标、正文、评阅权限或文件版本失配会拒绝旧预览或停止消费既有小结。

`GET /spaces/{id}/learning-activities/transfer?target=<NodeTarget JSON>` 返回同能力可继续讨论。对应 POST 携带目标、原讨论、讨论修订、原活动修订、目标活动修订和 request_id。源、目标节点目标与知识点须一致并属于同一能力版本。目标须为已启用的新版本，成功时两处指针和续学位置同事务更新。旧版本返回历史只读投影，Run 继续按冻结版本定位。

## B6-C 续学与历史深化（2026-11-05，已接原验收入口）

`GET /spaces/{id}/learning-resume` 纯读返回 revision、target、node_target、locator、sessions、available/reason、legal_actions。无记录为 revision=0/target=null。sessions 按 node/practice/discussion 分角色，读取投影带当前 Session 修订与状态。历史/恢复查询保持只读。

`PUT /spaces/{id}/learning-resume` 接收 target、可选 locator/node_target/sessions、event=reading|open、request_id、expected_revision。材料 locator 绑定原件摘要与准确解析页/块/表/文件行；practice locator 引 workspace_revision、step_id/file_id。角色、scope、版本、locator 组合和真实原文位置由服务端校验。Project 锁内 CAS/回执一次提交；409 保留调用方输入；成功请求重放返回当前安全位置且 replayed=true。

原讨论动作/消息/assist 与交互练习保存沿业务事务同步更新续学。练习 workspace PUT 可携 `resume_file_id`，须属于公开定义。`GET /history` 增可选 activity_id/activity_kind，游标绑定这些条件。Run 的 Space 来源和 detail_target 共用可信来源核验，冲突返回 source_unavailable_reason。节点目标带 node_revision_id，练习讨论使用 practice_session_id，保留 session_id 的原角色。

## B6-B 讨论消息的记忆覆盖（2026-11-05，已接原验收入口）

绑定学习讨论及练习协作的用户消息可带服务端生成的 `memory_coverage`，提交、同请求确认及消息列表均沿原返回位置。状态为 `matched`、`no_match`、`no_valid_match` 或 `unavailable`，含候选、纳入及按 Store/预算/Top-K 排除计数，有索引时附发布代际。覆盖表示冻结时的纳入情况。公开消息快照省去 B6-B 冻结的记忆正文与直接凭据，出站开始与 Run 结果分别查原审计和 Run。

## B6-A 记忆 Store 接口（2026-11-05，已接原验收入口）

| 接口 | 合同 |
| --- | --- |
| `POST /projects/{id}/memory-candidates` | 原四层与正文，新增 `request_id`。topic 用 `layer=project` 和同项目 `context_space_id`。Session/节点层核准确归属。 |
| `POST /memory-candidates/{id}/decision`、`PATCH /memory/{id}` | JSON 包含 `request_id`、`expected_revision` 和决定/正文。明确冲突返回 409，同请求同载荷返回当前安全投影。 |
| `DELETE /memory/{id}` | query 包含 `request_id`、`expected_revision`，成功或同请求重放返回 204。撤销后留身份及审计，清当前与历史正文。 |
| `POST /sessions/{id}/memory-confirmations` | `request_id`、`expected_session_revision`、`scope=topic/personal`、`content`。有 `source_message_id` 时须为准确可读消息的原文选段，独立记录显式置空。一次事务返回确认后的 Entry。 |
| `GET /memory/{id}/audit` | 按归属核验，`limit` 1–100，`cursor` 绑定记忆 ID。仅元数据。 |
| `GET /projects/{id}/memory` | 原管理列表可带 `context_space_id` 精确筛选。不可用来源的记忆投影以 `source_available=false` 标示并清显示正文。 |

旧客户端的写操作须刷新至带版本和请求标识的界面。当前源码需 0023，原长期验收数据仍为 0022。

## DOCX连续阅读增量（2026-11-01）

`GET /materials/{id}/parse-results/{result_id}/assets/{asset_id}?space_id=...` 沿既有管理认证和材料/Space可读边界，只服务冻结结果内枚举的PNG/JPEG资产。逐次核原件/结果来源与文件hash、资产hash/尺寸/MIME；未知资产、跨来源/Space、关闭来源及篡改拒绝，不接受任意ZIP entry或文件路径。响应no-store/nosniff，不以current结果代替指定版本。普通解析结果GET仅返回资产元信息，剥data_base64；新结果可带reader_structure_version=1与标题/inline/cell结构，旧结果仍按旧字段可读。原docx_block+quote DTO不变；跨块/单元格由前端拆准确多条片段，复用原引用草稿CAS与预算，不新增DOM offset权限、OCR或模型看图。

## v0.3.3 B5 合并增量（2026-11-01；原验收环境已接入，待用户验收）

| 接口/投影 | 合同 |
| --- | --- |
| `GET /spaces/{id}/learning-activities/current?target=<JSON>` | 精确 node/practice/material/exploration target，纯读；未开始返回 activity/session/current=null、revision=0，不建身份或修复 Agent 元数据。当前轮正文已隐藏时返回 session=null，保留原 current_session_id/revision 及可读 history，不泄漏隐藏内容、不替选旧轮；禁 reuse_or_start，允许显式 new_round。history 各 Session 的 legal_actions 独立决定该轮能否继续；显式访问隐藏 Session、选择/继续或旧回执仍返回 410。 |
| `POST /spaces/{id}/learning-activities/sessions` | target、mode（reuse_or_start/new_round/select_existing/continue_existing）、expected_activity_revision、request_id；选择已有轮还需准确 session_id/expected_session_revision。项目锁内签名/回执/CAS，必要恢复+选择+回执单事务；同 ID 异载荷 409，成功旧重放不抢 current。响应含 activity/session/current_session_id/revision/history/legal_actions。 |
| Session 投影 | 新 nullable learning_activity_id；旧行 NULL 不认领。读取另给 activity_target/activity_revision/current_session_id/is_current_activity_session/legal_actions，不以 focus 或 status 单独授予发送权。 |
| 原 `POST /sessions/{id}/messages` | 新绑定必须 expected_activity_revision 且等于当前轮；practice 绑定拒绝普通 chat。支持 reference_plan_token/selected_reference_keys/reference_policy_revision，沿用正文/引用独立草稿版本；同 request_id 返回原 Message/Run，引用选择参与签名。 |
| `GET /sessions/{id}/reference-context` | 同 Session 已发引用、草稿、策略及 Gateway 保守预算预览，完整 included/proposed_omissions/unavailable/suppressed、plan_token 和独立版本；无 Run/额度预留或元数据修复写入。 |
| `PUT /sessions/{id}/reference-policy` | suppressed_keys、expected_revision、request_id；仅抑制该 Session 的继承，独立 CAS/签名回执；正文/引用草稿及旧快照不改写。恢复通过同接口明确移除排除键。 |
| 原 `POST /practices/{id}/assist` | 新请求须准确 session_id、expected_session_revision、expected_activity_revision，另核原 workspace expected_revision；缺绑定返回 SESSION_ACTIVITY_REQUIRED。可带上述引用计划与 expected_draft_revision/expected_references_revision。入队 user Message/快照/单 Run/Session revision/草稿 CAS 同事务，完成 assistant/可选建议/Run 终态同事务。响应保留 Run 顶层，另给 message/session_revision/activity_revision/draft_cleared/draft_state；旧无绑定 Run 不追补消息，原请求重放及历史保留。 |
| Message 投影 | 顶层 source_references 为安全历史引用；assistant 另给 future_context 的来源元数据状态。实际模型输入仍独立逐来源/版本/hash复核，展示状态不是调用权限。失效/旧不可证明派生回答保留历史，未来请求不消费。 |

2026-11-03 重放修正：已绑定 Practice assist 用原请求重放时返回原 Run/Message 及当前 Session/Activity 修订、当前 draft_state，draft_cleared=false；只读投影，不再次清空草稿或新增消息/Run。当前草稿可能含提交后的新输入，调用方不能以旧提交覆盖它；旧无 Session 的 Run 保留旧响应。

2026-12-06 起，普通消息的引用预算预览与提交预检均按去除首尾空白后的问题计算。无需确认时，前端只提交引用策略修订，服务端根据当前有效引用重新核验。超条数、超预算、来源失效或策略版本变化时，沿用相关 409 拒绝与原确认规则。需要确认时，仍需提交当前计划 token 和用户选中的引用键。

实际引用唯一保存在 ContextSnapshot.resolved_context.source_references；同 locator 的多个 quote_fragments 分别核验/计预算，不拼造连续原文。reference_plan 只记选择与未纳入原因。超限或不可用项须明确确认；草稿/策略/来源/预算变化返回 REFERENCE_SET_CHANGED，禁止静默裁剪或自动换请求 ID 重发。完整实际 payload 在入队提交前按 Gateway 同一准备/估算核预算，拒绝不留 Message/Run/Usage；Worker 和最终出站再次核验，预检不承诺供应商实际 token/费用。

新增冻结迁移 0020/0021/0022，接 A 的 0019；旧 NULL Session 和原业务/费用行保留，活动 Run 冲突拒绝迁移，不删记录求通过。当前源码和原持久验收库head=0022，已按另行明确授权完成一致性备份/副本恢复验证、0018→0022与前端/API/Worker原入口同步；正式0015保持。原启动器仍拒绝不匹配库，不自动迁移。

## v0.3.3 B5-A（2026-11-01；已纳入统一B5及授权接入）

- `MemoryEntry` 响应新增服务端 `revision`，初始为 1；实际编辑和首次删除各递增，重复删除/同内容编辑不递增。原 PATCH/DELETE 输入不接受调用方版本或审计字段。删除保留 ID，置 expired/deleted 并清正文，旧排队快照不能再消费。
- 新冻结上下文保存 `memory_refs`（ID/revision/hash/scope）、准确历史消息名单和版本化 `source_dependencies`；Worker 仅使用经复核的冻结记忆，不补执行时新增条目。记忆改版/撤销/作用域变化返回 `409 MEMORY_CONTEXT_CHANGED`，不静默替换后发出。旧无 ID 记忆数组从未来请求剥离，不可证明的历史 assistant 排除未来消费，历史展示保留；排除原因记录于快照 `conversation_context.excluded` 和请求 `history_coverage`。
- Gateway 普通与流式请求在请求体发送前复核同一来源闭包。记忆 PATCH/DELETE 与请求体发送共用同库 OS 锁，personal 跨 Project 亦串行；锁忙返回 `409 MEMORY_COORDINATION_BUSY`，5 秒等待上限，不自动重试。请求体开始交给传输层前写身份级 `context_egress_started` 事件，正文发送完释放锁，不等待模型回答；已经发出的内容无法追回。取消前可证明正文未发送则释放预留，已开始发送而无实际 usage 则保留 unknown_usage，不抹费用。
- completed Session 的正文草稿、practice_code 草稿和只写引用端点统一返回 `409 SESSION_COMPLETED`；paused 原合法草稿读写及 completed 改名等独立管理动作保留。材料删除预览的 `active_runs` 纳入依赖它的 queued/running/awaiting_approval/awaiting_review Run；非解析依赖以 `MATERIAL_RUN_ACTIVE` 阻止删除，具体 Run/状态参与摘要。

本批新增冻结迁移 `20261101_0019_memory_revision`，只增加 memory_entry.revision；正式0015不动，原0018验收库已按B5接入授权升级0022。现有启动器对其他旧结构仍以DOMAIN_CUTOVER_REQUIRED拒绝，不自动迁移。当前原验收入口技术接入完成，用户产品验收尚未确认。

2026-10-31 格式提示修正：旧 .doc 仍在上传登记前以 422 MEDIA_UNSUPPORTED 拒绝，中文提示用户在 Word／WPS 另存为 .docx 后重传，不允许仅改扩展名。解析完成的可读取文件数量包含 ready 与 partial，partial 数量单独提示，不把部分可读误报为零可读。

2026-10-31 修复合同：Worker 构建模型输入前重新核对冻结引用的当前阅读权限、生命周期、原件实际字节 hash 与解析结果归属／hash／定位；拒绝失效来源，不替换为新的 current 结果。阅读器未成功建立或绑定资源限制时立即拒绝，已启动子进程须终止，不能产出可用结果。PDF 页数／文本预算截断为 partial；输入文件超限仍为 unsupported。Office 请求回传只含各 locator 的调用方字段，不能回传服务端派生字段。

## v0.3.3 03-B PDF／图片读取与资料引用（2026-10-30；技术完成，待统一验收）

本轮新增 reader 结果内容、引用写入与带引用的消息合同；B2 的上传、资料库、节点关联语义不变，03-A1 的上传／解析基础修复继续有效。没有新增表、列或迁移；新增 JSON 全部落在既有 `material_parse_result.body`、`session_draft.content` 与 `context_snapshot.resolved_context` 内。

| 方法与路径 | 当前合同 |
| --- | --- |
| `POST /materials/{id}/parse`（PDF） | 解析在独立子进程内用锁定 `pypdf==6.4.2` 逐页抽取，父进程以 Windows Job Object 施加内存上限并计时；结果 `body` 在既有 `schema_version=1` 下扩展 `reader`（name／version／limits）、`document`（kind／page_count／pages／extractor／diagnostics）与摘要。`pages[]` 固定 `{page,label?,status,chars,text?,truncated?}`，`page` 为从 1 开始的原始 page_index，`status` 为 `text`／`no_text`／`failed`／`limited`。全部页有文字才算 `ready`；任一无文字／失败／受限为 `partial`（仍推进 `current`）；加密、损坏、超限或无法证明资源限制为 `unsupported`（保留真实诊断，不推进 `current`）。`parser_name`／`parser_version` 在入队时冻结，与实际执行代码一致。 |
| `GET /nodes/{node_id}/materials` | 响应新增 `collection_revision`：节点资料**集合版本**，等于 `max(现存链接行 revision, link／unlink 回执里的 collection_revision)`。链接与解除都推进集合版本（解除回执记录 `集合版本+1`），因此旧视图的 `expected_revision` 无法在解除后重新链接同一集合（ABA）。链接行自身 `revision` 仍是行版本，`POST .../materials` 的 `expected_revision` 是集合版本，`POST .../materials/{link_id}/unlink` 的 `expected_revision` 是该链接行版本。 |
| `GET /sessions/{id}/drafts/message_composer/default` | 既有草稿对象新增 `references`（已核验引用数组，可为空）与 `references_revision`（引用部分独立版本，缺省为 0）。引用保存在同一 `session_draft` 表的保留 `target_id=default.source_references.v1` 行，正文与引用各自 CAS，互相不覆盖。该保留 target 不能由通用草稿端点直接读写（`422 INPUT_INVALID`）。 |
| `PUT /sessions/{id}/drafts/message_composer/default` | 保持 `content` + `expected_revision` 的正文合同；新增可选 `source_references` 与 `expected_references_revision`。带引用保存时先服务端核验，再按引用版本 CAS；省略 `source_references` 的纯正文保存不修改引用；显式携带引用列表且已存在引用、却缺少引用版本时返回 `409 REFERENCES_CONFLICT`，不清空也不覆盖。 |
| `PUT /sessions/{id}/drafts/message_composer/default/references` | 只写引用部分的原子端点（资料库插入路径）：`{source_references, expected_references_revision}` → 返回完整 composer 状态。正文与正文版本保持不变；引用版本不匹配时 `409 REFERENCES_CONFLICT`。空数组表示清除引用并推进引用版本。 |
| `POST /sessions/{id}/messages` | 新增可选 `source_references`（≤8 条）与 `expected_references_revision`。服务端在冻结上下文时重新核验 Project／Space／reading／生命周期／原件 hash／结果归属与范围，把核验后的引用写入 `context_snapshot.resolved_context.source_references`；无法证明的选中文字降级为页级引用（`text_verified=false`、`source_text=null`），不静默替换成当前解析或新原件。同一 `request_id` 的重放除正文外还要求引用签名一致，否则 `409 REQUEST_ID_CONFLICT`。发送按下述期望版本分别清空正文与引用草稿，响应 `draft_state` 同时返回两部分。 |
| 引用错误码 | `REFERENCE_UNAVAILABLE`（404／409：资料、结果或页不可用）、`REFERENCE_CHANGED`（409：原件 hash、区域或展示尺寸与原始不一致）、`REFERENCES_CONFLICT`（409：引用版本或并发冲突）、`INPUT_INVALID`（422：条数／引文长度／保留 target）。 |

`source_references` 输入形状固定为 `{material_id, source_sha256, parse_result_id?, quote?, locator}`，`locator` 判别为 `pdf_page{page}`、`image_region{x,y,width,height,display_width,display_height,orientation}`、`docx_block{block_id}`、`pptx_shape{slide,shape_id}` 或 `xlsx_range{sheet,range}`；未知字段一律拒绝。PDF 页引用必须携带仍可读的 `parse_result_id`；图片引用不使用解析结果，区域按原图尺寸与 EXIF 方向核验。单条引文 ≤4096 字符，合计 ≤16384 字符。来源生命周期关闭后，历史快照投影把引文置空并标 `hidden=true`，返回正文与索引不返回受控原文。

### 03-C Office 读取与引用（2026-10-30）

`POST /materials/{id}/parse` 对 DOCX／PPTX／XLSX 先在登记前用 `validate_ooxml` 校验包结构：必须有 `[Content_Types].xml`、格式主部件与主关系部件；拒绝 `vbaProject`／`macroEnabled`、任意 XML 的 DTD／实体声明、单部件 >25 MiB、压缩比 >100、累计解压超限与悬空内部关系目标（外部关系不获取）。校验通过后由同一有界子进程读取：

| 格式 | `body.document` | 引用 locator |
| --- | --- | --- |
| DOCX | `blocks[]`：`{block_id, kind: paragraph\|heading\|table, text, chars, style?, rows?, row_count?}`，按正文顺序 | `docx_block{block_id}` |
| PPTX | `slides[]`：`{slide, shapes[]}`，形状含 `{shape_id, name, kind, group, text, chars}` 或表格 `rows` | `pptx_shape{slide, shape_id}` |
| XLSX | `sheets[]`：`{name, dimension, rows_read, truncated, cells[]}`，单元格 `{ref, value?|formula?, cached?}`；公式与缓存值来自同一次原件双视图读取 | `xlsx_range{sheet, range}`（A1） |

Office 结果沿用 `schema_version=1`，`parser_name/version` 固定为 python-docx 1.2.0／python-pptx 1.0.2／openpyxl 3.1.5；有文字且未截断为 `ready`，无文字或触及预算为 `partial`，包不合规／损坏／无法证明资源限制为 `unsupported`（不推进 `current`）。引用核验要求冻结结果中确实存在对应块／形状／单元格；不存在的定位返回 `409 REFERENCE_UNAVAILABLE`，命中原文才 `text_verified=true`。

## v0.3.3 03-A1 上传与解析基础修复（2026-10-30；技术完成，WAITING_FOR_USER_ACCEPTANCE）

本节覆盖 B2 上传／解析合同中本轮实际变化的行为；未列出的 B2 语义不变。没有新增表、列、迁移或对外端点。

| 范围 | 当前合同 |
| --- | --- |
| `POST /spaces/{id}/materials/uploads` 请求体上限 | 在 ASGI 读取边界按**实际收到字节**计数，累计超过 30 MiB 立即 `413 MATERIAL_TOO_LARGE`，不等待 multipart 解析完成，也不依赖 `Content-Length` 是否真实。`Content-Length` 仅用于提前拒绝（声明值已超限时在读体前 413）。缺失、chunked 或声明值偏小的请求同样按实际字节受限；原先要求 `Content-Length` 否则 `411 LENGTH_REQUIRED` 的限制取消。拒绝后清理本次暂存目录，不产生 Material／回执／原件。 |
| 上传相对路径 | 保留 NFC 规范化与大小写不敏感碰撞检查，并逐段拒绝 Windows 会折叠成同一文件的别名：段尾 `.`／空格、设备名（`CON`/`PRN`/`AUX`/`NUL`/`COM1-9`/`LPT1-9`，含带扩展名形式）、`< > " \| ? *` 与控制字符。拒绝返回 `422 INVALID_PATH`，不静默重命名，也不覆盖同一次上传的其他条目原件。目录导入旧规则不变。 |
| 读取门控（document／original／parse-results／parse） | 显式 `space_id` 与省略 `space_id` 走同一门槛：Material 所属 Project 必须 active，Material 生命周期可读，`space_id` 省略时自动解析到 active、同 Project、具备 reading 能力且确有成员关系的 Space。省略上下文不得获得更宽权限；Project 暂停或 Space 归档时两种调用都以同一 `409 CONTEXT_UNAVAILABLE` 拒绝。 |
| `POST /materials/{id}/parse` 冻结上下文 | 在项目写锁内完成权限、幂等与未决 Run 复核，并把 `space_id,project_id,material_id,parse_result_id,source_sha256,document_revision,document_stage,parser_name,parser_version,schema_version,material_lifecycle_revision,space_lifecycle_revision` 冻结进既有 `ExecutionRun.input_data`。`document_revision` 是入队写入 queued 后的文档阶段版本。省略 `space_id` 时仍可按键 `request_id` + 本 Material 找到既有回执重放，不因自动解析到不同 Space 而重复入队。 |
| 解析阶段 CAS 与收尾 | `MaterialDocument` 的阶段推进（queued→running→终态）都以冻结版本做比较交换：Runner 开始时重核冻结上下文，发布前后重核 Space／Project 可读性、原件 hash、Run 身份与取消状态；只有 `ready`／`partial` 才更新 `current_parse_result_id`，`failed`／`unsupported`／`cancelled`／`interrupted` 保留真实结果与旧可读 current。取消、失败、中断收尾同样受 CAS 保护，已被后来 Run 接管的文档不再改写。 |
| 旧排队 Run 的上下文恢复 | 缺少冻结 `space_id` 的既有 queued Run，只从该 `run_id` 对应且唯一的 parse 回执恢复阅读上下文；无法唯一证明时明确失败并保留诊断，不猜 Space、不自动重试或重新排队。仅当该 Run 的结果仍是该 Material 最新结果且阶段仍为 queued 时，才允许关闭自己的 queued 阶段。 |

## v0.3.3 B2 上传资料库、解析结果与节点关联（2026-10-25；技术完成，待统一验收）

B2 新增 `material_document`、`material_parse_result`、`material_request`、`learning_node_material` 四表，迁移 head 为 `20261025_0018_material_library`，只新增表和索引；downgrade 因用户上传原件、解析结果、链接和回执不可逆而明确拒绝。单文件/目录原件位于 `data/materials/<id>/original/...`，不可变结果位于 `data/materials/<id>/results/<result_id>.json`，上传 Material 标识为 `source_path=upload:<material_id>`。

| 方法与路径 | 请求与语义 |
| --- | --- |
| `POST /spaces/{id}/materials/uploads` | 受认证 multipart：`kind=file\|directory,request_id,name,paths` 加重复 `files`。临时区校验后原子归入资料目录。文本/代码 1 MB、图片 10 MB 且 2000 万像素、PDF/OOXML 25 MB、目录 2000 件/20 MB、HTTP 30 MB；拒绝 HTML/SVG/未知二进制、畸形文件、宏和 zip bomb。同 request_id 重放返回原结果，改载荷 409。 |
| `GET /spaces/{id}/materials/library?include_deleted=false` | reading 门控资料库；可显式列出已删除元数据。每项附安全 document、文件、链接数、生命周期状态；永不返回 source_path/snapshot_path/manifest/analysis。 |
| `GET /materials/{id}/document?space_id=` | 安全 document 与文件清单。读取需 active Project/Space、reading capability 和 SpaceMaterial 成员关系。 |
| `GET\|HEAD /materials/{id}/original?space_id=` | 单文件原件，支持 Range/HEAD；目录返回 409 `DIRECTORY_ORIGINAL_MULTIPLE`。 |
| `GET\|HEAD /materials/{id}/original/files/{path}?space_id=` | 目录内单件原件；路径必须在不可变 manifest 内，读取前复核 SHA-256，不一致 409 `MATERIAL_CHANGED`。 |
| `GET /materials/{id}/parse-results` | 逐件、不可变解析结果；旧结果永久保留，当前指针只指向一个成功结果。 |
| `POST /materials/{id}/parse` | `{space_id,request_id}`；创建非模型 Run `material_parse`，本机复核原件后写不可变结果，不调用 Gateway、不写 Usage、不执行文件。逐件返回可读/跳过/不支持及稳定原因；PDF/Office/图片当前如实标 unsupported，留给 B3/B4。 |
| `GET /spaces/{id}/material-requests/{operation}/{request_id}` | upload/parse/link/unlink 幂等回执；绑定请求哈希和结果引用，不因后续删除或重建而重放旧副作用。 |
| `GET /materials/{id}/lifecycle-impact?operation=delete\|restore` | 只读预览原件/结果 SHA-256、节点链接、生命周期 revision、blockers 与依赖 digest；原件或结果异常时阻止恢复。 |
| `POST /content-lifecycle/material/{id}` | 复用生命周期写入口，要求 `state=active\|deleted,expected_revision,dependency_digest`。删除不物理删除原件、结果、链接或回执，正文不可读；恢复保留原节点链接。 |
| `GET /nodes/{id}/materials` | 精确节点版本上下文中的上传资料关联；已删除资料不返回正文。 |
| `POST /nodes/{id}/materials` | `{material_id,request_id,expected_revision}`；reading/active/可读引用校验，集合 revision 单调；重复关联同资料 409 `MATERIAL_ALREADY_LINKED`。 |
| `POST /nodes/{id}/materials/{link_id}/unlink` | 只删除该 link 行，不删除资料或其他节点链接；旧回执不能删除后来新建的 link。 |

Project/Space overview、shared-content 和旧 Material 消费者均使用不含宿主路径的天安全 DTO。旧 Material 文本快照仍兼容；B2 二进制原件必须走 original 路由。移除 reading capability 时若仍有 Material 文档或节点链接返回 409。Work Coding/Apply 对上传 Material 返回 409 `UPLOADED_SOURCE_NOT_WRITABLE`，阅读权限不扩大为写回权限。备份须同时覆盖数据库、原件、不可变结果和回执；第二目录恢复需校验 DB 完整性、外键、文件哈希、当前结果和节点链接。

## v0.3.3 B1 历史范围过滤与页面地址合同（2026-10-25；技术完成，待统一验收）

`GET /history` 新增可选 `project_id`、`space_id` 查询参数。`space_id` 必须同时带 `project_id`; 两者须属于当前默认 Workspace 且 Space 须属于该 Project, 否则分别返回 404/422。过滤在排序和分页前执行, 游标 payload 绑定 `type,q,sort,project_id,space_id`; 使用另一组过滤条件重放游标返回 400。GET 仍不写最近访问、不建 Snapshot/Run/Usage、不改 Session 状态。`type=learning` 的真实覆盖边界不变, B1 不用它冒充完整练习证据。

2026-12-13 补充。Learning、Work、Explore 的空间入口分别要求 learning、work、reading 能力。Explore 的 resources、session 和 memory 必须同时指定 project 与 space。混合空间从 Explore 打开概览、地图或学习记录时，保留原项目和空间并切到 Learning。阅读讨论仍在 Explore。普通切页构造完整新地址，退出节点后地图仅保留 view、project、space、tab，失配返回替换错误历史项。nodeRevision 依附 node 和 version，practiceSession 依附 practice，path 依附 material。续学恢复按目标保留原有定位和讨论身份，恢复本身不写入。

页面地址由前端唯一 owner 生成和校验: Learning 主入口为 `tab=overview|map|records|memory`; 独立工作区为 `tab=resources|practice`; 路线共创为 `tab=map&mode=planning`。旧 `tab=planning` 规范化为后者, 旧 `tab=reading` 规范化为 `tab=resources`。节点深链保留 `node`+`version`; 只有显式 `session` 才恢复原 Tutor; resources 的 `material`+`path` 仍由后端归属/清单验证, URL 本身不授予访问。未知、重复或跨能力组合返回地址错误, 不选择最近对象或第一条替代。Work 的 session/work/resources/memory 旧入口保持可访问。

## v0.3.1 F2/F3 修复合同（2026-10-18；统一验收待定）

`POST /nodes/{node_id}/practices/generate`接收`space_id,graph_version_id,node_revision_id,request_id`，精确校验同Project/Space已确认版本节点并返回201 Run（`node_practice_generate`）。新Run成功结果含`practice_id,title,type`；请求ID在项目和用途内幂等，改变同ID载荷返回409。题型限coding/quiz/writing，不自动创建Python运行配置。生成/点评快照和模型输入均不注入记忆。

`POST /practices/{id}/attempts`新增显式`mode=ai_review`，提交`submission={text},request_id,network_enabled=false`及可选同Space Session。返回201 `{attempt,run}`，Run用途`practice_review`；成功持久化未确认`tutor_evaluation`，findings含`summary,strengths,improvements,next_steps,limitations`，不修改掌握度。点评使用原出题快照和已存题目，不改用当前节点目标。默认mode仍为`python_tests`，原Python提交合同不变；缺少真实Python unittest Config返回422。`GET /practices/{id}/attempts`逐项附可空`assessment`；2026-10-23修复后仅返回当前合法可读的条目，Attempt或其Assessment来源正文已关闭的整条记录被过滤，不阻断其他历史，全部隐藏时返回200空列表。错误归属或Run/快照关系不匹配仍拒绝，不改写底层历史。Practice DTO的`coding_config`可空、`node_focus`为可验证的原节点精确版本或null。

`GET /sessions/{id}/lifecycle`返回`state,revision,session_revision,session_status`；`GET /sessions/{id}/lifecycle-impact?operation=archive|request_delete`只读预览；归档/恢复均使用archive，正文隐藏使用request_delete。唯一写入口仍是`POST /content-lifecycle/session/{id}`，新管理UI提交`state,expected_revision,expected_session_revision,dependency_digest`。active→archived可原子暂停无阻断活动Session；archived→active恢复台账但保持业务paused/completed；archived→redacted关闭正文不可页面恢复。旧未传Session revision调用继续遵守原S5限制。名称独立PATCH只改title并校验revision，可管理归档/完成会话；redacted拒绝改名。Session GET/list附只读生命周期投影。

历史Session条目新增`lifecycle_state,lifecycle_revision,session_revision,session_status`。redacted仅保留标题、来源、日期及状态元数据，无正文/继续路由；关联Run正文继续由原可见性规则保护。Project/Space管理复用原impact和POST lifecycle；UI删除仅标记`deleted_pending`并可恢复到archived，不调用物理DELETE，不表示最终逻辑删除或GC已完成。


## v0.3.1 U2 历史只读聚合（2026-10-16）

`GET /history`沿用现有`X-Learning-OS-Control`认证，读取默认Workspace中的独立LearningGraph、Session、Task、ExecutionRun及满足project可见性的Artifact；不新增历史实体、表或迁移。参数：`type=all|learning|work|session|task|run|artifact`（默认`all`）、`q`（默认空，最多200字）、`sort=created_at_desc|created_at_asc|updated_at_desc|updated_at_asc`（默认创建时间倒序）、`cursor`（最多2048字）及`limit`（默认30，1–100）。响应为`{items,next_cursor}`；条目含`id,type,title,status,created_at,updated_at,origin,relations,detail_target,can_continue`。游标按当前type/query/sort绑定，并以规范化时间、type和id稳定排序。

`learning`筛选Learning条目与可明确判定的Learning Session；`work`筛选Work Session与Task；`session`包含Learning、Work和通用Session。混合能力Space不强行分类。搜索只针对可见标题、目标、类型/状态、来源/关系名称及安全标签，不匹配Session正文/summary、Task instructions或Run输入/结果/错误。Session、Task、Run及Artifact继续应用既有Workspace和生命周期可见性；run-only成果不返回。Run条目只提供只读详情目标与原来源，不通过此接口触发resume、审批或Apply；详情调用现有Run读取界面。GET不记录最近访问、不建Snapshot/Run/Usage，不修改会话状态。

Learning Session若保存了有效的节点Focus，`detail_target`额外给出`node_id`和`graph_version_id`；它们只在同Project/Space、同一已确认地图版本的节点成员关系成立且可选revision匹配时返回。旧Focus可以缺少`node_revision_id`，服务端仍按已确认版本成员关系定位；若Focus缺失或校验失败，目标保持普通Learning Session/Space路由，不猜测替代节点。此投影只读，不更新Focus或数据库记录。

Settings的“历史与运行记录”只消费此接口；模型/API Key、预算/用量、执行环境仍消费现有配置接口。Key仍由现有设置合同返回非明文配置状态；前端不展示原始响应值，留空保存继续沿用既有密钥保留规则。本批不新增API Key存储或配置来源。

## v0.3.1 U1 旧焦点只读表示（2026-10-15）

Session 响应和概览列表的 `current_focus`、详情顶层 `focus` 使用同一纯解析输出。旧持久化 `type:"node"` 转为响应 `kind:"node"`，保留原 ID 与其他字段；已含 kind 时以 kind 为准，不修改数据库历史值。继续/发送仍经过原节点、版本和归属验证；GET 不调用 freeze_context，不生成 ContextSnapshot、Run、Usage 或恢复暂停 Session。本批不新增 HTTP 端点、表或迁移；导航查询地址属于前端页面合同，不替代 API 对象权限。

## v0.3.1 U4 聊天 Run 进度投影（2026-10-16）

`GET /runs/{id}`及`GET /sessions/{id}`的`runs`仅对`kind=chat`附加`progress: {generation_started: boolean}`。该布尔值只表示持久化RunEvent中是否存在真实`text_delta`，不返回事件正文或payload；它不代表模型内部思考，也不推断工具执行。queued/running/终态继续沿用Run的持久化status，SSE断开不等同于Run失败；chat没有真实工具开始/结束事件时，接口不提供工具执行状态。该投影无表/迁移，不改变Run事件、取消或重试合同。

## 桌面启动与退出（2026-10-14）

以下接口沿用 `X-Learning-OS-Control` 与 Origin 边界；Run Bearer 不能调用。无需数据库迁移。

| 方法与路径 | 请求与语义 |
| --- | --- |
| `GET /runtime/lifecycle` | `{managed,closing,pending_runs}`；受控实例另带非凭据 `instance_id`，供启动器核对同一实例。计数仅 queued/running/awaiting_approval；awaiting_review 不在退出取消范围。 |
| `POST /runtime/shutdown` | 空对象 `{}`，额外字段（含 PID/命令）拒绝 422。有效受控实例返回 202 `{status:"stopping"}`，先关闭新动作准入，事务取消待执行 Run，提交后向本实例 Worker 发私有停止信号；重复请求幂等。无启动器或实例身份失效返回 409 `LAUNCHER_REQUIRED`，无认证 401，跨站 403。202 仅代表接受请求，不是进程终止证据。 |

退出期间新写请求返回 503 `APPLICATION_STOPPING`；管理读取/health 与重复退出保留到 API 最后停止。
启动器先让 Worker 取消清理，再停止 API 并清理所属句柄；限时退出后对晚到排队/活动记录收尾，
保留 completed/awaiting_review 成果、用量和未知费用预留。退出信号、实例身份与清理记录只在私有
control；API 不接收客户端指定进程。前端接收 202 后卸载轮询工作区，退出页面不触发模型或 Apply。

2026-10-12 当前合同：S1–S6 技术实施与正式切换已有证据，源码与正式库 head 为 `20261012_0014_content_lifecycle`。本轮三项缺陷已修复并自动验证，待最终用户产品验收。2026-10-13 已按用户授权重启正式 8000 的 API/Worker，新合同现在也在正式验收进程生效；保留现有正式数据。证据见 [VERIFICATION.md](VERIFICATION.md)，授权/验收记录见[活动计划](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。后续 C 正式同步已验证原生手工 Python；收费 Coder/Apply 未验证，本次桌面批次无付费模型调用。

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

2026-10-14 R1 复用上述草稿接口：AI 方案目标是 `message_composer/proposal_request`，普通聊天仍是 `message_composer/default`，不新增 kind、端点或 Schema。首次无草稿会话时仅在用户点击保存后 POST 创建当前 Work Space 会话，再 PUT 目标；创建 ACK 已返回而 PUT 失败时重试复用已知会话。客户端恢复前确认会话的 Project/Space，PUT 仍使用 `expected_revision`；409 保留文本，延迟响应不覆盖请求后新输入。会话创建本身的响应完全丢失尚不具幂等保证，不将 PUT 重试保护扩大为该保证。Proposal 创建/生成的 `material_id` 继续可空；Coding 仍校验材料快照。

2026-10-15 R2 主辅面板复用不同 Session 的 `message_composer/default`；方案目标仍为独立 target。客户端核对 detail 的 Project/Space 后才读取消息/草稿，主辅同屏排除相同 ID；这只是 UI 上下文保护，服务端身份与归属校验不变。辅助发送使用现有 `request_id`、Session revision 与草稿 revision；重试不确定的同一消息复用 request_id。草稿 409 停止自动重试并保留文本，用户确认后可重新读取。打开/收起面板、刷新恢复不调用模型或 POST resume；辅助暂停会话须显式恢复，完成会话只读。新增的 AbortSignal 参数仅为前端 GET 取消，不改变接口响应或后端授权。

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

## v0.3.1 U5-A 节点网页资料

节点网页链接由稳定`node_id`关联，不绑定某个Session或节点版本。`GET /nodes/{id}/resources`列出可见节点的链接；`POST`提交`{url,title?}`并返回已保存链接，未提供标题时使用URL主机名；`PATCH /nodes/{id}/resources/{resource_id}`提交可选`url`/`title`和必需`expected_revision`；`DELETE`使用`?expected_revision=N`。写操作需节点所属Project处于active，版本不匹配返回409；同节点重复规范化URL返回409。不存在或不可见节点返回404，额外归属字段拒绝422。

URL只接受HTTP(S)、无userinfo且有效主机名；本机/环回/私有/链路本地IP、localhost和应用自身地址拒绝。后端不请求目标URL、不读取网页内容，也不将它加入Tutor上下文。前端iframe仅授予`sandbox="allow-scripts"`，不启用同源、表单、弹窗、下载或顶层导航；外部浏览器入口始终可用。初始URL校验不构成浏览器网络沙箱，网站重定向和子资源网络请求仍受普通浏览器网络策略约束。

迁移`20261016_0015_node_resources`只新增节点资料表，不回填旧链接；旧节点查询返回空列表。链接增删不改Session、Message、掌握状态、笔记或Usage。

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
| `GET /runtime/status`；`POST /runtime/probe`；`GET /health` | 查看/探测本机原生执行能力，或检查服务状态。probe.profiles 包含 offline/readonly/online；ready 要求 offline 与 readonly 通过，network_ready 另外要求 online。probe 返回 policy_version 与非秘密 runtime 身份；worker.runtime 提供同类启动身份。指纹绑定 Python 启动上下文及策略，旧结果不能复用；执行时重新验证授权。 |
| `POST /gateway/responses` | 独立 Run Bearer 认证的模型接口；绑定单个 Run/purpose，无通用管理权限。 |

供应商限流、模型超时、预算耗尽和取消沿用 Run 状态与 Gateway 用量记账机制；失败请求不得重复计费，未知用量不得释放保留预算。

2026-10-15 R1 补修：每次模型网络请求具有 180 秒总时限，覆盖等待响应头和读取响应体/SSE；持续保活不会重置期限。超时抛出 `504 provider_timeout`，Worker 将该 Run 标记 failed 并保留明确说明；已发送但未确认的用量记为 unknown_usage，额度预留继续保留，不自动重试。用户取消继续走取消路径。收到完成/失败/不完整终态事件即结束上游流并保留实际结算，不再等待连接 EOF。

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

## v0.3.3 模型输出和 Work 交付（2026-12-19）

`GET/PUT /settings` 返回只读 `max_output_tokens_limit`。按 [DeepSeek 模型规格](https://api-docs.deepseek.com/api/list-models/)，当前上下文窗口共 1,048,576 Token，`max_output_tokens` 可设为 1 至 393,216，包含推理，不能高于单次运行预算。内部任务共用已保存的最大输出。网关对调用方显式指定的更低额度仍取较小值。单次和每日预算是本地累计约束，输入估算和请求开销另占预算。截断诊断取本次请求的审计值，缺失时不推断。字节、超时和重试限制不变。

新建方案的来源和确认方案的交付空间均需处于活动状态。历史来源和交付空间分别判断。无代码来源的方案仍可确认，`POST /tasks/{task_id}/runs` 对缺少来源的方案任务返回 409 `SOURCE_MISSING`。交付空间归档后禁止确认到该空间、启动、审批和应用，历史仍可读取。新建 `work_delivery` 的 `diff` 和 `tests` 保存同一运行的成果引用（`artifact_id`、`version_id`、`sha256`），缺失时为 null。差异与测试正文保持原运行的可见范围。

## S4 执行终态与成果应用补偿合同（2026-10-11）

- **取消**：Run 为 `queued`、`awaiting_approval` 或 `awaiting_review` 时，取消请求直接收敛为 `cancelled`；`awaiting_approval` 的未处理审批同时失效。`running` 取消继续使用 `cancel_requested`，由 Worker 在安全边界收敛为 `cancelled`。进程恢复时，已请求取消的活动 Run 为 `cancelled`，其余活动 Run 为 `interrupted`。
- **成果应用 journal**：应用前建立与 manifest 同目录的原子 journal，记录原文件哈希、替版哈希、已应用路径和阶段。数据库提交失败且能证明未提交时回滚文件；提交结果不明确时保留 journal，由下次 Worker 启动恢复，禁止猜测性覆盖。
- **恢复**　Worker 先在写事务内核对 Run 和应用目录。成功且已应用、备份目录一致的 `applying/applied` 记录只补记 `committed`。仅在 Run 仍待验收、未提交、路径和变更清单一致、目标可归类为原版或替版且所需备份通过哈希校验时补偿文件。不确定时停止自动写回并要求人工复核，保留已有终态。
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
## v0.3.2增量API合同（2026-10-24；已实施，待统一人工验收）

批准范围及精确字段见唯一活动计划§4.2/4.4，本节是现有API真源的增量索引。规划新增`GET/POST /graphs/{id}/planning`、`POST /graphs/{id}/planning/candidates`、`POST /graphs/{id}/planning/generate`、`POST /graphs/{id}/planning/decision`及候选选择入口；GET不写入，写操作验证expected_revision/request_id、同图同Space绑定、active基线和当前候选。既有Session消息/草稿、GraphCandidate/decision与Run合同保持；所有权限/CAS由后端复验。

路线共创的 `POST /graphs/{id}/planning/generate` 可传 `record_in_discussion: true` 与可选的 `expected_draft_revision`。新请求将需求写入当前规划讨论和冻结上下文，版本匹配时清除已提交草稿。生成成功时在同一事务中发布候选、更新指针和写入助手摘要。原请求重放返回原 Run，同一规划讨论已有活动任务时拒绝新的互动生成。省略 `record_in_discussion` 继续沿用只生成候选的行为。模型请求使用 JSON 对象模式。仅输出格式无效或为空时可使用独立请求 ID 自动纠错一次，每次均独立核对 Run 状态和网关预算。

交互新增`GET /practices/{id}/interaction`、`GET/PUT /practices/{id}/workspace`、`POST /practices/{id}/interaction/check`、`POST /practices/{id}/assist`、`POST /practices/{id}/edit-proposals/{proposal_id}/decision`，显式`mode=interactive_review`复用attempts，node生成以显式交互请求选择新形式。只读初值revision0，不因GET创建行；保存/检查/建议/接受均校验当前版本与归属；检查request_id幂等，接受校验文件hash并原子更新。公开响应不含grading/答案；AI explain/hint/suggest_change复用Run与预算，不获得执行或自动掌握写入权限。旧API与默认模式保持，失败继续结构化AppError。接口实现和合成回归已核对，真实模型质量与产品验收仍未验证，详见 VERIFICATION。
