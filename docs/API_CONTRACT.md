# 首版 API 契约

前缀 /api/v1。列表直接返回 JSON 数组，单对象直接返回 JSON 对象；错误为 {"error":{"code":"...","message":"..."}}。所有 ID 为字符串。

GET /projects；POST /projects {title,goal}；GET/PATCH/DELETE /projects/{id}；GET /projects/{id}/overview 返回 {project,conversations,roadmaps,materials,exercises,proposals,tasks,memory_candidates,memory_entries,runs,learning_states}。

POST /projects/{id}/conversations {title,mode:learning|work,context?}；GET /conversations/{id}/messages；POST /conversations/{id}/messages {content} → {message,run}。

v0.3 P0 的 Conversation 新增 `context`。省略或 `{}` 表示项目讨论；节点讨论为 `{"kind":"learning_node","roadmap_id":"路线版本ID","node_id":"节点ID"}`。只接受上述字段，拒绝 null、未知字段、未确认路线和不属于当前项目的节点。绑定创建后不可变；历史已确认路线仍可继续讨论。数据库迁移 `20261009_0003` 将旧对话设为 `{}` 并保留消息。模型上下文包含项目、讨论模式、生效路线、绑定路线与节点、已保存学习状态、相关练习的题目和起始代码、已确认记忆及完整有效历史；不传参考答案或测试源码。

POST /projects/{id}/roadmaps {title,nodes:[{id,title,description}]}；POST /projects/{id}/roadmaps/generate {goal} → Run；POST /roadmaps/{id}/decision {decision:confirm|reject}。GET /projects/{id}/roadmaps。POST /projects/{id}/learning-states {node_id,status,notes}。

POST /projects/{id}/memory-candidates {layer:personal|project|conversation|learning,content,source}；POST /memory-candidates/{id}/decision {decision:confirm|reject}；PATCH /memory/{id} {content}；DELETE /memory/{id}。

POST /projects/{id}/materials/import {path}；GET /materials/{id}/files；GET /materials/{id}/file?path=relative → {path,content,language,analysis}；POST /materials/{id}/annotations {path,start_line,end_line,note}；GET /materials/{id}/annotations；POST /materials/{id}/explain {path,start_line,end_line,question} → Run。

POST /projects/{id}/exercises {title,instructions,starter_code,solution,test_code,node_id?}；POST /materials/{id}/exercises/generate {path?,goal?} → Run；GET /exercises/{id}/solution → {solution}；POST /exercises/{id}/attempts {code} → {attempt,run}；GET /exercises/{id}/attempts；POST /exercises/{id}/hint {code,level} → Run。Exercise 默认响应不包含 solution。

POST /projects/{id}/proposals {title,goal,background,hypothesis,method,risks,acceptance_criteria,material_id?}；POST /projects/{id}/proposals/generate {material_id?,goal} → Run；POST /proposals/{id}/decision {decision:confirm|reject} → {proposal,tasks}。PATCH /proposals/{id}。

POST /tasks/{id}/runs {permission_level:0|1} → Run；GET /runs/{id}；GET /runs/{id}/events?after=seq 为 SSE；POST /runs/{id}/cancel；GET /runs/{id}/artifacts；POST /approvals/{id}/decision {decision:accept|decline}；POST /runs/{id}/accept {apply:true}。

GET /settings；PUT /settings {api_key?,model?,daily_token_limit?,run_token_limit?,max_output_tokens?,input_price?,cached_price?,output_price?,price_date?}；GET /usage → {totals,records,budget}；GET /runtime/status；POST /runtime/probe；GET /health。

Run 字段：id,project_id,kind,task_id,status,input_data,result,error,permission_level,cancel_requested,created_at,updated_at。status：queued,running,awaiting_approval,awaiting_review,succeeded,failed,cancelled,interrupted。kind：chat,roadmap,hint,explain,proposal,exercise_generate,exercise,coding。事件：{seq,run_id,type,payload,created_at}。结果存于 run.result。Artifact 含 kind,path,content。预算和调用均由 Gateway 负责。

事件同时支持 Last-Event-ID 请求头与 after 查询参数补读，按 seq 去重。个人记忆跨项目共享，其来源项目删除后 project_id 可为 null；其他记忆保持项目隔离。项目阶段允许 learning、exploration、prototype、work、completed，与对话模式独立。

删除项目会先清除 Gateway 调用正文和回答，再保留可核账的 Token/价格记录；删除该项目下的源码快照、练习/Work 副本、差异备份和每 Run Codex 会话。来源项目删除时，未删除的 personal Memory 解绑后保留。
