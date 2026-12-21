import tempfile
import unittest
from pathlib import Path

from mycodex.agents.agent import Agent, IncompleteResponse
from mycodex.llm.tests.fake import FakeModelClient
from mycodex.models import ExecutionContext, ModelResponse
from mycodex.tools.registry import ToolRegistry


class IncompleteTests(unittest.TestCase):
    def test_truncated_tool_call_is_not_executed(self) -> None:
        calls = []

        def record_call(call, context) -> str:
            calls.append(call)
            return "ran"

        registry = ToolRegistry()
        registry.register("echo", {"type": "function", "name": "echo"}, record_call)
        
        truncated = ModelResponse(
            output = [
                {
                    "type": "function_call",
                    "call_id": "call_1",
                    "name": "echo",
                    "arguments": "{}",
                }
            ],
            incomplete_reason="max_output_tokens"
        )

        model = FakeModelClient(responses=[truncated])
        root = Path(tempfile.gettempdir())
        agent = Agent(
            model_client=model,
            tool_registry=registry,
            context=ExecutionContext(workspace_root=root, cwd=root),
        )

        with self.assertRaises(IncompleteResponse):
            agent.run({"type": "input_text", "text": "go"})

        self.assertEqual(calls, [])
        
        self.assertEqual(len(agent.history), 1)

