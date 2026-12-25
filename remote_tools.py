import json
import urllib.request
from typing import Any

from .helpers import auth_headers
from .registry import PeerEntry


def execute_tool(
    peer: PeerEntry,
    tool_name: str,
    args: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    url = f"http://{peer.ip}:{peer.port}/execute"
    data = json.dumps({"tool": tool_name, "args": args or {}}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", **auth_headers()},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return json.loads(res.read().decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
