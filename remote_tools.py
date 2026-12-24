import json
import urllib.request
from typing import Any

from .registry import PeerEntry

BLOCKED_TOOLS = {"execute_remote_tool"}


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
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return json.loads(res.read().decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def run_local_tool(
    services: Any,
    tool_name: str,
    args: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if tool_name in BLOCKED_TOOLS:
        return {"ok": False, "error": f"'{tool_name}' cannot be called remotely"}
    try:
        return {"ok": True, "result": services.tools.call(tool_name, args or {})}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
