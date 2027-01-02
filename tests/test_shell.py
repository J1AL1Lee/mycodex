import json
import tempfile
import unittest
from pathlib import Path

from mycodex.models import ExecutionContext
from mycodex.tools.shell import execute_shell, find_file_write


class ShellToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.context = ExecutionContext(
            workspace_root=self.root,
            cwd=self.root,
            command_approval=lambda command: True,
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_shell_executes_a_command(self) -> None:
        result = execute_shell(
            {
                "type": "function_call",
                "call_id": "shell_1",
                "name": "shell",
                "arguments": json.dumps({"command": "echo hello-from-shell"}),
            },
            self.context,
        )

        self.assertIn("exit_code: 0", result)
        self.assertIn("hello-from-shell", result)

    def test_shell_rejects_unexpected_arguments(self) -> None:
        result = execute_shell(
            {
                "type": "function_call",
                "call_id": "shell_2",
                "name": "shell",
                "arguments": json.dumps({"command": "echo hello", "extra": True}),
            },
            self.context,
        )

        self.assertEqual(
            result,
            "Invalid arguments: expected only 'command'.",
        )

    def test_shell_does_not_execute_a_rejected_command(self) -> None:
        # mkdir, not a redirection: a redirection is rejected before approval.
        target = self.root / "should-not-exist"
        denied_context = ExecutionContext(
            workspace_root=self.root,
            cwd=self.root,
            command_approval=lambda command: False,
        )

        result = execute_shell(
            {
                "type": "function_call",
                "call_id": "shell_3",
                "name": "shell",
                "arguments": json.dumps({"command": "mkdir should-not-exist"}),
            },
            denied_context,
        )

        self.assertEqual(result, "Command denied by user")
        self.assertFalse(target.exists())

    def test_shell_blocks_commands_without_an_approval_handler(self) -> None:
        context_without_approval = ExecutionContext(
            workspace_root=self.root,
            cwd=self.root,
        )

        result = execute_shell(
            {
                "type": "function_call",
                "call_id": "shell_4",
                "name": "shell",
                "arguments": json.dumps({"command": "echo blocked"}),
            },
            context_without_approval,
        )

        self.assertEqual(
            result,
            "Command blocked: no approval handler is configured.",
        )


# The command the model actually sent in a real run (shortened): a Python script
# that rewrites files, then the tests.
REAL_RUN_EDIT = """cd backend && python3 - <<'EOF'
def sub(path, old, new, count=1):
    s=open(path).read()
    assert s.count(old)==count, (path, old, s.count(old))
    s=s.replace(old,new)
    open(path,'w').write(s)
sub('shop/models.py', "return self.expires_at >= timezone.now()", "x")
EOF
.venv/bin/pytest -q --tb=short 2>&1 | tail -20"""


class FindFileWriteTests(unittest.TestCase):
    def test_finds_commands_that_write_files(self) -> None:
        cases = [
            (REAL_RUN_EDIT, "open() for writing"),
            ("python3 -c \"open('f.txt', 'a').write('x')\"", "open() for writing"),
            ("python3 -c \"open('f', mode='wb')\"", "open() for writing"),
            ("python3 -c \"Path('f').open('w')\"", "open() for writing"),
            ("python3 -c \"Path('f').write_text('x')\"", "write_text/write_bytes"),
            ("sed -i 's/a/b/' f.txt", "sed -i"),
            ("sed -i '' 's/a/b/' f.txt", "sed -i"),
            ("sed -E -i 's/a/b/' f.txt", "sed -i"),
            ("perl -pi -e 's/a/b/' f.txt", "perl -i"),
            ("echo hi | tee f.txt", "tee"),
            ("echo hi > f.txt", "redirection to a file"),
            ("echo hi >> f.txt", "redirection to a file"),
            ("cat > f.txt <<'EOF'\nhi\nEOF", "redirection to a file"),
            ("pytest 2>&1 > out.txt", "redirection to a file"),
        ]
        for command, reason in cases:
            with self.subTest(command=command):
                self.assertEqual(find_file_write(command), reason)

    def test_allows_commands_that_only_read(self) -> None:
        # The first four are commands the model ran in a real task.
        commands = [
            "cat README.md",
            "sed -n 700,720p shop/tests.py",
            "cd backend && .venv/bin/pytest -q --tb=short 2>&1 | tail -60",
            "git status; git branch; ls shop; wc -l shop/*.py",
            "sed -n '/class TestCoupons/,/class TestCreateOrder/p' shop/tests.py",
            'grep -n "a > b" f.txt',
            "grep -n 'open(p, \"w\")' f.txt",
            "ls missing 2>/dev/null",
            "make > /dev/null",
            "echo error >&2",
            "python3 -c \"print(open('f.txt').read())\"",
            "python3 -c \"print(open('f.txt', 'r').read())\"",
        ]
        for command in commands:
            with self.subTest(command=command):
                self.assertIsNone(find_file_write(command))


class ShellRejectsFileWritesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.approval_calls: list[str] = []

        def approve(command: str) -> bool:
            self.approval_calls.append(command)
            return True

        self.context = ExecutionContext(
            workspace_root=self.root, cwd=self.root, command_approval=approve
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def run_shell(self, command: str) -> str:
        return execute_shell(
            {
                "type": "function_call",
                "call_id": "shell_write",
                "name": "shell",
                "arguments": json.dumps({"command": command}),
            },
            self.context,
        )

    def test_file_write_is_not_executed(self) -> None:
        self.run_shell("echo hi > made.txt")

        self.assertFalse((self.root / "made.txt").exists())

    def test_file_write_is_rejected_before_approval(self) -> None:
        self.run_shell("echo hi > made.txt")

        self.assertEqual(self.approval_calls, [])

    def test_rejection_says_why_and_points_to_apply_patch(self) -> None:
        result = self.run_shell("sed -i 's/a/b/' f.txt")

        self.assertTrue(result.startswith("Command rejected"))
        self.assertIn("sed -i", result)
        self.assertIn("apply_patch", result)

    def test_read_command_still_runs(self) -> None:
        result = self.run_shell("echo readable")

        self.assertIn("readable", result)
        self.assertEqual(self.approval_calls, ["echo readable"])


if __name__ == "__main__":
    unittest.main()
