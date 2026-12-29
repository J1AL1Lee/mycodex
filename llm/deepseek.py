from typing import cast

import openai
from openai import OpenAI

from ..models import (
    ModelOutputItem,
    ModelResponse,
    ResponseItem,
    ToolSpec,
    Usage,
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
        
        usage = None
        if response.usage is not None:
            cached_tokens = 0
            reasoning_tokens = 0
            if response.usage.input_tokens_details is not None:
                cached_tokens = response.usage.input_tokens_details.cached_tokens
                reasoning_tokens = response.usage.output_tokens_details.reasoning_tokens
            usage = Usage(response.usage.input_tokens, 
                          cached_tokens,
                          response.usage.output_tokens,
                          reasoning_tokens
                        )

        return ModelResponse(
            output=cast(list[ModelOutputItem], output),
            incomplete_reason=incomplete_reason,
            usage=usage,
        )
