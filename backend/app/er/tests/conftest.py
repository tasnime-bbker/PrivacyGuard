"""Fixtures communes des tests ER — profils et captures synthétiques, AUCUN modèle.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.contracts_models import CaptureMode, CaptureSource, RawCapture, sha256_hex
from app.er import ProfilUtilisateur


@pytest.fixture
def profil_cible() -> ProfilUtilisateur:
    """Profil de l'utilisateur déclaré (inspiré de `fixtures/identities/user_0001`)."""
    return ProfilUtilisateur(
        user_id="user_0001",
        emails=frozenset({"sahar.bougares@example.com"}),
        phones=frozenset({"20123456"}),
        handles=frozenset({"sahar_fst", "sahar.bougares"}),
        cities=frozenset({"Tunis", "تونس"}),
        employers=frozenset({"SoftTech SARL"}),
        schools=frozenset({"Faculté des Sciences de Tunis"}),
        names=frozenset({"Sahar Bougares", "Sahar Bouqares", "سحر بوقارس", "sa7ar bou9ares"}),
        addresses=frozenset({"12 rue de Carthage", "12 نهج قرطاج"}),
    )


@pytest.fixture
def faire_capture():
    """Fabrique une `RawCapture` valide à partir d'un texte (hash calculé)."""

    def _faire(raw_text: str, *, title: str = "Fiche", lang: str = "fr") -> RawCapture:
        return RawCapture(
            id="cap_test",
            user_id="user_0001",
            source=CaptureSource(
                url="https://ex.example/x", domain="ex.example", mode=CaptureMode.search_api
            ),
            fetched_at=datetime(2026, 1, 1, tzinfo=UTC),
            title=title,
            lang=lang,
            raw_text=raw_text,
            content_hash=sha256_hex(raw_text),
            retention_until=datetime(2026, 4, 1, tzinfo=UTC),
        )

    return _faire
