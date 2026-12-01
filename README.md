# Learning OS v0.3.3

本地个人 AI 学习与工作空间，中文界面，默认使用 DeepSeek。React 前端、FastAPI API、SQLite 持久化和独立 Worker 均在本机运行。

## 当前开发与验收：v0.3.3

当前固定主项目目录为 `E:\learning work`，分支为 `codex/v033-learning-experience`。原 `E:\learning-work-v032` 是历史工作树记录，日常开发使用主目录。B5/B6 和 B7/B8 已获用户验收，B9 已接入原 `18770`，等待用户验收。进入当前路线的节点导师，可打开「带着已有进度继续」或「继续旧路线讨论」，并在 PDF、图片阅读器体验「发本页图提问」。阶段范围见 [v0.3.3 总计划](docs/superpowers/plans/2026-10-25-v0.3.3-master-plan.md)。

桌面 **Learning OS v0.3.3 启动.cmd** 与 **Learning OS 启动.cmd** 均已指向主目录的v0.3.3入口；旧入口脚本已另行保护。命令行使用：

```powershell
Set-Location 'E:\learning work'
.\scripts\start-v033.ps1 -Check
.\scripts\start-v033.ps1 -Detached
```

`-Check` 只读显示工作区、数据目录、版本和端口。启动使用原 B2 持久验收数据集，B5 至 B8 依次接入到 0022、0024、0025、0026。入口为 `http://127.0.0.1:18770`，使用原 API/Worker 和私有浏览器连接。缺少验收记录、库或版本不匹配时拒绝启动，迁移通过独立维护步骤完成。安装或恢复桌面入口用 `.\scripts\install-v033-desktop.ps1`，同名不同脚本会触发碰撞保护。

原正式库 `E:\learning work\data\learning.db` 仍为 0015。当前长期验收库为 `data/control/b2-acceptance-8c8be864c0c44ccbbb50e1cf7dcad8e8/learning.db`，版本 `20261128_0026_page_images`，由 `start-v033.ps1` 绑定。正式历史接入新版仍需另行授权迁移。API 健康回执和 OpenAPI 的版本字段仍为 `0.3.0`，运行验收以源码提交和数据库版本为准。

前端开发使用 `.\scripts\start-v033.ps1 -DevFrontend`：先复用/启动同一 18770 后端，再在当前终端运行 5183 前端。待 Vite 就绪，打开命令输出的私有 HTML 路径；该入口带本机凭据，不分享其内容。关闭前端终端后，API/Worker 仍须从应用内明确退出。直接 `npm run dev` 必须显式提供 `LEARNING_OS_API_ORIGIN`，不再默认连接 8000；Playwright 仍使用自己的隔离绑定。

当前入口只对该次验收的子进程设置并恢复环境，不改系统/用户全局环境；不继承终端中的模型密钥，不自动调用模型或重新探测沙箱。历史 probe、`ready` JSON 或旧启动记录均不代表当前在线；实际运行证据见 [VERIFICATION](docs/VERIFICATION.md)。

以下为旧正式及 v0.3.2 的历史使用记录，不能代替上述 v0.3.3 入口。

v0.3 已实施三入口、能力地图/Session、共享与软生命周期，正式库已受控切换到 `20261012_0014_content_lifecycle`。2026-10-12 本轮三个缺陷已修复，后端260项、浏览器30项及静态/构建检查通过，**待最终用户产品验收**。范围与未交付项见 [PRODUCT.md](docs/PRODUCT.md)、[UX_V0_3.md](docs/UX_V0_3.md)，实际证据见 [VERIFICATION.md](docs/VERIFICATION.md)。

2026-10-13 C 批次已按用户授权同步正式 API/Worker 与前端，使用[私有正式入口](data/control/open-learning-os-8000.html)（127.0.0.1:8000）验收。正式沙箱离线/L0/联网探测通过，execution_enabled=true，页面手工 Python 的三项真实测试通过；原项目、Session、用量与关联文件对账保留，数据库无需迁移。本批没有收费模型调用，真实 Coding/Apply 尚未验证；C 待用户验收。模型凭据保留，AI 操作仍由用户显式触发并沿用既有预算。

