import unittest


class AgentTests(unittest.TestCase):
    def load_agent(self):
        try:
            from agent import Agent
        except ImportError:
            self.fail("Agent 尚未实现")
        return Agent()

    def test_add_tool_produces_numeric_result(self):
        agent = self.load_agent()
        self.assertEqual(agent.run({"tool": "add", "arguments": {"a": 2, "b": 3}}), 5)

    def test_unknown_tool_is_rejected(self):
        agent = self.load_agent()
        with self.assertRaisesRegex(ValueError, "未知工具"):
            agent.run({"tool": "unsafe", "arguments": {}})

    def test_arguments_are_required(self):
        agent = self.load_agent()
        with self.assertRaises(ValueError):
            agent.run({"tool": "add", "arguments": {"a": 1}})


if __name__ == "__main__":
    unittest.main()
