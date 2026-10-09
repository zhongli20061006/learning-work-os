"""A small deterministic tool runner for learning agent boundaries.

This example does not call a language model. A real model can propose the same
structured actions; the runner still validates and dispatches them explicitly.
"""
from collections.abc import Callable
from dataclasses import dataclass
from numbers import Real


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    function: Callable[[Real, Real], Real]

    def invoke(self, arguments: dict):
        if set(arguments) != {"a", "b"}:
            raise ValueError("参数必须包含 a 和 b")
        if any(isinstance(value, bool) or not isinstance(value, Real) for value in arguments.values()):
            raise ValueError("参数必须是数字")
        return self.function(arguments["a"], arguments["b"])


class Agent:
    def __init__(self):
        self.tools = {"add": Tool("add", "将两个数字相加", lambda a, b: a + b)}

    def run(self, action: dict):
        if not isinstance(action, dict) or not isinstance(action.get("arguments"), dict):
            raise ValueError("操作必须包含工具名和参数对象")
        tool = self.tools.get(action.get("tool"))
        if tool is None:
            raise ValueError("未知工具")
        return tool.invoke(action["arguments"])


if __name__ == "__main__":
    print(Agent().run({"tool": "add", "arguments": {"a": 2, "b": 3}}))
