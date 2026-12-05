"""Tests de la mémoire des réponses utilisateur (déduplication des scans).

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.er import (
    DecisionEr,
    JournalDecisionsFichier,
    JournalDecisionsMemoire,
    ReponseUtilisateur,
    deja_tranche,
)

_HASH = "a" * 64


def _reponse(
    *, decision: DecisionEr = DecisionEr.confirme, user: str = "user_0001", content_hash: str = _HASH
) -> ReponseUtilisateur:
    return ReponseUtilisateur(
        user_id=user,
        content_hash=content_hash,
        decision=decision,
        horodatage=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_a_revoir_nest_pas_une_reponse() -> None:
    with pytest.raises(ValidationError):
        _reponse(decision=DecisionEr.a_revoir)


def test_horodatage_naif_refuse() -> None:
    with pytest.raises(ValidationError):
        ReponseUtilisateur(
            user_id="u", content_hash=_HASH, decision=DecisionEr.confirme,
            horodatage=datetime(2026, 1, 1),
        )


def test_hash_invalide_refuse() -> None:
    with pytest.raises(ValidationError):
        ReponseUtilisateur(
            user_id="u", content_hash="pas-un-hash", decision=DecisionEr.rejete,
            horodatage=datetime(2026, 1, 1, tzinfo=UTC),
        )


def test_journal_memoire_roundtrip() -> None:
    journal = JournalDecisionsMemoire()
    assert journal.reponse_connue("user_0001", _HASH) is None
    journal.enregistrer(_reponse())
    retrouvee = journal.reponse_connue("user_0001", _HASH)
    assert retrouvee is not None
    assert retrouvee.decision is DecisionEr.confirme


def test_journal_fichier_dernier_gagne(tmp_path) -> None:
    journal = JournalDecisionsFichier(tmp_path / "journal.jsonl")
    journal.enregistrer(_reponse(decision=DecisionEr.confirme))
    journal.enregistrer(_reponse(decision=DecisionEr.rejete))  # l'utilisateur change d'avis
    retrouvee = journal.reponse_connue("user_0001", _HASH)
    assert retrouvee is not None
    assert retrouvee.decision is DecisionEr.rejete


def test_journal_fichier_cle_distincte(tmp_path) -> None:
    journal = JournalDecisionsFichier(tmp_path / "journal.jsonl")
    journal.enregistrer(_reponse())
    assert journal.reponse_connue("user_0002", _HASH) is None
    assert journal.reponse_connue("user_0001", "b" * 64) is None


def test_deja_tranche_evite_la_resoumission(faire_capture) -> None:
    journal = JournalDecisionsMemoire()
    cap = faire_capture("sahar.bougares@example.com")
    assert deja_tranche(cap, "user_0001", journal) is None  # jamais vu
    journal.enregistrer(
        ReponseUtilisateur(
            user_id="user_0001", content_hash=cap.content_hash,
            decision=DecisionEr.confirme, horodatage=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    deja = deja_tranche(cap, "user_0001", journal)
    assert deja is not None
    assert deja.decision is DecisionEr.confirme
