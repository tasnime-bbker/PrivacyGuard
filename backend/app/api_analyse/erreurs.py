"""Réponses d'erreur de l'espace d'analyse, dans la forme de A.

`{"error": {"code", "message"}}`, rendues en `JSONResponse` et non levées : le
gestionnaire de A transforme tout 409 levé en `CHECK_STOPPED`, ce qui ferait perdre
le code.
"""

from __future__ import annotations

from fastapi.responses import JSONResponse


def erreur(statut: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=statut, content={"error": {"code": code, "message": message}})


SESSION_ABSENTE = (404, "SESSION_ABSENTE", "Session de collecte introuvable.")
MASQUAGE_INDISPONIBLE = (503, "MASQUAGE_INDISPONIBLE",
                         "Le masquage n'est pas installé : aucune analyse n'est possible.")


def session_absente() -> JSONResponse:
    return erreur(*SESSION_ABSENTE)


def masquage_indisponible() -> JSONResponse:
    return erreur(*MASQUAGE_INDISPONIBLE)
