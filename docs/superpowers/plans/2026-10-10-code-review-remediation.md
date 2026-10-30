# 代码审查与修复工单（2026-10-10）

**Goal:** 在不放宽现有安全边界的前提下，修掉本次只读审查确认的并发、取消、清理、前端缺陷；并让"代码 head = 20261009_0006 + 正式库 = 20261009_0003"这个**当前无法启动**的状态有明确出口。

**Scope:** 只处理本文件列出的条目。不要顺带重构，不要改安全边界的设计意图，**不要执行 D5 数据库切换**（见 P0-2 的禁止项）。

**Tech stack:** Python 3.11 / FastAPI / SQLAlchemy 2 async / aiosqlite / Alembic / React 19 + Vite / Windows MXC 沙箱。

**审查方式:** 只读审查（未改动任何源文件，已用 `git ls-files` + mtime 全量核对）。所有"证据"标注了是**实测**、**读码**还是**他人报告未复现**。行号取自审查时的工作树（尚无 commit），代码改动后请按符号名重新定位。

---

## 0. 先读：环境陷阱与可复现基线

这台机器的 `%TEMP%` 对子进程不可写（PowerShell 可写，python/node 子进程不可写）。它会造成两个**与代码无关的假失败**：

| 命令 | 直接跑 | 把 TEMP 指到工作区 |
|---|---|---|
| `pytest -q` | `1 failed, 111 passed` | **`112 passed`** |
| `npm run build` | `[vite:esbuild-transpile] remove ...Access is denied` | 构建成功 |

跑测试/构建前先重定向 TEMP，否则你会去修一个不存在的问题，而且 `vite build` 失败时会先清空 `web/dist`（后端要挂载的 SPA）。

```powershell
$tmp = 'E:\learning work\.review-tmp'; New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$env:TEMP = $tmp; $env:TMP = $tmp
Push-Location 'E:\learning work\backend'
& '.\.venv\Scripts\python.exe' -m pytest -q
& '.\.venv\Scripts\python.exe' -m ruff check src tests migrations
Pop-Location
Push-Location 'E:\learning work\web'; npm run build; Pop-Location
```

**审查实测基线（请以此为准）**
- `pytest -q`：**112 passed**（跑了 3 次：45.2s / 45.6s；失败用例单独跑 `1 passed`），0 skip / 0 error。
- `ruff check src tests migrations`：`All checks passed!`（ruff 0.16.10）。
- `npm run build`（tsc -b && vite build）：成功。`assets/index-*.js` 692.42 kB（gzip 211.33 kB），CSS 68.95 kB（gzip 17.47 kB）。
- 真实服务（全新空库，端口 8222）：`GET /api/v1/health` 200；`/runtime/status` 显示 `worker.alive=true`、`codex_available=true`、`sandbox_ready=false`、`execution_enabled=false`（fail-closed 生效，符合设计）。
- 边界实测：无 capability → 401；错误 capability → 401；外部 Origin → 403；`Sec-Fetch-Site: cross-site` → 403；伪造 Host → 400；`gateway/responses` 无 run bearer → 401。
- 正式库 `data/learning.db`：revision `20261009_0003`，23 张表，`integrity_check=ok`，`foreign_key_check` 空。

---

## 1. 明确"不要修"的假问题（本次审查中一度被报为缺陷、复核后推翻）

**这四条不要为它们改代码**：

