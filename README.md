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
- Optional JSON Lines event log with every model call, tool call, token count, estimated cost, duration, and the final result
- Optional full-content debug trace of the prompt, system prompt, model output, and tool results
- `shell` function tool with JSON argument validation, approval, timeout, and an output limit that keeps the start and the end of long output; commands that write files are rejected, so edits go through `apply_patch`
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

- By default, only read-only commands run. The model can read and search files in the workspace and edit them with `apply_patch`, but it cannot run tests or programs, so it cannot verify its changes. Each command is printed to stderr as `Command: ...` if it ran, or `Denied: ...` if it did not.
- With `--yes`, every shell command is approved automatically. Each command is printed to stderr as `Command: ...` so you can see what ran.

```bash
mycodex run --yes "Fix the failing test in tests/test_math.py"
```

> **Warning:** `--yes` lets the model run any command it chooses, with your full user permissions and no sandbox. Use it only in a workspace you can afford to lose.

#### Read-only commands

Without `--yes`, a command runs only if every part of it is one of these:

- `cat`, `head`, `tail`, `wc`, `ls`, `pwd`, `echo`, `grep`, `rg`, `find`, `diff`, `stat`, `file`, `sort`
- `sed -n` with a script that only prints, such as `sed -n 10,20p` or `sed -n '/start/,/end/p'`
- `cd` into a folder of the workspace

Parts can be joined with `|`, `&&`, `||`, or `;`. Anything else is denied, including:

- paths outside the workspace: absolute paths, `~`, and `..`
- redirections (`>`, `<`, `2>&1`), `$`, backticks, and line breaks
- options that write files or run other programs, such as `find -exec`, `find -delete`, `sort -o`, and `rg --pre`
- `git`, because `apply_patch` can write `.git/config`, and some git settings run a command on a plain `git status`

