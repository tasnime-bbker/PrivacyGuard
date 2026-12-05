"""Tests de la construction du profil depuis les identifiants vérifiés.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.contracts_models import IdentifierKind, VerifiedIdentifier
from app.er import ProfilUtilisateur


def _vi(kind: IdentifierKind, value: str) -> VerifiedIdentifier:
    return VerifiedIdentifier(
        user_id="user_0001", kind=kind, value=value,
        verified_at=datetime(2026, 1, 1, tzinfo=UTC), method="synthetic",
    )


def test_depuis_identifiants_agrege_et_normalise() -> None:
    profil = ProfilUtilisateur.depuis_identifiants(
        [
            _vi(IdentifierKind.email, "sahar.bougares@example.com"),
            _vi(IdentifierKind.phone, "20 123 456"),       # sera normalisé
            _vi(IdentifierKind.name, "Sahar Bougares"),
            _vi(IdentifierKind.city, "Tunis"),
        ],
        adresses=["12 rue de Carthage"],
        villes_supplementaires=["تونس"],
    )
    assert profil.user_id == "user_0001"
    assert profil.phones == frozenset({"20123456"})          # 5 formats -> forme nationale
    assert "sahar.bougares@example.com" in profil.emails
    assert "12 rue de Carthage" in profil.addresses
    assert {"Tunis", "تونس"} <= profil.cities


def test_profil_vide_n_allume_rien() -> None:
    # Un ensemble de référence vide ne doit jamais provoquer de correspondance.
    profil = ProfilUtilisateur(user_id="user_0001")
    assert profil.emails == frozenset()
    assert profil.phones == frozenset()
