"""Accès en LECTURE aux sessions de collecte de A.

Le code de A n'est pas modifié : on lit son magasin de sessions et on reprend sa
règle de propriété (`owned_session` de `main.py`) sans importer `main.py`.
"""

from __future__ import annotations

import json
from typing import Any

from app.services.auth import principal
from app.services.scan_archive import LOCAL_USER
from app.services.session_results import save_session_results
from app.services.session_store import session_store


class AccesSessionsA:
    def session(self, session_id: str) -> dict[str, Any] | None:
        """La session si elle appartient au demandeur (même règle que A), sinon None."""
        session = session_store.get(session_id)
        compte = principal.get()
        if session is None or (compte.id if compte else None) != session.get("owner_id"):
            return None
        return session

    def existe(self, session_id: str) -> bool:
        return session_store.get(session_id) is not None

    def proprietaire(self, session: dict[str, Any]) -> str:
        return session.get("owner_id") or LOCAL_USER

    def collecte_en_cours(self, session: dict[str, Any]) -> bool:
        return any(not tache.done() for tache in session.get("tasks", {}).values())

    def instantane(self, session_id: str, session: dict[str, Any]) -> dict[str, Any]:
        """Résultats de la collecte, comme A les rend en JSON (`/results/{id}/json`)."""
        return json.loads(save_session_results(session_id, session))
