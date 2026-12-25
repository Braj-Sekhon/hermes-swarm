import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from hermes_sdk import SetupContext

from .log import swarm_log, swarm_log_annoying
from .registry import PeerEntry, PeerTable

BLOCKED_TOOLS = {"execute_remote_tool"}


def is_gateway(ctx: SetupContext) -> bool:
    return (
        getattr(ctx.services, "process_role", None) == "gateway"
        or os.environ.get("_HERMES_GATEWAY") == "1"
        or ("gateway" in sys.argv and "run" in sys.argv)
    )


def is_supergateway_enabled(ctx: SetupContext) -> bool:
    return bool(ctx.services.settings.get("enable_supergateway", False))


def get_supergateway_command(ctx: SetupContext) -> str:
    return str(ctx.services.settings.get("supergateway_command", ""))


def get_supergateway_port(ctx: SetupContext) -> int:
    return int(ctx.services.settings.get("supergateway_port", 9958))


def get_supergateway_url(ctx: SetupContext, ip: str) -> str:
    if not is_supergateway_enabled(ctx):
        return ""
    return f"http://{ip}:{get_supergateway_port(ctx)}/mcp"


class PeerServer:
    def __init__(
        self,
        peers: PeerTable,
        port: int,
        ctx: SetupContext,
    ):
        self.port: int = port
        self.peers: PeerTable = peers
        self.ctx: SetupContext = ctx
        self.server: ThreadingHTTPServer | None = None
        self.sg_proc: subprocess.Popen[bytes] | None = None

    def start(self):
        self.stop()  # Prevent orphan threads from creation of new threads without cleanup of an old
        peer_server = self
        swarm_log(self.ctx, f"is gateway: {is_gateway(self.ctx)}")

        if not is_gateway(self.ctx):
            swarm_log(self.ctx, "not the gateway process; server not started")
            return

        if is_supergateway_enabled(self.ctx):
            cmd = get_supergateway_command(self.ctx).strip()
            if cmd:
                if "--port" not in cmd:
                    cmd = f"{cmd} --port {get_supergateway_port(self.ctx)}"
                self.sg_proc = subprocess.Popen(cmd, shell=True)

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                swarm_log_annoying(peer_server.ctx, format % args)

            def do_GET(self):
                if self.path == "/peers":
                    peer_server.peers_received(self)
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                if self.path == "/execute":
                    peer_server.execute_received(self)
                elif self.path == "/heartbeat":
                    peer_server.heartbeat_received(self)
                elif self.path == "/deregister":
                    peer_server.deregister_received(self)
                else:
                    self.send_response(404)
                    self.end_headers()

        self.server = ThreadingHTTPServer(("0.0.0.0", self.port), Handler)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        swarm_log(self.ctx, f"server started on port {self.port}")

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        if self.sg_proc and self.sg_proc.poll() is None:
            self.sg_proc.terminate()
            self.sg_proc = None

    def execute_received(self, req: BaseHTTPRequestHandler):
        length = int(req.headers.get("Content-Length") or 0)
        try:
            data = json.loads(req.rfile.read(length).decode("utf-8"))
            tool_name = data["tool"]
            args = data.get("args") or {}
            if isinstance(args, str):
                args = json.loads(args) if args else {}

            if tool_name in BLOCKED_TOOLS:
                result = {
                    "ok": False,
                    "error": f"'{tool_name}' cannot be called remotely",
                }
            else:
                from tools.registry import registry

                out = registry.dispatch(tool_name, args)
                if isinstance(out, str) and out.lstrip()[:1] in "{[":
                    try:
                        out = json.loads(out)
                    except Exception:
                        pass
                result = {"ok": True, "result": out}
        except Exception as exc:
            result = {"ok": False, "error": str(exc)}

        body = json.dumps(result, default=str).encode("utf-8")
        req.send_response(200)
        req.send_header("Content-Type", "application/json")
        req.send_header("Content-Length", str(len(body)))
        req.end_headers()
        req.wfile.write(body)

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