## 历史：v0.3.2 隔离验收版本（2026-10-24）

V1–V5已按明确合并授权实施，当前 **WAITING_FOR_USER_ACCEPTANCE**；正式8000尚未切换。新版本位于`E:\learning-work-v032`、分支`codex/v032-learning-workspace`，开发前端5182/API18832使用独立合成数据；当前源码与合成库head0017对应。打开新目录的[私有验收入口](data/control/open-v032-review.html)，使用“C++ 入门 · 0.3.2 合成验收”查看真实关系地图、节点资料/公开课、可调Tutor及三种动手练习；“路线共创”已有可编辑的未确认手工候选。另有“学习方法 · 0.3.2 合成验收”非代码样例。完整步骤、实际测试与限制见[验证记录](docs/VERIFICATION.md)首节。

当前开发实例没有模型密钥、真实AI记录或沙箱探针；模型按钮需要另行配置并产生真实用量，本轮未替用户操作。不要用下方默认8000启动命令重启新工作树；不要把正式库复制到开发目录。若18832或5182已退出，按本批验证记录里的隔离启动说明恢复，私有HTML只在本机使用，不分享其中访问凭据。旧版本历史记录见下方，不代表本轮执行能力或验收通过。

## 旧正式版本启动参考（不用于 v0.3.3）

在 PowerShell 中进入项目目录：

```powershell
Set-Location 'E:\learning work'
.\scripts\setup.ps1
.\scripts\start.ps1
```

日常使用可双击桌面 **Learning OS 启动.cmd**：后台启动服务并打开本机私有入口，重复双击复用同一 API/Worker。安装或恢复桌面入口用 `.\scripts\install-desktop.ps1`；它不会覆盖同名的其他脚本。已有服务也可执行 `.\scripts\open.ps1` 或打开 `data\control\open-learning-os-8000.html`。之后可直接访问 <http://127.0.0.1:8000>。

页面左下角 **退出 Learning OS** 关闭当前启动器所属 API、Worker 和执行子进程；有待执行任务或未保存内容时先提示。确认退出取消排队/执行任务，保留项目、Session、成果和费用记录，浏览器显示退出页，可自行关闭标签。已完成/待验收成果不会因此验收、取消或应用。其他 Python、日常 Codex 和浏览器不属于清理范围。强杀启动器或系统断电不等于这个受控退出流程。

命令行 `start.ps1` 仍在前台运行，`Ctrl+C` 也可停止所属服务；`-NoBrowser` 不打开页面，`-Detached` 改为后台启动。后台日志在配置 data 下 `control/launcher/*.stdout.log`，启动失败有桌面提示；旧版/单独启动的 API 无受控实例时退出接口会拒绝，需要先停止旧服务再从新入口启动。Windows 执行启动固定为已验证的 CPython 3.11.4 与现有项目 venv；版本、基础解释器或项目依赖不匹配时停止，不退回系统依赖。Node 20.19+/22.12+、uv 和 Codex CLI 是本机前置依赖；安装脚本使用 `D:\pip_tmp` 保存依赖缓存。

首次使用，在「设置与用量」输入 DeepSeek API Key；Windows 下使用 DPAPI 保存到应用控制目录。也可复制 `.env.example` 为 `.env` 并设置 `LEARNING_OS_DEEPSEEK_API_KEY`。已存在的 `DEEPSEEK_API_KEY` 环境变量也可使用。浏览器只接收脱敏值。环境变量优先于界面保存的密钥。

