import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from mycodex.agents.agent import Agent
from mycodex.events import EventLogger, ListLogger
from mycodex.llm.base import ModelClient, ModelError
from mycodex.llm.tests.fake import FakeModelClient
from mycodex.main import ExitCode, run_once
from mycodex.models import ExecutionContext, ModelResponse, ResponseItem, ToolSpec
from mycodex.tools.registry import ToolRegistry


class RaisingModelClient(ModelClient):
    """A model client that fails with the given error on every call."""

    def __init__(self, error: Exception):
        self.error = error

    def generate(
        self,
        history: list[ResponseItem],
        tool_space: list[ToolSpec],
        instructions: str,
    ) -> ModelResponse:
        raise self.error


def make_agent(
    model_client: ModelClient,
    max_turn: int = 50,
    logger: EventLogger | None = None,
) -> Agent:
    root = Path(tempfile.gettempdir())
    return Agent(
        model_client=model_client,
        tool_registry=ToolRegistry(),
        context=ExecutionContext(workspace_root=root, cwd=root),
        max_turn=max_turn,
        logger=logger,
    )


def run_and_capture(agent: Agent) -> tuple[ExitCode, str, str]:
    """Run one task and return (exit code, stdout, stderr)."""
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = run_once(agent, "do it")
    return code, stdout.getvalue(), stderr.getvalue()


class RunOnceTests(unittest.TestCase):
    def test_success_prints_answer_and_returns_ok(self) -> None:
        answer = ModelResponse(
            output=[
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "done."}],
                }
            ]
        )
        agent = make_agent(FakeModelClient(responses=[answer]))

        code, stdout, stderr = run_and_capture(agent)

        self.assertEqual(code, ExitCode.OK)
        self.assertIn("done", stdout)
        self.assertEqual(stderr, "")

    def test_truncated_output_returns_truncated(self) -> None:
        truncated = ModelResponse(output=[], incomplete_reason="max_output_tokens")
        agent = make_agent(FakeModelClient(responses=[truncated]))

        code, stdout, stderr = run_and_capture(agent)

        self.assertEqual(code, ExitCode.TRUNCATED)
        self.assertEqual(stdout, "")
        self.assertIn("cut off", stderr)

    def test_too_many_turns_returns_max_turns(self) -> None:
        # The model keeps calling a tool and never gives a final answer.
        tool_call = ModelResponse(
            output=[
                {
                    "type": "function_call",
                    "call_id": "call_1",
                    "name": "echo",
                    "arguments": "{}",
                }
            ]
        )
        agent = make_agent(FakeModelClient(responses=[tool_call] * 5), max_turn=2)

        code, stdout, stderr = run_and_capture(agent)

        self.assertEqual(code, ExitCode.MAX_TURNS)
        self.assertEqual(stdout, "")
        self.assertIn("2 model calls", stderr)

    def test_model_error_returns_model_api(self) -> None:
        agent = make_agent(RaisingModelClient(ModelError("connection refused")))

        code, stdout, stderr = run_and_capture(agent)

        self.assertEqual(code, ExitCode.MODEL_API)
        self.assertEqual(stdout, "")
        self.assertIn("connection refused", stderr)

    def test_unexpected_error_returns_error(self) -> None:
        agent = make_agent(RaisingModelClient(ValueError("something odd")))

        code, stdout, stderr = run_and_capture(agent)

        self.assertEqual(code, ExitCode.ERROR)
        self.assertEqual(stdout, "")
        self.assertIn("something odd", stderr)

    def test_run_finished_is_the_last_event(self) -> None:
        logger = ListLogger()
        truncated = ModelResponse(output=[], incomplete_reason="max_output_tokens")
        agent = make_agent(FakeModelClient(responses=[truncated]), logger=logger)

        run_and_capture(agent)

        self.assertEqual(
            logger.events[-1],
            {"event": "run_finished", "exit_code": 5, "exit_name": "TRUNCATED"},
        )

    def test_exit_codes_keep_their_numbers(self) -> None:
        # Scripts depend on these numbers, so changing one is a breaking change.
        self.assertEqual(
            {code.name: code.value for code in ExitCode},
            {
                "OK": 0,
                "ERROR": 1,
                "USAGE": 2,
                "CONFIG": 3,
                "MODEL_API": 4,
                "TRUNCATED": 5,
                "MAX_TURNS": 6,
            },
        )


if __name__ == "__main__":
    unittest.main()
