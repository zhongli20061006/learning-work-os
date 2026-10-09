# Learning OS 产品基线 v0.2

Learning OS 是以 AI 为核心的个人学习与工作操作系统，服务长期能力成长和真实成果交付。

核心闭环：学习 → 理解 → 探索 → 方案 → 执行 → 成果 → 新的学习。

## 原则与对象

- Project 是最高级容器，保存学习记录、文献、代码、文档、任务和实验。阶段为 learning、exploration、prototype、work、completed。
- Learning 支持分支、试错、理解与成长；Work 管理目标、版本、任务和验收。共享项目数据，切换视图不改变项目阶段、不授权执行。
- Roadmap 是版本化课程路线；Research Map 是研究探索空间。AI 发现问题和提出建议，用户确认后改变路线。
- Proposal 包含目标、背景、假设、方法、风险、验收标准，连接 Idea → Proposal → Task → Execution。
- Task 包含输入、相关文档、权限、Agent、验收标准。执行结束与用户验收分开记录。
- Memory 分个人、项目、对话、学习状态四层；重要信息先成为候选，确认后进入长期记忆，允许修改和删除。

## 完整产品版图

编程与 AI 开发学习包含知识学习、代码练习、项目阅读、项目实践，支持 Learn → Project 和 Project → Learn；提供结构分析、技术栈、模块解释、调用链和练习。

英语流程：Goal → Roadmap → Vocabulary → Reading → Listening → Speaking → Writing → Assessment。个人词库由阶段、目标和能力过滤，状态为陌生、见过、理解、阅读掌握、主动使用。

Reading Engine 统一文章、新闻、论文、教材、技术文档的标注、解释、句子分析、笔记、讨论。听力结合音频、Transcript、逐句分析、听写、总结、观点讨论，支持有题干和无题干考试；口语先提供基础语音交流、主题讨论和考试模拟。

科研流程：研究目标 → Research Map → 论文阅读 → 知识网络 → 假设 → Proposal → Work。Paper Reader 左侧 Paper Map，中间正文，右侧 Research Assistant；地图包含章节目录、主要内容、概念、阅读状态；助手提供解释、研究分析、批判模式。知识图谱节点为论文、方法、模型、数据集，关系为提出、改进、竞争、使用。

Work 模式：Assist 逐步确认；Collaborative 默认协作；Autonomous 已授权低风险自动执行。权限：L0 只读，L1 项目内修改，L2 网络与依赖安装，L3 高风险操作必须确认。

Execution Manager 可接 Codex、DeepSeek Harness、OpenHands；Model Gateway 可接 DeepSeek、OpenAI、Anthropic。产品、模型、执行器分离，集中管理 Prompt、上下文、Token、预算和成本。

首版为本地单人中文 Web 应用，默认 DeepSeek BYOK、Python 练习、Codex 执行器和原生沙箱，无 Docker 依赖。英语、完整科研、语音、知识图谱、多用户、支付、Assist、Autonomous 留在后续版本。ChatGPT 订阅不等同于模型 API 额度。

首页入口为 Learning、Work、Projects、Explore；侧边栏按项目 → 分区 → 对话组织。