在「设置与用量」运行沙箱验证。Windows 默认采用 Codex MXC：普通文件可读；Learning OS 正式及当前 data（包含数据库、密钥、control 与备份）、项目 .env、任务 .env 和日常 Codex 私有目录拒读；写入仅限当前任务副本，L0 连任务副本也不可写。分别验证离线、L0 只读和联网策略；离线拒绝连接，联网额外验证本地服务、HTTPS 与管理 API 拒绝访问。离线和 L0 检查通过即可运行普通练习；联网检查通过后才能运行勾选联网的任务。验证绑定当前 Python 启动上下文、执行器和文件策略，有效期 24 小时；旧启动方式的结果不能复用。验证失败时保留学习和阅读功能并展示原因。程序不会自动设置 Windows 沙箱用户或修改用户的 Codex 配置。

2026-10-13 B-W 隔离接入及截图修复已获用户认可，C 已同步到正式 8000；分批授权与实际证据记录于 [VERIFICATION.md](docs/VERIFICATION.md)。Windows 的 `start.ps1` 为完整服务入口；直接使用 `.venv\Scripts\python.exe` 启动沙箱诊断可能再次引入 venv 转发器 Job，诊断需使用与该入口相同的已校验基础解释器/venv 上下文。

默认练习模板显示与提交值不同步的问题已加载到正式前端；验收使用 8000 的「C 正式沙箱验收」项目。原 8013/8014/5175 隔离示例和数据保留作历史参考，不与正式数据合并。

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
# 沙箱验证通过已启动界面的「设置与用量」执行，使用实际 API 启动上下文。
```

`--model` 验证会使用配置的密钥并产生少量 API 用量。沙箱探测与手工练习使用本机 Codex，不调用模型。`verify_execution.py` 仍引用旧练习路由，本批没有修复该历史验证脚本，不能将它作为当前 v0.3 验收入口；B-W 使用新 Practice API 的专用隔离验证器，步骤与证据见 [VERIFICATION.md](docs/VERIFICATION.md)。真实付费 Coding/Apply 需单独授权。浏览器集成测试由现有入口启动隔离API/Vite并使用隔离数据目录：

```powershell
Set-Location 'E:\learning work\web'
npm run test:e2e
```

若 Playwright 对应 Chromium 未安装，先运行 `npx playwright install chromium`；也可用 `PLAYWRIGHT_CHROMIUM_EXECUTABLE` 指定已安装的兼容 Chromium 可执行文件。

当前前端开发通过上方 v0.3.3 入口绑定 5183→18770；不要照旧示例把新前端代理到 8000。生产构建与源码目录对应，构建操作会改写 `web/dist`，正在验收时应先使用隔离输出并核对后另行同步。当前验收 API 文档位于 <http://127.0.0.1:18770/docs>；直接调用管理接口仍需本机私有凭据，不要把凭据写入代码、URL 查询参数或普通日志。

当前阶段、批次授权和验收状态从[开发计划](docs/DEVELOPMENT_PLAN.md)进入，实际检查结果见[验证记录](docs/VERIFICATION.md)。旧计划和审查工单按各自日期保留历史含义，文件是否仍在使用须重新核对当前入口与引用。

`scripts/prune_orphaned_data.py`处理业务孤儿数据，会连接正式数据库；`--apply`还会清除相应调用正文、凭据及快照目录。它不用于测试库或构建缓存整理；维护操作须按[项目宪法](AGENTS.md)核对授权、运行状态和备份，不能在服务运行时把它当作通用清理命令。用量及日期价格记录按脚本原规则保留。

项目开发约束及 Codex 指令入口见 [项目宪法](AGENTS.md)。产品范围见 `docs/PRODUCT.md`，工程架构见 `docs/ARCHITECTURE.md`，接口见 `docs/API_CONTRACT.md`，实施计划见 `docs/DEVELOPMENT_PLAN.md`。

首版实现编程学习与 Collaborative Work。英语、语音、完整科研阅读、知识图谱、更多 Provider／执行器、多用户和付费订阅属于后续版本。原生沙箱约束文件与网络，不提供容器级 CPU／内存隔离。
