# Learning OS 验证与验收记录

## W1 安装前置排查（2026-10-13；等待普通启动对照）

用户对上一轮 W1 方案明确回复“OK，开始吧”，授权 W1；W2/W3、宿主 elevated、
系统/发行版设置或正式切换没有获准。当前进展见
[活动计划 W1 记录](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。

1. **完成内容**：已建立可复现的项目 Python→WSL 只读脚本，并定位到当前诊断工具环境中
   Python 与 PowerShell 的原生 token 标记差异；普通启动尚未对照，未宣布根因全部查明。
2. **修改范围**：本记录、活动计划及忽略目录 `data/control/sandbox-wsl-w1-20261013`；
   未改业务模块/启动器，未安装 Linux Codex、添加服务或切换执行器。
3. **检查结果**：项目 Python 是普通安装的 3.11.4 / 64 位，GetCurrentPackageFullName
   返回 15700（没有包身份）。筛选环境、句柄处理不改变拒绝访问；`host_launch.py direct`
   外层退出 1；一次隐藏 Start-Process 对照也退出 1。内部 WSL 都返回
   4294967295 / Wsl/E_ACCESSDENIED，双向通信前置未通过、未运行。
   `token-comparison.json` 实际显示 Python TokenIsSandboxed=1、PowerShell=0，
   两者 restricted=0/AppContainer=0/elevated=1。这纠正了“非受限且管理员就等于无沙箱”的
   不充分判断，不能由此推定正式 Worker 同样失败。脚本 syntax/记录/保护检查另有本轮证据；
   没有业务实现变化，不重跑业务回归。
4. **需要的用户操作**：在普通 PowerShell（非 Codex 内终端）执行以下一条只读命令：

   ```powershell
   & 'E:\learning work\backend\.venv\Scripts\python.exe' -I -B 'E:\learning work\data\control\sandbox-wsl-w1-20261013\host_launch.py' external
   ```

   预期结果保存到该目录 external.json；只需反馈已运行，无需提供日志或凭据。
   必须由本 agent 读取内部 exit_code/token/严格 nonce 结果，不能由外层命令成功替代。
5. **已知问题**：当前工具环境的启动门未通过，普通环境及全部 Linux Codex 边界未验证。
   [类似用户报告](https://github.com/openai/codex/issues/21470) 支持调查方向，不是本机已确诊
   原因；[Microsoft token API](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ne-winnt-token_information_class)
   是接口依据。本轮未变更 token 或采用绕过系统限制的启动方式。
6. **风险与回退**：目前没有安装/模型/任务/正式数据增量；本轮 baseline 保留文档原状及
   日常文件/WSL 配置保护信息。撤销仅限精确文档增量和本批新增诊断项，不覆盖业务数据。
7. **当前状态**：**WAITING_FOR_EXTERNAL_LAUNCH_EVIDENCE**；W1 已批准、尚未完成。
   安装/原生隔离验证等待必要外部证据，W2/W3 未开始；正式执行继续停用。

## WSL 候选评估（2026-10-13；接入未批准）

用户要求“可以考虑 wsl 方案，电脑上也有”。本轮授权为读取现有环境和准备方案，
不是安装、执行器切换、网络暴露或正式 Run 授权。具体候选、批次及停止门见
[活动计划末尾](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。

1. **完成内容**：确认本机 WSL 2.7.11.0、Ubuntu WSL2；通过 PowerShell 启动 Ubuntu
   读取公开环境信息。Ubuntu 26.04 LTS 中已有 bubblewrap 0.11.1、Node 22.23.2、
   Python 3.14.4；PATH 未发现 Linux Codex 或 pwsh。bubblewrap 的合成命名空间启动退出 0。
   官方同版本 `rust-v0.162.0-alpha.17.2` Linux x64 musl 包存在，压缩包 111,435,698 字节，
   发布元信息的 SHA-256 为 `e537d5467761567f355f515187a6258c0e4c9d4039fbd23b7cff8c4048f2cdd1`；
   只读取元信息，未下载、安装或运行 Linux Codex。基础可用不等于接入完成。
2. **修改范围**：本记录、活动计划，以及忽略目录
   `data/control/sandbox-wsl-assessment-20261013` 中的评估/官方包元信息、文档保护基线和哈希。
   未修改业务源码、正式库、日常 Codex 配置/登录/程序、Ubuntu 配置或全局 WSL 设置。
   Ubuntu 从 Stopped 启动供检查；没有结束它的共享服务、执行 `wsl --shutdown` 或触碰 Docker。
3. **本轮检查**：`wsl --version`、直接 PowerShell 的 `wsl --list --verbose` 和
   `wsl -d Ubuntu --exec /usr/bin/id` 均退出 0；Linux 只读 Python 盘点退出 0；
   `/usr/bin/bwrap --unshare-all ... /usr/bin/true` 的内部/外部退出均 0。
   项目 `.venv` Python 的 `subprocess.run` 启动 WSL 列表/身份检查实际返回
   **4294967295，Wsl/E_ACCESSDENIED**；使用绝对 wsl.exe、CREATE_NO_WINDOW 或空 stdin
   仍失败。Python 当前令牌 elevated=true、restricted=false、AppContainer=false，
   因此不能简单归为“没有管理员权限”；原因及正式 Worker 环境尚未验证。
   最初盘点包装器还因 Windows GBK 输出替换字符失败（外层退出 1）；随后诊断输出改为 ASCII JSON，
   没有修改产品处理逻辑。模型/业务 Run/安装/系统沙箱初始化均 0；无业务变更，未重跑业务套件。
4. **用户核对指南**：阅读活动计划的 WSL 前置门、首批范围与回退条款；本轮不需操作业务数据。
   日常 Codex 三个文件哈希与此前保护基线相同，只证明文件未变，不证明全部日常功能已验收。
5. **已知问题**：Python→WSL 启动链阻断接入；Linux Codex 原生边界未测。
   当前 Ubuntu 挂载 Windows 盘且 Windows 程序互操作开启；不能把 WSL 本身当作私有文件隔离。
   WSL 使用 NAT，当前 Windows Gateway 的 127.0.0.1 地址不能直接照搬；未尝试访问正式 Gateway
   或管理 API。Linux Python 与 Windows 解释器版本、路径、大小写及依赖可能不同，需另验证。
6. **风险与回退**：本轮只有证据和文档增量，无安装/业务数据增量；文档原状在本轮 baseline。
   只撤销本轮精确增量，不覆盖之前提案或未跟踪 `learning work/`。后续候选只允许任务专用目录，
   不改 .wslconfig、Ubuntu 的 /etc/wsl.conf、默认用户、sudo、Windows 账户/ACL/防火墙；
   需要这些更改时另报方案。不能承诺共享 WSL 的资源和网络对日常工具绝无影响。
7. **当前状态**：评估 **WAITING_FOR_USER_ACCEPTANCE**；WSL 安装/接入批次未批准。
   A 的 elevated 就绪阻断和 R 未批准状态保留，B/C 未开始；正式执行继续停用。

参考：[OpenAI WSL](https://learn.chatgpt.com/docs/windows/wsl)、
[Linux 沙箱前提](https://learn.chatgpt.com/docs/sandboxing)、
[Codex App Server](https://learn.chatgpt.com/docs/app-server)、
[Microsoft WSL 设置作用域](https://learn.microsoft.com/en-us/windows/wsl/wsl-config)、
[WSL NAT 与 localhost](https://learn.microsoft.com/en-us/windows/wsl/networking)、
[同版本官方安装包](https://github.com/openai/codex/releases/tag/rust-v0.162.0-alpha.17.2)。

## updateRequired 只读定位（2026-10-13；处理方案待批准）

用户引用 A 报告中的“先定位具体更新内容，再提出环境处理与回退方案”，要求“那先做这一步吧”。
本轮只做定位与方案，不初始化、不解密旧账户凭据、不做登录校验，不改变机器权限或正式执行。

1. **完成内容**：取得官方 `rust-v0.162.0-alpha.17.2` 标签，commit
   `f04373e4fb0767b92277665293da747bcc0cb27c`，与本机 CLI 版本一致。
   [readiness 源码](https://github.com/openai/codex/blob/f04373e4fb0767b92277665293da747bcc0cb27c/codex-rs/app-server/src/request_processors/windows_sandbox_processor.rs#L317)
   显示 elevated 初始化不完整时返回 updateRequired；
   [初始化检查](https://github.com/openai/codex/blob/f04373e4fb0767b92277665293da747bcc0cb27c/codex-rs/windows-sandbox-rs/src/identity.rs#L79)
   先核对当前 CODEX_HOME 的版本 5 marker，再核对账户凭据等。本项目独立 HOME 两者均缺失，
   **marker 缺失已足够解释状态**。该返回值不要求升级 Windows 或 CLI；后续执行兼容性仍未验证。
2. **修改范围**：本记录、活动计划，以及 `data/control/sandbox-update-readonly-20261013`
   内的 `confirm_diagnosis.py`、8 个主要官方源文件/辅助参考、机器公开元信息和诊断结果。
   未修改业务源码、正式 DB、.env、日常配置/登录/共用程序，未初始化系统，未提交/发布。
3. **本轮验证**：根目录 `.\backend\.venv\Scripts\python.exe -B
   data/control/sandbox-update-readonly-20261013/confirm_diagnosis.py` **退出 0**，结果如下。

   | 检查 | 实测 | 证明及限制 |
   | --- | --- | --- |
   | 官方源码来源 | 8 个文件 Git blob SHA-1 与版本标签树一致 | 同版本源码分支；非其它用户 issue 的推断 |
   | 实际候选配置/RPC | elevated，规则严格匹配，readiness=updateRequired | 本轮重新复核；只读 RPC，无 command/exec |
   | 独立 HOME 工件 | marker 和 sandbox_users.json 均不存在 | 初始化完整性首项失败；没有伪造标记 |
   | 日常 marker/旧错误 | 2026-09-30 的空标记与防火墙拒绝访问 | 历史遗留，不作为本轮新失败 |
   | 机器环境 | 25H2 / 26200.9457；两账户 enabled，服务 running；检查进程有管理员令牌，Firewall LocalPolicyModifyState=0 | 不证明实际 setup 或私有拒读已通过 |
   | 日常 config/auth/codex.exe 哈希 | 三者与本轮开始一致 | 保护文件核对，不证明全部日常交互 |
   | setup/model/command；解密/登录次数 | 全部 0 | 未发生这些动作，不产生模型费用 |
   | 私有拒读、其它原生边界、密码恢复 | 未运行/未验证 | 不将源码支持或配置识别写成执行通过 |

   原 raw 源码 URL 因路径移动/访问返回 404，未当作有效引用；通过官方版本标签树和 Git blob API
   获取并校验实际文件。没有业务实现变化，pytest/Ruff/前端构建/E2E 未重跑。
4. **用户验收指南**：读取[活动计划的新定位与 R 方案](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)，
   重点核对初始化目标、机器级账户影响、恢复能力不足即停止和授权范围；不需要操作正式数据，
   不发送凭据。诊断结果为 `diagnosis.json`，机器元信息为 `host-facts.json`。
5. **已知问题**：补初始化会涉及机器级共享账户；
   [账户配置源码](https://github.com/openai/codex/blob/f04373e4fb0767b92277665293da747bcc0cb27c/codex-rs/windows-sandbox-rs/src/setup_provisioning/sandbox_users.rs#L66)
   的更新路径会生成新密码并更新既有账户。独立 HOME 不能隔离这一系统后果。旧加密账户凭据文件
   存在，但未读取正文、解密或验证是否匹配当前密码；恢复有效性未知，不能直接承诺可无损初始化。
   当前编码 Run 各自使用独立 CODEX_HOME；初始化本轮诊断目录不等于完成生产接入。
   B 仍需单独处理初始化责任与 Run 隔离，不能每个 Run 自动重设机器账户。
6. **风险与回退**：本轮仅只读检查与证据写入；文档 baseline 已保留，无系统/DB 回退需求。
   推荐 R 先做受保护备份及旧 Windows 账户凭据恢复检查，任何前置失败不初始化；通过且用户
   明确批准后，再用官方 CLI 初始化独立 HOME 并续做 A 合成边界。ACL/防火墙按具体项恢复，
   密码必须用事前验证有效的旧值恢复，不能靠复制配置文件回退。完整范围、命令与边界在活动计划，
   R 仍待批准，不把当前进程拥有管理员权限当成操作授权。
7. **当前状态**：本轮只读定位 **WAITING_FOR_USER_ACCEPTANCE**；A 仍
   **BLOCKED_AT_READINESS**。R 未执行，B/C 未开始，真实执行入口没有放行。

## 沙箱权限对齐 A：只读就绪检查阻断（2026-10-13）

用户先要求放宽至普通 Codex 的开发文件权限，随后明确要求继续保护 Learning OS 的数据库、
模型密钥和浏览器管理凭据，并回复“OK，开始吧”批准[活动计划 A 批次](superpowers/plans/2026-10-09-v0.3-domain-upgrade.md)。
本轮仅允许合成文件与独立环境验证，不授权机器级初始化、业务接入或正式执行放行。

1. **本批实际内容**：当前 CLI 为 `0.162.0-alpha.17.2`。独立 App Server 的有效设置选择
   `elevated`，识别广泛只读、任务目录写入与私有路径 deny，配置值匹配，profile allowed=true。
   `windowsSandbox/readiness` 返回 **updateRequired**，未达到执行前置条件。本轮没有发送
   command/exec，没有读取真实私有文件来测试，也没有系统 setup 或模型请求。
2. **修改范围**：仅本记录、活动计划及忽略目录 `data/control/sandbox-align-20261013` 内的
   `inspect_elevated.py`、合成哨兵、独立 CODEX_HOME 与诊断结果。业务代码/正式 DB/.env/日常
   Codex 配置及登录/共用程序未修改，没有重启正式服务或执行 Git 提交/发布。
3. **本轮验证**：根目录运行 `.\backend\.venv\Scripts\python.exe -B
   data\control\sandbox-align-20261013\inspect_elevated.py`，首次外层沙箱内 **退出 1**，
   子进程 `3221225794`（0xC0000142，DLL 初始化失败）。经执行审批在外层沙箱之外运行仅含
   只读 RPC 的同一脚本后能启动；诊断比较曾受可选 null 字段影响，按实际语义修正并保留失败记录。
   最终 **退出 0**，实际结果如下；该退出码不代表原生边界通过。

   | 检查 | 本轮实测 | 证据范围 |
   | --- | --- | --- |
   | config/read 与 profile/list | elevated；有效规则匹配；allowed=true | 只证明配置识别，未证明隔离执行 |
   | windowsSandbox/readiness | updateRequired | 执行前置条件未满足；未确定具体更新内容 |
   | command/exec / setup / model 调用数 | 0 / 0 / 0 | 未进行任务执行、系统初始化或付费模型验证 |
   | 日常 config.toml、auth.json、codex.exe 前后哈希 | 全部相同 | 文件保护核对；不替代日常 Codex 全部产品实测 |
   | 普通读取、私有拒读、越界拒写、L0、网络、超时/终止、输出上限 | 未运行 | 因 readiness 门禁停止，全部未验证 |
   | pytest/Ruff/前端构建/E2E | 未运行 | 业务实现未变化，不用无关绿套件替代原生证据 |

4. **用户核对指南**：读取本节及 `inspection.json`，预期 `status=blocked_at_readiness`、
   `readiness.status=updateRequired`、`protected_files_unchanged=true`，三类调用数均 0。
   本批不需要启动应用或操作正式数据；Python/Coder/Apply 没有放行，其它功能验收独立继续。
   若日常登录/配置异常或执行入口意外放行，反馈入口与错误，不发送凭据。
5. **已知阻断**：elevated 未就绪，A 未达到可接入验收标准。协议仅给状态枚举，没有说明需更新
   的具体配置/组件；没有据此认定 Windows 需要升级或管理员初始化一定有效。现有日常
   `.sandbox/setup_error.json` 的防火墙拒绝访问是历史记录，不是本轮系统操作或根因证明。
6. **风险与回退**：本批 App Server 已关闭，正式数据及日常文件保持原状；只读 RPC 检查未修改
   系统账户、ACL 或防火墙。更新前文档保存在本轮 `baseline`；回退仅核对本批文档增量，不动
   既有提案、未跟踪目录、业务和费用增量。诊断与证据保留在忽略目录，没有数据库回退需求。
   后续须先定位具体更新与恢复边界，再提出环境处理方案；机器级变更和 B/C 仍未批准。
7. **当前状态**：**BLOCKED_AT_READINESS**，本批未达验收标准；按计划停止，不进入后续接入，
   不将只读检查成功写成沙箱恢复、隔离有效或用户产品验收通过。

证据：`inspection.json`、`candidate-profile.json`、`protected-before.json`、`protected-after.json`、
`inspection-outer-sandbox-failed.json`、`inspection-profile-format.json`、`inspection-first-readiness.json`。
只读官方核对：[Windows sandbox](https://learn.chatgpt.com/docs/windows/windows-sandbox)、
[App Server](https://learn.chatgpt.com/docs/app-server)。官方说明 elevated 初始化需要管理员批准，
但本机 updateRequired 的具体更新与撤销范围未由这些资料确定。

## 正式验收进程启动（2026-10-13；等待用户实际验收）

用户明确要求“把全功能可用的进程拉起来，我先验收其它功能”。本次授权覆盖正式本机 API/Worker 的补丁加载、前端构建同步和打开验收入口；继续保留 Python/Coder/Apply 的沙箱门禁，不调用正式 probe，不扩展到下一开发阶段、付费模型测试、Git 提交或公开发布。

1. **完成内容**：使用既有 `scripts/serve.py` 启动正式 API 与独立 Worker，提供本轮修复后的后端和新前端构建。正式入口为 `http://127.0.0.1:8000`，保留原有 5 个 Project 及其历史；8013 无模型/Worker 的示例实例另行保留。通过 `scripts/open_app.py --port 8000` 打开私有正式入口，凭据未打印或放入查询串。
2. **修改范围**：没有新增业务实现或数据库迁移。重新构建前端并将构建文件同步到 `web/dist`，保留旧资源；按核对过的项目进程身份停止空闲的旧 API/Worker，使用隐藏窗口启动既有 supervisor。同步 README、七份相关真源说明与活动计划的当前运行事实。证据与保护备份在 `data/control/user-acceptance-20261013`。
3. **实际验证**：`npm run build -- --outDir <本轮目录>/web-build` **退出 0**，包含 TypeScript 编译和 Vite 构建；JS 751.25 kB、CSS 70.46 kB，大 chunk 提示保留。health=200/v0.3.0；runtime、settings、projects、learning-items、work-items 与首页均 200。Worker alive，模型凭据 configured=true，`execution_enabled=false`、`network_execution_enabled=false`。只读 Chromium 1223 检查 Learning、Work、项目、设置四入口全部通过，JavaScript 错误 0、HTTP 失败 0、写请求 0。首次浏览器检查误用导航标签作为设置页标题，定位实际标题后通过；没有修改产品或弱化断言。原库与启动前一致性备份的 **54 张非 runtime_state 表逐行一致**，revision=0014、integrity=ok、FK 0；运行状态表按正常启动刷新。启动与检查没有模型调用，未重新执行完整 pytest/E2E，因为源码没有新增实现变化。
4. **用户验收指南**：浏览器已打开，后续可用[私有正式入口](../data/control/open-learning-os-8000.html)或根目录 `.\scripts\open.ps1` 重开。依次检查 Learning 的独立保存/重开及项目内节点、Tutor 历史；Work 的手工任务与 Work Space；项目/Space 导航、材料读取和标注；Session 历史与生命周期提示；设置/用量及 Run 历史。AI 请求仅在你显式提交后按现有配置和预算执行。验收已保存内容的修改、归档和删除会影响正式数据，请选择你用于验收的对象；失败时反馈入口、操作和界面错误，不发送密钥。
5. **已知边界**：真实 Python/Coder/Apply 仍受原生执行器不可用阻断，不能宣称全功能真实执行可用。凭据已配置和 Worker 在线不证明供应商凭据有效或教学质量通过；本次没有代用户运行真实模型请求。跨关联 Project 完整掌握矩阵、跨上下文续聊、永久 GC 等未交付项保持原范围，不因服务启动变成已实现。
6. **风险与回退**：启动前无活动 Run、无待恢复应用 journal；先用 SQLite backup 取得一致性库并核验完整性/外键，另备份材料、应用目录、旧前端与修改前文档。备份 `before/learning.db` SHA256 为 `4d01ee1a1987274dbcb64d32d26b06a2b3312853ebf8f8c01cf31b6764d80fc4`。用户开始验收后可能新增业务和费用记录，不能直接覆盖回该旧备份；遇到问题先保留增量，只针对确实需要的代码/构建差异处理。没有改动日常 Codex 配置、系统权限或安装程序，未暂存/提交/推送/标签/发布。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`（其它已实现功能）。真实原生执行恢复仍为 BLOCKED。等待用户实际使用反馈，不自动进入下一阶段。

实际日志：`build.txt`、`preflight.json`、`api-smoke.json`、`browser-smoke.json`、`data-after-start.json`、`service-out.txt`／`service-error.txt`。服务由本轮后台 supervisor 保持运行；其启动 PID 为 47848，首次就绪 Worker PID 为 42844，PID 只是当时证据，不当作永久运行事实。

## Codex 接入隔离复核（2026-10-13；恢复阻断）

用户授权优先处理 Learning OS 项目内的 Codex 接入兼容问题，保护日常 Codex 的配置、登录状态和安装程序；未授权机器级初始化、系统权限修改、共用程序升级或正式执行放行。本次使用独立 `CODEX_HOME`、合成哨兵和任务专用临时目录，直接复用当前 `CodexClient`，没有付费模型调用。

| 本轮检查 | 实际结果 | 证据边界 |
| --- | --- | --- |
| 本机可执行文件与协议导出 | `0.162.0-alpha.17.2`；`app-server generate-json-schema --experimental` 退出 0 | 只读使用现有程序，协议写入隔离目录 |
| 实际客户端 `config/read`、`permissionProfile/list` | `learning_os` 被识别，filesystem 与 network 配置完整，stderr 无对应警告 | 生产参数构造没有复现旧诊断脚本的 profile 错误；不证明原生隔离有效 |
| `windowsSandbox/readiness` | `status=ready` | 该结果不能代替 MXC 命令执行与边界探测 |
| MXC `command/exec`，保留／移除 `outputBytesCap` | 两者均报 `native MXC is unavailable on this executor` | 删除输出参数未证明能解决当前阻断；不推断 elevated 对该字段的支持 |
| 相同可执行文件、相同 profile 的 CLI，显式 `windows.sandbox=mxc` | 退出 1，同样报执行器不可用 | 失败不限于 app-server；旧未显式选择 MXC 的成功命令不能证明 MXC 可用 |
| 当前 `_probe_profile(..., network_enabled=False)` | `ready=false`、`checks={}`，同样报执行器不可用 | 未运行到文件与网络边界检查；不称越界检查已完成或失败 |
| backend：`python -m pytest tests/test_sandbox_network.py tests/test_runtime_handlers.py -q --basetemp <隔离目录>/pytest` | **20 passed / 3.44s，退出 0** | 环境过滤、网络授权、过期／分模式 readiness、无沙箱拒绝执行及现有运行处理回归；不证明真实执行恢复 |
| 日常 Codex 的 `config.toml`、`auth.json`、共用 `codex.exe` 前后 SHA256 | 三者均一致 | 本轮未改动这些文件；日常 Codex 的全部交互功能未做产品实测 |
| 正式 `GET /runtime/status`，只读 | `sandbox_ready=false`、`execution_enabled=false`、`network_execution_enabled=false`、Worker alive | 未调用正式 probe；未重启服务或修改正式业务数据 |

**旧判断纠正**：2026-10-12 的 `diagnose_s6_mxc.py` 将路径直接放入 `permissions.learning_os`，漏了 `filesystem` 层；不能把它产生的警告归因于生产 `permissions_profile()`。当前配置实际支持 `mxc`／`elevated`，也不是不可配置的硬编码选择。通用 readiness 的 `notConfigured`／`ready` 不能单独解释 MXC 能力；更底层不可用原因仍未定位。官方说明 MXC 不要求管理员初始化，显式 MXC 在能力不可用时失败；本轮不把这种失败转换成系统配置授权。参考 [Windows sandbox](https://learn.chatgpt.com/docs/windows/windows-sandbox)、[Permissions](https://learn.chatgpt.com/docs/permissions)、[App Server](https://learn.chatgpt.com/docs/app-server)。

**完成与修改范围**：完成实际参数、协议、独立 CLI 和原生离线探测的隔离复核，更新本记录与活动计划，保留诊断证据；没有修改业务实现、模型、迁移或测试断言。后端全套、前端构建和浏览器套件本次未重跑，因为业务代码与前端没有变化；此前结果按其日期保留。

**用户核对路径**：可继续打开日常 Codex 检查登录、已有聊天与正常文件操作；Learning OS 设置应继续显示执行停用。Python 练习、Coder 和 Apply 尚不能进行真实产品验收。出现登录状态变化、普通 Codex 异常或 Learning OS 意外放行时，反馈入口和错误文本；勿发送凭据。

**风险与回退**：当前授权范围内尚未找到经证据证明有效的项目接入修复，不能宣称恢复。进一步安装／系统处理的范围及回退方案尚未明确，不自动实施；也未证明所有项目内办法均不可能有效。本轮仅两份既有文档变更，原文本已保存在 `data/control/sandbox-compat-20261013/baseline`，回退须逐段核对新增编辑；不需要数据库回退，不覆盖已有脏工作树。

**当前状态**：`BLOCKED`（真实原生执行恢复）。v0.3 三缺陷修复原有 `READY_FOR_USER_ACCEPTANCE` 状态不因此变成全面产品验收。证据目录为 `data/control/sandbox-compat-20261013`，包括 `rpc-before.json`、`rpc-confirmation.json`、`cli-mxc.json`、`targeted.txt`、`protection-final.json`；诊断使用的脚本和导出 Schema 均保留在忽略目录。没有提交、推送、标签或发布。

## v0.3 缺陷修复最终验证（2026-10-12；待用户产品验收）

本节为三项缺陷修复的最终证据。下方按日期保留旧批次验证，“正式库未切换”和 WAITING 等历史描述不代表当前状态。原大版本审查已定位为 [review.md](../data/control/audit-v03-20261012/review.md)；本轮证据保存在 `data/control/v03-repair-20261012`，不是新产品真源。

| 本轮命令/检查 | 最终实际结果 | 证明范围 |
| --- | --- | --- |
| backend：生命周期/runtime 全套及两条既有 Gateway 掩码用例（完整命令见本轮 validation-commands.txt） | **86 passed / 35.53s，退出 0** | 84 项生命周期/Worker 用例及2条相邻存储格式合同；原始/共享、来源、并发、摘要和故障 |
| backend：`python -m pytest -q --tb=short -p no:cacheprovider --basetemp <隔离目录>/cases` | **260 passed / 119.04s，退出 0** | 最后一次业务代码修改后的完整后端回归；比输入审查 202 项增加 58 项 |
| backend：`python -m ruff check src tests migrations` | **All checks passed，退出 0** | 源码、测试及迁移静态检查 |
| web：`npm run typecheck` | **退出 0** | TypeScript |
| web：`npm run build -- --outDir <本轮目录>/web-build-final` | **退出 0**，JS 751.25 kB / gzip 225.81 kB | 隔离构建，未覆盖 web/dist；大 chunk 提示保留 |
| web：`npm run test:e2e -- --workers=1` | **30 passed / 1.3m，退出 0** | 最终代码的隔离 API、浏览器回归；真实执行/回答仍未验证 |
| 正式库/服务只读核对 | **0014，integrity ok，FK 0；health 200 / 0.3.0；Worker alive；execution_enabled=false** | 正式切换现状，不能证明旧进程已加载本轮补丁 |
| 新隔离验收 API :8013 | **health/runtime 200；Worker false；execution_enabled=false；active/archived messages 200，redacted 410；正文从 overview 撤下** | 新代码实际进程、独立示例库，无 UsageRecord、无付费调用 |

最终日志：`handoff/targeted.txt`、`handoff/backend.txt`、`static-final.txt`、`completion-frontend/typecheck.txt`、`completion-frontend/build.txt`、`handoff-e2e.txt`、`final-readonly.json`。中途235/252/257项通过属于较早代码，completion/backend.txt曾有2条Gateway格式断言失败；已按原合同修正并保持原断言，最后全套260项通过。本机沙箱内Python `_ctypes` DLL、Node spawn EPERM 已按执行审批改在沙箱外运行，不改全局设置或安全断言；Task/AppError夹具错误先校正后重新RED，不算漏洞证据。

### 根因、修复与因果测试

1. **生命周期 P1**：共享读取检查了台账，原始 Router、聚合及 Context/Run 边界缺少同一规则。新增 `lifecycle/access.py`，按对象和动作判定；接入 materials/sessions/learning/work/projects/spaces、共享、上下文、队列和运行入口。项目写锁串行化 Annotation 与关闭，关闭确认重读 Session、Run/Approval 依赖。来源保护覆盖源 Session、历史源 Run/快照、冻结 Evidence、派生 Artifact/Proposal/Task 和掌握建议，保留归档 Origin 的独立使用与冻结快照。定向 RED 曾明确复现 17 个入口失败，复核补充的 13/2/3/5 个有效失败随后 GREEN。
2. **Worker 脱敏 P1**：RunEvent 脱敏没有覆盖 `str(exc)` 持久化。Worker先脱敏再截断，保留异常类；redactor补齐Authorization/JSON、短值、特殊字符和带空格引用值，按既有合同整段遮盖敏感赋值。API再次处理不改变已脱敏诊断。数据库、GET Run、事件/SSE、结构化错误与历史DB不改写共**9项合成故障回归通过**；短值3项、诊断稳定性7项的RED与Gateway旧格式失败均保留。
3. **最终删除 P2**：finalize_delete 预览却按 request_delete 确认。state.py 匹配目标 operation，graph.py 将 lifecycle state/revision 纳入摘要。Project/Space 的 archived → deleted_pending → deleted、错误 operation、依赖变化、revision 冲突、活动阻断和 deleted 不可复活共 **10 项回归通过**；未关闭摘要检查。

### 生命周期检查范围与边界

- Material：原文件列表/正文、标注读写、解释、两类练习生成、Context 冻结、Task 源材料、共享及 Project/Space 当前聚合。
- Session：列表、详情、消息/草稿读写、resume/patch/证据选择、共享消息/快照、Run/成果/事件读取、SSE 与取消控制；活动 Session/四类活动 Run 阻止关闭。
- Evidence：评价列表/决策、Session/Navigator 选择、模型输入、掌握历史/建议、跨项目冻结引用与缺少直接 Session 外键的历史 Origin。revoked 历史仍可读，新的使用阻止。
- Artifact/Proposal/Task：当前聚合、共享与版本入口、新版本/新关联、方案编辑/确认、Task 读取/排队，以及实际服务端结果 ID 指向的 Proposal 来源链。withdrawn 保留原版本审计。
- 检查的是持久化可信来源关系，不是任意文本去重或全库正文搜索。未验证真实模型返回、Python/Coder/Apply、物理 GC、外部导出/备份清除；没有增加生命周期管理 UI。无 source_run/快照/服务端结果关系的历史手工复制文本无法自动推断来源，不宣称已消除所有可能的文本副本。

### 账本、仓库与风险

正式库对象数量与审查一致：5 Project、10 Space、5 Session、11 Message、1 Task、1 Material、8 Artifact、12 Run、37 UsageRecord；活动 Run 0。settled **351,849 tokens**，budget.used 同值、reserved 0；37 条费用未知。本轮只读，没有业务数据修复或迁移。

S6-C 隔离账本仍为 settled **6,739 tokens**（3 条），超过历史授权 6,000 **739**；另有 1 条未知用量 reserved **6,995 tokens**，budget.used/reserved 与其一致，4 条费用均未知。活动 Run 0 不证明供应商无费用。历史授权上限在验证脚本中主要事后核对，Gateway 有 per-run/day 的事前预留门，但没有将此次 6,000 的整个验证工作流上限作为同一硬约束。最小后续建议：在发送前把工作流剩余额度与未决预留一并交给统一预算门，限制 max_output；未知用量经供应商证据核定，不释放为零。本轮只报告，不扩展预算实现。

主 Git 根为 `E:/learning work`，HEAD **3500e3f**；当前 **61 个跟踪文件变化、26 个未跟踪源码文件、暂存 0**。清单为 `git-manifest.txt`。README 与包元数据/锁文件的本项目版本同步为0.3.0，依赖不变。新增两条忽略规则只屏蔽 `/backend/data/` 与 `/backend/pytest-of-*/` 本机测试产物；未删除任何文件，0013/0014 迁移、lifecycle 模块、security.py、测试和 S5/S6 脚本仍待审查纳入。既有删除/修改保留，不能把整个 diff 当成本轮变更。保护基线 f986980 是 S6-0 快照，不是最终验收检查点；本轮36份精确基线备份保存在 baseline，不自动提交。

此前正式 Run.error 的凭据形状只读抽查匹配数为 0；这不证明任意格式的历史秘密都不存在。新 API 保护历史响应，正式历史行保留；如后续发现真实持久化秘密，需另外批准轮换与数据处理。正式 :8000 仍是修复前进程，本轮没有重启它；不要从它验证补丁生效。隔离 :8013 使用新代码，密钥为空、没有 Worker、Provider 指向不可用本机地址；预置问答明确标注“验收示例”。

### 用户验收、回退与停止

打开[本轮私有隔离入口](../data/control/v03-repair-20261012/acceptance-data/control/open-learning-os-8013.html)，进入 **127.0.0.1:8013**。若实例已停止，在项目根运行 `backend\.venv\Scripts\python.exe data\control\v03-repair-20261012\acceptance_server.py`，再打开上述文件；不要重复 --prepare 覆盖验收数据。生命周期缺陷由隔离 API 测试验证，用户不用删除正式历史来证明修复。

1. Learning 打开“隔离验收：独立学习”，修改/保存、返回列表、刷新重开；应保留内容且无需 Project/Runtime。
2. Work 打开“隔离验收：手工任务”，保存并更改进度；应保留且不创建执行 Run。
3. Projects 打开“v0.3 修复验收（隔离示例）”，查看来源学习区/交付区、Material example.py 和用户笔记；原有导航、代码/Markdown 展示应正常。
4. 重开“可继续的历史示例”和“已归档的只读历史”，预置消息应在原 Session；归档继续/修改应明确提示只读，已隐藏正文不应出现在当前列表/共享正文。示例回答没有真实模型调用。
5. 在 Work Space 审阅“可编辑方案”，可编辑或明确确认创建交付 Task；真实运行应保留沙箱禁用提示，审阅/Apply 门不被自动跳过。该实例没有 Worker；不用于真实 Tutor/Navigator/模型生成验收。

反馈请包含入口、具体操作、预期/实际结果与报错文案。真实模型、沙箱、外部发布仍未验证/未授权。回退仅比较 baseline 与本轮精确文件差异，先保留新增用户编辑、验收库和账务；不整仓 reset、不以旧数据库覆盖增量。正式恢复流程继续使用 S6 的一致性备份与增量保护规则，本轮无需数据库回退。

**当前状态：READY_FOR_USER_ACCEPTANCE。** 待最终用户实际产品验收；不执行下一阶段、正式补丁加载、Git 提交/推送/标签或发布。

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
| AI Proposal | POST proposals/generate → proposal → draft → 用户确认 Task | 审计时缺少可达生成入口；R4 已补 Work 表单并以浏览器验证只排队、打开 Run 详情。真实 Provider 生成与 Proposal 持久化未验证 |
| Codex Task 执行 / 验收 | Proposal Task runs → coding → 沙箱/隔离副本/Codex/Run Bearer 网关 → awaiting_review → 用户 Apply | R4 已补 Work 必经对象的 Workspace 校验、Run/成果重开入口和 RunPanel 人工审阅勾选；浏览器用隔离回放验证 UI。真实 Coder、原生沙箱、测试报告生成及真实 Apply 未验证；当前 app-server 执行器返回 MXC 不可用 |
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
7. **P2 / 其他前端 AI 流程缺口。** 当前 UI 仍不调用 domainApi.assess/assessmentDecision/masteryDecision/sessionEvidence、不展示 pending 评价与掌握候选；Navigator 没有证据选择；材料解释的直接 async 不进入现有错误提示。AI Proposal 可达入口已由 R4 增加，但真实生成未验证。R2 已将 learning+work 组合 Space 普通聊天选择为 Tutor；真实模型行为后果仍未验证。不能要求用户用 API 代替已承诺的产品路径。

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

## S2-R R-2 / R-3 合并实施验证（2026-10-11）

本节是技术回归证据，不是用户产品验收。用户已授权 R-2 与 R-3 合并实施并一起验收；用户验收仍待进行。R-3 的真实练习运行受到原生沙箱 readiness 阻断。

- **R-2 后端**：最小用例曾因消息 DTO 不接受 `expected_draft_revision` 复现 422；上下文用例曾观察到 general mastery 被读入节点 Project 快照。修复后草稿 CAS／证据冻结／Project scope／组合 Space Tutor 角色定向回归通过；最终额外复核 **2 passed**。全量后端 `pytest -q`：**181 passed / 78.17s**；Ruff `check src tests migrations`：All checks passed。TEMP/TMP 指向仓库内任务目录 `backend/data/control/s2r-r23-pytest-temp-20261011`。
- **R-2 / R-3 浏览器**：`npm run test:e2e -- contextual-learning.spec.ts --workers=1`，Chromium 1223，最终 **8 passed / 31.7s**。覆盖节点草稿发送／重开／冲突保留、用户消息历史、Markdown 安全渲染、事件故障下的手动重连 UI、排队 Run 取消、Practice 草稿刷新恢复、原 Attempt 的 Run 详情重开。事件断线是浏览器注入 503；Attempt 为 queued；均不证明真实 Tutor SSE 或真实执行。
- **前端**：`npm run typecheck` 通过。隔离构建写到 `data/control/s2r-r23-web-build-20261011`，JS 742.60 kB（gzip 223.66 kB）、CSS 69.99 kB（gzip 17.67 kB）；未覆盖 `web/dist`。Playwright 测试使用 `PLAYWRIGHT_CHROMIUM_EXECUTABLE=C:/Users/g/AppData/Local/ms-playwright/chromium-1223/chrome-win64/chrome.exe`。
- **R-3 原生离线探测**：在 [隔离证据目录](../data/control/s2r-r23-native-20261011/offline-probe-summary.json) 的独立 SQLite 与 scratch 下，通过 `_probe_profile(..., network_enabled=False)` 调用本机 Codex CLI。CLI 版本为 `0.162.0-alpha.17.2`；探测返回 `ready=false`、`checks={}`、错误存在但无法安全归类，退出码 1。因离线沙箱探测未 ready，没有进入 Worker/Python unittest 阶段，也没有产生 Attempt／测试报告。在线网络 profile 未运行；真实模型调用为 0；未调用系统沙箱初始化。
- **数据／服务边界**：正式 `data/learning.db` 仅核对文件大小与时间戳，没有连接或迁移；当前用户演示服务未启动、停止或更新。测试工具启动的是独立临时 Playwright API/UI 服务和隔离 SQLite。未提交、暂存或执行 Git 写操作。新增临时目录按用户指示保留，待后续批量清理。

当前结论：R-2 技术交付待用户产品验收。R-3 的 fail-closed、代码草稿和 Run 历史入口已由隔离测试验证；真实 Python 沙箱运行没有验证，不能称 R-3 完成。状态：`WAITING_FOR_USER_ACCEPTANCE`；环境级沙箱修复须另获明确授权。

## S2-R R-4 Work 实施验证（2026-10-11；等待产品验收）

用户授权在 R-2/R-3 自动化回归后继续 R-4；这不是 R-2/R-3 或 R-4 的产品验收。R-4 验证结果如下：

- **Work UI / 材料输入**：`DomainWorkspace.tsx` 可从学习/阅读来源 Space、材料和目标显式排队 AI Proposal；RunPanel 显示 queued 状态。模型输入从当前 Project 所选 Material 的不可变快照读取文件，稳定排序后合计最多 32,000 字符；逐文件通过 SHA256 校验，标为不可信并记录截断。Proposal 卡片呈现来源和方案正文，确认后创建 Task。Coder Task 运行详情沿用同一个 Run 和 Artifact 读取路径；卡片不再直接 Apply，RunPanel 只有在差异/测试报告可见且“已检查”勾选后启用应用。执行禁用时展示沙箱 readiness 提示。
- **授权**：`test_work_execution_and_review_routes_reject_foreign_workspace_without_side_effects` 的 RED 显示 `POST /projects/{foreign}/proposals` 与 `POST /projects/{foreign}/artifacts` 都返回 201；补齐校验后矩阵 **1 passed**。覆盖 Work Proposal 创建/生成/编辑/确认、manual 与 Proposal Task 读取/运行、Run 读取/取消/事件/成果、Approval 决策、Artifact 创建/列表/版本读写；断言未新增 ContextSnapshot、Usage、Task、Run、Artifact 或 ArtifactVersion。其他 Workspace 统一 404。
- **回归**：Proposal 材料输入用例先因缺少 `source_material` RED，修复后 **1 passed**，覆盖快照正文、32,000 字符上限和截断标记，不调用模型。最终后端全量 `..venv\Scripts\python.exe -m pytest -q` **183 passed / 78.17s**；`..venv\Scripts\python.exe -m ruff check src tests migrations` All checks passed。最后一次 `npm run typecheck` 通过。最终 UI 文案后的 Chromium 1223 定向回归 **3 passed / 16.4s**（原有材料标注→手工 Proposal/Task，AI Proposal 仅入队，Coder 详情及审阅门回放）。隔离构建 `data/control/s2r-r4-web-build-20261011` 通过（最终 JS 745.28 kB / gzip 224.33 kB；CSS 69.99 kB / gzip 17.67 kB），未覆盖 `web/dist`。测试只证明隔离 API/ORM 和 UI 状态，不证明模型结果、真实 Coder 或用户体验验收。
- **R-3/R-4 沙箱边界**：离线 `_probe_profile` 的 app-server 执行失败原因为 `native MXC is unavailable on this executor`；Codex CLI 单命令 MXC 检查 `echo MXC_OK` 退出码 0，不能代替 app-server readiness。Worker Python 练习与 Coder 均未运行；未测网络 profile，模型调用为 0。未改 Codex/Windows 全局状态。
- **数据与服务**：`data/learning.db` 仍为 4,124,672 bytes，SHA256 `E3EE18D5B6CB7C943EC1821CD76B481866778E37BC0B22A9EF1B8C11408378AB`；只读校验，未连接或迁移。用户当前演示未被更新或停止；构建、pytest、Playwright API/UI 均在隔离目录/临时服务执行。`git diff --check` 退出 0，未做 Git 写操作。

R-4 的 AI Proposal 可达入口、Workspace 授权门和人工审阅 UI 已实施；真实 Proposal/Coder 及 Apply 仍未验证。R-3 真实练习也未完成。因此 R-4 代码技术交付等待用户产品验收，S2-R 的实际学习/工作任务标准暂未因测试通过而宣称达成。状态：`WAITING_FOR_USER_ACCEPTANCE`。

## S3 安全门实施验证（2026-10-11；等待统一产品验收）

用户明确授权将 S3-A 至 S3-E 合并实施并统一验收。本节记录技术事实，不把自动化测试或真实服务检查写成产品验收。

- **已实施范围**：项目、Space、材料、练习、记忆和 Navigator 的读写动作统一先校验当前 Workspace；越 Workspace 统一返回 404，授权失败前不创建快照、Run、Task、成果或用量。模型 Gateway 与浏览器 capability、Run Bearer 仍分离；持久化的请求、响应、Run 事件、模型产物和诊断错误使用脱敏副本；发往供应商的内存输入不被静默改写。供应商请求体与响应体各有 2,000,000 字节上限；既有单 Run／每日预算和未知用量保留规则未放宽。
- **授权矩阵证据**：新增跨 Workspace 负向矩阵先复现项目列表泄露（RED），修复后定向安全与脱敏／限额用例 **4 passed**；最终后端全量 `TEMP`/`TMP` 指向仓库内临时目录，`pytest -q` **187 passed / 95.45s**，Ruff `check src tests` **All checks passed**。
- **前端回归**：`npm run typecheck` 通过；隔离构建写入 `data/control/s3-web-build-20261011-v3`，JS 745.28 kB（gzip 224.33 kB）、CSS 69.99 kB（gzip 17.67 kB），未覆盖 `web/dist`；Chromium 1223 定向 `workspace.spec.ts contextual-learning.spec.ts --workers=1` **25 passed / 1.3m**，Learning／Work 既有入口仍可用。
- **原生环境**：获授权运行 `scripts/verify_runtime.py --sandbox`，结果退出码 1，`ready=false`、`network_ready=false`，离线与在线 profile 均报告 `native MXC is unavailable on this executor`。没有修改 Codex/Windows 全局配置；因此 Python 练习和 Coder 仍由执行门禁停用。该结果是环境未就绪，不是代码安全门通过。
- **真实模型**：首次脚本探测因旧隔离库缺少 `project.workspace_id` 在本地建 Run 前失败，未触达供应商。随后在全新 `data/control/s3-real-model-20261011` 中执行一次固定提示和 `max_output_tokens=128` 的真实 DeepSeek 调用，结果 `completed`，输入 **205**、输出 **2** tokens；隔离库中的 UsageRecord 为 `settled`，成本为 `null`（没有价格配置）。密钥与完整响应未输出。该证据只证明一次受限真实链路与结算，不证明教学质量或大模型长期稳定性。
- **环境误差**：一次未设置仓库内 `TEMP`/`TMP` 的构建因 `D:\pip_tmp` 不可写失败；按项目约束改用仓库内临时目录后构建通过。`git diff --check` 退出 0（仅换行格式提示）。
- **边界与未验证项**：供应商侧日志留存无法由本地自动证明；原生 app-server 未 ready，真实 Python/Coder 执行和 Apply 未验证；正式 `data/learning.db` 未连接、未迁移、未覆盖，Git 未暂存或提交。S2-R 的产品验收不因本节测试通过而自动成立。

当前状态：`WAITING_FOR_USER_ACCEPTANCE`。用户可在隔离实例中检查越 Workspace 返回 404、密钥形状在诊断与事件中被脱敏、超限请求在发出前拒绝、沙箱未就绪时执行入口停用，以及一次真实模型调用的用量记录；验收后再分别记录后续授权。

## S4 执行生命周期与成果补偿实施验证（2026-10-11；等待统一产品验收）

用户明确授权“开始 S4，整个 S4 做完我再验收”。本节记录 S4-A 至 S4-D 的合并技术交付；自动化通过不等于用户产品验收，四个子批次仍分别保留证据边界。

1. **已实施范围**：
   - **S4-A 取消与终态一致性**：排队、等待审批和等待审阅的 Run 可立即进入 `cancelled`；等待审批的待处理审批一并过期。执行中的 Run 仍通过 `cancel_requested` 由 Worker 收敛到 `cancelled`，异常退出且未请求取消的活动 Run 收敛到 `interrupted`。终态 Run 的前端不再显示“等待执行器取消”的误导提示。
   - **S4-B 成果应用补偿**：应用前写入同目录原子 journal，记录原文件哈希、替换文件哈希和已应用路径；逐文件应用后更新状态。数据库提交失败时仅在能证明未提交时立即回滚；提交结果不明确时保留 journal 交给 Worker 恢复，不猜测数据库状态。
   - **S4-C 重启恢复**：Worker 启动先扫描 `data_dir/applications` 的 `applying/applied` journal。所有源文件仍为原版或可明确识别的替版时恢复到原版并标记 `rolled_back`，Run 保持人工审阅入口；源文件出现不可归类修改时不覆盖用户文件，journal 标记 `needs_review`，Run 进入 `interrupted` 并记录人工处理原因。
   - **S4-D 真实进程退出证据**：独立子进程领取 queued Run 后以 `os._exit(17)` 模拟进程崩溃；第二个 Worker 恢复得到 `interrupted`，清除 `worker_id`，事件链为 `queued → running → interrupted`。该证据没有连接正式库、没有调用模型或沙箱。
2. **修改范围**：
   - `backend/src/runtime/queue.py`：取消状态矩阵与待审批过期。
   - `backend/src/runtime/worker.py`：取消/中断终态、应用 journal 启动恢复、人工复核分支。
   - `backend/src/work/service.py`：应用 journal、逐文件进度、哈希判定、幂等回滚和歧义保护。
   - `backend/src/work/router.py`：应用后数据库 flush/commit 异常的可证明回滚与提交不确定保留。
   - `web/src/RunPanel.tsx`：终态取消文案收敛。
   - `backend/tests/test_runtime.py`：取消、进程恢复、journal 明确回滚与歧义保护回归。
   - 未改迁移、正式库、LearningNode/Task 归属字段、CHECK、mastery `scope_key` 或 S3 跨 Workspace 授权校验。
3. **测试结果**：
   - 后端全量：`TEMP/TMP=E:\learning work\data\control\s4-pytest-temp-20261011 backend\.venv\Scripts\python.exe -m pytest -q`，**192 passed / 98.54s**。
   - Ruff：`.\.venv\Scripts\python.exe -m ruff check src tests migrations`，**All checks passed**。
   - 前端：`npm run typecheck`，通过；隔离构建 `npm run build -- --outDir E:\learning work\data\control\s4-web-build-20261011`，通过，JS 745.30 kB（gzip 224.33 kB），CSS 69.99 kB（gzip 17.67 kB），未覆盖 `web/dist`。
   - 浏览器：Chromium 1223、仓库内临时目录、无真实模型调用；`workspace.spec.ts` **17 passed / 52.5s**，`contextual-learning.spec.ts` **8 passed**。先前一次合并运行出现 5174 `ECONNREFUSED`（5 passed、20 个连接级失败，未出现产品断言失败）；使用新隔离临时目录分拆重跑后两套均通过，因此将前一次记为环境失败，不作为产品失败或通过证据。
   - 进程退出专项输出：`crash_exit=17`、`recovery_exit=0`、`recovered=1`、`status=interrupted`、`worker_id=null`、事件为 `queued,running,interrupted`。
   - 定向 journal／取消回归合计 16 passed；未调用真实模型、未执行原生沙箱探测。
4. **用户验收指南**：
   - 在隔离 S4 入口创建/查看一个 Run，分别观察排队取消、等待审批取消和运行中请求取消：终态应是 `cancelled`，不再显示等待执行器；审批待办应失效。
   - 从 Work Run 详情执行一次已审阅应用后重开页面，确认成功提交仍保留成果；若模拟数据库失败，确认源文件自动回滚；若源文件在应用期间被外部编辑，系统应停在人工复核，不覆盖编辑。
   - 在独立实例停止 Worker/进程后重新启动，确认活动 Run 变为 `interrupted` 或已请求取消的 `cancelled`，且历史事件可重开。验收只应使用隔离库，不要连接 `data/learning.db`。
   - 该入口不自动运行 Worker、模型或沙箱，便于先核对 UI 与状态文案；真实 Python/Coder/Apply 仍需原生 app-server readiness 后另行验证。
5. **已知问题与未验证边界**：
   - 本轮没有真实 Python/Coder 执行、真实成果应用和用户源文件冲突的浏览器产品证据；当前环境的 app-server 原生 MXC 仍未 ready，S3 既有 fail-closed 结果保持有效。
   - journal 只对“原版/替版”哈希可明确判定的文件自动回滚；任何第三种内容进入 `needs_review`，由人工决定，不自动覆盖。
   - 正式库仍未连接/迁移，成本与供应商日志仍不在本批验证范围。
6. **风险与回退**：
   - 未执行迁移、正式业务库写入、Git 写操作或不可逆源文件覆盖；应用补偿先备份并在歧义时停手。
   - 回退只能按 S4 精确差异审查 `queue.py`、`worker.py`、`service.py`、`work/router.py`、`RunPanel.tsx` 及测试，保留新增 Run、事件、journal、用量和此前 S2/S3 用户改动；不得整仓回退或以旧库覆盖增量。
   - 本轮临时目录与隔离证据按用户此前指示保留，后续可批量清理。
7. **当前状态**：`WAITING_FOR_USER_ACCEPTANCE`。S4-A 至 S4-D 已完成技术实施与隔离验证，等待用户统一产品验收；不自动进入 S5、正式迁移、原生沙箱修复或真实模型调用。

## S4.5-W1～W6 技术验证记录（2026-10-11）

S4.5 调整版已按用户授权连续实施。顶层 Learning/Work 项目选择、Work Context/Work Surface/Discussion、Learning 项目引导与既有 Proposal/Task/Run/Artifact 链路已接入。后端 192 项测试通过，Ruff 通过，前端 typecheck 与隔离构建通过；定向独立入口浏览器回归 2 项通过。未调用真实模型、未运行原生沙箱、未连接正式库。产品可用性、完整文件工作能力与真实执行仍等待人工体验验收。

当前状态：`WAITING_FOR_USER_ACCEPTANCE`。

## S5 生命周期、迁移与恢复记录（2026-10-12）

S5-A～S5-E 已完成技术实施与隔离验证。后端全量 202 passed，S5/迁移专项 70 passed，Ruff、前端 typecheck 与隔离构建通过。新增 Lifecycle Dependency Graph 只读预览、Project/Space 独立生命周期状态、对象级软删除台账、业务不变量快照、迁移/恢复验证脚本。正式库未连接/迁移，未执行真实模型、原生沙箱、永久删除或 S6 切换。

串行 Playwright 全量回归 `npm run test:e2e -- --workers=1`：30 passed；并行执行时出现的共享隔离数据竞争通过串行复跑排除为环境并发因素。

当前状态：`WAITING_FOR_USER_ACCEPTANCE`。
