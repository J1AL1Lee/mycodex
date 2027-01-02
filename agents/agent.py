import time
from dataclasses import asdict, dataclass

from ..events import EventLogger, NullLogger
from ..llm.base import ModelClient
from ..llm.pricing import Pricing, estimate_cost
from ..models import (
    ExecutionContext,
    InputText,
    ModelResponse,
    OutputText,
    ResponseItem,
    UserMessage,
)
from ..tools.registry import ToolRegistry


@dataclass
class TaskStats:
    """Totals for one task, summed over all model calls."""

    turns: int = 0
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cost_usd: float | None = None


def elapsed_ms(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


class IncompleteResponse(RuntimeError):
    """The model's output was cut off before it finished."""


class MaxTurnExceeded(RuntimeError):
    """The model kept calling tools without giving a final answer."""


class Agent:
    def __init__(
        self,
        model_client: ModelClient,
        tool_registry: ToolRegistry,
        context: ExecutionContext,
        max_turn: int = 50,
        instructions: str = "",
        logger: EventLogger | None = None,
        pricing: Pricing | None = None,
        tracer: EventLogger | None = None,
    ):
        self.model_client = model_client
        self.tool_registry = tool_registry
        self.context = context
        self.max_turn = max_turn
        self.history: list[ResponseItem] = []
        self.instructions = instructions
        self.logger = logger or NullLogger()
        self.pricing = pricing
        # `logger` records sizes only. `tracer` records full content, for debugging.
        self.tracer = tracer or NullLogger()

    def run(self, user_message: InputText) -> OutputText:
        self.stats = TaskStats()
        start = time.perf_counter()
        self.logger.log("task_started", prompt_chars=len(user_message["text"]))
        self.tracer.log(
            "task_started",
            prompt=user_message["text"],
            instructions=self.instructions,
        )

        try:
            result = self._run_turns(user_message)
        except Exception as error:
            self.logger.log(
                "task_finished",
                status="error",
                error_type=type(error).__name__,
                error=str(error),
                duration_ms=elapsed_ms(start),
                **asdict(self.stats),
            )
            raise

        self.logger.log(
            "task_finished",
            status="ok",
            duration_ms=elapsed_ms(start),
            **asdict(self.stats),
        )
        return result

    def _run_turns(self, user_message: InputText) -> OutputText:
        self.history.append(
            UserMessage(type="message", role="user", content=[user_message])
        )
        turn_count = 0
        while turn_count < self.max_turn:
            start = time.perf_counter()
            model_response: ModelResponse = self.model_client.generate(
                self.history,
                self.tool_registry.specs(),
                self.instructions,
            )
            self._log_model_call(turn_count + 1, elapsed_ms(start), model_response)
            # Before the truncation check, so a cut-off output is traced too.
            self.tracer.log(
                "model_output", turn=turn_count + 1, output=model_response.output
            )
            final_text: OutputText | None = None
            called_a_tool = False

            if model_response.incomplete_reason is not None:
                raise IncompleteResponse(
                    f"Model output was cut off:({model_response.incomplete_reason})."
                    "No toolcall from this response was executed"
                )
            for output in model_response.output:
                if output["type"] == "message":
                    self.history.append(output)
                    for content_item in output["content"]:
                        if content_item["type"] == "output_text":
                            final_text = OutputText(
                                type="output_text",
                                text=content_item["text"],
                            )

                elif output["type"] in {"function_call", "custom_tool_call"}:
                    self.history.append(output)
                    start = time.perf_counter()
                    tool_output = self.tool_registry.execute(output, self.context)
                    self.history.append(tool_output)
                    self.logger.log(
                        "tool_call",
                        turn=turn_count + 1,
                        name=output["name"],
                        call_id=output["call_id"],
                        duration_ms=elapsed_ms(start),
                        output_chars=len(str(tool_output["output"])),
                    )
                    self.tracer.log(
                        "tool_result",
                        turn=turn_count + 1,
                        name=output["name"],
                        call_id=output["call_id"],
                        output=tool_output["output"],
                    )

                    called_a_tool = True
            turn_count += 1
            if called_a_tool:
                continue

            if final_text is not None:
                return final_text

            raise RuntimeError("Model response contained neither a tool call nor text.")
        raise MaxTurnExceeded(
            f"Stopped after {self.max_turn} model calls without a final answer."
        )

    def _log_model_call(
        self, turn: int, duration_ms: int, response: ModelResponse
    ) -> None:
        self.stats.turns = turn
        usage = response.usage
        cost = None
        if usage is not None:
            self.stats.input_tokens += usage.input_tokens
            self.stats.cached_input_tokens += usage.cached_input_tokens
            self.stats.output_tokens += usage.output_tokens
            self.stats.reasoning_tokens += usage.reasoning_tokens

            if self.pricing is not None:
                cost = estimate_cost(usage, self.pricing)
                self.stats.cost_usd = (self.stats.cost_usd or 0) + cost

        self.logger.log(
            "model_call",
            turn=turn,
            duration_ms=duration_ms,
            incomplete_reason=response.incomplete_reason,
            cost_usd=cost,
            **(asdict(usage) if usage else {}),
        )
