"""Journal des réponses « c'est moi / pas moi », avec effacement par utilisateur."""

from __future__ import annotations

import json

from app.er import DecisionEr, ReponseUtilisateur

from ..decisions import JournalAnalyse
from .conftest import QUAND, USER

AUTRE = "00000000-0000-0000-0000-00000000b002"
H1, H2 = "1" * 64, "2" * 64


def _reponse(user: str, empreinte: str, decision: DecisionEr) -> ReponseUtilisateur:
    return ReponseUtilisateur(user_id=user, content_hash=empreinte, decision=decision,
                              horodatage=QUAND)


def test_effacer_ne_retire_que_l_utilisateur_vise(tmp_path) -> None:
    journal = JournalAnalyse(tmp_path / "decisions.jsonl")
    journal.enregistrer(_reponse(USER, H1, DecisionEr.confirme))
    journal.enregistrer(_reponse(USER, H2, DecisionEr.rejete))
    journal.enregistrer(_reponse(AUTRE, H1, DecisionEr.rejete))
    assert journal.effacer(USER) == 2
    assert journal.reponse_connue(USER, H1) is None
    assert journal.reponse_connue(AUTRE, H1) is not None


def test_effacer_sans_fichier(tmp_path) -> None:
    assert JournalAnalyse(tmp_path / "absent.jsonl").effacer(USER) == 0


def test_derniere_reponse_prime(tmp_path) -> None:
    journal = JournalAnalyse(tmp_path / "d.jsonl")
    journal.enregistrer(_reponse(USER, H1, DecisionEr.confirme))
    journal.enregistrer(_reponse(USER, H1, DecisionEr.rejete))
    assert journal.reponse_connue(USER, H1).decision is DecisionEr.rejete


def test_le_fichier_ne_contient_aucun_texte(tmp_path) -> None:
    chemin = tmp_path / "d.jsonl"
    JournalAnalyse(chemin).enregistrer(_reponse(USER, H1, DecisionEr.confirme))
    contenu = chemin.read_text(encoding="utf-8")
    assert set(json.loads(contenu)) == {"user_id", "content_hash", "decision", "horodatage"}
