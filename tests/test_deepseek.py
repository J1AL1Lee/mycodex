import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx2
import openai

from mycodex.llm.base import ModelError
from mycodex.llm.deepseek import DeepSeekModelClient
from mycodex.models import ModelResponse, Usage


def completed_response(usage: object) -> SimpleNamespace:
    """A fake API response that finished normally, with the given usage."""
    return SimpleNamespace(
        status="completed",
        incomplete_details=None,
        output=[],
        usage=usage,
    )


class DeepSeekUsageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = DeepSeekModelClient(api_key="test")

    def generate_with(self, fake_response: SimpleNamespace) -> ModelResponse:
        with patch.object(
            self.client.client.responses, "create", return_value=fake_response
        ):
            return self.client.generate([], [], "Hi")

    def test_usage_is_translated(self) -> None:
        api_usage = SimpleNamespace(
            input_tokens=100,
            input_tokens_details=SimpleNamespace(cached_tokens=40),
            output_tokens=20,
            output_tokens_details=SimpleNamespace(reasoning_tokens=5),
            total_tokens=120,
        )

        response = self.generate_with(completed_response(api_usage))

        self.assertEqual(
            response.usage,
            Usage(
                input_tokens=100,
                cached_input_tokens=40,
                output_tokens=20,
                reasoning_tokens=5,
            ),
        )

    def test_missing_usage_is_none(self) -> None:
        # The docs mark `usage` as nullable. The answer is still good, so no error.
        response = self.generate_with(completed_response(None))

        self.assertIsNone(response.usage)

    # The docs do not mark the *_details objects as required, and each one can be
    # missing on its own, so each case is tested with only one of them missing.
    def test_missing_input_details_keeps_reasoning_tokens(self) -> None:
        api_usage = SimpleNamespace(
            input_tokens=100,
            input_tokens_details=None,
            output_tokens=20,
            output_tokens_details=SimpleNamespace(reasoning_tokens=5),
            total_tokens=120,
        )

        response = self.generate_with(completed_response(api_usage))

        self.assertEqual(
            response.usage,
            Usage(
                input_tokens=100,
                cached_input_tokens=0,
                output_tokens=20,
                reasoning_tokens=5,
            ),
        )

    def test_missing_output_details_keeps_cached_tokens(self) -> None:
        api_usage = SimpleNamespace(
            input_tokens=100,
            input_tokens_details=SimpleNamespace(cached_tokens=40),
            output_tokens=20,
            output_tokens_details=None,
            total_tokens=120,
        )

        response = self.generate_with(completed_response(api_usage))

        self.assertEqual(
            response.usage,
            Usage(
                input_tokens=100,
                cached_input_tokens=40,
                output_tokens=20,
                reasoning_tokens=0,
            ),
        )


class DeepSeekErrorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = DeepSeekModelClient(api_key="test")

    def test_api_error_becomes_model_error(self) -> None:
        api_error = openai.APIConnectionError(
            request=httpx2.Request("POST", "https://api.deepseek.com/responses")
        )

        with (
            patch.object(self.client.client.responses, "create", side_effect=api_error),
            self.assertRaises(ModelError) as caught,
        ):
            self.client.generate([], [], "Hi")

        # `raise ... from error` keeps the original exception as __cause__.
        self.assertIs(caught.exception.__cause__, api_error)

    def test_failed_response_becomes_model_error(self) -> None:
        failed_response = SimpleNamespace(
            status="failed",
            error=SimpleNamespace(message="server exploded"),
            incomplete_details=None,
            output=[],
        )

        with (
            patch.object(
                self.client.client.responses, "create", return_value=failed_response
            ),
            self.assertRaises(ModelError) as caught,
        ):
            self.client.generate([], [], "Hi")

        self.assertIn("server exploded", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
