import io
import json
import unittest
from datetime import datetime
from pathlib import Path

from mycodex.events import JsonlLogger, ListLogger, NullLogger


class JsonlLoggerTests(unittest.TestCase):
    def setUp(self) -> None:
        # StringIO behaves like an open text file, but keeps the text in memory.
        self.stream = io.StringIO()
        self.logger = JsonlLogger(self.stream)

    def lines(self) -> list[str]:
        return self.stream.getvalue().splitlines()

    def test_each_event_is_one_line(self) -> None:
        self.logger.log("task_started", prompt_chars=12)
        self.logger.log("task_finished", status="ok")

        self.assertEqual(len(self.lines()), 2)

    def test_each_line_is_json_with_event_and_fields(self) -> None:
        self.logger.log("tool_call", name="shell", duration_ms=412)

        record = json.loads(self.lines()[0])

        self.assertEqual(record["event"], "tool_call")
        self.assertEqual(record["name"], "shell")
        self.assertEqual(record["duration_ms"], 412)

    def test_timestamp_is_utc_iso_format(self) -> None:
        self.logger.log("task_started")

        record = json.loads(self.lines()[0])
        ts = datetime.fromisoformat(record["ts"])

        self.assertEqual(ts.utcoffset().total_seconds(), 0)

    def test_values_json_does_not_know_are_written_as_text(self) -> None:
        # A logging problem must never crash the agent.
        self.logger.log("task_started", cwd=Path("/tmp"))

        record = json.loads(self.lines()[0])

        self.assertEqual(record["cwd"], "/tmp")


class ListLoggerTests(unittest.TestCase):
    def test_keeps_each_event_as_a_dict(self) -> None:
        logger = ListLogger()

        logger.log("model_call", turn=1)
        logger.log("tool_call", name="shell")

        self.assertEqual(
            logger.events,
            [
                {"event": "model_call", "turn": 1},
                {"event": "tool_call", "name": "shell"},
            ],
        )


class NullLoggerTests(unittest.TestCase):
    def test_accepts_any_event_without_error(self) -> None:
        NullLogger().log("anything", cwd=Path("/tmp"), turn=1)


if __name__ == "__main__":
    unittest.main()
