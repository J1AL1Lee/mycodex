import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx2
import openai

from mycodex.llm.base import ModelError
from mycodex.llm.deepseek import DeepSeekModelClient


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
