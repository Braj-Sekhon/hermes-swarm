import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from .registry import PeerEntry, PeerTable


class PeerServer:
    def __init__(self, peers: PeerTable, port: int):
        self.port: int = port
        self.peers: PeerTable = peers
        self.server: HTTPServer | None = None

    def start(self):
        self.stop()
        peer_server = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/peers":
                    peer_server.peers_received(self)
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                if self.path == "/heartbeat":
                    peer_server.heartbeat_received(self)
                elif self.path == "/deregister":
                    peer_server.deregister_received(self)
                else:
                    self.send_response(404)
                    self.end_headers()

        self.server = HTTPServer(("0.0.0.0", self.port), Handler)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        print(f"[hermes-swarm] server started on port {self.port}")

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def heartbeat_received(self, req: BaseHTTPRequestHandler):
        length = int(req.headers.get("Content-Length") or 0)
        data = json.loads(req.rfile.read(length).decode("utf-8"))

        self.peers.heartbeat(
            PeerEntry(
                name=data["name"],
                ip=data["ip"],
                port=data["port"],
                last_seen=time.monotonic(),
            )
        )

        req.send_response(200)
        req.end_headers()

    def deregister_received(self, req: BaseHTTPRequestHandler):
        length = int(req.headers.get("Content-Length") or 0)
        data = json.loads(req.rfile.read(length).decode("utf-8"))

        self.peers.remove(data["name"])

        req.send_response(200)
        req.end_headers()

    def peers_received(self, req: BaseHTTPRequestHandler):
        self.peers.cleanup()

        peer_list = []
        for p in self.peers.peers.values():
            peer_list.append(
                {
                    "name": p.name,
                    "ip": p.ip,
                    "port": p.port,
                    "last_seen": p.last_seen,
                }
            )

        body = json.dumps({"peers": peer_list}).encode("utf-8")
        req.send_response(200)
        req.send_header("Content-Type", "application/json")
        req.send_header("Content-Length", str(len(body)))
        req.end_headers()
        req.wfile.write(body)
