import json
import tempfile
import unittest
from pathlib import Path

from mycodex.events import JsonlLogger, NullLogger
from mycodex.main import open_logger


class OpenLoggerTests(unittest.TestCase):
    def setUp(self) -> None:
        # A fresh folder for each test, deleted afterwards with everything in it.
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "run.jsonl"

    def tearDown(self) -> None:
        self.directory.cleanup()

    def read_events(self) -> list[dict]:
        lines = self.path.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    def test_no_path_gives_a_null_logger(self) -> None:
        with open_logger(None) as logger:
            self.assertIsInstance(logger, NullLogger)

    def test_path_gives_a_logger_that_writes_json_lines(self) -> None:
        with open_logger(str(self.path)) as logger:
            self.assertIsInstance(logger, JsonlLogger)
            logger.log("task_started")
            logger.log("task_finished", status="ok")

        events = self.read_events()

        self.assertEqual(
            [event["event"] for event in events], ["task_started", "task_finished"]
        )

    def test_file_is_closed_after_the_with_block(self) -> None:
        with open_logger(str(self.path)) as logger:
            pass

        self.assertTrue(logger.stream.closed)

    def test_file_is_closed_even_when_the_program_exits(self) -> None:
        # main() calls sys.exit() inside the with block. SystemExit is an
        # exception, so the with block still closes the file on the way out.
        with self.assertRaises(SystemExit), open_logger(str(self.path)) as logger:
            logger.log("run_finished", exit_code=0)
            raise SystemExit(0)

        self.assertTrue(logger.stream.closed)
        self.assertEqual(len(self.read_events()), 1)

    def test_a_second_run_appends_instead_of_overwriting(self) -> None:
        with open_logger(str(self.path)) as logger:
            logger.log("task_started")
            logger.log("task_finished")
        with open_logger(str(self.path)) as logger:
            logger.log("task_started")

        self.assertEqual(len(self.read_events()), 3)


if __name__ == "__main__":
    unittest.main()