1. **`test_business_api.py::test_project_delete_scrubs_model_payload_and_removes_only_owned_files` 失败 = 环境假失败**，不是代码缺陷。TEMP 可写时该用例与其他 111 项全过。根因：SQLite 在大级联删除时需要临时存储。真实改进见 **P1-8**（加 `temp_store` / 可写性预检 / 500 兜底），不要动删除逻辑本身。
2. **"项目删除功能因级联必然失败"——不成立**，同 1。
3. **"`docs/VERIFICATION.md` 是过时宣传文档"——不成立。** 它记录的 "112 项"、"692.42 kB / gzip 211.33 kB" 与我独立实测**逐字节一致**；57/83/94/99/112 是分阶段历史条目，不是互相矛盾。合理的部分只是：时长随机器变化（记录 40.36s，实测 45-62s）、未写明 TEMP 前提、沙箱结论依赖手动脚本 → 见 **P2-6**。
4. **"worker 丢失了失败原因（`str(exc)` 是错误码）"——不成立。** `AppError.__init__` 调用了 `super().__init__(message)`（[errors.py:6](backend/src/errors.py#L6)），因此 `str(exc)` 就是可读 message，[worker.py:187](backend/src/runtime/worker.py#L187) 存的是正确内容。

---

## 2. P0

### P0-1 先把当前 v0.3 工作树变成可回退的提交（⚠️ 需用户确认后执行）

**现状（实测）**：仓库只有 1 个 commit `df1fc72`；工作树 **48 个 modified/deleted + 39 个 untracked**。v0.3 领域升级的核心产物全部处于未跟踪状态：

- `backend/src/models/`（由 `models.py` 拆分）、`src/identity/`、`src/spaces/`、`src/sessions/`、`src/practices/`、`src/navigator/`、`src/agents/`、`src/control_access.py`、`src/runtime/domain_handlers.py`
- `backend/migrations/domain_schema.py` + 4 个 2026-10-09 迁移
- `docs/DOMAIN_MODEL.md`、`docs/superpowers/**`、`web/tests/**`、`scripts/domain_*.py`、`scripts/verify_*.py`、`scripts/open*.py|ps1`

**风险**：没有增量历史 → 无法二分、无法 reset 回单点、无法 review diff；P0-2 的切换一旦出问题，唯一退路是备份。且**没有 CI**（`.github` 不存在），[check.ps1](scripts/check.ps1) 只能手动跑。

**动作**：按功能边界拆成若干提交（建议：① 后端领域模型+迁移 ② 后端路由/服务 ③ 运行时/沙箱 ④ 前端 ⑤ 文档与脚本），提交前对每个提交跑一次基线命令。

**验收**：`git status` 干净（`data/`、`.venv/`、`node_modules/`、`web/dist/` 仍被忽略）；`pytest -q` 仍 112 passed；每个提交可单独回退。

**注意**：这是改变 Git 历史的用户可见操作，执行前请让用户确认提交粒度与分支名。

### P0-2 决定并执行数据库切换出口（⚠️ 禁止项见下）

**现状（实测复现）**：正式库 `data/learning.db` 在 `20261009_0003`，代码迁移 head 为 `20261009_0006_domain_constraints`。[database.py:29-36](backend/src/database.py#L29-L36) 在 `alembic_version != [(head,)]` 时主动抛错：

```
RuntimeError: DOMAIN_CUTOVER_REQUIRED: 已有数据库需要经过副本验证与正式切换；普通启动不会自动升级。
ERROR:    Application startup failed. Exiting.
```

→ 现在执行 `.\scripts\start.ps1` 会直接失败。我用**真实库副本**复现（未动原库），全新空库则能正常启动。

**这是设计正确的 fail-closed 保护，不要放宽它**：不要改成自动 `upgrade`，不要自动 `stamp head`，不要吞掉这个异常。

**出口二选一**：
- (a) **推荐**：完成 P0-1 后按既有流程推进 D5——副本演练 + SQLite/文件集备份 + 停止 API/Worker + 切换，并把结果写回 `docs/VERIFICATION.md`。
- (b) 若暂时只需要"能跑起来"：把工作树回退到 0003 基线代码，而不是放宽守卫。

**验收**：`scripts/start.ps1` 能启动；`GET /api/v1/health` 返回 200；正式库 revision 与代码 head 一致；`docs/DEVELOPMENT_PLAN.md` 的 D5 状态与实际一致。

**禁止**：在没有已验证备份的情况下对正式库执行 `alembic upgrade`；不要用 `scripts/domain_migrate.py` 之外的临时脚本直接改正式库。

---

## 3. P1（每条：位置 / 证据 / 根因 / 修法 / 验收）

### P1-1 乐观并发 CAS 不在写事务内 → 静默丢更新

- **位置**：[spaces/router.py:77-116](backend/src/spaces/router.py#L77-L116)（`patch_space`，完全没有加锁）、[sessions/router.py:103-136](backend/src/sessions/router.py#L103-L136)（`resume` / `patch_session`）。正确写法已存在：[projects/service.py:29-36](backend/src/projects/service.py#L29-L36) 的 `lock_project`，learning / work / navigator 都在用。
- **证据（实测）**：用应用真实 engine 并发跑两个同 `expected_revision` 的 PATCH → 两个都返回 200，一个改动消失，`revision` 只 +1；SELECT 之后 `connection.in_transaction` 为 `False`。
- **根因**：pysqlite 默认 `isolation_level` 下 SQLAlchemy 只在 DML 前发 `BEGIN`，所以"SELECT + 比对 revision"发生在写事务之外，CAS 不成立。与 `docs/DOMAIN_MODEL.md` 中"同一事务比较并递增"的描述相矛盾。
- **现实触发**：双击提交类按钮（前端多处缺 `disabled={busy}`，见 P1-10）或开两个标签页。
- **修法**：在 `Database.__init__` 注册 engine 级 `begin` 事件执行 `BEGIN IMMEDIATE`（SQLAlchemy pysqlite 官方配方）；或对热点路由改为 `UPDATE ... WHERE revision = :expected` 后按 `rowcount == 0` 返回 409。
- **验收**：新增并发测试——两个并发 PATCH 携带相同 `expected_revision`，必须**恰好一个 200、一个 409**，且 `revision` 只 +1。

### P1-2 素材导入的密钥过滤可绕过 → 凭据可能进快照并送进模型上下文

- **位置**：[materials/service.py:80-90](backend/src/materials/service.py#L80-L90)（`SECRET_FILE` 按文件名、`SECRET_CONTENT` 按内容）。
- **证据（实测）**：`config.yaml` 含 `database_url: postgres://admin:hunter2@db.internal/prod`、`app.json` 含 `{"token_value": "abcdefghijklmnop12345"}` —— 两者都进入 manifest，并可通过 `GET /materials/{id}/file?path=config.yaml` 原样读回（200）。只有 `.env.local` 因文件名被跳过。
- **影响**：与 README「跳过密钥文件」的承诺不符；快照内容会进入模型上下文 → 本机凭据有外送给 provider 的风险。
- **修法**：新增"素材导入根目录允许清单"设置；`SECRET_CONTENT` 增补 `://user:pass@`、`*_token`、`*_key`、`*_secret` 的取值形态；导入命中时明确跳过并记录原因。
- **验收**：新增测试——上述两份文件必须被跳过（或整个导入被拒），且原因对用户可见。

### P1-3 取消与完成之间存在竞态，终端状态没有单一写入者

- **位置**：`handle_model` 在终端事务前**有** cancel 复查（[domain_handlers.py:228-231](backend/src/runtime/domain_handlers.py#L228-L231)）；`handle_exercise`（[handlers.py:182-201](backend/src/runtime/handlers.py#L182-L201)）与 `handle_coding`（[handlers.py:519-547](backend/src/runtime/handlers.py#L519-L547)）**没有**。取消交付完全依赖 worker 的 0.2s 轮询 + `task.cancel()`（[worker.py:163-181](backend/src/runtime/worker.py#L163-L181)）。
- **证据（读码，逻辑完整）**：`cancel_run` 对 `running` 只置 `cancel_requested`（[queue.py:99-101](backend/src/runtime/queue.py#L99-L101)）；若 handler 在轮询发现前完成终端提交，取消被忽略（run 仍 succeeded/artifacts 照写）；若在终端提交过程中被取消，则可能出现 run 标 cancelled 而部分副作用已提交。
- **修法**：在 `handle_exercise` / `handle_coding` 的终端事务开头补同样的 `cancel_requested` 复查（最好在 `BEGIN IMMEDIATE` 内），保证"cancelled"不会被终端提交覆盖；或引入单一终端状态写入者。
- **验收**：新增测试——在终端提交前写入 `cancel_requested`，run 必须结束为 `cancelled`，且不产生新的 artifact / `status="succeeded"`。

### P1-4 取消 coding 不杀进程树 → 沙箱孙进程可能变孤儿

- **位置**：[handlers.py:548-554](backend/src/runtime/handlers.py#L548-L554) 只发 `turn/interrupt`；[codex.py:250-257](backend/src/runtime/codex.py#L250-L257) 只 `terminate()/kill()` 直接子进程；coding 路径不调用 `command/exec/terminate`（仅 `bounded_command` 在取消/超时路径调用，[handlers.py:78-83](backend/src/runtime/handlers.py#L78-L83)）。没有任何 Job Object。
- **证据（读码）**：取消一个正在跑长 `command/exec` 的 coding run，或 worker 被强杀（[serve.py:19-29](scripts/serve.py#L19-L29) 的 `taskkill /T /F` 到不了沙箱孙进程）时，被沙箱启动的 python/pwsh 会继续无主运行。
- **修法**：每次 `command/exec` 放入 Windows Job Object 承载；或在所有终端路径（取消/超时/`tool_call_limit`/`client/disconnected`）记录并终止执行中的 pid。
- **验收**：新增测试——假 Codex 客户端阻塞在 `command/exec`，取消后断言该 pid 已不存在（无孤儿）。

### P1-5 worker 崩溃后 run 永久 `running`，并占住项目写槽位

- **位置**：[worker.py:102-132](backend/src/runtime/worker.py#L102-L132) 的 `recover()` 只在 worker **启动时**执行；心跳只被展示（[sandbox.py:266-274](backend/src/runtime/sandbox.py#L266-L274)）；槽位由部分唯一索引 [models/runtime.py:24](backend/src/models/runtime.py#L24) 约束。
- **证据（读码）**：worker 中途死掉后，`running` 的 run 会一直占住该项目 L1 coding 槽位（新 run 409），`DELETE /projects/{id}` 也会以 `RUN_ACTIVE` 拒绝，直到有人重启 worker。
- **缓解（已存在，故严重度定为中）**：[serve.py:64-66](scripts/serve.py#L64-L66) 在任一子进程退出时整体退出，正常路径下重启即触发 `recover()`。
- **修法**：API 侧按心跳新鲜度回收——`RuntimeState["worker"].heartbeat` 超过约 3× 心跳间隔即把 `running`/`awaiting_approval` 标 `interrupted`（复用 `recover()` 逻辑），并在 `/runtime/status` 暴露该状态。
- **验收**：新增测试——伪造过期心跳 + `running` run，触发回收后 run 变 `interrupted` 且槽位释放。

### P1-6 未知用量把 token 合计当 0

- **位置**：[model_gateway/router.py:103-106](backend/src/model_gateway/router.py#L103-L106)。
- **证据（读码 + 线上数据）**：`unknown_usage` 记录的 `input/output tokens` 为 0 却被计入 totals；只有 `cost` 被正确置 `null`（`router.py:108-112`）。正式库 37 条记录 `cost` 全为 `null`（这部分行为正确）。
- **影响**：与 README「未知价格或中断用量显示为未知，不按零计算」的承诺不一致（cost 做到了，token 没做到）。
- **修法**：存在 `unknown_usage` 记录时 token 合计返回 `null`，或改为"仅 settled 的小计 + `unknown_usage_records` 计数"。
- **验收**：改 `tests/test_gateway.py` 的未知用量用例，断言 token 合计不把未知算作 0。

### P1-7 Windows 下 `/api/` 未匹配路径返回 200 HTML（本项由本次审查独立发现）

- **位置**：[main.py:18-27](backend/src/main.py#L18-L27) `SPAFiles.get_response` 的守卫 `path.startswith("api/")`。
- **证据（实测 + 根因验证）**：`GET /api/v1/nope`（带 capability）→ `200 text/html`，返回 `index.html`。根因：Starlette 1.7 `StaticFiles.get_path` 使用 `os.path.normpath(os.path.join(*route_path.split("/")))`，在 Windows 上得到 `api\v1\nope`，守卫永远不成立（已在 `.venv` 内验证 `startswith("api/") == False`）。
- **影响**：未匹配的 API 路径返回 200 + HTML，前端会报"本机服务未返回有效数据"而非明确的 404；也掩盖路由拼写错误。
- **修法**：判断前归一化分隔符（`path.replace("\\", "/")`），或对 `/api/` 前缀直接返回 JSON 404。
- **验收**：新增测试——带 capability 请求未匹配的 `/api/v1/*` 必须 404 且 `content-type` 为 `application/json`。

### P1-8 大级联删除/迁移依赖可写 TEMP，且失败不可诊断

- **位置**：[projects/router.py:147-148](backend/src/projects/router.py#L147-L148)（`DELETE FROM project` 在 commit 时依赖 SQLite 临时存储）；[domain_constraints.py:25-34](backend/migrations/versions/2026-10-09_domain_constraints.py#L25-L34)（逐表重建，9188 行 run_event 的复制同样需要）；[database.py:46-52](backend/src/database.py#L46-L52) 未设置 `temp_store`。
- **证据（实测）**：TEMP 不可写时删除项目与迁移复制都会抛 `sqlite3.OperationalError: unable to open database file`；TEMP 可写时一切正常。
- **修法**：连接上执行 `PRAGMA temp_store=MEMORY`（或把 `SQLITE_TMPDIR` 指向 `data_dir`）；启动/迁移前做一次临时目录可写性预检，失败时给出明确错误码。
- **验收**：在 TEMP 不可写的环境里，删除项目/迁移要么成功，要么报明确的"临时目录不可用"，而不是 `unable to open database file`。

### P1-9 前端：`/runtime/status` 失败会把成功的写操作报成失败

- **位置**：[App.tsx:43-47](web/src/App.tsx#L43-L47)（`Promise.all([api.projects(), api.runtime()])`）+ [App.tsx:72-79](web/src/App.tsx#L72-L79)（`refresh()` 位于上报失败的 `try` 内）。
- **证据（读码，已核对）**：`runtime/status` 500/超时时 —— (a) 首次加载不会 `setProjects`，侧栏显示"还没有项目"并弹出错误，尽管 `/projects` 返回 200；(b) 之后每次成功写入（建 Session、发消息、确认记忆、导入素材）都会被报成失败，调用方跳过成功分支。
- **修法**：projects 与 runtime 分开请求；`refresh()` 的失败不得判定业务操作失败。
- **验收**：让 `/runtime/status` 返回 500，创建 Session 仍提示成功且侧栏正常显示项目列表。

### P1-10 主操作静默失败（未捕获的 promise）

- **位置**：[DomainWorkspace.tsx:1159-1175](web/src/DomainWorkspace.tsx#L1159-L1175)、`974-979`、`1642-1652`、`492`；[RunPanel.tsx:115](web/src/RunPanel.tsx#L115)（经 `mutate` 之外的 `void` 调用）；[Settings.tsx:103](web/src/Settings.tsx#L103)。
- **证据（读码）**：API 不可用或返回 409 时，"让代码导师解释所选行"等按钮点了没有任何反馈（无错误、无 loading），只有 console 里一条未捕获 rejection。
- **修法**：统一走 `mutate()` / try-catch，用 `humanError` 呈现。
- **验收**：后端返回 409/500 时界面必须出现错误提示。

### P1-11 遗留死代码（会误导后续开发）

> 2026-10-23 当前引用复核：下方是2026-10-10的历史调查，不能作为整文件删除清单。当前`Learning.tsx`和`Work.tsx`的首页/独立内容实现由App与测试入口使用，`LearningNode.tsx`也在正式依赖链中，须保留。当前无入口的候选仅为`Materials.tsx`整文件、Work中的旧`Work/Proposals/Tasks`子树及Learning中的旧`Memory`导出；本次尚未移除。清理仍需按当前代码逐项核对；本段其余旧条目保留历史含义。当前批次与实际验证入口为[开发计划](../../DEVELOPMENT_PLAN.md)和[验证记录](../../VERIFICATION.md)。

- **位置**：[projects/context.py:10](backend/src/projects/context.py#L10) 引用了已被删除的模型（`Conversation/Exercise/LearningState/RoadmapVersion`）→ **import 即 `ImportError`**，且全仓库无人 import；`web/src/Learning.tsx`、`Materials.tsx`、`Work.tsx`、`Conversation.tsx`、`LearningNode.tsx` 无人引用（[App.tsx:6-8](web/src/App.tsx#L6-L8) 只引 3 个组件），它们调用的 `/conversations/...`、`/roadmaps`、`/learning-states`、`/exercises/...` 已无路由，`overview` 也不再返回 `roadmaps/conversations/exercises/learning_states`；`api.ts` 中约一半接口属于这批废弃调用。
- **证据（读码 + 构建产物）**：这些组件的文案在 `dist` 产物中 0 命中 = 未被打包。
- **修法**：删除（推荐），或移植到新契约并真正接线。删除时同步清理 `api.ts` 的废弃半区。
- **验收**：`tsc -b` 与 `npm run build` 通过；仓库内 grep 无残留引用。

---

## 4. P2 清理与加固清单

| ID | 问题 | 位置 | 修法 |
|---|---|---|---|
| P2-1 | capability 文件与启动器 HTML 继承 `Authenticated Users:(M)` / `Users:(RX)`，`0o600` 在 Windows 无效（`icacls` 实测）→ 同机其它账户可读并获取完整管理 API | [control_access.py:14-38](backend/src/control_access.py#L14-L38) | 显式 owner-only DACL（关闭继承）或用 DPAPI 包裹 capability；启动器 HTML 同等处理 |
| P2-2 | `/docs`、`/redoc`、`/openapi.json` 无凭据可访问（实测 200），整个 API 面可枚举 | [main.py:47](backend/src/main.py#L47)、`main.py:52-54` | `docs_url=None, openapi_url=None`，或纳入 capability 校验；把"非 `/api/` 即公开"改为显式公开白名单 |
| P2-3 | 网关路由先 `await request.json()` 再查 2MB 上限，uvicorn 无 body 限制 | [router.py:128-131](backend/src/model_gateway/router.py#L128-L131) | 先校验 `Content-Length` / 用带上限的流式读取 |
| P2-4 | provider 失败/中断会**永久**占用当日预算（`reserved_tokens` 只在成功结算时释放） | [service.py:232](backend/src/model_gateway/service.py#L232)、`278-284`、`367-369` | 明确的 provider 拒绝（无用量）应释放预留；只对结果不确定的情况保持保守 |
| P2-5 | `masked_key` 对 ≤4 字符的 key 全量回显 | [secrets.py:59-60](backend/src/model_gateway/secrets.py#L59-L60) | 低于阈值时全部打码 |
| P2-6 | `VERIFICATION.md` 未写明 TEMP 前提；时长随机器变化 | [VERIFICATION.md](docs/VERIFICATION.md) | 在"重跑检查"里补 TEMP 前提与预期输出；数字以新跑一次为准 |
| P2-7 | 未文档化的 `DEEPSEEK_API_KEY` 兜底会把无关工具的变量当凭据发给 provider | [config.py:21](backend/src/config.py#L21) | 移除无前缀兜底，或明确写入文档与设置页来源提示 |
| P2-8 | 无分页/无项目过滤：`/usage`（还会加载全文列）、`/assessments`（全局返回所有项目，含用户笔记 `findings`） | [model_gateway/router.py:92-102](backend/src/model_gateway/router.py#L92-L102)、[learning/router.py:391-397](backend/src/learning/router.py#L391-L397) | 加分页 + 项目维度过滤 |
| P2-9 | `GET /projects/{id}/navigator` 遇畸形 fingerprint（模型产物）直接 500 | [navigator/router.py:54-61](backend/src/navigator/router.py#L54-L61) | `isinstance` 守卫 → 返回 `is_stale=True` 或 `MODEL_OUTPUT_INVALID` |
| P2-10 | `GET /spaces/{id}/graph` 造了一个只 `flush()` 不 `commit()` 的 graph，每次 GET 返回不同 id | [learning/router.py:146-167](backend/src/learning/router.py#L146-L167) | 补 `await session.commit()` |
| P2-11 | `memory_entry.project_id` 是 `ondelete=CASCADE` → README「删除项目保留个人记忆」实际只由单个 handler 兜住 | [models/memory.py:26-28](backend/src/models/memory.py#L26-L28)、[projects/router.py:144-146](backend/src/projects/router.py#L144-L146) | 改为 `ON DELETE SET NULL` + 回填 `layer='personal' AND deleted=0` 的行 |
| P2-12 | `execution_run.status` 无 CHECK，而两个部分唯一索引按字面量状态匹配 → 非法状态静默关掉并发保护 | [models/runtime.py:14](backend/src/models/runtime.py#L14)、`24-25` | 补 CHECK（沿用 0006 的表重建手法） |
| P2-13 | `accept_run` 在持有 SQLite 写锁期间重写用户真实源码目录；回滚只捕获 `SQLAlchemyError` | [work/router.py:252-265](backend/src/work/router.py#L252-L265)、`286-289` | 文件操作移出事务；`except BaseException` → `application.rollback()` |
| P2-14 | 磁盘：`data/` 150MB，其中 `control/` 132.7MB 是每 run 的 codex-home 副本（4 个 run 占 125MB）；`scratch` 从不清（线上有 3 个 cancelled run 残留） | `data/control/runs/*`、`data/scratch/*`、[prune_orphaned_data.py](scripts/prune_orphaned_data.py) | 终端路径清理 scratch；run 结束/项目删除时回收 codex-home；扩展 prune 覆盖终态 run |
| P2-15 | 无 CI；ruff 只开 `E/F/I`；`integration` marker 无人使用 | `.github`（不存在）、[pyproject.toml:26](backend/pyproject.toml#L26) | 加最小 CI 跑基线命令（含 TEMP 重定向）；开 `B`（bugbear）规则 |
| P2-16 | 版本号四处不一致：pyproject `0.2.0`、FastAPI `0.3.0`、web `0.1.0`、README 标题 `v0.2` | [pyproject.toml:3](backend/pyproject.toml#L3)、[main.py:47](backend/src/main.py#L47)、[package.json:4](web/package.json#L4)、[README.md:1](README.md#L1) | 统一到单一版本源 |
| P2-17 | 前端单 chunk 692kB，`treeshake: false`（为绕开 React 19 CJS 的 Rollup OOM；VERIFICATION.md 已如实记录该权衡） | [vite.config.ts:22-27](web/vite.config.ts#L22-L27) | 拆分废弃接口后重开 tree-shaking，并记录 gzip 体积对比 |
| P2-18 | 无持久服务端日志（`data/logs/server.*.log` 为 0 字节） | `data/logs/` | 明确日志落盘与轮转策略 |
| P2-19 | `PATCH/DELETE /memory/{id}` 只按主键操作、无项目/归属范围、不校验已确认状态；DELETE 清空 `history/origin` 与文档「保留来源和修改历史」不一致 | [memory/router.py:118-142](backend/src/memory/router.py#L118-L142) | 加范围与状态校验；保留 history/origin 或修正文档 |
| P2-20 | `GET /assessments` 与 `POST /assessments/{id}/decision` 不按项目范围；`POST /materials/{id}/practices/generate` 收原始 `dict`（100 万字符 goal 可入库、`session_id` 静默丢弃） | [learning/router.py:391-413](backend/src/learning/router.py#L391-L413)、[practices/router.py:145-158](backend/src/practices/router.py#L145-L158) | 加项目范围与真正的 Pydantic 输入模型（含长度上限） |
| P2-21 | 客户端可控的 `?source=` 审计字段可被 HTTP 伪造（worker 内部用 `source="model"`） | [learning/router.py:180](backend/src/learning/router.py#L180) | 路由包一层固定 `source="manual"`，或 `Literal["manual"]` |

---

## 5. 必须补的测试（当前完全没覆盖的高风险面）

1. **沙箱真实拦截**：`_probe_profile` 从未被任何测试执行 → 删掉它 112 项仍全绿。需要真实 Codex 上的探测断言（越界读写必须被拒、离线拒绝连接、联网放行），并断言"沙箱不可用时执行必须停用"。
2. **`apply_application` 的回滚**：「写错误时回滚」只有正向与预检冲突用例，没有任何负向注入。需要：① 两个文件中第二个写失败 → 断言第一个字节级还原；② 写成功后 commit 失败 → 断言 `rollback()` 还原源码；③ 新建文件被回滚后必须删除。
3. **DPAPI 正向路径**：现有用例只断言"非 Windows 上拒绝"（monkeypatch `os.name="posix"`）。需要 Windows 上的 `write`/`read` 往返、磁盘字节非明文、以及"环境变量优先于界面保存的 key"。
4. **密钥过滤的端到端**：现有断言只看 `shell_environment()` 返回的 dict，需要真的 spawn 子进程断言变量不存在。
5. **取消/超时/崩溃**：需要在真实命令执行**过程中**取消（配合 P1-4 断言无孤儿进程）、worker 被杀后的回收（配合 P1-5）、以及 `chunk 阶段边界` 的恢复。
6. **并发 CAS**：P1-1 的并发用例（当前 TOCTOU 只有代码级证据，无测试）。
7. **契约一致性**：以 `create_app` 枚举全部特权路由断言无 capability 时 401（`test_business_api.py` / `test_domain_api.py` 用的是裸 `FastAPI()`，绕过了控制中间件）；补未匹配 `/api/*` 的 404 JSON（P1-7）。

---

## 6. 未验证事项与需用户决策

**本次审查未跑、也无法替代的**：真实 MXC 沙箱探测、真实 DeepSeek 调用、真实 Codex coding turn、Playwright e2e。这些必须由 P0-2 的切换流程和 §5 的测试补齐。特别是"沙箱确实拦住越界访问"目前只有手动脚本证据。

**另有一条他人报告未复现**（标注为待确认）：e2e 中 `web/tests/workspace.spec.ts:123` 在默认 4 worker 下约 50% 失败（`--repeat-each=3 --workers=1` 时 12/12 通过），且第二次全量运行因端口残留（`reuseExistingServer: false`）全部失败。请自行复现后再改。

**需要用户决策**：
1. P0-1 的提交粒度与分支名（改变 Git 历史，需确认）。
2. P0-2 选 (a) 推进 D5 还是 (b) 回退代码到 0003 基线。
3. 当前**没有任何模型凭据**（无 `.env`、无 `data/control/*.dpapi`）——重启后需在设置页重新填写 DeepSeek API Key。

---

## 7. 本次审查的方法与副作用披露

- **方法**：6 路并行只读深挖（安全边界、运行时、数据层、HTTP API、前端、测试真实性）+ 主导者一线复核。两条被报为"高危/关键"的结论在复核时被**推翻**（见 §1 第 1、3 条），一条高危被降级（P1-5），一条被证伪（§1 第 4 条）。§1 的存在就是为了避免后续为假问题改代码。
- **未改动任何源文件**：已用 `git ls-files` + mtime 全量核对，审查窗口内无任何 tracked 文件被写入。
- **副作用 1**：`web/dist` 被重建。本机 TEMP 不可写会让 `vite build` 先清空 `dist` 再失败（`dist` 被 gitignore，无法从 git 恢复）；已用重定向 TEMP 的构建恢复，产物与 `VERIFICATION.md` 记录一致。
- **副作用 2**：`data/learning.db` 被一次只读备份操作 checkpoint 了 WAL（mtime 变化，原 4.2MB `-wal` 已合并）。复核：`integrity_check=ok`、各表行数与操作前完全一致、revision 仍为 `20261009_0003`。
- **工作区最终状态**：所有审查临时目录已清理；未跟踪文件 = 项目自身的未提交文件（本文件是其中之一）。
