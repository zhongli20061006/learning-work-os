# Learning OS v0.3

本地个人 AI 学习与工作空间，中文界面，默认使用 DeepSeek。React 前端、FastAPI API、SQLite 持久化和独立 Worker 均在本机运行。

v0.3 已实施三入口、能力地图/Session、共享与软生命周期，正式库已受控切换到 `20261012_0014_content_lifecycle`。2026-10-12 本轮三个缺陷已修复，后端260项、浏览器30项及静态/构建检查通过，**待最终用户产品验收**。范围与未交付项见 [PRODUCT.md](docs/PRODUCT.md)、[UX_V0_3.md](docs/UX_V0_3.md)，实际证据见 [VERIFICATION.md](docs/VERIFICATION.md)。

2026-10-13 已按用户授权重新构建前端、重启正式 API/Worker，使用[私有正式入口](data/control/open-learning-os-8000.html)（127.0.0.1:8000）验收其它功能，保留原有正式数据。模型凭据已配置，AI 操作由用户显式触发并沿用现有预算；启动与只读检查未触发模型调用。真实 Python/Coder/Apply 仍为 `execution_enabled=false`。8013 的[无模型隔离示例](data/control/v03-repair-20261012/acceptance-data/control/open-learning-os-8013.html)仍保留，勿与正式验收入口混淆。

## 启动

在 PowerShell 中进入项目目录：

```powershell
Set-Location 'E:\learning work'
.\scripts\setup.ps1
.\scripts\start.ps1
```

启动脚本会打开浏览器，通过本机私有入口建立连接；之后可直接访问 <http://127.0.0.1:8000>。已有服务运行时，执行 `.\scripts\open.ps1` 或打开 `data\control\open-learning-os-8000.html`。`Ctrl+C` 停止 API 和 Worker。Python 3.11–3.13、Node 20.19+/22.12+、uv 和 Codex CLI 是本机前置依赖；安装脚本使用 `D:\pip_tmp` 保存依赖缓存。

首次使用，在「设置与用量」输入 DeepSeek API Key；Windows 下使用 DPAPI 保存到应用控制目录。也可复制 `.env.example` 为 `.env` 并设置 `LEARNING_OS_DEEPSEEK_API_KEY`。已存在的 `DEEPSEEK_API_KEY` 环境变量也可使用。浏览器只接收脱敏值。环境变量优先于界面保存的密钥。

在「设置与用量」运行沙箱验证。Windows 默认采用 Codex MXC，分别验证离线与联网执行：任务目录可读写、目录外用户文件不可读写；离线模式拒绝连接，联网模式验证本地服务及 HTTPS。离线检查通过即可运行普通练习；联网检查通过后才能运行勾选联网的任务。验证绑定当前执行器和文件策略，有效期 24 小时；验证失败时保留学习和阅读功能并展示原因。程序不会自动设置 Windows 沙箱用户或修改用户的 Codex 配置。

Python 练习默认离线，可勾选「允许此练习联网」练习 HTTP/API；Work 任务默认允许联网，可取消勾选。选择随 Run 保存，已授权的网络请求不重复询问；网络授权不扩大文件权限，原项目仍须验收后才应用修改。

管理接口使用与模型凭据分离的本机访问凭据，存于执行任务无法读取的控制目录。公开页面不分发此凭据；联网任务无法通过应用 API 读取项目、导入宿主目录、修改预算或自行验收。启动入口通过 URL fragment 交给浏览器并立即清除，后续 API/SSE 请求自动带上凭据。

## 使用闭环

1. 创建项目并输入目标，生成或手动编辑路线。确认后成为当前路线；拒绝新建议保留旧路线。
2. 在已确认路线中点击「进入节点学习」，结合节点目标、笔记和 AI 导师展开讨论；创建并关联 Python 练习，提交代码并查看真实测试输出。面包屑和返回按钮可回到路线／概览，从节点进入练习后可返回原节点。分级提示与参考答案分别触发；练习通过不会自动标记知识掌握。
3. 导入本地项目目录，阅读冻结的源码快照、静态结构与带行号的代码，保存标注，请求解释或生成项目练习。
4. 在 Work 编写或生成 Proposal，关联导入材料，确认后生成任务。在独立副本运行 Codex，查看进度、审批、差异与测试报告。
5. 检查成果后验收。应用前验证原文件哈希；发生冲突则停止覆盖，写入异常则回滚。运行结束与用户验收分别记录。

附带 `examples\python-agent`，可作为第一个导入材料；它是无需网络的 Python 工具调度示例，带 unittest。建议实践任务：添加乘法工具及边界测试。

个人记忆经过确认后跨项目共享；其他记忆按项目隔离。删除来源项目保留已确认的个人记忆。项目阶段与 Learning／Work 视图独立。每次模型调用保存 Prompt 版本、用量和预算记录；未知价格或中断用量显示为未知，不按零计算。

## 开发与验证

```powershell
.\scripts\check.ps1
.\backend\.venv\Scripts\python.exe scripts\verify_runtime.py --model
.\backend\.venv\Scripts\python.exe scripts\verify_runtime.py --sandbox
.\backend\.venv\Scripts\python.exe scripts\verify_execution.py
```

`--model` 验证会使用配置的密钥并产生少量 API 用量。沙箱探测与练习验收使用本机 Codex，不调用模型；`verify_execution.py` 需要 API 和 Worker 已启动，覆盖正常运行、真实失败、联网、超时和取消。加上 `--coding` 会使用现有模型预算，在临时项目验证代码修改、测试和验收应用。浏览器集成测试在 API 与 Worker 已启动时运行：

```powershell
Set-Location 'E:\learning work\web'
npm run test:e2e
```

若 Playwright 对应 Chromium 未安装，先运行 `npx playwright install chromium`；也可用 `PLAYWRIGHT_CHROMIUM_EXECUTABLE` 指定已安装的兼容 Chromium 可执行文件。

前端开发运行 `npm run dev`，Vite 在 5173 端口代理到本机 8000；从项目根运行 `.\backend\.venv\Scripts\python.exe scripts\open_app.py --port 5173` 建立开发页面的本机连接。修改前端后重新 `npm run build`，再启动正式入口。API 文档位于 <http://127.0.0.1:8000/docs>；直接调用管理接口需读取本机私有凭据并设置 `X-Learning-OS-Control`，不要将凭据写入代码、URL 查询参数或任务上下文。

实际检查结果记录在 `docs/VERIFICATION.md`。若此前删除项目遗留孤立的私有调用正文和快照，先运行 `./backend/.venv/Scripts/python.exe scripts/prune_orphaned_data.py` 预览；附加 `--apply` 后才执行清理，用量及日期价格记录会保留。

项目开发约束及 Codex 指令入口见 [项目宪法](AGENTS.md)。产品范围见 `docs/PRODUCT.md`，工程架构见 `docs/ARCHITECTURE.md`，接口见 `docs/API_CONTRACT.md`，实施计划见 `docs/DEVELOPMENT_PLAN.md`。

首版实现编程学习与 Collaborative Work。英语、语音、完整科研阅读、知识图谱、更多 Provider／执行器、多用户和付费订阅属于后续版本。原生沙箱约束文件与网络，不提供容器级 CPU／内存隔离。
