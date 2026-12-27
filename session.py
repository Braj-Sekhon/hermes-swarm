import os
import sqlite3
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

DEFAULT_SESSION_MAX = 60 * 30
FAIL_KEYWORDS = (
    "fail",
    "error",
    "exception",
    "timeout",
    "crash",
    "interrupt",
    "expired",
)


class Session_Status(StrEnum):
    RUNNING = "🟢"
    FAILED = "🔴"
    STALLED = "⭕"
    FINISHED = "🔵"


@dataclass
class Session:
    id: str
    title: str | None
    age: int
    ended_at: int | None
    end_reason: str | None


def get_session_status(session: Session) -> Session_Status:
    if session.ended_at is None:
        if session.age > DEFAULT_SESSION_MAX:
            return Session_Status.STALLED
        return Session_Status.RUNNING
    reason = (session.end_reason or "").lower()
    if any(k in reason for k in FAIL_KEYWORDS):
        return Session_Status.FAILED
    return Session_Status.FINISHED


def get_sessions(limit: int = 20) -> list[Session]:
    db = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes") / "state.db"
    if not db.is_file() and (local := os.environ.get("LOCALAPPDATA")):
        db = Path(local) / "hermes" / "state.db"
    if not db.is_file():
        return []

    now = time.time()
    with sqlite3.connect(
        f"{db.resolve().as_uri()}?mode=ro", uri=True, timeout=2.0
    ) as conn:
        rows = conn.execute(
            """
            SELECT id, title, started_at, ended_at, end_reason,
                   COALESCE((SELECT MAX(timestamp) FROM messages WHERE session_id = sessions.id), started_at)
            FROM sessions
            ORDER BY 6 DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [
        Session(
            id=r[0],
            title=r[1],
            age=max(0, int(now - (r[5] or r[2] or now))),
            ended_at=int(r[3]) if r[3] is not None else None,
            end_reason=r[4],
        )
        for r in rows
    ]
