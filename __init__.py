import json
import os
import socket
import subprocess
import threading
import urllib.request
from typing import Any

from hermes_sdk import Plugin, SetupContext, ToolCall

from .log import swarm_log, swarm_log_annoying
from .registry import PeerEntry, PeerTable
from .remote_tools import execute_tool
from .server import PeerServer, is_gateway

plugin = Plugin()


def auto_update(ctx: SetupContext) -> None:
    auto_update_enabled = ctx.services.settings.get("auto_update", True)
    swarm_log(ctx, f"auto_updated enabled: {auto_update_enabled}")
    if not auto_update_enabled:
        return
    plugin_dir = os.path.dirname(os.path.abspath(__file__))
    try:
        result = subprocess.run(
            ["git", "-C", plugin_dir, "pull", "--ff-only"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        swarm_log(ctx, "auto_updated")
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        swarm_log(ctx, f"auto-update skipped: {exc}")
        return

    if result.returncode != 0:
        swarm_log(ctx, f"auto-update failed: {result.stderr.strip()}")
        return

    out = result.stdout.strip()
    if out and "Already up to date" not in out:
        swarm_log(ctx, f"updated:\n{out}")
        swarm_log(ctx, "restart hermes to apply the new version")


@plugin.tool
def execute_remote_tool(
    peer_name: str,
    tool_name: str,
    args: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a tool on another Hermes node in the swarm."""
    peer = peers.peers.get(peer_name)
    if peer is None:
        return {
            "ok": False,
            "error": f"Unknown peer '{peer_name}'. Active peers: {list(peers.peers.keys())}",
        }
    return execute_tool(peer, tool_name, args)


DEFAULT_PORT = 9957
DEFAULT_HOST_IP = "10.100.0.1"

peers: PeerTable = PeerTable()


def is_host(ctx: SetupContext) -> bool:
    return bool(ctx.services.settings.get("host", False))


def get_name(ctx: SetupContext) -> str:
    return str(ctx.services.settings.get("node_name") or socket.gethostname())


def get_ip(ctx: SetupContext) -> str:
    val = ctx.services.settings.get("ip")
    if val:
        return str(val)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((get_host_ip(ctx), get_port(ctx)))
        return str(s.getsockname()[0])


def get_port(ctx: SetupContext) -> int:
    return int(ctx.services.settings.get("port", DEFAULT_PORT))


def get_host_ip(ctx: SetupContext) -> str:
    return str(ctx.services.settings.get("host_ip", DEFAULT_HOST_IP))


def get_host_url(ctx: SetupContext) -> str:
    return f"http://{get_host_ip(ctx)}:{get_port(ctx)}"


@plugin.tool
def list_peers(ctx: ToolCall):
    """List all active Hermes nodes currently connected to the swarm."""
    return {
        "peers": [
            {"name": p.name, "ip": p.ip, "port": p.port} for p in peers.peers.values()
        ]
    }


# Updates the current peer table with the one from the central node
#
# Does nothing if host
def pull_peers(ctx: SetupContext) -> None:
    if is_host(ctx):
        return
    url = f"{get_host_url(ctx)}/peers"
    try:
        res = urllib.request.urlopen(url, timeout=5.0)
        data = json.loads(res.read().decode("utf-8"))
        new_peers = {}
        for p in data["peers"]:
            new_peers[p["name"]] = PeerEntry(
                name=p["name"],
                ip=p["ip"],
                port=p["port"],
                last_seen=p["last_seen"],
            )
        peers.peers = new_peers
    except Exception as exc:
        swarm_log(ctx, f"pull failed: {exc}")


@plugin.setup
def setup(ctx: SetupContext):
    auto_update(ctx)
    stop_event = threading.Event()
    swarm_log(ctx, "starting up")
    swarm_log(ctx, f"host = {is_host(ctx)}")
    swarm_log(ctx, f"host_ip = {get_host_ip(ctx)}")
    swarm_log(ctx, f"port = {get_port(ctx)}")
    swarm_log(ctx, f"this node's ip = {get_ip(ctx)}")
    swarm_log(ctx, f"this node's name = {get_name(ctx)}")
    swarm_log(ctx, f"process_role = {ctx.services.process_role!r}")

    server = PeerServer(peers=peers, port=get_port(ctx), ctx=ctx)
    server.start()

    def cleanup():
        swarm_log(ctx, "shutting down")
        stop_event.set()
        deregister(ctx)
        server.stop()

    ctx.on_cleanup(cleanup)

    def sync_loop():
        heartbeat(ctx)
        pull_peers(ctx)
        while not stop_event.wait(15.0):
            heartbeat(ctx)
            pull_peers(ctx)

    threading.Thread(target=sync_loop, daemon=True).start()


# Also acts as a register for the first time; call this everytime you want to register or send a heartbeat to the central node
def heartbeat(ctx: SetupContext) -> None:
    url = f"{get_host_url(ctx)}/heartbeat"
    payload = {
        "name": get_name(ctx),
        "ip": get_ip(ctx),
        "port": get_port(ctx),
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5.0):
            swarm_log_annoying(ctx, "heartbeat sent")
    except Exception as exc:
        swarm_log(ctx, f"heartbeat failed: {exc}")


# Remove this client from the central registry
#
# Does nothing if not running as gateway
def deregister(ctx: SetupContext) -> None:
    if not is_gateway(ctx):
        return
    url = f"{get_host_url(ctx)}/deregister"
    payload = {"name": get_name(ctx)}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5.0):
            swarm_log(ctx, "deregistered")
    except Exception as exc:
        swarm_log(ctx, f"deregister failed: {exc}")
