import openai
from typing import cast

from openai import OpenAI

from ..models import (
    ModelOutputItem,
    ModelResponse,
    ResponseItem,
    ToolSpec,
)
from .base import ModelClient, ModelError


class DeepSeekModelClient(ModelClient):
    def __init__(
        self,
        api_key: str,
        max_output_tokens: int = 16_384,
        model: str = "deepseek-v4-flash",
    ):
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://api.deepseek.com",
        )
        self.model = model
        self.max_output_tokens = max_output_tokens

    def generate(
        self,
        history: list[ResponseItem],
        tool_space: list[ToolSpec],
        instructions: str,
    ) -> ModelResponse:
        try:
            response = self.client.responses.create(
                model=self.model,
                input=history,
                tools=tool_space,
                reasoning={"effort": "none"},
                max_output_tokens=self.max_output_tokens,
                instructions=instructions,
            )
        except openai.APIError as error:
            raise ModelError(f"Model request failed: {error}") from error

        if response.status == "failed":
            message = response.error.message if response.error else "Unknown error"
            raise ModelError(f"Model Request Failed: {message}")

        incomplete_reason = None
        if response.status == "incomplete":
            details = response.incomplete_details
            incomplete_reason = (details.reason if details else None) or "unknown"

        output = [item.model_dump(exclude_none=True) for item in response.output]

        return ModelResponse(
            output=cast(list[ModelOutputItem], output),
            incomplete_reason=incomplete_reason,
        )
