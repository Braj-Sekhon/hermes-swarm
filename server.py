import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from .registry import PeerTable


class PeerServer:
    def __init__(self, peers: PeerTable, port: int):
        self.port: int = port
        self.peers: PeerTable = peers
        self.server: HTTPServer | None = None

    def start(self):
        self.stop()
        self.server = HTTPServer(("0.0.0.0", self.port), BaseHTTPRequestHandler)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        print(f"[hermes-swarm] server started on port {self.port}")

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def heartbeat_received(self):
        pass

    def deregister_received(self):
        pass

    def peers_received(self):
        pass
