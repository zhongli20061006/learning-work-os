# Learning OS v0.3.3

本地个人 AI 学习与工作空间，中文界面，默认使用 DeepSeek。React / TypeScript / Vite 前端、FastAPI 后端、SQLite / Alembic 持久化与独立 Worker 均在本机运行。

## 当前状态与验收边界（2026-12-06）

- **主项目目录与分支**：`E:\learning work` / `codex/v033-learning-experience`（原 `E:\learning-work-v032` 仅作历史工作树记录，日常开发固定在主目录）。
- **已获用户验收（`USER_ACCEPTED`）**：E1 工作区归并、节点工作台与文档阅读整改、B5/B6、B7/B8。
- **已接入 `18770` 长期验收环境，待人工验收（`WAITING_FOR_USER_ACCEPTANCE`）**：
  - **B9 整体验证与收尾**（阶段范围见 [v0.3.3 总计划](docs/superpowers/plans/2026-10-25-v0.3.3-master-plan.md)）。
  - **后端一致性补丁**：SQLite 显式 `BEGIN IMMEDIATE` 关键写事务与统一锁序、Worker 终态归属与短预算心跳韧性、项目硬删除安全分层清理及网关迟到结算脱敏。
  - **节点导师、资料关联与动手练习整改**：节点内上传资料自动关联当前节点、`partial`（部分可读）状态同步显示、划词「询问导师」保留正文并支持引用冲突同步重发；节点导师升级为三段式全高紧凑面板；动手练习重构为左右两栏工作区（右侧合并「步骤辅导 / 节点导师」双 Tab，快捷提问一键创建或复用练习讨论）；练习 AI 点评启用 JSON 模式。
  - **路线共创 AI 优先双栏**：左侧单对话框支持空白路线直接生成、持续修订、任务取消与状态同步；右侧实时预览候选路线、前置关系与变更统计并支持轻量微调与确认启用；后端增加结构化 JSON 清洗与单次格式纠错重试。
  - **节点练习生成诊断与公式渲染修复**：节点练习生成启用 JSON 模式、LaTeX 反斜杠容错解析与单次压缩重试，失败时将底层原因（`max_output_tokens`、`content_filter`、Schema 校验或超时）写入 `run_event` 并在「运行详情」自动展开「事件记录」；修复「在练习中应用」浮层与「运行详情」抽屉互斥及 `z-index` 重叠；练习题干与选项支持 KaTeX 数学公式渲染。
- **数据库与发布边界**：
  - 长期验收库：`data/control/b2-acceptance-8c8be864c0c44ccbbb50e1cf7dcad8e8/learning.db`（Schema `20261128_0026_page_images`），由 `scripts/start-v033.ps1` 绑定。
  - 原正式库：`data/learning.db` 仍保持 `20261016_0015_node_resources`，正式历史迁入新版、合并 `main` 与对外推送均需单独授权。
  - API 健康回执和 OpenAPI 的版本字段仍为 `0.3.0`，实际交付与验收以源码提交和数据库版本为准；详细证据见 [VERIFICATION.md](docs/VERIFICATION.md)。

## 核心能力与使用闭环

1. **路线共创与学习地图**：创建项目并输入目标，在「路线共创」左侧与 AI 对话生成初稿或持续修订，右侧实时预览候选路线、前置关系与变更统计，可轻量手工微调并显式确认启用；拒绝新候选保留原路线。
2. **节点学习工作台**：从学习地图进入节点，右侧为三段式「节点导师」面板，左侧可阅读 PDF（文本层与划词选区）、图片区域、DOCX / PPTX / XLSX、Bilibili 或网页资料链接；节点内上传资料自动关联当前节点，支持划词「询问导师」、在 PDF / 图片阅读器受控使用「发本页图提问」，以及跨路线「带着已有进度继续 / 继续旧路线讨论」。
3. **动手练习（左右两栏）**：在节点「练习入口」按当前节点目标生成交互练习（预测选择、分步操作、代码/文本编辑，支持 KaTeX 数学公式），左侧专注作答与编辑，右侧在「步骤辅导 / 节点导师」双 Tab 间协作并可发起 AI 点评；既有历史 Python 练习保持可读/可运行，练习通过不会自动修改掌握度。
4. **主题记忆与本地检索**：支持主题范围记忆轻确认与本地 FTS5 词法检索；个人记忆经确认后跨项目共享，删除来源项目保留已确认的个人记忆，其余记忆按项目隔离。
5. **Work 独立工作区**：导入本地源码目录（附带无需网络的示例 [examples/python-agent](examples/python-agent)），阅读冻结快照与静态结构，在 Work 编写或生成 Proposal、确认后生成 Task，在独立副本以 Codex 原生沙箱运行并查看进度、审批、差异与测试报告；验收应用前核对原文件哈希，冲突停止覆盖，运行结束与用户验收分别记录。

