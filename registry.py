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

    def cleanup(self) -> None:
        now = time.monotonic()
        self.peers = {
            name: peer
            for name, peer in self.peers.items()
            if peer.last_seen + self.ttl >= now
        }

    def heartbeat(self, peer: PeerEntry) -> None:
        self.peers[peer.name] = peer

    def remove(self, name: str):
        _ = self.peers.pop(name, None)
