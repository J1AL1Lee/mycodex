import unittest

from mycodex.tools.readonly import is_read_only


class ReadOnlyCommandTests(unittest.TestCase):
    def assert_all(self, commands: list[str], expected: bool) -> None:
        for command in commands:
            with self.subTest(command=command):
                self.assertIs(is_read_only(command), expected)

    def test_allows_commands_the_model_used_in_real_runs(self) -> None:
        self.assert_all(
            [
                "cat README.md",
                "sed -n 700,720p shop/tests.py",
                "cd backend && sed -n '470,540p;600,680p;690,740p' shop/tests.py",
                "sed -n '/class TestCoupons/,/class TestCreateOrder/p' shop/tests.py",
                "cd backend && cat shop/models.py shop/middleware.py shop/urls.py",
                "ls shop; wc -l shop/*.py",
                'cd backend && grep -n "class Test" shop/tests.py | head -40',
            ],
            True,
        )

    def test_allows_other_read_commands(self) -> None:
        self.assert_all(
            [
                "pwd",
                "ls -la",
                "head -n 20 main.py",
                "tail -5 main.py",
                "echo hello",
                'find . -name "*.py"',
                'grep -rn "/api/products" backend',
                "grep -n 'a > b' f.txt",
                'rg -n "def main" .',
                "sort names.txt | head",
                "diff a.txt b.txt",
                "cat f.txt || cat g.txt",
            ],
            True,
        )

    def test_rejects_commands_that_run_code(self) -> None:
        self.assert_all(
            [
                "pytest",
                "python3 x.py",
                "cd backend && .venv/bin/pytest -q",
                "make test",
                "sh -c 'cat f'",
                "FOO=1 cat f.txt",
            ],
            False,
        )

    def test_rejects_commands_that_write_or_delete(self) -> None:
        self.assert_all(
            [
                "rm f.txt",
                "echo x > f.txt",
                "cat a.txt >> b.txt",
                "sed -i 's/a/b/' f.txt",
                "sed -n '1w out.txt' f.txt",
                "sed -n '1e date' f.txt",
                "sed 's/a/b/' f.txt",
                "sort -o out.txt f.txt",
                "sort -uo out.txt f.txt",
                "sort --output=out.txt f.txt",
                "mkdir x",
                "touch x",
            ],
            False,
        )

    def test_rejects_read_commands_that_run_or_write_something_else(self) -> None:
        self.assert_all(
            [
                "find . -exec rm {} +",
                "find . -delete",
                "find . -fprint out.txt",
                "rg --pre sh pattern .",
                "sort --compress-program=sh f.txt",
            ],
            False,
        )

    def test_rejects_git(self) -> None:
        # apply_patch can write .git/config, and core.fsmonitor runs on git status.
        self.assert_all(["git status", "git diff", "git log --oneline"], False)

    def test_rejects_joined_commands_when_one_part_is_not_read_only(self) -> None:
        self.assert_all(
            [
                "cat f.txt; rm f.txt",
                "cat f.txt;rm f.txt",
                "cat f.txt && rm f.txt",
                "cat f.txt || rm f.txt",
                "cat f.txt | sh",
                "cat f.txt & rm f.txt",
                "(cat f.txt)",
                "cat f.txt &&",
                "; cat f.txt",
            ],
            False,
        )

    def test_rejects_redirections_even_harmless_ones(self) -> None:
        self.assert_all(
            ["cat f.txt 2>&1", "ls missing 2>/dev/null", "cat < f.txt"],
            False,
        )

    def test_rejects_expansions_and_heredocs(self) -> None:
        self.assert_all(
            [
                "cat $HOME/.ssh/id_rsa",
                'cat "$HOME/x"',
                "cat `ls`",
                "cat $(ls)",
                "cat <<EOF\nhi\nEOF",
                "cat f.txt\nrm f.txt",
            ],
            False,
        )

    def test_rejects_paths_outside_the_workspace(self) -> None:
        self.assert_all(
            [
                "cat /etc/passwd",
                "cat ~/.ssh/id_rsa",
                "cat ../secret.txt",
                "cat backend/../../secret.txt",
                "cd / && ls",
                "cd .. && cat x",
                "cd ~",
                "ls /",
                "find / -name id_rsa",
                "grep --file=/etc/passwd x",
                "grep -e root /etc/passwd",
                "grep -nf /etc/passwd f.txt",
                "rg -e root /etc",
                "rg --files /etc",
                "sed -n 1,5p /etc/passwd",
                "diff a.txt /etc/passwd",
            ],
            False,
        )

    def test_rejects_commands_it_cannot_parse(self) -> None:
        self.assert_all(['cat "f.txt', "", "   ", "cd", "cd a b"], False)


if __name__ == "__main__":
    unittest.main()
