import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from mycodex.agents.agent import Agent
from mycodex.llm.tests.fake import FakeModelClient
from mycodex.main import run_once
from mycodex.models import ExecutionContext, ModelResponse
from mycodex.tools.registry import ToolRegistry


class RunOnceTests(unittest.TestCase):
    def test_success_prints_answer_and_returns_0(self) -> None:
        registry = ToolRegistry()
        truncated = ModelResponse(
            output = [
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [
                        {
                            "type": "output_text",
                            "text": "done.",
                        }
                    ],
                }
                
            ]
        )
        model = FakeModelClient(responses=[truncated])
        root = Path(tempfile.gettempdir())
        agent = Agent(
            model_client=model,
            tool_registry=registry,
            context=ExecutionContext(workspace_root=root, cwd=root),
            instructions="Hi",
        )

        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = run_once(agent, "do it")

        self.assertEqual(code, 0)
        self.assertIn("done", stdout.getvalue())
        self.assertEqual(stderr.getvalue(), "")
        

    def test_failure_prints_error_and_returns_1(self) -> None:
        registry = ToolRegistry()
        truncated = ModelResponse(
            output = [],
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

        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = run_once(agent, "do it")
        
        self.assertEqual(code, 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("cut off", stderr.getvalue())

