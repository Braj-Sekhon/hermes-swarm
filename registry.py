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

    # Does not lock the peer table
    def _cleanup_unsafe(self) -> None:
        now = time.monotonic()
        self.peers = {
            name: peer
            for name, peer in self.peers.items()
            if peer.last_seen + self.ttl >= now
        }

    def cleanup(self) -> None:
        with self.lock:
            self._cleanup_unsafe()

    def get_peer(self, peer_name: str) -> PeerEntry | None:
        with self.lock:
            return self.peers.get(peer_name, None)

    def list_peers(self):
        with self.lock:
            self._cleanup_unsafe()
            return {
                "peers": [
                    {
                        "name": p.name,
                        "ip": p.ip,
                        "port": p.port,
                        "mcp_urls": list(p.mcp_urls),
                    }
                    for p in self.peers.values()
                ]
            }

    def heartbeat(self, peer: PeerEntry) -> None:
        with self.lock:
            peer.last_seen = time.monotonic()
            self.peers[peer.name] = peer

    def remove(self, name: str):
        with self.lock:
            _ = self.peers.pop(name, None)
