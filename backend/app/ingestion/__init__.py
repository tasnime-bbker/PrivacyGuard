"""Ingestion PrivacyGuard : adapte la collecte brute en RawCapture. Propriétaire : Membre B."""

from .recherche_publique import (
    EntreeInvalide,
    capture_depuis_finding,
    captures_depuis_resultats,
)

__all__ = [
    "EntreeInvalide",
    "capture_depuis_finding",
    "captures_depuis_resultats",
]
