import unittest

from mycodex.main import parse_args


class CliTests(unittest.TestCase):
    def test_no_command_means_interactive(self) -> None:
        args1 = parse_args([])

        self.assertEqual(args1.command, None)
        self.assertEqual(args1.max_turns, 50)

    def test_run_reads_prompt(self) -> None:
        args2 = parse_args(["run", "hi"])
        self.assertEqual(args2.command, "run")
        self.assertEqual(args2.prompt, "hi")

    def test_option_after_run(self) -> None:
        args3 = parse_args(["run", "--max-turns", "3", "hi"])
        self.assertEqual(args3.max_turns, 3)

    def test_option_before_run_is_kept(self) -> None:
        args4 = parse_args(["--max-turns", "3", "run", "hi"])
        self.assertEqual(args4.max_turns, 3)

    def test_run_requires_prompt(self) -> None:
        with self.assertRaises(SystemExit):
            parse_args(["run"])

    def test_log_file_is_off_by_default(self) -> None:
        self.assertIsNone(parse_args([]).log_file)
        self.assertIsNone(parse_args(["run", "hi"]).log_file)

    def test_log_file_after_run(self) -> None:
        args = parse_args(["run", "--log-file", "run.jsonl", "hi"])
        self.assertEqual(args.log_file, "run.jsonl")

    def test_log_file_before_run_is_kept(self) -> None:
        # Same trap as --max-turns: the run subparser must not overwrite it.
        args = parse_args(["--log-file", "run.jsonl", "run", "hi"])
        self.assertEqual(args.log_file, "run.jsonl")

    def test_trace_file_is_off_by_default(self) -> None:
        self.assertIsNone(parse_args([]).trace_file)
        self.assertIsNone(parse_args(["run", "hi"]).trace_file)

    def test_trace_file_after_run(self) -> None:
        args = parse_args(["run", "--trace-file", "trace.jsonl", "hi"])
        self.assertEqual(args.trace_file, "trace.jsonl")

    def test_trace_file_before_run_is_kept(self) -> None:
        args = parse_args(["--trace-file", "trace.jsonl", "run", "hi"])
        self.assertEqual(args.trace_file, "trace.jsonl")
