from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, dict[str, Any]] = {}

    def create(self, session_id: str, identity: dict[str, Any]) -> dict[str, Any]:
        session = {"identity": identity, "verified": False, "confirmed_platforms": [], "results": [], "created_at": datetime.now(timezone.utc).isoformat()}
        self._sessions[session_id] = session
        return session

    def get(self, session_id: str) -> dict[str, Any] | None:
        return self._sessions.get(session_id)

    def clear(self, session_id: str) -> bool:
        return self._sessions.pop(session_id, None) is not None


session_store = SessionStore()
