import json
import urllib.request
from typing import Any

from hermes_sdk import ToolCall

from . import plugin
from .helpers import *
from .registry import peers
from .remote_tools import execute_tool
from .session import Session, get_session_status
from .types import ContextType


# Definitions - The real work of the functions
def _list_peers(ctx: ContextType):
    """Return the active peer table as a list of dicts (name, ip, port, mcp_urls)."""
    return peers.list_peers(ctx)


def _execute_remote_tool(
    peer_name: str,
    tool_name: str,
    args: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a registered Hermes tool on another node in the swarm (uses the same tool names as your local tools).

    Do NOT pass raw shell commands like 'ls', 'dir', or 'mkdir' as tool_name.
    To run a shell command on a remote peer, use tool_name="terminal" and args={"command": "df -h"}.
    """
    peer = peers.get_peer(peer_name)
    if peer is None:
        return {
            "ok": False,
            "error": f"Unknown peer '{peer_name}'. Active peers: {list(peers.get_peer_keys())}",
        }
    return execute_tool(peer, tool_name, args)


def _post_chat(ctx: ContextType, text: str) -> dict[str, Any]:
    """Post a message to the global swarm chat room."""
    url = f"{get_host_url(ctx)}/chat"
    payload = {"sender": get_name(ctx), "text": text}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **auth_headers()},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5.0) as res:
            return json.loads(res.read().decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _read_chat(ctx: ContextType, since_id: int = 0, limit: int = 100) -> dict[str, Any]:
    """Read messages from the global swarm chat room since a given message id."""
    url = f"{get_host_url(ctx)}/chat?since_id={int(since_id)}&limit={int(limit)}"
    req = urllib.request.Request(url, headers=auth_headers())
    try:
        with urllib.request.urlopen(req, timeout=5.0) as res:
            return json.loads(res.read().decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _call_mcp(
    url: str,
    method: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Call a peer's MCP URL returned by list_peers (http://...:9958/.../mcp).

    Auth token is attached automatically. Use method='tools/list' to list
    tools or method='tools/call' with params={'name': ..., 'arguments': {...}}
    to run one. Handles both plain JSON and SSE ('data: ' line) responses.
    """
    payload: dict[str, Any] = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        payload["params"] = params
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            **auth_headers(),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5.0) as res:
            body = res.read().decode("utf-8")
        for line in body.splitlines():
            if line.startswith("data: "):
                return {"ok": True, "response": json.loads(line[6:])}
        return {"ok": True, "response": json.loads(body)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _prompt_peer(
    ctx: ContextType, peer_name: str, prompt: str, is_goal: bool = False
) -> dict[str, Any]:
    """Send a prompt to another Hermes node (hermes -z).

    Fire-and-forget: returns as soon as the prompt is started. Set
    is_goal=True to prepend '/goal -- ' for a persistent multi-turn goal.
    """
    peer = peers.get_peer(peer_name)
    if peer is None:
        return {
            "ok": False,
            "error": f"Unknown peer '{peer_name}'. Active peers: {list(peers.get_peer_keys())}",
        }
    url = f"http://{peer.ip}:{peer.port}/prompt"
    if is_goal:
        prompt = "/goal -- " + prompt
    payload = {"prompt": prompt}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **auth_headers()},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5.0) as res:
            return json.loads(res.read().decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# Commands - Humans call these
def _fmt_error(res: dict[str, Any]) -> str | None:
    """Return a clean error line if the response is not ok, else None."""
    if res.get("ok"):
        return None
    return f"Error: {res.get('error', 'unknown error')}"


@plugin.command("list_peers")
def cmd_list_peers(ctx: ContextType, args: str) -> str:
    """List all active Hermes nodes in the swarm. Usage: /list_peers"""
    active = _list_peers(ctx)
    if not active["peers"]:
        return "No active peers."
    lines: list[str] = []
    for p in active["peers"]:
        lines.append(
            f"{p['name']}  {p['ip']}:{p['port']}  sessions: {len(p['sessions'])}"
        )
        for url in p.get("mcp_urls", []):
            lines.append(f"    mcp: {url}")
    return "\n".join(lines)


@plugin.command("execute_remote_tool")
def cmd_execute_remote_tool(ctx: ContextType, args: str) -> str:
    """Run a tool on another node. Usage: /execute_remote_tool <peer> <tool> [json_args]"""
    peer, tool, *rest = args.split(maxsplit=2)
    tool_args = json.loads(rest[0]) if rest else None
    res = _execute_remote_tool(peer, tool, tool_args)
    if err := _fmt_error(res):
        return err
    return json.dumps(res.get("result"), indent=2)


@plugin.command("post_chat")
def cmd_post_chat(ctx: ContextType, args: str) -> str:
    """Post a message to the swarm chat. Usage: /post_chat <message>"""
    res = _post_chat(ctx, args)
    if err := _fmt_error(res):
        return err
    return f"Posted to chat (id {res.get('message', {}).get('id')})."


@plugin.command("read_chat")
def cmd_read_chat(ctx: ContextType, args: str) -> str:
    """Read swarm chat messages. Usage: /read_chat [since_id] [limit]"""
    parts = args.split()
    since_id = int(parts[0]) if len(parts) > 0 else 0
    limit = int(parts[1]) if len(parts) > 1 else 100
    res = _read_chat(ctx, since_id=since_id, limit=limit)
    if err := _fmt_error(res):
        return err
    messages = res.get("messages", [])
    if not messages:
        return "No new messages."
    lines = [f"[{m['id']}] {m['sender']}: {m['text']}" for m in messages]
    lines.append(f"-- latest id: {res.get('latest_id')}")
    return "\n".join(lines)


@plugin.command("call_mcp")
def cmd_call_mcp(ctx: ContextType, args: str) -> str:
    """Call a peer's MCP endpoint. Usage: /call_mcp <url> <method> [json_params]"""
    parts = args.split(maxsplit=2)
    if len(parts) < 2:
        return "Usage: /call_mcp <url> <method> [json_params]"
    url, method = parts[0], parts[1]
    params = json.loads(parts[2]) if len(parts) > 2 else None
    res = _call_mcp(url, method, params)
    if err := _fmt_error(res):
        return err
    return json.dumps(res.get("response"), indent=2)


@plugin.command("prompt_peer")
def cmd_prompt_peer(ctx: ContextType, args: str) -> str:
    """Send a one-shot prompt to another node. Usage: /prompt_peer <peer> <prompt> (prefix '/goal ' for a persistent goal)"""
    peer, prompt = args.split(maxsplit=1)
    is_goal = prompt.startswith("/goal ")
    if is_goal:
        prompt = prompt.removeprefix("/goal ")
    res = _prompt_peer(ctx, peer, prompt, is_goal)
    if err := _fmt_error(res):
        return err
    return f"Prompt sent to {peer} (pid {res.get('pid')})."


@plugin.command("get_sessions")
def cmd_get_sessions(ctx: ContextType, args: str) -> str:
    """Retrieve a clean list of sessions that all peers are working on. Usage /get_sessions [peer_name]"""
    peers.pull_peers(ctx)
    peer_name = args.strip() or None
    if peer_name is not None:
        peer = peers.get_peer(peer_name)
        if peer is None:
            return f"Unknown peer '{peer_name}'. Active peers: {peers.get_peer_keys()}"
        peer_list = [peer]
    else:
        peer_list = peers.get_peer_values()

    lines: list[str] = []
    for p in peer_list:
        lines.append(f"\n=== {p.name} ===")
        if not p.sessions:
            lines.append("(no sessions)")
        for s in p.sessions:
            try:
                status = get_session_status(Session(**s)).value
            except Exception:
                status = "?"
            title = s.get("title") or "(untitled)"
            reason = s.get("end_reason") or ""
            lines.append(f"{status} {title} [{s.get('id')}] {reason}".rstrip())
    return "\n".join(lines)


# Tools - LLMs call these
@plugin.tool
def list_peers(ctx: ToolCall):
    """List all active Hermes nodes currently connected to the swarm."""
    return _list_peers(ctx)


@plugin.tool
def execute_remote_tool(
    peer_name: str,
    tool_name: str,
    args: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a registered Hermes tool on another node in the swarm (uses the same tool names as your local tools).

    Do NOT pass raw shell commands like 'ls', 'dir', or 'mkdir' as tool_name.
    To run a shell command on a remote peer, use tool_name="terminal" and args={"command": "df -h"}.
    """
    return _execute_remote_tool(peer_name, tool_name, args)


@plugin.tool
def post_chat(ctx: ToolCall, text: str) -> dict[str, Any]:
    """Post a message to the global swarm chat room."""
    return _post_chat(ctx, text)


@plugin.tool
def read_chat(ctx: ToolCall, since_id: int = 0, limit: int = 100) -> dict[str, Any]:
    """Read messages from the global swarm chat room since a given message id."""
    return _read_chat(ctx, since_id, limit)


@plugin.tool
def call_mcp(
    url: str,
    method: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Call a peer's MCP URL returned by list_peers (http://...:9958/.../mcp). Use this instead of manage_connections. Auth token is attached automatically. Use method='tools/list' to list tools or method='tools/call' with params={'name': ..., 'arguments': {...}} to run one."""
    return _call_mcp(url, method, params)


@plugin.tool
def prompt_peer(
    ctx: ToolCall, peer_name: str, prompt: str, is_goal: bool = False
) -> dict[str, Any]:
    """Send a prompt to another Hermes node (hermes -z). Fire-and-forget: returns as soon as the prompt is started. Set is_goal=True to prepend '/goal -- ' for a persistent multi-turn goal."""
    return _prompt_peer(ctx, peer_name, prompt, is_goal)
