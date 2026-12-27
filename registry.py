import threading
import time
from dataclasses import dataclass
from enum import Enum

DEFAULT_TTL = 45


class SessionStatus(Enum):
    RUNNING = "🟢"
    FAILED = "🔴"
    STALLED = "⭕"
    FINISHED = "🔵"


@dataclass
class Session:
    status: SessionStatus
    title: str
    machine_mame: str


@dataclass
class PeerEntry:
    name: str
    ip: str
    port: int
    last_seen: float
    mcp_urls: list[str]
    sessions: list[Session]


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

    def set_peers(self, new_peers: dict[str, PeerEntry]):
        with self.__lock:
            self.__peers = new_peers

    def list_peers(self):
        with self.__lock:
            self._cleanup_unsafe()
            return {
                "peers": [
                    {
                        "name": p.name,
                        "ip": p.ip,
                        "port": p.port,
                        "mcp_urls": list(p.mcp_urls),
                    }
                    for p in self.__peers.values()
                ]
            }

    def heartbeat(self, peer: PeerEntry) -> None:
        with self.__lock:
            peer.last_seen = time.monotonic()
            self.__peers[peer.name] = peer

    def remove(self, name: str):
        with self.__lock:
            _ = self.__peers.pop(name, None)


peers: PeerTable = PeerTable()
