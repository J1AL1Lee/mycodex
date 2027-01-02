"""A conservative check for shell commands that only read the workspace.

Used to approve commands automatically when nobody is there to approve them.
It works on the text of the command, so it errs on the side of saying no: a
command it cannot fully understand is not read-only. It is not a sandbox: a
symbolic link inside the workspace can still point outside it.

git is left out on purpose: apply_patch can write .git/config, and settings
such as core.fsmonitor make a plain `git status` run any command.
"""

import re
import shlex

# Words that join commands. Each part must be read-only on its own.
_SEPARATORS = {"|", "&&", "||", ";"}

# Commands that only read, with no options that write or run something else.
_SIMPLE = {"cat", "head", "tail", "wc", "ls", "pwd", "diff", "stat", "file"}

_FIND_ACTIONS = {
    "-exec",
    "-execdir",
    "-ok",
    "-okdir",
    "-delete",
    "-fls",
    "-fprint",
    "-fprint0",
    "-fprintf",
}

# A sed script that only prints: addresses such as 10, 10,20 or /start/,/end/,
# each followed by p, joined by ;. For example: 470,540p;600,680p
_SED_ADDRESS = r"(?:\d+|/[^/]*/)"
_SED_PRINT_ONLY = re.compile(rf"(?:{_SED_ADDRESS}(?:,{_SED_ADDRESS})?p;?)+")

# `..` as a whole path part, also after `=` as in --file=../x.
_PARENT = re.compile(r"(?:^|[/=])\.\.(?:$|/)")


def is_read_only(command: str) -> bool:
    """Return True only if every part of `command` reads inside the workspace."""
    # $ and backticks expand even inside double quotes; a newline allows heredocs.
    if any(char in command for char in "$`\n"):
        return False

    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:  # For example an unclosed quote.
        return False

    parts: list[list[str]] = [[]]
    for word in words:
        if word in _SEPARATORS:
            parts.append([])
        elif word and all(char in "();<>|&" for char in word):
            return False  # A redirection, a subshell or a background job.
        else:
            parts[-1].append(word)

    return all(part and _part_is_read_only(part) for part in parts)


def _part_is_read_only(words: list[str]) -> bool:
    name, args = words[0], words[1:]

    if name in _SIMPLE:
        return _paths_stay_inside(args)
    if name == "echo":
        return True
    if name == "cd":
        return len(args) == 1 and _paths_stay_inside(args)
    if name == "sed":
        return _sed_is_read_only(args)
    if name == "find":
        return not _FIND_ACTIONS & set(args) and _paths_stay_inside(args)
    if name == "grep":
        return _paths_stay_inside(_without_pattern(args))
    if name == "rg":
        return not any(arg.startswith("--pre") for arg in args) and _paths_stay_inside(
            _without_pattern(args)
        )
    if name == "sort":
        writes = any(
            arg.startswith(("--output", "--compress-program"))
            or re.fullmatch(r"-[a-zA-Z]*o\S*", arg)
            for arg in args
        )
        return not writes and _paths_stay_inside(args)
    return False


def _sed_is_read_only(args: list[str]) -> bool:
    options = [arg for arg in args if arg.startswith("-")]
    positional = [arg for arg in args if not arg.startswith("-")]
    if not options or not all(re.fullmatch(r"-[nEr]+", arg) for arg in options):
        return False
    if not any("n" in arg for arg in options):
        return False  # Without -n, sed prints every line: fine, but not needed.
    if not positional or not _SED_PRINT_ONLY.fullmatch(positional[0]):
        return False
    return _paths_stay_inside(positional[1:])


# With these, the first argument that is not an option may be a file, not the
# pattern, so nothing is dropped. Short options can be joined, as in -nf FILE.
_PATTERN_ELSEWHERE = re.compile(r"-[a-zA-Z]*[ef]|--regexp|--file")


def _without_pattern(args: list[str]) -> list[str]:
    """Drop the search pattern, which often starts with / as in /api/users."""
    if any(_PATTERN_ELSEWHERE.match(arg) for arg in args):
        return args
    rest = list(args)
    for index, arg in enumerate(rest):
        if not arg.startswith("-"):
            del rest[index]
            break
    return rest


def _paths_stay_inside(args: list[str]) -> bool:
    for arg in args:
        if arg.startswith(("/", "~")) or "=/" in arg or "=~" in arg:
            return False
        if _PARENT.search(arg):
            return False
    return True
