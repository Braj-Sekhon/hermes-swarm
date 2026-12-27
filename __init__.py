import json
import os
import subprocess
import threading
import urllib.request
from typing import Any

from hermes_sdk import Plugin, SetupContext, ToolCall

from .helpers import *
from .log import swarm_log, swarm_log_annoying
from .registry import PeerEntry, peers
from .server import PeerServer

plugin = Plugin()
from .tools import *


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


# Updates the current peer table with the one from the central node
#
# Does nothing if host
def pull_peers(ctx: SetupContext) -> None:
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
            )
        peers.set_peers(new_peers)
    except Exception as exc:
        swarm_log(ctx, f"pull failed: {exc}")


@plugin.setup
def setup(ctx: SetupContext):
    auto_update(ctx)
    set_auth_token(get_auth_token(ctx))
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
        "mcp_urls": get_mcp_servers(ctx),
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **auth_headers()},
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
        headers={"Content-Type": "application/json", **auth_headers()},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5.0):
            swarm_log(ctx, "deregistered")
    except Exception as exc:
        swarm_log(ctx, f"deregister failed: {exc}")
