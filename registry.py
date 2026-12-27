import json
import threading
import time
import urllib.request
from dataclasses import dataclass
from typing import Any

from .helpers import auth_headers, get_host_url, is_host
from .log import swarm_log
from .types import ContextType

DEFAULT_TTL = 45


@dataclass
class PeerEntry:
    name: str
    ip: str
    port: int
    last_seen: float
    mcp_urls: list[str]
    sessions: list[dict[str, Any]]


class PeerTable:
    def __init__(self, ttl: float = DEFAULT_TTL) -> None:
        self.ttl: float = ttl
        self.__peers: dict[str, PeerEntry] = {}
        self.__lock = threading.Lock()

    # Does not lock the peer table
    def _cleanup_unsafe(self) -> None:
        now = time.monotonic()
        self.__peers = {
            name: peer
            for name, peer in self.__peers.items()
            if peer.last_seen + self.ttl >= now
        }

    def cleanup(self) -> None:
        with self.__lock:
            self._cleanup_unsafe()

    def get_peer(self, peer_name: str) -> PeerEntry | None:
        with self.__lock:
            return self.__peers.get(peer_name, None)

    def get_peer_keys(self):
        with self.__lock:
            return list(self.__peers.keys())

    def get_peer_values(self):
        with self.__lock:
            return list(self.__peers.values())

    def _set_peers_unsafe(self, new_peers: dict[str, PeerEntry]):
        self.__peers = new_peers

    def set_peers(self, new_peers: dict[str, PeerEntry]):
        with self.__lock:
            self._set_peers_unsafe(new_peers)

    def _pull_peers_unsafe(self, ctx: ContextType) -> None:
        if is_host(ctx):
            return
        url = f"{get_host_url(ctx)}/peers"
        try:
            req = urllib.request.Request(url, headers=auth_headers())
            res = urllib.request.urlopen(req, timeout=5.0)
            data = json.loads(res.read().decode("utf-8"))
            new_peers = {}
            for p in data["peers"]:
                mcp_urls = p.get("mcp_urls")
                sessions = p.get("sessions")
                new_peers[p["name"]] = PeerEntry(
                    name=p["name"],
                    ip=p["ip"],
                    port=p["port"],
                    last_seen=time.monotonic(),
                    mcp_urls=mcp_urls if isinstance(mcp_urls, list) else [],
                    sessions=sessions if isinstance(sessions, list) else [],
                )
            self.__peers = new_peers
        except Exception as exc:
            swarm_log(ctx, f"fetch failed: {exc}")

    def pull_peers(self, ctx: ContextType) -> None:
        with self.__lock:
            self._pull_peers_unsafe(ctx)

    def _list_peers_unsafe(self):
        return {
            "peers": [
                {
                    "name": p.name,
                    "ip": p.ip,
                    "port": p.port,
                    "mcp_urls": list(p.mcp_urls),
                    "sessions": list(p.sessions),
                }
                for p in self.__peers.values()
            ]
        }

    def list_peers(self, ctx: ContextType):
        with self.__lock:
            self._cleanup_unsafe()
            self._pull_peers_unsafe(ctx)
            return self._list_peers_unsafe()

    def heartbeat(self, peer: PeerEntry) -> None:
        with self.__lock:
            peer.last_seen = time.monotonic()
            self.__peers[peer.name] = peer

    def remove(self, name: str):
        with self.__lock:
            _ = self.__peers.pop(name, None)


peers: PeerTable = PeerTable()
