import os
import argparse
import sys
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
            args = parse_args(["run"])