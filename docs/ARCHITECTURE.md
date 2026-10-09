# Learning OS Technical Architecture v0.1

## 运行结构

React + TypeScript + Vite 前端 → 本机 FastAPI → SQLite。独立 Python Worker 领取持久化队列任务，通过 Model Gateway 调用 DeepSeek，通过 Codex App Server stdio 执行代码与处理审批。

Python 3.11、Pydantic 2、SQLAlchemy 2 async、aiosqlite、Alembic。前端构建后由 API 提供同源静态页面；开发时 Vite 转发 /api。API 只绑定 127.0.0.1。长任务不使用 FastAPI BackgroundTasks。

## 业务域

projects：项目、对话、消息；learning：路线、节点状态、练习、尝试；memory：候选、正式记忆；materials：项目快照、源码、静态分析、标注；work：方案、任务、成果验收；runtime：队列、事件、审批、Codex；model_gateway：Provider、Prompt、预算、用量。

数据模型定义于 backend/src/models.py；各业务域通过明确服务边界互相调用。项目阶段独立于对话模式。路线和 Proposal 版本不可静默替换。数据库记录原始来源和日期。

## 外部接口

业务 API 前缀 /api/v1，JSON 对象使用 snake_case，时间使用 UTC ISO 8601，用户日期及每日预算按 Asia/Shanghai。详细交互契约见 API_CONTRACT.md。SSE 事件有递增 seq，支持 Last-Event-ID 补读。

DeepSeek Responses 为无状态接口，由系统组装完整历史。Gateway 对每次调用保留预算预留，按最终 usage 结算；中断而用量不明时不当作零费用。价格缺失显示未知。Codex 的用量事件只作交叉核查，不能与 Gateway 重复累计。

Codex 使用 Learning OS 独立配置和绑定 Run 的临时凭据连接本地 Gateway。真实 API Key 不进入任务工作目录、Prompt、浏览器响应或执行环境；本地保存使用系统级保护，不写入普通业务模型。开发者本身的 Codex 配置不修改。

## 执行与权限

练习通过 command/exec 在 scratch 目录执行固定 Python argv，默认禁止网络、限制输出与时长。Work 在独立任务副本中执行，使用受限读根、工作区写根和审批接口。禁止调用不带沙箱的 process/spawn。权限不能靠 Prompt 保证；沙箱不能验证时执行功能停用。

同一项目最多一个活动写 Run，SSE 事件持久化；Worker 崩溃后活动 Run 标为 interrupted，不自动重放副作用。执行成功 → awaiting_review，用户验收后 Task → done。验收应用文件前校验原始哈希，冲突拒绝覆盖；修改文件备份并可回滚。

导入只读取用户指定本地目录，跳过密钥文件、依赖、构建文件、二进制、符号链接与 Windows reparse points。代码解释引用快照的文件和行号。静态调用链与推断关系分开显示。

## 验证

使用真实临时 SQLite 测业务规则，仅在服务边界替换模型和 Codex。真实 DeepSeek 与 Windows 沙箱另外运行集成检查，未通过不得以模拟测试宣称通过。原生沙箱不提供容器级 CPU/内存隔离。