## 启动与开发（v0.3.3）

### 前置依赖

- Windows 本机已验证的 CPython 3.11.4 与项目 venv（`backend\.venv`，版本或依赖不匹配时拒绝启动，不退回系统 Python）。
- Node.js 20.19+ / 22.12+、uv、Codex CLI。首次安装依赖运行 `.\scripts\setup.ps1`（依赖缓存使用 `D:\pip_tmp`）。

### 日常启动（18770 长期验收环境）

桌面快捷方式 **Learning OS v0.3.3 启动.cmd** 与 **Learning OS 启动.cmd** 均已指向主目录的 v0.3.3 入口（安装或恢复用 `.\scripts\install-v033-desktop.ps1`，同名不同脚本触发碰撞保护）。命令行使用：

```powershell
Set-Location 'E:\learning work'
.\scripts\start-v033.ps1 -Check
.\scripts\start-v033.ps1 -Detached
```

- `-Check`：只读核对工作区、数据目录、数据库版本（`20261128_0026_page_images`）、完整性和待处理任务数；缺少验收记录、版本不匹配或存在活动 Run 时拒绝启动，不自动迁移或取消任务。
- `-Detached`：后台启动服务并打开私有浏览器入口（`http://127.0.0.1:18770`）；追加 `-NoBrowser` 可不自动打开浏览器。不加 `-Detached` 时在前台运行，`Ctrl+C` 停止所属服务。
- 该入口仅对当前子进程设置并恢复环境变量，不修改系统/用户全局环境，不继承终端中的模型密钥，也不自动调用模型或探测沙箱。

### 前端开发模式（5183 -> 18770）

```powershell
Set-Location 'E:\learning work'
.\scripts\start-v033.ps1 -DevFrontend
```

命令会先复用或启动同一 `18770` 后端，再在当前终端运行 `5183` Vite 开发服务器并输出带本机凭据的私有 HTML 路径（仅本机使用，切勿分享）。直接执行 `npm run dev` 必须显式设置 `LEARNING_OS_API_ORIGIN`，不再默认代理到 `8000`。关闭前端终端后，API / Worker 仍需从应用左下角退出。

### 受控退出

使用页面左下角 **退出 Learning OS** 关闭当前启动器所属 API、Worker 与执行子进程；有待执行任务或未保存内容时会先提示。确认退出会取消排队/执行任务，但保留项目、Session、成果与费用记录，不会自动验收或应用待审成果。强杀进程或断电不等于受控退出；后台日志位于当前 data 目录的 `control/launcher/*.stdout.log`。

## 模型密钥、沙箱与安全边界

- **模型密钥与计费**：在「设置与用量」输入 DeepSeek API Key，Windows 下通过 DPAPI 保存在应用控制目录；也可复制 [.env.example](.env.example) 为 `.env` 并设置 `LEARNING_OS_DEEPSEEK_API_KEY`（或使用已有 `DEEPSEEK_API_KEY` 环境变量，环境变量优先于界面保存值，浏览器仅见脱敏值）。每次调用保存 Prompt 版本、用量与预算记录；未知价格或中断用量记为未知，不按零计算。
- **原生沙箱（Codex MXC）**：在「设置与用量」按当前启动上下文运行离线、L0 只读和联网三项探测（有效期 24 小时）。普通文件可读，正式库与当前 data 目录（数据库、密钥、control 与备份）、项目 `.env`、任务 `.env` 及日常 Codex 私有目录拒读；写入仅限当前任务副本，L0 不可写。Python 练习默认离线（可按次勾选联网），Work 任务默认允许联网（可取消勾选）；网络授权不扩大文件边界。
- **本机控制凭据隔离**：管理接口凭据与模型凭据分离并存于执行任务不可读的控制目录；公开页面不分发该凭据，启动入口通过 URL fragment 传给浏览器后立即清除。验收 API 文档位于 <http://127.0.0.1:18770/docs>，直接调用管理接口同样需要控制凭据，勿将凭据写入代码、URL 查询参数或普通日志。

