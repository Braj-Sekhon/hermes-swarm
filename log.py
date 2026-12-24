from hermes_sdk import SetupContext


def log_all_enabled(ctx: SetupContext) -> bool:
    """Whether any logging should happen at all."""
    return not ctx.services.settings.get("stop_all_logs", False)


def log_annoying_enabled(ctx: SetupContext) -> bool:
    """Whether verbose logs (heartbeats, received requests) should print."""
    return log_all_enabled(ctx) and not ctx.services.settings.get(
        "stop_annoying_logs", True
    )


def swarm_log(ctx: SetupContext, msg: str) -> None:
    if log_all_enabled(ctx):
        print(f"[hermes-swarm] {msg}")


def swarm_log_annoying(ctx: SetupContext, msg: str) -> None:
    if log_annoying_enabled(ctx):
        print(f"[hermes-swarm] {msg}")
