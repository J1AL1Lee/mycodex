import argparse
import contextlib
import os
import sys
from collections.abc import Callable, Iterator
from enum import IntEnum
from pathlib import Path

from .agents.agent import Agent, IncompleteResponse, MaxTurnExceeded
from .agents.prompt import ShellMode, build_instructions
from .events import EventLogger, JsonlLogger, NullLogger
from .llm.base import ModelError
from .llm.deepseek import DeepSeekModelClient
from .llm.pricing import DEEPSEEK_FLASH_PEAK
from .models import ExecutionContext
from .tools.apply_patch import apply_patch_spec, execute_apply_patch
from .tools.readonly import is_read_only
from .tools.registry import ToolRegistry
from .tools.shell import execute_shell, shell_spec


class ExitCode(IntEnum):
    OK = 0
    ERROR = 1
    USAGE = 2
    CONFIG = 3
    MODEL_API = 4
    TRUNCATED = 5
    MAX_TURNS = 6


@contextlib.contextmanager
def open_logger(path: str | None) -> Iterator[EventLogger]:
    if path is None:
        yield NullLogger()
        return

    with open(path, "a", encoding="utf-8") as stream:
        yield JsonlLogger(stream)


def main() -> None:
    args = parse_args()
    api_key = os.environ.get("DEEPSEEK_API_KEY")

    if not api_key:
        print("Error: DEEPSEEK_API_KEY is not set.", file=sys.stderr)
        sys.exit(ExitCode.CONFIG)
    approval, shell_mode = shell_policy(args)
    with (
        open_logger(args.log_file) as logger,
        open_logger(args.trace_file) as tracer,
    ):
        agent = build_agent(args, api_key, approval, shell_mode, logger, tracer)
        if args.command == "run":
            sys.exit(run_once(agent, args.prompt))
        else:
            run_interactive(agent)


def confirm_command(command: str) -> bool:
    print("\nModel wants to run:")
    print(command)

    answer = input("Do you approve? (y/n): ").strip().lower()
    return answer in {"y", "yes"}


def approve_all(command: str) -> bool:
    print(f"Command: {command}", file=sys.stderr)
    return True


def approve_read_only(command: str) -> bool:
    if is_read_only(command):
        print(f"Command: {command}", file=sys.stderr)
        return True
    print(f"Denied: {command}", file=sys.stderr)
    return False


def shell_policy(args: argparse.Namespace) -> tuple[Callable[[str], bool], ShellMode]:
    """Choose who approves shell commands, and what the model is told about it."""
    if args.command != "run":
        return confirm_command, "full"
    if args.yes:
        return approve_all, "full"
    return approve_read_only, "read_only"


def build_agent(
    args: argparse.Namespace,
    api_key: str,
    approval,
    shell_mode: ShellMode,
    logger: EventLogger,
    tracer: EventLogger,
) -> Agent:
    workspace = Path.cwd().resolve()

    registry = ToolRegistry()
    registry.register("shell", shell_spec, execute_shell)
    registry.register(
        "apply_patch",
        apply_patch_spec,
        execute_apply_patch,
    )

    model = DeepSeekModelClient(
        max_output_tokens=args.max_output_tokens, api_key=api_key
    )

    context = ExecutionContext(
        workspace_root=workspace,
        cwd=workspace,
        command_approval=approval,
        timeout_ms=args.shell_timeout * 1000,
    )

    agent = Agent(
        model_client=model,
        tool_registry=registry,
        context=context,
        max_turn=args.max_turns,
        instructions=build_instructions(workspace, registry.specs(), shell_mode),
        logger=logger,
        pricing=DEEPSEEK_FLASH_PEAK,
        tracer=tracer,
    )
    return agent


def run_interactive(agent: Agent):
    print(f"MyCodex workspace: {agent.context.workspace_root}")
    print("Type 'exit' or 'quit' to stop.")
    while True:
        try:
            prompt = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if prompt.lower() in {"exit", "quit"}:
            break

        if not prompt:
            continue

        try:
            result = agent.run(
                {
                    "type": "input_text",
                    "text": prompt,
                }
            )
            print(result["text"])
        except Exception as error:
            print(f"Error: {error}")


def run_once(agent: Agent, prompt: str) -> ExitCode:
    code = run_and_report(agent, prompt)
    agent.logger.log("run_finished", exit_code=int(code), exit_name=code.name)
    return code


def run_and_report(agent: Agent, prompt: str) -> ExitCode:
    try:
        result = agent.run(
            {
                "type": "input_text",
                "text": prompt,
            }
        )
    except IncompleteResponse as error:
        print(f"Error: {error}", file=sys.stderr)
        return ExitCode.TRUNCATED
    except MaxTurnExceeded as error:
        print(f"Error: {error}", file=sys.stderr)
        return ExitCode.MAX_TURNS
    except ModelError as error:
        print(f"Error: {error}", file=sys.stderr)
        return ExitCode.MODEL_API
    except Exception as error:
        print(f"Error: {error}", file=sys.stderr)
        return ExitCode.ERROR

    print(result["text"])
    return ExitCode.OK


def positive_int(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return number


def add_common_options(parser: argparse.ArgumentParser, use_defaults: bool) -> None:
    def default(value: int):
        return value if use_defaults else argparse.SUPPRESS

    parser.add_argument(
        "--max-output-tokens", type=positive_int, default=default(16_384)
    )
    parser.add_argument(
        "--shell-timeout", type=positive_int, default=default(60), help="seconds"
    )
    parser.add_argument("--max-turns", type=positive_int, default=default(50))
    parser.add_argument(
        "--log-file",
        default=default(None),
        help="append JSON Lines events to this file",
    )
    parser.add_argument(
        "--trace-file",
        default=default(None),
        help="append a full-content debug trace to this file",
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="mycodex")
    add_common_options(parser, use_defaults=True)

    subparsers = parser.add_subparsers(dest="command")
    run_parser = subparsers.add_parser("run", help="run one task and exit")
    add_common_options(run_parser, use_defaults=False)
    run_parser.add_argument("prompt", help="the task to run")
    run_parser.add_argument(
        "--yes", action="store_true", help="approve every shell command"
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    main()
