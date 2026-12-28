from abc import ABC, abstractmethod

from ..models import ModelResponse, ResponseItem, ToolSpec


class ModelClient(ABC):
    @abstractmethod
    def generate(
            self,
            history: list[ResponseItem],
            tool_space: list[ToolSpec],
            instructions: str,
    ) -> ModelResponse:
        ...

