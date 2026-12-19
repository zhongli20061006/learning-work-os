# <img src="docs/assets/learning-os.svg" width="100%" alt="Learning OS v0.3.3 · 从一段原文，到一次交付。">

<p align="center">
  <strong>本地个人 AI 学习与工作空间</strong><br>
  读懂原文，动手练习，在项目里验证。
</p>

<p align="center">
  <a href="#快速开始">快速开始</a> ·
  <a href="#从阅读到交付">示例</a> ·
  <a href="#模型与数据">模型与数据</a> ·
  <a href="#开发与验证">开发验证</a> ·
  <a href="docs/VERIFICATION.md">验收</a>
</p>

<p align="center">
  <a href="web/tests/ui-themes.spec.ts-snapshots/overview-paper-1366x768-win32.png"><img width="32%" src="web/tests/ui-themes.spec.ts-snapshots/overview-paper-1366x768-win32.png" alt="书卷暖纸 · 学习概览"></a>
  <a href="web/tests/ui-themes.spec.ts-snapshots/map-tech-light-1366x768-win32.png"><img width="32%" src="web/tests/ui-themes.spec.ts-snapshots/map-tech-light-1366x768-win32.png" alt="轻科技蓝 · 学习地图"></a>
  <a href="web/tests/ui-themes.spec.ts-snapshots/node-tech-dark-1366x768-win32.png"><img width="32%" src="web/tests/ui-themes.spec.ts-snapshots/node-tech-dark-1366x768-win32.png" alt="深色极客 · 节点阅读"></a>
  <br><sub>书卷暖纸　·　轻科技蓝　·　深色极客　｜　点击预览原图</sub>
</p>

**v0.3.3** 已通过整版验收。界面为中文，项目、学习记录和执行历史保存在本机。AI 功能默认使用你自己的 DeepSeek API Key，调用会将本次请求内容发送给模型服务商。

| 今天想做什么 | 从哪里开始 |
| --- | --- |
| 学一门新技能 | 在 **Learning** 描述目标，预览并修订 AI 生成的路线，确认后启用。 |
| 继续昨天的学习 | 从**学习概览**回到原文、节点或练习，接着写已保存的草稿。 |
| 随手记一件事 | 在 **Work** 新建独立任务，直接更新进度，无需先建项目。 |
| 改一段项目代码 | 在**项目 Work** 讨论方案、确认任务，查看隔离副本的差异与测试，再决定是否应用。 |

## 快速开始

### 已有 v0.3.3 环境

使用桌面快捷方式 **Learning OS v0.3.3 启动.cmd**，或在仓库根目录用 PowerShell 运行以下命令。

```powershell
.\scripts\start-v033.ps1 -Check
.\scripts\start-v033.ps1 -Detached
```

`-Check` 核对现有绑定、数据库版本、完整性与待处理任务。`-Detached` 启动或复用本机 **18770** 服务，通过私有入口打开浏览器。仅启动后台服务可加 `-NoBrowser`。入口不存在或旧库版本不匹配时，先核对数据目录，勿复制数据库替换现有环境。

<details>
<summary><strong>首次使用全新副本</strong> · 安装依赖并启动空白环境</summary>

新克隆不包含已有用户的 18770 绑定、数据库或密钥。以下步骤仅供**没有历史数据的全新副本**使用。

1. 准备 Windows、CPython **3.11.4**、uv 和 Node.js 20.19+ 或 22.12+。代码执行还需要 Codex CLI 与可用的 Windows 原生沙箱。
2. 在仓库根目录执行下列命令。`setup.ps1` 使用锁文件安装依赖并构建前端，缓存目录为 `D:\pip_tmp`。Windows 启动器会核对基础解释器与项目虚拟环境。
3. 在默认配置下，通用启动器使用本机 **8000** 和 `data/learning.db`。首次空库启动会初始化表结构。已有 18770 环境请使用上面的专用入口。

```powershell
$env:UV_PYTHON = '3.11.4'
.\scripts\setup.ps1
.\scripts\start.ps1 -Detached
```

如已有旧版 `0015` 正式库，普通启动会拒绝就地升级。请先阅读[数据切换安排](docs/superpowers/plans/2026-10-25-v0.3.3-master-plan.md)。当前 18770 环境使用 `0026`，两套数据独立保留。

</details>

<details>
<summary><strong>退出、重开与启动日志</strong></summary>

- 使用页面左下角的**退出 Learning OS**。确认退出会取消排队或执行中的任务，待验收成果仍需本人决定是否应用。
- 再次运行原启动命令可重开页面。前台运行时可用 Ctrl+C 停止所属服务。后台日志位于当前数据目录下的 `control/launcher/*.stdout.log`。
- 已有 18770 环境可用 [install-v033-desktop.ps1](scripts/install-v033-desktop.ps1) 恢复桌面快捷方式。本机控制凭据与模型密钥分开管理，请勿分享私有启动文件或带凭据的地址。

</details>

## 从阅读到交付

试试仓库内的 [Python 工具型 Agent 示例](examples/python-agent)。给它增加一个乘法工具，先弄清参数如何校验，再决定怎样改代码。

**01　读懂调用链**
在项目内具备阅读能力的空间打开「导入本地项目快照」，选择示例目录的工作副本。对照 [agent.py](examples/python-agent/agent.py) 和 [test_agent.py](examples/python-agent/test_agent.py)，从工具注册读到调用与校验。示例本身可离线运行。