The check is deliberately strict, so some harmless commands are denied too. It is **not** a sandbox: it only reads the text of the command, and a symbolic link inside the workspace can still point to a file outside it. Whatever the model reads is sent to the model API.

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
| `--log-file PATH` | off | Append a JSON Lines event log to this file (see [Logging](#logging)) |
| `--trace-file PATH` | off | Append a full-content debug trace to this file (see [Trace](#trace)) |

If a response is cut off by `--max-output-tokens`, MyCodex stops with an error (exit code `5` in run mode) instead of running a partial tool call. Raise the limit and try again.

## Logging

With `--log-file`, MyCodex writes one JSON object per line ([JSON Lines](https://jsonlines.org/)) for each step of a task. It works in both modes, and the option can go before or after `run`:

```bash
mycodex run --log-file run.jsonl "Run the tests and report"
mycodex --log-file chat.jsonl
```

The file is opened in append mode, so later runs are added to the end instead of replacing earlier ones. Each task starts with a `task_started` event. Each line is written and flushed immediately, so the log survives a crash.

A successful run looks like this:

```json
{"ts": "2026-12-30T09:34:21.102+00:00", "event": "task_started", "prompt_chars": 24}
{"ts": "2026-12-30T09:34:22.931+00:00", "event": "model_call", "turn": 1, "duration_ms": 1829, "incomplete_reason": null, "cost_usd": 0.00021254399999999998, "input_tokens": 1520, "cached_input_tokens": 1024, "output_tokens": 48, "reasoning_tokens": 0}
{"ts": "2026-12-30T09:34:23.344+00:00", "event": "tool_call", "turn": 1, "name": "shell", "call_id": "call_1", "duration_ms": 412, "output_chars": 38}
{"ts": "2026-12-30T09:34:24.230+00:00", "event": "model_call", "turn": 2, "duration_ms": 886, "incomplete_reason": null, "cost_usd": 5.7816000000000003e-05, "input_tokens": 1610, "cached_input_tokens": 1536, "output_tokens": 22, "reasoning_tokens": 0}
{"ts": "2026-12-30T09:34:24.231+00:00", "event": "task_finished", "status": "ok", "duration_ms": 3129, "turns": 2, "input_tokens": 3130, "cached_input_tokens": 2560, "output_tokens": 70, "reasoning_tokens": 0, "cost_usd": 0.00027036}
{"ts": "2026-12-30T09:34:24.231+00:00", "event": "run_finished", "exit_code": 0, "exit_name": "OK"}
```

When a task fails, `task_finished` has `"status": "error"` with the error, for example:

```json
{"ts": "2026-12-30T09:40:02.517+00:00", "event": "task_finished", "status": "error", "error_type": "IncompleteResponse", "error": "Model output was cut off:(max_output_tokens).No toolcall from this response was executed", "duration_ms": 2210, "turns": 1, "input_tokens": 900, "cached_input_tokens": 0, "output_tokens": 20, "reasoning_tokens": 0, "cost_usd": 0.000294}
```

### Events

Every event has `ts` (UTC time in ISO 8601 format) and `event` (the event name).

| Event | When | Fields |
| --- | --- | --- |
| `task_started` | A prompt starts | `prompt_chars` |
| `model_call` | After each model call | `turn`, `duration_ms`, `incomplete_reason`, `cost_usd`, and, when the API reports usage, `input_tokens`, `cached_input_tokens`, `output_tokens`, `reasoning_tokens` |
| `tool_call` | After each tool call | `turn`, `name`, `call_id`, `duration_ms`, `output_chars` |
| `task_finished` | A prompt ends, successfully or not | `status` (`ok` or `error`), `error_type` and `error` (on error only), `duration_ms`, `turns`, and the token and cost totals for the task |
| `run_finished` | `run` mode exits | `exit_code`, `exit_name` (see [Exit codes](#exit-codes)) |

Notes on the fields:

- `reasoning_tokens` is already included in `output_tokens`.
- A truncated model call is still logged and counted, because it used tokens.
- If the API does not report usage for a call, its token fields are left out and its `cost_usd` is `null`.

### Cost

`cost_usd` is an **estimate** in US dollars, using the `deepseek-flash` peak-hour prices from the [DeepSeek pricing page](https://api-docs.deepseek.com/quick_start/pricing/) (checked 2026-12-29): $0.30 per million uncached input tokens, $0.006 per million cached input tokens, and $1.20 per million output tokens. Off-peak prices are half of these, so the real cost is the same or lower. The prices are set in `llm/pricing.py`; update them there if DeepSeek changes its prices.

### Privacy

The log records sizes, not content: it does not contain your prompt, shell commands, patches, or tool output. Error messages are recorded in full.

### Reading the log

[jq](https://jqlang.org/) works well with JSON Lines. For example:

```bash
# Total estimated cost of every task in the file
jq -s 'map(select(.event == "task_finished") | .cost_usd // 0) | add' run.jsonl

# The slowest tool calls
jq -c 'select(.event == "tool_call") | {name, duration_ms}' run.jsonl | sort -t: -k3 -n | tail -5

# Failed tasks
jq -c 'select(.event == "task_finished" and .status == "error") | {error_type, error}' run.jsonl
```

## Trace

`--trace-file` records what the model actually saw and did, for debugging: why it chose a tool, what a failed patch looked like, or what a command printed. It works in both modes, and the option can go before or after `run`:

```bash
mycodex run --log-file run.jsonl --trace-file trace.jsonl "Fix the failing test"
```

Like the event log, the file is JSON Lines, opened in append mode, and written and flushed one line at a time.

> **Warning:** The trace contains your prompt, the system prompt, every shell command, every patch, and the full output of every tool, which can include file contents and secrets. Use it only for local debugging. Do not commit it or share it without reading it first.

| Event | When | Fields |
| --- | --- | --- |
| `task_started` | A prompt starts | `prompt`, `instructions` (the system prompt) |
| `model_output` | After each model call, including a truncated one | `turn`, `output` (the model's output items as returned: text, function call arguments, and patches) |
| `tool_result` | After each tool call | `turn`, `name`, `call_id`, `output` (the full text the tool returned) |

`turn` and `call_id` match the same fields in the event log, so the two files can be read side by side. Timing, tokens, cost, and errors are only in the event log.

For example:

```bash
# Every command the model ran
jq -r 'select(.event == "model_output") | .output[] | select(.type == "function_call") | .arguments | fromjson | .command' trace.jsonl

# Every patch it sent
jq -r 'select(.event == "model_output") | .output[] | select(.type == "custom_tool_call") | .input' trace.jsonl

# Everything it said
jq -r 'select(.event == "model_output") | .output[] | select(.type == "message") | .content[].text' trace.jsonl
```

## Development

The automated test suite is offline: it does not call DeepSeek and does not require an API key.

```bash
python -m unittest discover -s tests -v
```

The tests cover `apply_patch` (add, delete, update, path validation, and all-or-nothing preflight), the shell tool and its approval, the read-only command check, the agent loop with `FakeModelClient`, tool errors, the turn limit, truncation handling, run mode and exit codes, command-line parsing, token usage and cost estimates, event logging, and tracing.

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
├── models.py               # Messages, tool calls, token usage, and execution context
├── events.py               # Event loggers (JSON Lines, null, and in-memory for tests)
├── agents/
│   ├── agent.py            # Agent loop
│   └── prompt.py           # System prompt
├── llm/
│   ├── base.py             # ModelClient interface
│   ├── deepseek.py         # DeepSeek client
│   ├── pricing.py          # Model prices and cost estimates
│   └── tests/fake.py       # Deterministic model for tests
├── tools/
│   ├── registry.py         # Tool registration and dispatch
│   ├── shell.py            # Shell tool
│   ├── readonly.py         # Read-only command check for run mode
│   └── apply_patch.py      # Custom patch tool
└── tests/                  # Offline automated tests
```

## Current limits

`apply_patch` intentionally supports only a small subset of the official format. It does not support `*** Move to`, `*** End of File`, or named `@@` context headers.

The shell tool rejects commands that look like they write files, such as `sed -i`, `> file`, `tee`, or a Python script that opens a file for writing, and tells the model to use `apply_patch` instead. This keeps a cooperative model on the right tool; it is **not** a security check. It only looks at the text of the command, so it is easy to get around, and it can reject a harmless command by mistake. `rm`, `mv`, `cp`, and `mkdir` are not rejected.

There is no sandbox. In interactive mode every shell command needs your approval, but an approved command runs with your full user permissions. In run mode without `--yes`, only [read-only commands](#read-only-commands) run. `apply_patch` edits files inside the workspace without asking, in both modes. Use MyCodex only in a controlled learning workspace, never in production or around important data.
