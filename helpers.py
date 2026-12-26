import hmac
import json
import os
import socket
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from hermes_sdk import SetupContext, ToolCall

DEFAULT_PORT = 9957
DEFAULT_SUPERGATEWAY_PORT = 9958
DEFAULT_HOST_IP = "10.100.0.1"
DEFAULT_SERVER_JSON = {
    "outputTransport": "streamableHttp",
    "mcpServers": {},
}


def ensure_supergateway_config(ctx: SetupContext | ToolCall) -> Path:
    path = get_supergateway_config(ctx)
    if not path.exists() or path.read_text(encoding="utf-8").strip() == "":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(DEFAULT_SERVER_JSON, indent=2) + "\n", encoding="utf-8"
        )
    return path


def get_supergateway_config(ctx: SetupContext | ToolCall) -> Path:
    val = str(ctx.services.settings.get("supergateway_config", "")).strip()
    if val:
        return Path(val).expanduser().resolve()
    hermes_home = os.environ.get("HERMES_HOME")
    base = Path(hermes_home).expanduser() if hermes_home else Path.home() / ".hermes"
    return (base / "server.json").resolve()


def get_auth_token(ctx: SetupContext) -> str:
    return str(ctx.services.settings.get("auth_token", "")).strip()


def should_check_auth(ctx: SetupContext) -> bool:
    return get_auth_token(ctx) != ""


_auth_token = ""


def set_auth_token(token: str) -> None:
    global _auth_token
    _auth_token = token


def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {_auth_token}"} if _auth_token else {}


def is_authorized_request(ctx: SetupContext, request: BaseHTTPRequestHandler):
    if not should_check_auth(ctx):
        return True
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return False
    return hmac.compare_digest(auth[7:], get_auth_token(ctx))


def is_host(ctx: SetupContext) -> bool:
    return bool(ctx.services.settings.get("host", False))


def get_name(ctx: SetupContext | ToolCall) -> str:
    return str(ctx.services.settings.get("node_name") or socket.gethostname())


def get_ip(ctx: SetupContext | ToolCall) -> str:
    val = ctx.services.settings.get("ip")
    if val:
        return str(val)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((get_host_ip(ctx), get_port(ctx)))
        return str(s.getsockname()[0])


def get_port(ctx: SetupContext | ToolCall) -> int:
    return int(ctx.services.settings.get("port", DEFAULT_PORT))


def get_host_ip(ctx: SetupContext | ToolCall) -> str:
    return str(ctx.services.settings.get("host_ip", DEFAULT_HOST_IP))


def get_host_url(ctx: SetupContext | ToolCall) -> str:
    return f"http://{get_host_ip(ctx)}:{get_port(ctx)}"


def is_gateway(ctx: SetupContext) -> bool:
    return (
        getattr(ctx.services, "process_role", None) == "gateway"
        or os.environ.get("_HERMES_GATEWAY") == "1"
        or ("gateway" in sys.argv and "run" in sys.argv)
    )


def is_supergateway_enabled(ctx: SetupContext) -> bool:
    return bool(ctx.services.settings.get("enable_supergateway", False))


def get_supergateway_command(ctx: SetupContext) -> str:
    return str(ctx.services.settings.get("supergateway_command", ""))


def get_supergateway_port(ctx: SetupContext) -> int:
    return int(
        ctx.services.settings.get("supergateway_port", DEFAULT_SUPERGATEWAY_PORT)
    )


def get_supergateway_url(ctx: SetupContext) -> str:
    if not is_supergateway_enabled(ctx):
        return ""
    return f"http://{get_ip(ctx)}:{get_supergateway_port(ctx)}/mcp"