**02　检验理解**
在学习节点中打开「生成 / 选择练习」，尝试解释乘法工具应该拒绝哪些输入。可以请求步骤提示、提交点评或回看导师讨论。练习通过后，由你决定是否调整掌握状态。

**03　明确验收标准**
在项目 Work 中创建方案，关联本地代码快照。写明 `2 × 3` 应返回 `6`，非法参数仍被拒绝，已有测试全部通过。确认方案后生成任务。没有代码快照的方案也能保留，代码执行需先有关联的可写来源。

**04　看完差异再应用**
沙箱就绪后，在隔离副本执行。打开运行详情核对差异和测试报告，再决定是否写回。原文件发生变化时停止应用。已验收成果可以回到原运行查看证据。

<details>
<summary>只想本地阅读和运行示例？</summary>

```powershell
Push-Location .\examples\python-agent
try {
    ..\..\backend\.venv\Scripts\python.exe -B agent.py
    ..\..\backend\.venv\Scripts\python.exe -B -m unittest -v
} finally {
    Pop-Location
}
```

</details>

## 模型与数据

- **模型与预算**　在「设置与用量 → 模型与 API」保存密钥与预算。Windows 使用 DPAPI 保护保存的密钥。各任务共用最大输出设置。按 [DeepSeek 模型规格](https://api-docs.deepseek.com/api/list-models/)，上下文共 1,048,576 Token，最大输出 393,216 Token，包含推理。单次总预算还要覆盖输入和请求开销。实际输出受模型、预算、字节和时限约束。
- **资料与引用**　支持 PDF、图片、Word、Excel 和 PowerPoint 等资料。阅读时可选取原文向导师提问。发送 PDF 页面图或图片区域前，先核对预览、模型和独立图片额度。切换路线时可以挑选旧讨论和练习记录，核对交接摘要后继续。
- **记忆与历史**　主题记忆支持本地检索，确认的个人记忆可跨项目使用。打开暂停的历史会话只供回看，主动恢复后再继续。用量不明时会保留未知状态。
- **执行范围**　Python 练习与项目 Work 页面发起的代码任务默认离线。直接调用任务启动接口时请显式传入 `network_enabled: false`，该接口省略字段时默认为开启。网络权限与文件写入分别控制。沙箱验证未通过时执行入口停用，历史仍可查看。

## 开发与验证

前端使用 React 19、TypeScript、Vite，后端使用 FastAPI、SQLAlchemy、SQLite 与 Alembic。独立 Worker 处理排队任务。日常开发可以复用已绑定的 18770 后端。

```powershell
.\scripts\start-v033.ps1 -DevFrontend
```

此命令在 **5183** 启动 Vite 并提供私有入口。这里的修改会写入同一持久环境。关闭前端终端后，后端与 Worker 仍由原启动器管理。

<details>
<summary><strong>测试与构建命令</strong> · 从仓库根目录执行</summary>

```powershell
Push-Location .\backend
try {
    .\.venv\Scripts\python.exe -B -m pytest -q tests\test_v033_entry.py tests\test_schema_startup.py
    uv run --locked --cache-dir 'D:\pip_tmp\learning-os-uv' ruff check src tests migrations
} finally {
    Pop-Location
}

Push-Location .\web
try {
    npm run typecheck
    npm run test:e2e
} finally {
    Pop-Location
}
```

Playwright 使用隔离 API（18765）、前端（5174）和临时数据。可用 `PLAYWRIGHT_CHROMIUM_EXECUTABLE` 指定已有 Chromium。生产构建 `npm run build` 和综合检查 [check.ps1](scripts/check.ps1) 会写入 `web/dist`。在线服务使用该目录时，请将验证构建输出到独立目录。

</details>

<details>
<summary><strong>维护注意事项</strong> · 密钥、旧版本和数据清理</summary>

- 通用配置项见 [.env.example](.env.example)。18770 启动脚本会清除子进程继承的终端模型密钥，宜通过应用设置管理。真实模型验证会产生 API 费用，ChatGPT 订阅不包含这些用量。
- 健康接口和包元数据仍可显示 `0.3.0`。判断交付版本时请同时核对 Git 标签、数据库版本和[验证记录](docs/VERIFICATION.md)。
- [prune_orphaned_data.py](scripts/prune_orphaned_data.py) 的 `--apply` 会删除数据及关联文件，不能用作日常清理。旧版 `verify_execution.py` 不适用于当前验收流程。

</details>

## 项目文档

| 使用场景 | 阅读入口 |
| --- | --- |
| 了解功能和交互 | [产品范围](docs/PRODUCT.md) · [体验规范](docs/UX_V0_3.md) |
| 理解数据如何流转 | [架构](docs/ARCHITECTURE.md) · [领域模型](docs/DOMAIN_MODEL.md) · [接口合同](docs/API_CONTRACT.md) |
| 查询版本与验证 | [开发路线](docs/DEVELOPMENT_PLAN.md) · [v0.3.3 总计划](docs/superpowers/plans/2026-10-25-v0.3.3-master-plan.md) · [验收记录](docs/VERIFICATION.md) |
| 参与开发 | [项目约定](AGENTS.md) · [界面与主题计划](docs/PLAN_UI_UX_REVAMP_AND_THEMES.md) |
