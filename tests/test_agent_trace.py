import json
import tempfile
import unittest
from pathlib import Path

from mycodex.agents.agent import Agent, IncompleteResponse
from mycodex.events import ListLogger
from mycodex.llm.tests.fake import FakeModelClient
from mycodex.models import ExecutionContext, ModelResponse, ToolCall
from mycodex.tools.registry import ToolRegistry

PROMPT = "fix the bug in calc.py"
INSTRUCTIONS = "You are a test agent."
PATCH = "*** Begin Patch\n*** Add File: secret.txt\n+patch content\n*** End Patch"
TOOL_OUTPUT = "tool output content"
ANSWER = "final answer content"


def echo_tool(call: ToolCall, context: ExecutionContext) -> str:
    return TOOL_OUTPUT


def make_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register("shell", {"type": "function", "name": "shell"}, echo_tool)
    registry.register(
        "apply_patch", {"type": "custom", "name": "apply_patch"}, echo_tool
    )
    return registry


SHELL_CALL = {
    "type": "function_call",
    "call_id": "call_1",
    "name": "shell",
    "arguments": json.dumps({"command": "cat calc.py"}),
}
PATCH_CALL = {
    "type": "custom_tool_call",
    "call_id": "call_2",
    "name": "apply_patch",
    "input": PATCH,
}
ANSWER_MESSAGE = {
    "type": "message",
    "role": "assistant",
    "content": [{"type": "output_text", "text": ANSWER}],
}


class AgentTraceTests(unittest.TestCase):
    def make_agent(self, responses: list[ModelResponse]) -> Agent:
        root = Path(tempfile.gettempdir())
        self.logger = ListLogger()
        self.tracer = ListLogger()
        return Agent(
            model_client=FakeModelClient(responses=responses),
            tool_registry=make_registry(),
            context=ExecutionContext(workspace_root=root, cwd=root),
            instructions=INSTRUCTIONS,
            logger=self.logger,
            tracer=self.tracer,
        )

    def run_agent(self, responses: list[ModelResponse]) -> list[dict]:
        """Run one task and return the trace events."""
        self.make_agent(responses).run({"type": "input_text", "text": PROMPT})
        return self.tracer.events

    def run_full_task(self) -> list[dict]:
        """A shell call, then a patch, then the final answer."""
        return self.run_agent(
            [
                ModelResponse(output=[SHELL_CALL]),
                ModelResponse(output=[PATCH_CALL]),
                ModelResponse(output=[ANSWER_MESSAGE]),
            ]
        )

    def test_events_come_in_order(self) -> None:
        events = self.run_full_task()

        self.assertEqual(
            [event["event"] for event in events],
            [
                "task_started",
                "model_output",
                "tool_result",
                "model_output",
                "tool_result",
                "model_output",
            ],
        )

    def test_task_started_records_prompt_and_instructions(self) -> None:
        events = self.run_full_task()

        self.assertEqual(events[0]["prompt"], PROMPT)
        self.assertEqual(events[0]["instructions"], INSTRUCTIONS)

    def test_model_output_records_function_call_arguments(self) -> None:
        events = self.run_full_task()

        self.assertEqual(events[1]["turn"], 1)
        self.assertEqual(events[1]["output"], [SHELL_CALL])

    def test_model_output_records_patch_text(self) -> None:
        events = self.run_full_task()

        self.assertEqual(events[3]["turn"], 2)
        self.assertEqual(events[3]["output"], [PATCH_CALL])

    def test_tool_result_records_full_output(self) -> None:
        events = self.run_full_task()
        shell_result, patch_result = events[2], events[4]

        self.assertEqual(shell_result["turn"], 1)
        self.assertEqual(shell_result["name"], "shell")
        self.assertEqual(shell_result["call_id"], "call_1")
        self.assertEqual(shell_result["output"], TOOL_OUTPUT)
        self.assertEqual(patch_result["turn"], 2)
        self.assertEqual(patch_result["call_id"], "call_2")

    def test_final_answer_is_traced(self) -> None:
        events = self.run_full_task()

        self.assertEqual(events[-1]["turn"], 3)
        self.assertEqual(events[-1]["output"], [ANSWER_MESSAGE])

    def test_truncated_output_is_traced_before_the_error(self) -> None:
        agent = self.make_agent(
            [ModelResponse(output=[PATCH_CALL], incomplete_reason="max_output_tokens")]
        )

        with self.assertRaises(IncompleteResponse):
            agent.run({"type": "input_text", "text": PROMPT})

        model_outputs = [e for e in self.tracer.events if e["event"] == "model_output"]
        self.assertEqual(model_outputs[0]["output"], [PATCH_CALL])
        # The patch from a cut-off response is never run.
        self.assertNotIn("tool_result", [e["event"] for e in self.tracer.events])

    def test_event_log_has_no_content(self) -> None:
        # The README promises that --log-file records sizes, not content.
        self.run_full_task()
        log_text = json.dumps(self.logger.events)

        for content in [
            PROMPT,
            INSTRUCTIONS,
            PATCH,
            "cat calc.py",
            TOOL_OUTPUT,
            ANSWER,
        ]:
            self.assertNotIn(content, log_text)
