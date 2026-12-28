import contextlib
import io
import unittest
from pathlib import Path

from mycodex.main import approve_all, build_instructions, parse_args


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
        workspace = Path.cwd().resolve()
        res = build_instructions(workspace, {}, shell_enabled=False)
        self.assertIn("disabled", res)
        self.assertNotIn(
            "disabled", build_instructions(Path("/tmp"), [], shell_enabled=True)
        )
