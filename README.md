# Learning OS v0.2

本地个人 AI 学习与工作空间，中文界面，默认使用 DeepSeek。React 前端、FastAPI API、SQLite 持久化和独立 Worker 均在本机运行。

已加入 v0.3 UX P0：面包屑、节点内导师、页面内流式回应和 Markdown/公式。范围及后续掌握度设计见 [UX_V0_3.md](docs/UX_V0_3.md)。

## 启动

在 PowerShell 中进入项目目录：

```powershell
Set-Location 'E:\learning work'
.\scripts\setup.ps1
.\scripts\start.ps1
```

打开 <http://127.0.0.1:8000>。`Ctrl+C` 停止 API 和 Worker。Python 3.11–3.13、Node 20.19+/22.12+、uv 和 Codex CLI 是本机前置依赖；安装脚本使用 `D:\pip_tmp` 保存依赖缓存。

首次使用，在「设置与用量」输入 DeepSeek API Key；Windows 下使用 DPAPI 保存到应用控制目录。也可复制 `.env.example` 为 `.env` 并设置 `LEARNING_OS_DEEPSEEK_API_KEY`。已存在的 `DEEPSEEK_API_KEY` 环境变量也可使用。浏览器只接收脱敏值。环境变量优先于界面保存的密钥。

在「设置与用量」运行沙箱验证。仅在工作区读写、越界读写拒绝和网络拒绝全部通过时，Python 练习与 Codex 任务才能执行。验证失败时界面保留学习、对话、路线、记忆与源码阅读，并展示失败原因。程序不会自行设置 Windows 沙箱用户或放宽权限。本工作站 unelevated Codex 无法限制工作区外的读取，故上述真实探测失败，代码执行会保持禁用，直到原生沙箱能够通过探测。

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
```

最后两条会实际调用外部模型或本机 Codex。模型验证会使用配置的密钥并产生少量 API 用量。浏览器集成测试在 API 与 Worker 已启动时运行：

```powershell
Set-Location 'E:\learning work\web'
npm run test:e2e
```

若 Playwright 对应 Chromium 未安装，先运行 `npx playwright install chromium`；也可用 `PLAYWRIGHT_CHROMIUM_EXECUTABLE` 指定已安装的兼容 Chromium 可执行文件。

前端开发运行 `npm run dev`，Vite 在 5173 端口代理到本机 8000。修改前端后重新 `npm run build`，再启动正式入口。API 文档位于 <http://127.0.0.1:8000/docs>。

实际检查结果记录在 `docs/VERIFICATION.md`。若此前删除项目遗留孤立的私有调用正文和快照，先运行 `./backend/.venv/Scripts/python.exe scripts/prune_orphaned_data.py` 预览；附加 `--apply` 后才执行清理，用量及日期价格记录会保留。

产品范围见 `docs/PRODUCT.md`，工程架构见 `docs/ARCHITECTURE.md`，接口见 `docs/API_CONTRACT.md`，实施计划见 `docs/DEVELOPMENT_PLAN.md`。

首版实现编程学习与 Collaborative Work。英语、语音、完整科研阅读、知识图谱、更多 Provider／执行器、多用户和付费订阅属于后续版本。原生沙箱约束文件与网络，不提供容器级 CPU／内存隔离。
