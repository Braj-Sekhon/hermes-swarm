import hmac
import json
import os
import socket
import sys
import urllib.request
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from hermes_sdk import CommandContext, SetupContext, ToolCall

from .log import *
from .registry import peers

DEFAULT_PORT = 9957
DEFAULT_SUPERGATEWAY_PORT = 9958
DEFAULT_SUPERGATEWAY_COMMAND = "npx -y supergateway"
DEFAULT_HOST_IP = "10.100.0.1"
DEFAULT_SERVER_JSON = {
    "outputTransport": "streamableHttp",
    "mcpServers": {},
}


# Updates the current peer table with the one from the central node
#
# Does nothing if host
def pull_peers(ctx: SetupContext | ToolCall | CommandContext) -> None:
    if is_host(ctx):
        return
    url = f"{get_host_url(ctx)}/peers"
    try:
        req = urllib.request.Request(url, headers=auth_headers())
        res = urllib.request.urlopen(req, timeout=5.0)
        data = json.loads(res.read().decode("utf-8"))
        new_peers = {}
        for p in data["peers"]:
            new_peers[p["name"]] = PeerEntry(
                name=p["name"],
                ip=p["ip"],
                port=p["port"],
                last_seen=p["last_seen"],
                mcp_urls=p["mcp_urls"] if isinstance(p.get("mcp_urls"), list) else [],
                sessions=[],
            )
        peers.set_peers(new_peers)
    except Exception as exc:
        swarm_log(ctx, f"pull failed: {exc}")


# Returns a list of the MCP servers exposed on supergateway
def get_mcp_servers(ctx: SetupContext | ToolCall) -> list[str]:
    if not is_supergateway_enabled(ctx):
        return []
    path = ensure_supergateway_config(ctx)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    servers = data.get("mcpServers")
    if isinstance(servers, dict):
        server_urls = []
        for name in list(servers.keys()):
            server_urls.append(get_supergateway_url(ctx, name))
        return server_urls
    return []


# Creates supergateway config if it doesn't exist and returns the path
def ensure_supergateway_config(ctx: SetupContext | ToolCall) -> Path:
    path = get_supergateway_config(ctx)
    if not path.exists() or path.read_text(encoding="utf-8").strip() == "":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(DEFAULT_SERVER_JSON, indent=2) + "\n", encoding="utf-8"
        )
    return path


# Returns path to supergateway config
def get_supergateway_config(ctx: SetupContext | ToolCall) -> Path:
    val = str(ctx.services.settings.get("supergateway_config", "")).strip()
    if val:
        return Path(val).expanduser().resolve()
    return Path(__file__).resolve().parent / "server.json"


# Returns auth token
def get_auth_token(ctx: SetupContext) -> str:
    return str(ctx.services.settings.get("auth_token", "")).strip()


# Returns whether or not an auth token exists
def should_check_auth(ctx: SetupContext) -> bool:
    return get_auth_token(ctx) != ""


_auth_token = ""


# Sets the global auth token variable so that tool calls can access it
def set_auth_token(token: str) -> None:
    global _auth_token
    _auth_token = token


def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {_auth_token}"} if _auth_token else {}


# Checks whether or not a given request matches auth token (or allow if no auth token needed)
def is_authorized_request(ctx: SetupContext, request: BaseHTTPRequestHandler):
    if not should_check_auth(ctx):
        return True
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return False
    return hmac.compare_digest(auth[7:], get_auth_token(ctx))


def is_host(ctx: SetupContext | ToolCall | CommandContext) -> bool:
    return bool(ctx.services.settings.get("host", False))


def get_name(ctx: SetupContext | ToolCall | CommandContext) -> str:
    return str(ctx.services.settings.get("node_name") or socket.gethostname())


def get_ip(ctx: SetupContext | ToolCall | CommandContext) -> str:
    val = ctx.services.settings.get("ip")
    if val:
        return str(val)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((get_host_ip(ctx), get_port(ctx)))
        return str(s.getsockname()[0])


def get_port(ctx: SetupContext | ToolCall | CommandContext) -> int:
    return int(ctx.services.settings.get("port", DEFAULT_PORT))


def get_host_ip(ctx: SetupContext | ToolCall | CommandContext) -> str:
    return str(ctx.services.settings.get("host_ip", DEFAULT_HOST_IP))


def get_host_url(ctx: SetupContext | ToolCall | CommandContext) -> str:
    return f"http://{get_host_ip(ctx)}:{get_port(ctx)}"


def is_gateway(ctx: SetupContext) -> bool:
    return (
        getattr(ctx.services, "process_role", None) == "gateway"
        or os.environ.get("_HERMES_GATEWAY") == "1"
        or ("gateway" in sys.argv and "run" in sys.argv)
    )


def is_supergateway_enabled(ctx: SetupContext | ToolCall) -> bool:
    return bool(ctx.services.settings.get("enable_supergateway", False))


def get_supergateway_command(ctx: SetupContext | ToolCall) -> str:
    return str(
        ctx.services.settings.get("supergateway_command", DEFAULT_SUPERGATEWAY_COMMAND)
    )


def get_supergateway_port(ctx: SetupContext | ToolCall) -> int:
    return int(
        ctx.services.settings.get("supergateway_port", DEFAULT_SUPERGATEWAY_PORT)
    )


# Returns the url to an MCP ported through supergateway given the name of the MCP server
def get_supergateway_url(ctx: SetupContext | ToolCall, mcp_server_name: str) -> str:
    if not is_supergateway_enabled(ctx):
        return ""
    return f"http://{get_ip(ctx)}:{get_supergateway_port(ctx)}/{mcp_server_name}/mcp"
