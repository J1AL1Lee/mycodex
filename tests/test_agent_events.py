import tempfile
import unittest
from pathlib import Path

from mycodex.agents.agent import Agent, IncompleteResponse
from mycodex.events import ListLogger
from mycodex.llm.pricing import Pricing
from mycodex.llm.tests.fake import FakeModelClient
from mycodex.models import ExecutionContext, ModelResponse, ToolCall, Usage
from mycodex.tools.registry import ToolRegistry

# Simple prices, so expected costs are easy to work out by hand.
TEST_PRICING = Pricing(
    cache_miss_input_per_million=1.0,
    cache_hit_input_per_million=0.5,
    output_per_million=2.0,
)

# Turn 1: cost = (60 x 1.0 + 40 x 0.5 + 20 x 2.0) / 1,000,000 = 0.00012
USAGE_1 = Usage(
    input_tokens=100, cached_input_tokens=40, output_tokens=20, reasoning_tokens=5
)
# Turn 2: cost = (100 x 1.0 + 200 x 0.5 + 50 x 2.0) / 1,000,000 = 0.0003
USAGE_2 = Usage(
    input_tokens=300, cached_input_tokens=200, output_tokens=50, reasoning_tokens=0
)


def echo_tool(call: ToolCall, context: ExecutionContext) -> str:
    return "ran"


def tool_call_response(usage: Usage | None = None) -> ModelResponse:
    return ModelResponse(
        output=[
            {
                "type": "function_call",
                "call_id": "call_1",
                "name": "echo",
                "arguments": "{}",
            }
        ],
        usage=usage,
    )


def answer_response(usage: Usage | None = None) -> ModelResponse:
    return ModelResponse(
        output=[
            {
                "type": "message",
                "role": "assistant",
                "content": [{"type": "output_text", "text": "done"}],
            }
        ],
        usage=usage,
    )


class AgentEventTests(unittest.TestCase):
    def run_agent(
        self,
        responses: list[ModelResponse],
        pricing: Pricing | None = None,
        prompt: str = "do it",
    ) -> list[dict]:
        """Run one task and return the events it logged."""
        registry = ToolRegistry()
        registry.register("echo", {"type": "function", "name": "echo"}, echo_tool)
        root = Path(tempfile.gettempdir())
        self.logger = ListLogger()
        agent = Agent(
            model_client=FakeModelClient(responses=responses),
            tool_registry=registry,
            context=ExecutionContext(workspace_root=root, cwd=root),
            logger=self.logger,
            pricing=pricing,
        )
        agent.run({"type": "input_text", "text": prompt})
        return self.logger.events

    def names(self, events: list[dict]) -> list[str]:
        return [event["event"] for event in events]

    def test_events_come_in_order(self) -> None:
        events = self.run_agent([tool_call_response(), answer_response()])

        self.assertEqual(
            self.names(events),
            [
                "task_started",
                "model_call",
                "tool_call",
                "model_call",
                "task_finished",
            ],
        )

    def test_task_started_records_prompt_length(self) -> None:
        events = self.run_agent([answer_response()], prompt="hello")

        self.assertEqual(events[0]["prompt_chars"], 5)

    def test_tool_call_records_name_turn_and_output_size(self) -> None:
        events = self.run_agent([tool_call_response(), answer_response()])
        tool_call = events[2]

        self.assertEqual(tool_call["name"], "echo")
        self.assertEqual(tool_call["call_id"], "call_1")
        self.assertEqual(tool_call["turn"], 1)
        self.assertEqual(tool_call["output_chars"], len("ran"))

    def test_durations_are_whole_milliseconds(self) -> None:
        events = self.run_agent([tool_call_response(), answer_response()])

        for event in events:
            if "duration_ms" in event:
                self.assertIsInstance(event["duration_ms"], int)
                self.assertGreaterEqual(event["duration_ms"], 0)

    def test_model_calls_record_usage_and_cost(self) -> None:
        events = self.run_agent(
            [tool_call_response(USAGE_1), answer_response(USAGE_2)],
            pricing=TEST_PRICING,
        )
        first_call, second_call = events[1], events[3]

        self.assertEqual(first_call["turn"], 1)
        self.assertEqual(first_call["input_tokens"], 100)
        self.assertEqual(first_call["cached_input_tokens"], 40)
        self.assertAlmostEqual(first_call["cost_usd"], 0.00012)
        self.assertEqual(second_call["turn"], 2)
        self.assertAlmostEqual(second_call["cost_usd"], 0.0003)

    def test_task_finished_sums_all_turns(self) -> None:
        events = self.run_agent(
            [tool_call_response(USAGE_1), answer_response(USAGE_2)],
            pricing=TEST_PRICING,
        )
        finished = events[-1]

        self.assertEqual(finished["status"], "ok")
        self.assertEqual(finished["turns"], 2)
        self.assertEqual(finished["input_tokens"], 400)
        self.assertEqual(finished["cached_input_tokens"], 240)
        self.assertEqual(finished["output_tokens"], 70)
        self.assertEqual(finished["reasoning_tokens"], 5)
        self.assertAlmostEqual(finished["cost_usd"], 0.00042)

    def test_cost_is_none_without_pricing(self) -> None:
        # "No price known" is not the same as "free", so it must not be 0.
        events = self.run_agent([answer_response(USAGE_1)])

        self.assertIsNone(events[1]["cost_usd"])
        self.assertIsNone(events[-1]["cost_usd"])

    def test_missing_usage_still_logs_the_call(self) -> None:
        events = self.run_agent([answer_response(usage=None)], pricing=TEST_PRICING)

        self.assertNotIn("input_tokens", events[1])
        self.assertIsNone(events[1]["cost_usd"])
        self.assertEqual(events[-1]["input_tokens"], 0)

    def test_truncated_task_is_logged_as_error_and_still_raises(self) -> None:
        truncated = ModelResponse(
            output=[], incomplete_reason="max_output_tokens", usage=USAGE_1
        )

        # The exception must still reach the caller, so run_once can pick the exit code.
        with self.assertRaises(IncompleteResponse):
            self.run_agent([truncated], pricing=TEST_PRICING)
        events = self.logger.events

        self.assertEqual(
            self.names(events), ["task_started", "model_call", "task_finished"]
        )
        # The truncated call used tokens too, so it is logged and counted.
        self.assertEqual(events[1]["incomplete_reason"], "max_output_tokens")
        self.assertEqual(events[-1]["status"], "error")
        self.assertEqual(events[-1]["error_type"], "IncompleteResponse")
        self.assertEqual(events[-1]["input_tokens"], 100)


if __name__ == "__main__":
    unittest.main()
