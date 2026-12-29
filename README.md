# MyCodex

MyCodex is a minimal Codex-style coding agent built to learn the core agent loop:

```text
User input
  -> model call
  -> shell or apply_patch tool call
  -> tool validation and execution
  -> tool result added to history
  -> model call
  -> final text response
```

It is intentionally small and educational, not a production coding agent.

## Features

- Interactive chat mode with persistent conversation history
- One-shot `run` mode for scripts, with clean stdout and meaningful exit codes
- DeepSeek client through the OpenAI Python SDK and Responses API
- System prompt that tells the model its workspace, operating system, tools, and to verify its own changes
- Truncated model output is detected, and tool calls from a truncated response are never executed
- Configurable output token limit, shell timeout, and maximum number of model calls
- `shell` function tool with JSON argument validation, approval, timeout, and output limits
- `apply_patch` custom tool with safe workspace-relative paths
- `apply_patch` support for add, delete, and simple update operations
- Offline automated tests using `unittest` and `FakeModelClient`

## Requirements

- Python 3.11 or newer (the Python that ships with macOS is older, so install a newer one, for example with [uv](https://docs.astral.sh/uv/))
- A DeepSeek API key

## Install

With uv:

```bash
git clone https://github.com/J1AL1Lee/mycodex.git
cd mycodex
uv venv --python 3.12
uv pip install -e .
source .venv/bin/activate
```

Without uv, use any Python 3.11+ interpreter:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

The editable install provides a `mycodex` command and installs the required `openai` SDK.

## Set the API key

MyCodex reads the key from the `DEEPSEEK_API_KEY` environment variable.

For the current terminal session only (the key is not echoed or saved in shell history):

```bash
read -s "DEEPSEEK_API_KEY?DeepSeek key: "; export DEEPSEEK_API_KEY
```

The command above is for zsh, the default macOS shell. In bash, use `read -s -p "DeepSeek key: " DEEPSEEK_API_KEY; export DEEPSEEK_API_KEY`.

To keep it for every session, add this line to `~/.zshrc` and run `source ~/.zshrc`. The key is then stored in plain text in that file:

```bash
export DEEPSEEK_API_KEY="your-api-key"
```

Never commit an API key.

## Run

Change into the workspace you want the agent to operate on. The agent uses the current directory as its workspace.

### Interactive mode

```bash
mycodex
```

You can also run `python -m mycodex`. Type `exit` or `quit` to leave. Each new prompt keeps the previous conversation history.

Every shell command the model wants to run is shown first, and runs only if you answer `y`.

Example prompt:

```text
Create hello.py that prints the sum of 1 to 100, then make sure it works.
```

### Run mode

`run` executes one task, prints the final answer, and exits:

```bash
mycodex run "Add a docstring to every function in utils.py"
```

In run mode nobody is there to approve commands, so:

- By default, every shell command is denied. The model can still edit files with `apply_patch`, and it is told it cannot run commands, so it cannot verify its changes.
- With `--yes`, every shell command is approved automatically. Each command is printed to stderr as `Command: ...` so you can see what ran.

```bash
mycodex run --yes "Fix the failing test in tests/test_math.py"
```

> **Warning:** `--yes` lets the model run any command it chooses, with your full user permissions and no sandbox. Use it only in a workspace you can afford to lose.

The final answer goes to stdout, and errors go to stderr, so you can save just the answer:

```bash
mycodex run "Summarize what main.py does" > summary.txt
```

### Exit codes

Each kind of failure has its own exit code, so a script can decide what to do next:

| Code | Name | Meaning | What to do |
| --- | --- | --- | --- |
| `0` | `OK` | The task finished and the final answer was printed | Nothing |
| `1` | `ERROR` | An unexpected error | Read the message on stderr |
| `2` | `USAGE` | Invalid command-line arguments | Check `mycodex run --help` |
| `3` | `CONFIG` | `DEEPSEEK_API_KEY` is not set | Set the API key |
| `4` | `MODEL_API` | The model API call failed: network error, invalid key, rate limit, or a failed response | Check the key, or retry later |
| `5` | `TRUNCATED` | The model's output was cut off | Retry with a larger `--max-output-tokens` |
| `6` | `MAX_TURNS` | The model made too many calls without a final answer | Retry with a larger `--max-turns`, or split the task |

Codes `2` and `3` also apply to interactive mode, because they happen before a session starts. The other failure codes are only returned by `run`; in interactive mode, errors are printed and the session continues.

For example, a script can retry a truncated answer with a larger limit:

```bash
mycodex run "Explain main.py" > answer.txt
if [ $? -eq 5 ]; then
    mycodex run --max-output-tokens 65536 "Explain main.py" > answer.txt
fi
```

These numbers are part of the command-line interface. Changing them would break scripts that rely on them.

### Options

These options work in both modes. In run mode they can go before or after `run`.

| Option | Default | Meaning |
| --- | --- | --- |
| `--max-output-tokens N` | `16384` | Maximum tokens the model may generate in one call |
| `--shell-timeout SECONDS` | `60` | Time limit for each shell command |
| `--max-turns N` | `50` | Maximum model calls for one task before giving up |

If a response is cut off by `--max-output-tokens`, MyCodex stops with an error (exit code `5` in run mode) instead of running a partial tool call. Raise the limit and try again.

## Development

The automated test suite is offline: it does not call DeepSeek and does not require an API key.

```bash
python -m unittest discover -s tests -v
```

The tests cover `apply_patch` (add, delete, update, path validation, and all-or-nothing preflight), the shell tool and its approval, the agent loop with `FakeModelClient`, tool errors, the turn limit, truncation handling, run mode, and command-line parsing.

Lint and format with [Ruff](https://docs.astral.sh/ruff/):

```bash
uvx ruff check --fix .
uvx ruff format .
```

## Project layout

```text
mycodex/
├── main.py                 # Command-line interface: interactive and run modes
├── __main__.py             # Enables: python -m mycodex
├── models.py               # Messages, tool calls, and execution context
├── agents/
│   ├── agent.py            # Agent loop
│   └── prompt.py           # System prompt
├── llm/
│   ├── base.py             # ModelClient interface
│   ├── deepseek.py         # DeepSeek client
│   └── tests/fake.py       # Deterministic model for tests
├── tools/
│   ├── registry.py         # Tool registration and dispatch
│   ├── shell.py            # Shell tool
│   └── apply_patch.py      # Custom patch tool
└── tests/                  # Offline automated tests
```

## Current limits

`apply_patch` intentionally supports only a small subset of the official format. It does not support `*** Move to`, `*** End of File`, or named `@@` context headers.

There is no sandbox. In interactive mode every shell command needs your approval, but an approved command runs with your full user permissions. `apply_patch` edits files inside the workspace without asking, in both modes. Use MyCodex only in a controlled learning workspace, never in production or around important data.
