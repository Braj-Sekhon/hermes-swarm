import time
from pathlib import Path

from hermes_sdk import CommandContext, SetupContext, ToolCall

LOG_FILE = Path(__file__).resolve().parent / "hermes-swarm.log"


def log_all_enabled(ctx: SetupContext) -> bool:
    """Whether any logging should happen at all."""
    return not ctx.services.settings.get("stop_all_logs", False)


def log_annoying_enabled(ctx: SetupContext) -> bool:
    """Whether verbose logs (heartbeats, received requests) should print."""
    return log_all_enabled(ctx) and not ctx.services.settings.get(
        "stop_annoying_logs", True
    )


# Prints to stdout and appends to the log file, with a timestamp
def _log(msg: str) -> None:
    line = f"[hermes-swarm] {time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n"
    print(line, end="")
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line)


def swarm_log(ctx: SetupContext | ToolCall | CommandContext, msg: str) -> None:
    if log_all_enabled(ctx):
        _log(msg)


def swarm_log_annoying(ctx: SetupContext | ToolCall | CommandContext, msg: str) -> None:
    if log_annoying_enabled(ctx):
        _log(msg)
