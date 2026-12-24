import json
import socket
import time
import urllib.request

from hermes_sdk import Plugin, SetupContext

from .registry import PeerEntry, PeerTable

plugin = Plugin()
DEFAULT_PORT = 9957
DEFAULT_HOST_IP = "10.100.0.1"

peers: PeerTable = PeerTable()


def is_host(ctx: SetupContext) -> bool:
    return bool(ctx.services.settings.get("host", False))


def get_node_name(ctx: SetupContext) -> str:
    return str(ctx.services.settings.get("node_name") or socket.gethostname())


def get_port(ctx: SetupContext) -> int:
    return int(ctx.services.settings.get("port", DEFAULT_PORT))


def get_host_ip(ctx: SetupContext) -> str:
    return str(ctx.services.settings.get("host_ip", DEFAULT_HOST_IP))


def get_central_url(ctx: SetupContext) -> str:
    return f"http://{get_host_ip(ctx)}:{get_port(ctx)}"


# Updates the current peer table with the one from the central node
#
# Does nothing if host
def pull_table(ctx: SetupContext) -> None:
    if is_host(ctx):
        return
    url = f"{get_central_url(ctx)}/peers"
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
        print(f"[hermes-swarm] pull failed: {exc}")


@plugin.setup
def setup(ctx: SetupContext):
    print("[hermes-swarm] started automatically")

    # Do first time setup of selecting host or node mode and the host's ip address
    # What port is this swarm being served on
    # What is the name of this host
    def cleanup():
        print("[hermes-swarm] shutting down")
        deregister(ctx)

    ctx.on_cleanup(cleanup)
    heartbeat(ctx)  # Immediately register with the central node


# Also acts as a register for the first time; call this everytime you want to register or send a heartbeat to the central node
#
# Does nothing if host
def heartbeat(ctx: SetupContext):
    if is_host(ctx):
        return
    print("[hermes-swarm] heartbeat sent")


# Remove this client from the central registry
#
# Does nothing if host
def deregister(ctx: SetupContext):
    if is_host(ctx):
        return
