# Learning OS v0.2 验收记录

验收时间：2026-10-08（Asia/Shanghai）。这里区分真实服务结果和代码边界测试，不把模拟执行描述成真实 Codex 成功。

## 已通过

- **后端测试：** pytest 57 项通过，覆盖 Alembic 升级/回退、持久化、Roadmap 并发版本、记忆编辑历史、过滤密钥、审批边界、运行取消、未知用量预算保留、差异/哈希冲突和多文件回滚。Ruff 检查通过。
- **前端：** `npm run build`（TypeScript + Vite）成功；Chromium 1223 下 Playwright 6 项通过：导航、路线/记忆实际 API 持久化、设置密钥脱敏、项目快照标注与 Proposal 交付链、沙箱未就绪时执行禁用，以及桌面/手机布局和控制台错误检查。
- **真实模型接口：** 通过已配置 DeepSeek API，以固定文本提示实际调用 Responses 非流式及 SSE 流式路径。非流式用量为 113 输入 / 23 输出 Token；SSE 用量为 113 输入 / 2 输出 Token，收到 9 个事件并完成结算。
- **真实 API + Worker + DeepSeek SSE：** `scripts/verify_learning.py` 生成 3 节点 Roadmap 并确认，导入本仓库新建的 `examples/python-agent` 快照，随后调用 DeepSeek 生成一项项目练习；Worker 保存 Exercise，验证结果未暴露 `solution`。重新生成期间模型曾在默认推理设置下将 4096 个输出 Token 全用作内部推理并返回 incomplete；对结构化练习使用 low reasoning 后完整通过。临时项目已删除，账单用量留存。验收摘要在 `data/verification/learning-flow.json`。
- **删除与保留：** 删除项目会保留有效的个人记忆和数值用量记录，删除项目快照、副本、备份与独立 Codex 会话，并清除关联模型调用的原文/回答内容。`.\backend\.venv\Scripts\python.exe scripts\prune_orphaned_data.py --apply` 用于安全清理由早期开发版本遗留、且数据库已经没有所有者的 ID 目录；本轮已清理 6 份快照和 4 条孤立调用正文，保留了用量数字和费用快照。

## 沙箱限制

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
