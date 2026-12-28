import sys
import unittest
import contextlib
import io
import tempfile

from pathlib import Path
from mycodex.main import parse_args
from mycodex.main import build_instructions, approve_all


class CliTests(unittest.TestCase):
    def test_yes(self) -> None: 
        args1 = parse_args(["run", "--yes", "hi"])
        self.assertEqual(args1.yes, True)
        args2 = parse_args(["run", "hi"])
        self.assertEqual(args2.yes, False)
        
    def test_approveall(self) -> None: 
        self.assertEqual(approve_all("ls"), True)
        self.assertIn("ls", stderr.getvalue())
        
    def test_build_instruction(self) -> None: 
        workspace = Path.cwd().resolve()
        res = build_instructions(workspace, {}, shell_enabled = False)
        self.assertIn("disabled", res)
    