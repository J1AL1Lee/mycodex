import platform
from pathlib import Path

from ..models import ToolSpec


def build_instructions(cwd: Path, tools: list[ToolSpec], shell_enabled: bool) -> str:
    tool_lines = "\n".join(
        f"- {tool['name']}: {tool.get('description', '')}" for tool in tools
    )
    shell_name = "cmd.exe" if platform.system() == "Windows" else "/bin/sh"

    if shell_enabled:
        shell_rule = ""
    else:
        shell_rule = (
            "- Shell commands are disabled in this run. Do not call the shell tool. "
            "You can still edit files with apply_patch. "
            "Say in your final answer that you could not verify your changes."
        )
    return (
        f"""You are MyCodex, a coding agent working in the user's terminal.

# Environment
- Working directory: {cwd}
- Operating system: {platform.system()} {platform.release()}
- Shell commands run with: {shell_name}

# Tools
{tool_lines}

# Rules
- Read the relevant files before you change them.
- Use apply_patch to edit files, with paths relative to the working directory.
- After changing anything, verify it yourself: run the tests or the program,
  or read the file back. Read the output before you claim success.
- If verification fails, fix the problem and verify again.
- If the user denies a command, do not retry it. Explain what you could not do.
- In the final answer, say what you changed and how you verified it. If you
  could not verify it, say so.
"""
        + shell_rule
    )
