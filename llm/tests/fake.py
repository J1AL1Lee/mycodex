from ...models import ModelResponse, ResponseItem, ToolSpec
from ..base import ModelClient


class FakeModelClient(ModelClient):
    def __init__(self, responses: list[ModelResponse]):
        self.responses = responses
        self.index = 0
        self.last_instructions: str | None = None
        

    def generate(
        self,
        history: list[ResponseItem],
        tool_space: list[ToolSpec],
        instructions: str,
    ) -> ModelResponse:
        self.last_instructions = instructions
        response = self.responses[self.index]
        self.index += 1
        return response
