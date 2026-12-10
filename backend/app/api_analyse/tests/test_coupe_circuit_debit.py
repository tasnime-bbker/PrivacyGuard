"""Coupe-circuit de débit : au premier `LimiteDebitAtteinte` d'une analyse, les captures
restantes passent directement en repli (même motif), sans nouvel appel au fournisseur.

Les autres erreurs gardent le comportement habituel (un appel par capture). Une
nouvelle analyse (nouveau travailleur) repart normalement. Données INVENTÉES.
"""

from __future__ import annotations

import io
import json

from app.classification import ResultatClassification, classifier_signalement
from app.contracts_models import FindingCategory, IdentifierKind, VerifiedIdentifier
from app.llm_gateway import LimiteDebitAtteinte

from ..travailleur import classeur_avec_coupe_circuit, entree_travailleur
from ..travailleur import main as principal
from .conftest import QUAND, USER, faux_masqueur

NOM = "Personne Fictive"
EMAIL = "personne.fictive@exemple.test"


def _ids() -> list[VerifiedIdentifier]:
    return [VerifiedIdentifier(user_id=USER, kind=k, value=v, verified_at=QUAND, method="test")
            for k, v in ((IdentifierKind.name, NOM), (IdentifierKind.email, EMAIL))]


def _entree(n: int = 5) -> dict:
    resultats = [{"title": f"Page {i}", "url": f"https://site{i}.example/x",
                  "domain": f"site{i}.example", "category": "other website",
                  "snippet": f"{NOM}, fiche numéro {i}, joignable à {EMAIL}"} for i in range(n)]
    return entree_travailleur(user_id=USER, instantane={"results": resultats},
                              identifiants=_ids(), date_ingestion=QUAND)


def _repli(motif: str) -> ResultatClassification:
    return ResultatClassification(categorie=FindingCategory.other, confiance=0.0, repli=True,
                                  raison=f"passerelle : {motif}")


class Classeur:
    """Faux classeur : rejoue une suite de résultats (le dernier se répète), compte les appels."""

    def __init__(self, *resultats: ResultatClassification):
        self.resultats, self.appels = list(resultats), 0

    def __call__(self, document) -> ResultatClassification:
        rang = min(self.appels, len(self.resultats) - 1)
        self.appels += 1
        return self.resultats[rang]


OK = ResultatClassification(categorie=FindingCategory.contact, confiance=0.9, repli=False)


def _analyser(classeur, n: int = 5):
    flux_sortie, flux_erreur = io.StringIO(), io.StringIO()
    code = principal(io.StringIO(json.dumps(_entree(n))), flux_sortie, flux_erreur,
                     disponible=lambda: True, masquer=faux_masqueur, classer=classeur)
    assert code == 0
    lignes = [json.loads(ligne) for ligne in flux_erreur.getvalue().splitlines()]
    motifs = [ligne["repli"] for ligne in lignes if "repli" in ligne]
    return json.loads(flux_sortie.getvalue())["bilan"], motifs


# --- Coupe-circuit seul --------------------------------------------------------------
def test_aucun_appel_apres_le_premier_limite_debit() -> None:
    classeur, signales = Classeur(OK, _repli("LimiteDebitAtteinte"), OK), []
    classer = classeur_avec_coupe_circuit(classeur, signales.append)
    resultats = [classer(object()) for _ in range(5)]
    assert classeur.appels == 2
    assert [r.repli for r in resultats] == [False, True, True, True, True]
    assert all(r.categorie is FindingCategory.other and r.confiance == 0.0
               for r in resultats[1:])
    assert {r.raison for r in resultats[1:]} == {"passerelle : LimiteDebitAtteinte"}
    assert signales == ["LimiteDebitAtteinte"] * 4


def test_autres_erreurs_un_appel_par_capture() -> None:
    for motif in ("ErreurReseau", "ModeleIndisponible", "DelaiDepasse"):
        classeur, signales = Classeur(_repli(motif), OK), []
        classer = classeur_avec_coupe_circuit(classeur, signales.append)
        resultats = [classer(object()) for _ in range(4)]
        assert classeur.appels == 4
        assert [r.repli for r in resultats] == [True, False, False, False]
        assert signales == [motif]


def test_chaque_coupe_circuit_est_independant() -> None:
    classeur = Classeur(_repli("LimiteDebitAtteinte"), OK)
    premier = classeur_avec_coupe_circuit(classeur, lambda m: None)
    premier(object())
    premier(object())
    assert classeur.appels == 1
    second = classeur_avec_coupe_circuit(classeur, lambda m: None)
    assert second(object()).repli is False
    assert classeur.appels == 2


# --- Travailleur : compteur et motifs ------------------------------------------------
def test_travailleur_bilan_et_motifs_justes() -> None:
    classeur = Classeur(OK, OK, _repli("LimiteDebitAtteinte"), OK)
    bilan, motifs = _analyser(classeur, n=5)
    assert classeur.appels == 3
    assert bilan["classees"] == 5
    assert bilan["replis"] == 3
    assert motifs == ["LimiteDebitAtteinte"] * 3


def test_travailleur_autre_erreur_inchangee() -> None:
    classeur = Classeur(_repli("ErreurReseau"), OK)
    bilan, motifs = _analyser(classeur, n=4)
    assert classeur.appels == 4
    assert bilan["replis"] == 1 and motifs == ["ErreurReseau"]


def test_nouvelle_analyse_repart_normalement() -> None:
    classeur = Classeur(_repli("LimiteDebitAtteinte"), OK)
    bilan, _ = _analyser(classeur, n=3)
    assert classeur.appels == 1 and bilan["replis"] == 3
    bilan, motifs = _analyser(classeur, n=3)
    assert classeur.appels == 4
    assert bilan["replis"] == 0 and motifs == []


# --- Avec la vraie classification (passerelle doublée) -------------------------------
def test_vraie_classification_un_seul_appel_puis_repli() -> None:
    appels = []

    def interroger(*args, **kwargs):
        appels.append(1)
        raise LimiteDebitAtteinte("HTTP 429 : limite de débit")

    def classer(document):
        return classifier_signalement(document, interroger=interroger)

    bilan, motifs = _analyser(classer, n=4)
    assert len(appels) == 1
    assert bilan["classees"] == 4 and bilan["replis"] == 4
    assert motifs == ["LimiteDebitAtteinte"] * 4
