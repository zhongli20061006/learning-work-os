# Python 工具型 Agent 阅读示例

这是一个完整的本地工具执行示例，不调用模型。它将模型可能提出的 action 与实际函数执行分开，便于理解参数校验、工具白名单和执行结果。

阅读顺序：Tool 数据结构 → Tool.invoke 参数校验 → Agent.tools 注册 → Agent.run 调用 → test_agent.py 验证。

运行 `python -m unittest -v` 验证示例，运行 `python agent.py` 输出加法结果。

建议实践方案：为 Agent 增加 multiply 工具，保留参数校验，为乘法写测试。验收标准：2 × 3 返回 6、无效参数仍被拒绝、全部 unittest 测试通过。

可以在 Learning OS 的 Explore 导入本目录，阅读代码并标注，再将上述实践方案转入 Work。运行和修改发生在任务副本中，用户验收后才应用到原项目。
