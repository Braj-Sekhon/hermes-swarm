import json
import os
import shutil
import subprocess
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .helpers import *
from .log import swarm_log, swarm_log_annoying
from .registry import PeerEntry, PeerTable
from .types import ContextType

BLOCKED_TOOLS = {"execute_remote_tool"}

MAX_CHAT_HISTORY = 1000
MAX_CHAT_LIMIT = 100


class PeerServer:
    def __init__(
        self,
        peers: PeerTable,
        port: int,
        ctx: ContextType,
    ):
        self.port: int = port
        self.peers: PeerTable = peers
        self.ctx: ContextType = ctx
        self.server: ThreadingHTTPServer | None = None
        self.sg_proc: subprocess.Popen[bytes] | None = None
        self.chat_lock = threading.Lock()
        self.chat_log: list[dict[str, Any]] = []
        self.chat_next_id = 1

    def start(self):
        self.stop()  # Prevent orphan threads from creation of new threads without cleanup of an old
        peer_server = self
        swarm_log(self.ctx, f"is gateway: {is_gateway(self.ctx)}")

        if not is_gateway(self.ctx):
            swarm_log(self.ctx, "not the gateway process; server not started")
            return

        if is_supergateway_enabled(self.ctx):
            cfg_path = ensure_supergateway_config(self.ctx)
            cmd = get_supergateway_command(self.ctx).strip()
            swarm_log(self.ctx, f"raw supergateway command: {cmd}")
            if cmd:
                if "--config" not in cmd:
                    cmd = f'{cmd} --config "{cfg_path}"'
                if "--port" not in cmd:
                    cmd = f"{cmd} --port {get_supergateway_port(self.ctx)}"
                if "--exitWithProcess" not in cmd:
                    cmd = f"{cmd} --exitWithProcess {os.getpid()}"
                env = dict(os.environ)
                token = get_auth_token(self.ctx)
                if token:
                    env["SUPERGATEWAY_API_KEY"] = token
                else:
                    env.pop("SUPERGATEWAY_API_KEY", None)
                swarm_log(self.ctx, f"supergateway config: {cfg_path}")
                swarm_log(
                    self.ctx, f"supergateway api key: {'set' if token else 'none'}"
                )
                swarm_log(self.ctx, f"starting supergateway: {cmd}")
                self.sg_proc = subprocess.Popen(
                    cmd, shell=True, env=env, stdin=subprocess.DEVNULL
                )
            else:
                swarm_log(
                    self.ctx,
                    "supergateway enabled but supergateway_command is empty; not started",
                )

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                swarm_log_annoying(peer_server.ctx, format % args)

            def do_GET(self):
                if not is_authorized_request(peer_server.ctx, self):
                    self.send_response(401)
                    self.end_headers()
                    return
                if self.path == "/peers":
                    peer_server.peers_received(self)
                elif self.path.split("?")[0] == "/chat":
                    peer_server.chat_received(self)
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                if not is_authorized_request(peer_server.ctx, self):
                    self.send_response(401)
                    self.end_headers()
                    return
                if self.path == "/execute":
                    peer_server.execute_received(self)
                elif self.path == "/heartbeat":
                    peer_server.heartbeat_received(self)
                elif self.path == "/deregister":
                    peer_server.deregister_received(self)
                elif self.path == "/chat":
                    peer_server.chat_post_received(self)
                elif self.path == "/prompt":
                    peer_server.prompt_received(self)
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

    def prompt_received(self, req: BaseHTTPRequestHandler):
        length = int(req.headers.get("Content-Length") or 0)
        try:
            data = json.loads(req.rfile.read(length).decode("utf-8"))
            prompt = str(data["prompt"])
            # One-shot: start hermes in the background and return immediately
            proc = subprocess.Popen([shutil.which("hermes") or "hermes", "-z", prompt])
            result = {"ok": True, "pid": proc.pid}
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
        mcp_urls = data.get("mcp_urls")
        sessions = data.get("sessions")

        self.peers.heartbeat(
            PeerEntry(
                name=data["name"],
                ip=data["ip"],
                port=data["port"],
                last_seen=time.monotonic(),
                mcp_urls=mcp_urls if isinstance(mcp_urls, list) else [],
                sessions=sessions if isinstance(sessions, list) else [],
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

    def chat_post_received(self, req: BaseHTTPRequestHandler):
        length = int(req.headers.get("Content-Length") or 0)
        try:
            data = json.loads(req.rfile.read(length).decode("utf-8"))
            sender = str(data["sender"])
            text = str(data["text"])
            with self.chat_lock:
                message = {
                    "id": self.chat_next_id,
                    "sender": sender,
                    "timestamp": time.time(),
                    "text": text,
                }
                self.chat_next_id += 1
                self.chat_log.append(message)
                if len(self.chat_log) > MAX_CHAT_HISTORY:
                    self.chat_log = self.chat_log[-MAX_CHAT_HISTORY:]
            result = {"ok": True, "message": message}
        except Exception as exc:
            result = {"ok": False, "error": str(exc)}

        body = json.dumps(result, default=str).encode("utf-8")
        req.send_response(200)
        req.send_header("Content-Type", "application/json")
        req.send_header("Content-Length", str(len(body)))
        req.end_headers()
        req.wfile.write(body)

    def chat_received(self, req: BaseHTTPRequestHandler):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(req.path).query)
        try:
            since_id = int(query.get("since_id", ["0"])[0])
            limit = int(query.get("limit", [str(MAX_CHAT_LIMIT)])[0])
        except ValueError:
            since_id = 0
            limit = MAX_CHAT_LIMIT
        limit = max(1, min(limit, MAX_CHAT_LIMIT))

        with self.chat_lock:
            messages = [m for m in self.chat_log if m["id"] > since_id][-limit:]
            latest_id = self.chat_log[-1]["id"] if self.chat_log else 0
        result = {"ok": True, "messages": messages, "latest_id": latest_id}

        body = json.dumps(result, default=str).encode("utf-8")
        req.send_response(200)
        req.send_header("Content-Type", "application/json")
        req.send_header("Content-Length", str(len(body)))
        req.end_headers()
        req.wfile.write(body)

    def peers_received(self, req: BaseHTTPRequestHandler):
        self.peers.cleanup()

        peer_list = []
        for p in self.peers.get_peer_values():
            peer_list.append(
                {
                    "name": p.name,
                    "ip": p.ip,
                    "port": p.port,
                    "last_seen": p.last_seen,
                    "mcp_urls": p.mcp_urls,
                    "sessions": p.sessions,
                }
            )

        body = json.dumps({"peers": peer_list}).encode("utf-8")
        req.send_response(200)
        req.send_header("Content-Type", "application/json")
        req.send_header("Content-Length", str(len(body)))
        req.end_headers()
        req.wfile.write(body)
