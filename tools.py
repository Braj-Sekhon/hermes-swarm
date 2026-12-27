import json
from typing import Any

from hermes_sdk import CommandContext

from . import plugin
from .registry import peers
from .remote_tools import execute_tool


# Definitions - The real work of the functions
def _list_peers():
    return peers.list_peers()


def _execute_remote_tool(
    peer_name: str,
    tool_name: str,
    args: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a tool on another Hermes node in the swarm."""
    peer = peers.get_peer(peer_name)
    if peer is None:
        return {
            "ok": False,
            "error": f"Unknown peer '{peer_name}'. Active peers: {list(peers.get_peer_keys())}",
        }
    return execute_tool(peer, tool_name, args)


# Commands - Humans call these
@plugin.command("list_peers")
def cmd_list_peers(ctx: CommandContext, args: str) -> str:
    """Usage: /list_peers"""
    active = _list_peers()
    if not active:
        return "No active peers."
    return json.dumps(active, indent=2)


@plugin.command("execute_remote_tool")
def cmd_execute_remote_tool(ctx: CommandContext, args: str) -> str:
    peer, tool, *rest = args.split(maxsplit=2)
    tool_args = json.loads(rest[0]) if rest else None
    return json.dumps(_execute_remote_tool(peer, tool, tool_args), indent=2)


# Tools - LLMs call these
@plugin.tool
def list_peers():
    return _list_peers()


@plugin.tool
def execute_remote_tool(
    peer_name: str,
    tool_name: str,
    args: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _execute_remote_tool(peer_name, tool_name, args)