## 测试、构建与维护

```powershell
# 综合检查（后端 pytest、Ruff 与前端构建；会写入缓存与 web/dist）
.\scripts\check.ps1

# 后端定向回归与静态检查（位于 backend 目录）
.\.venv\Scripts\python.exe -B -m pytest -q tests\test_node_practice.py tests\test_runtime_handlers.py
.\.venv\Scripts\python.exe -m ruff check src tests migrations

# 前端类型检查、构建与隔离 Playwright 浏览器回归（位于 web 目录）
npm run typecheck
npm run build
npm run test:e2e
```

- 生产构建 `npm run build` 会改写 `web/dist`；若 `18770` 正在运行，应先确认无活动 Run 并受控停机再构建同步，或使用隔离输出目录验证。
- 若 Playwright Chromium 尚未安装，先运行 `npx playwright install chromium`（或通过 `PLAYWRIGHT_CHROMIUM_EXECUTABLE` 指定本机兼容 Chromium）。Playwright 始终使用隔离 API（`18765`）、隔离前端（`5174`）与临时数据目录，不污染验收库或正式库。
- `.\backend\.venv\Scripts\python.exe scripts\verify_runtime.py --model` 会使用已配置密钥并产生少量真实 API 费用；`scripts\verify_execution.py` 仍指向早期旧练习路由，不作为当前 v0.3.3 验收入口。
- **维护脚本警告**：`scripts/prune_orphaned_data.py` 直接连接正式数据库处理孤儿业务数据，`--apply` 会清除相应正文、凭据与快照目录，严禁在服务运行时或作为通用清理命令执行，操作前须按 [AGENTS.md](AGENTS.md) 核对授权与备份。

## 文档导航

| 文档 | 责任范围 |
| --- | --- |
| [AGENTS.md](AGENTS.md) | 项目宪法、执行级别、安全/数据保护与 Git 检查点约束 |
| [docs/PRODUCT.md](docs/PRODUCT.md) | 产品范围、工作流保护与版本边界 |
| [docs/UX_V0_3.md](docs/UX_V0_3.md) | 前端交互与体验规则 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 系统架构与模块边界 |
| [docs/DOMAIN_MODEL.md](docs/DOMAIN_MODEL.md) | 领域模型、Session / Activity / 记忆与引用合同 |
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | HTTP / SSE 接口合同 |
| [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) | 当前阶段路线、批次状态与活动计划索引 |
| [docs/superpowers/plans/2026-10-25-v0.3.3-master-plan.md](docs/superpowers/plans/2026-10-25-v0.3.3-master-plan.md) | v0.3.3 阶段总计划与里程碑范围 |
| [docs/VERIFICATION.md](docs/VERIFICATION.md) | 各阶段自动化验证、运行同步与用户验收事实记录 |

## 历史参考与范围边界

- **旧正式版本（`8000` / `0015`）**：早期正式入口使用 `.\scripts\start.ps1`、`.\scripts\open.ps1` 与 `.\scripts\install-desktop.ps1`（对应 `http://127.0.0.1:8000` 与 `data/learning.db` 的 `0015` 库）；请勿用该入口启动或覆盖 v0.3.3 验收环境，也不要把正式库直接复制到验收目录。更早的 v0.3.2 隔离验收记录保留在 [VERIFICATION.md](docs/VERIFICATION.md) 与 [DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md)。
- **后续版本范围**：英语专项、语音交互、完整科研阅读器、知识图谱、更多模型 Provider / 执行器、多用户与付费订阅属于后续版本。原生沙箱仅约束文件系统与网络边界，不提供容器级 CPU / 内存隔离。
