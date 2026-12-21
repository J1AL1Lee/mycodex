import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mycodex.llm.deepseek import DeepSeekModelClient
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
            instructions="Hi",
        )

        with self.assertRaises(IncompleteResponse):
            agent.run({"type": "input_text", "text": "go"})

        self.assertEqual(calls, [])
        
        self.assertEqual(len(agent.history), 1)
        
        self.assertEqual(model.last_instructions, "Hi")
        
    # 写在 IncompleteTests 类里面
    def test_deepseek_reports_truncation(self) -> None:
        client = DeepSeekModelClient(api_key="test", max_output_tokens=123)

        fake_response = SimpleNamespace(
            output=[],
            status = "incomplete",
            incomplete_details = SimpleNamespace(reason="max_output_tokens"),
        )

        with patch.object(
            client.client.responses, "create", return_value=fake_response
        ) as create:
            response = client.generate([], [], "Hi")

        self.assertEqual(response.incomplete_reason, "max_output_tokens")
        self.assertEqual(create.call_args.kwargs["max_output_tokens"], 123)
        
        self.assertEqual(create.call_args.kwargs["instructions"], "Hi")

        
        


