import contextlib
import io
import unittest
from pathlib import Path

from mycodex.main import (
    approve_all,
    approve_read_only,
    build_instructions,
    confirm_command,
    parse_args,
    shell_policy,
)


class CliTests(unittest.TestCase):
    def test_yes(self) -> None:
        args1 = parse_args(["run", "--yes", "hi"])
        self.assertEqual(args1.yes, True)
        args2 = parse_args(["run", "hi"])
        self.assertEqual(args2.yes, False)

    def test_approveall(self) -> None:
        stderr = io.StringIO()

        with contextlib.redirect_stderr(stderr):
            result = approve_all("ls")

        self.assertTrue(result)
        self.assertIn("ls", stderr.getvalue())

    def test_build_instruction(self) -> None:
        read_only = build_instructions(Path("/tmp"), [], shell_mode="read_only")
        full = build_instructions(Path("/tmp"), [], shell_mode="full")

        self.assertIn("read-only shell", read_only)
        self.assertIn("could not run the tests", read_only)
        self.assertNotIn("read-only shell", full)

    def approve_quietly(self, command: str) -> tuple[bool, str]:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            result = approve_read_only(command)
        return result, stderr.getvalue()

    def test_approve_read_only_runs_read_commands(self) -> None:
        result, stderr = self.approve_quietly("cat README.md")

        self.assertTrue(result)
        self.assertEqual(stderr, "Command: cat README.md\n")

    def test_approve_read_only_denies_other_commands(self) -> None:
        result, stderr = self.approve_quietly("pytest")

        self.assertFalse(result)
        self.assertEqual(stderr, "Denied: pytest\n")


class ShellPolicyTests(unittest.TestCase):
    def test_interactive_mode_asks_the_user(self) -> None:
        self.assertEqual(shell_policy(parse_args([])), (confirm_command, "full"))

    def test_run_with_yes_approves_everything(self) -> None:
        args = parse_args(["run", "--yes", "hi"])
        self.assertEqual(shell_policy(args), (approve_all, "full"))

    def test_run_without_yes_approves_only_read_commands(self) -> None:
        args = parse_args(["run", "hi"])
        self.assertEqual(shell_policy(args), (approve_read_only, "read_only"))
