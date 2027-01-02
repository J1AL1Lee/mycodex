import json
import re
import subprocess

from ..models import ExecutionContext, ToolCall, ToolSpec

shell_spec: ToolSpec = {
    "type": "function",
    "name": "shell",
    "description": "Execute shell and return the output. The input is a shell command string.",
    "parameters": {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "The shell command to execute.",
            }
        },
        "required": ["command"],
        "additionalProperties": False,
    },
}


# A mode string such as 'w', "a" or 'wb' that opens a file for writing.
_WRITE_MODE = r"""(?:mode\s*=\s*)?['"][rbt+]*[wax][rbt+]*['"]"""

# Checked on the whole command, because the code is usually inside quotes, but
# only when an interpreter runs it: `grep 'open(p, "w")'` only reads.
_INTERPRETER = re.compile(r"\b(?:python[\d.]*|perl|ruby|node)\b")
_SCRIPT_WRITES = [
    ("open() for writing", re.compile(r"\bopen\s*\([^)]*,\s*" + _WRITE_MODE)),
    ("open() for writing", re.compile(r"\.open\s*\(\s*" + _WRITE_MODE)),
    ("write_text/write_bytes", re.compile(r"\.write_(?:text|bytes)\s*\(")),
]

# Checked after quoted text is removed, so `grep "a > b"` is not a redirection.
_SHELL_WRITES = [
    ("sed -i", re.compile(r"\bsed\b[^|;&\n]*\s(?:-[a-zA-Z]*i|--in-place)")),
    ("perl -i", re.compile(r"\bperl\b[^|;&\n]*\s-[a-zA-Z]*i")),
    ("tee", re.compile(r"\btee\b")),
]
_QUOTED = re.compile(r"'[^']*'" + r'|"(?:[^"\\]|\\.)*"')
# Redirections that do not write a file: 2>&1, >&2 and > /dev/null.
_HARMLESS_REDIRECTS = re.compile(r"\d*>&\d+|\d*>>?\s*/dev/null\b")


def find_file_write(command: str) -> str | None:
    """Say how `command` writes files, or return None if it does not seem to.

    This is a guide for a cooperative model, not a security check: it works on
    the text of the command and is easy to get around.
    """
    if _INTERPRETER.search(command):
        for name, pattern in _SCRIPT_WRITES:
            if pattern.search(command):
                return name

    unquoted = _QUOTED.sub("", command)
    for name, pattern in _SHELL_WRITES:
        if pattern.search(unquoted):
            return name

    if ">" in _HARMLESS_REDIRECTS.sub("", unquoted):
        return "redirection to a file"

    return None


def _omitted_note(omitted: int) -> str:
    return (
        f"[... {omitted:,} bytes omitted. Read large files in parts with sed -n, "
        "or narrow the output with grep, head or tail. ...]\n"
    )


def truncate_middle(text: str, max_bytes: int) -> str:
    """Keep the start and the end of `text`, and say how much was left out.

    The start holds the exit code and the end holds test summaries and stderr,
    so both matter more than the middle. The result is at most `max_bytes`.
    """
    data = text.encode("utf-8")
    if len(data) <= max_bytes:
        return text

    # The note for the whole text is at least as long as the real one. One more
    # byte for a line break, in case the start ends in the middle of a line.
    budget = max_bytes - len(_omitted_note(len(data)).encode("utf-8")) - 1
    head = data[: max(budget, 0) // 2]
    tail = data[len(data) - (max(budget, 0) - len(head)) :]

    # Cut at line breaks, so no half line is shown, unless that would throw
    # away more than half of what is kept.
    line_end = head.rfind(b"\n")
    if line_end >= len(head) // 2:
        head = head[: line_end + 1]
    line_start = tail.find(b"\n")
    if 0 <= line_start < len(tail) // 2:
        tail = tail[line_start + 1 :]

    omitted = len(data) - len(head) - len(tail)
    start = head.decode("utf-8", errors="ignore")
    if start and not start.endswith("\n"):
        start += "\n"
    return start + _omitted_note(omitted) + tail.decode("utf-8", errors="ignore")


def execute_shell(
    call: ToolCall,
    context: ExecutionContext,
) -> str:
    if call["type"] != "function_call":
        return "Invalid tool call: shell requires a function_call."

    try:
        arguments = json.loads(call["arguments"])
    except json.JSONDecodeError as error:
        return f"Invalid JSON arguments: {error}"

    if not isinstance(arguments, dict):
        return "Invalid arguments: expected a JSON object."

    if set(arguments) != {"command"}:
        return "Invalid arguments: expected only 'command'."

    command = arguments.get("command")

    if not isinstance(command, str) or not command.strip():
        return "Invalid arguments: 'command' must be a non-empty string."

    file_write = find_file_write(command)
    if file_write is not None:
        return (
            f"Command rejected: it writes files ({file_write}). "
            "Change files with apply_patch. "
            "Reading files and running tests with the shell is fine."
        )

    if context.command_approval is None:
        return "Command blocked: no approval handler is configured."

    if not context.command_approval(command):
        return "Command denied."

    try:
        completed = subprocess.run(
            command,
            check=False,
            cwd=context.cwd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=context.timeout_ms / 1000.0,  # Convert milliseconds to seconds
        )
    except subprocess.TimeoutExpired:
        return f"Command timed out after {context.timeout_ms} milliseconds."
    except OSError as error:
        return f"Failed to execute command: {error}"

    result = (
        f"exit_code: {completed.returncode}\n"
        f"stdout: {completed.stdout}\n"
        f"stderr: {completed.stderr}"
    )
    return truncate_middle(result, context.max_output_bytes)
