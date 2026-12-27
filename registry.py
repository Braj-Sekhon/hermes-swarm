import threading
import time
from dataclasses import dataclass

DEFAULT_TTL = 45


@dataclass
class PeerEntry:
    name: str
    ip: str
    port: int
    last_seen: float
    mcp_urls: list[str]


class PeerTable:
    def __init__(self, ttl: float = DEFAULT_TTL) -> None:
        self.ttl: float = ttl
        self.peers: dict[str, PeerEntry] = {}
        self.lock = threading.Lock()

    def cleanup(self) -> None:
        with self.lock:
            now = time.monotonic()
            self.peers = {
                name: peer
                for name, peer in self.peers.items()
                if peer.last_seen + self.ttl >= now
            }

    def heartbeat(self, peer: PeerEntry) -> None:
        with self.lock:
            self.peers[peer.name] = peer

    def remove(self, name: str):
        with self.lock:
            _ = self.peers.pop(name, None)
