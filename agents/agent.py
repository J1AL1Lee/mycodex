from ..llm.base import ModelClient
from ..models import (
    ExecutionContext,
    InputText,
    ModelResponse,
    OutputText,
    ResponseItem,
    UserMessage,
)
from ..tools.registry import ToolRegistry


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
    ):
        self.model_client = model_client
        self.tool_registry = tool_registry
        self.context = context
        self.max_turn = max_turn
        self.history: list[ResponseItem] = []
        self.instructions = instructions

    def run(self, user_message: InputText) -> OutputText:
        self.history.append(
            UserMessage(type="message", role="user", content=[user_message])
        )
        turn_count = 0
        while turn_count < self.max_turn:
            model_response: ModelResponse = self.model_client.generate(
                self.history,
                self.tool_registry.specs(),
                self.instructions,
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
                    self.history.append(
                        self.tool_registry.execute(output, self.context)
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
