"""Tests de la passerelle Ollama — la couche HTTP est SIMULÉE.

Aucun test ne contacte Ollama : on remplace `urllib.request.urlopen` par une
fausse implémentation. La suite tourne sans qu'Ollama soit démarré. Couvre la
réponse normale, le délai dépassé, l'erreur réseau puis reprise réussie, l'erreur
serveur 5xx (reprise), le modèle absent (4xx, sans reprise), et la garantie que
le contenu d'un prompt ou d'une réponse n'est jamais journalisé.
"""

from __future__ import annotations

import io
import json
import logging
import urllib.error
import urllib.request

import pytest
from pydantic import BaseModel

from app.llm_gateway import (
    DelaiDepasse,
    ErreurReseau,
    ErreurServeur,
    ModeleIndisponible,
    SortieNonConforme,
    interroger_modele,
    interroger_modele_valide,
)

HOTE = "http://localhost:11434"


class _FausseReponse:
    """Objet renvoyé par un faux `urlopen` : supporte le `with` et `.read()`."""

    def __init__(self, corps: bytes) -> None:
        self._corps = corps

    def read(self) -> bytes:
        return self._corps

    def __enter__(self) -> _FausseReponse:
        return self

    def __exit__(self, *_exc) -> bool:
        return False


def _enveloppe(contenu: str) -> bytes:
    """Corps JSON d'une réponse /api/chat d'Ollama contenant `contenu`."""
    return json.dumps({"message": {"content": contenu}}).encode("utf-8")


def _erreur_http(code: int, corps: bytes = b"{}") -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url=f"{HOTE}/api/chat", code=code, msg="erreur simulée",
        hdrs=None, fp=io.BytesIO(corps),
    )


def _brancher(monkeypatch, sequence) -> list[int]:
    """Branche un faux `urlopen` qui déroule `sequence` (exceptions levées, sinon
    renvoyées). Renvoie une liste qui compte les appels effectués."""
    appels: list[int] = []
    etapes = iter(sequence)

    def faux_urlopen(requete, timeout=None):  # noqa: ARG001 — signature d'urlopen
        appels.append(1)
        etape = next(etapes)
        if isinstance(etape, Exception):
            raise etape
        return etape

    monkeypatch.setattr(urllib.request, "urlopen", faux_urlopen)
    return appels


def test_reponse_normale(monkeypatch) -> None:
    appels = _brancher(monkeypatch, [_FausseReponse(_enveloppe("REPONSE_BRUTE"))])
    sortie = interroger_modele("un prompt", hote=HOTE)
    assert sortie == "REPONSE_BRUTE"
    assert len(appels) == 1  # un seul appel, aucune reprise


def test_delai_depasse_leve_apres_une_seule_reprise(monkeypatch) -> None:
    appels = _brancher(monkeypatch, [TimeoutError("trop long"), TimeoutError("trop long")])
    with pytest.raises(DelaiDepasse):
        interroger_modele("un prompt", hote=HOTE, delai_s=0.1)
    assert len(appels) == 2  # tentative + une seule reprise


def test_erreur_reseau_puis_reprise_reussie(monkeypatch) -> None:
    appels = _brancher(monkeypatch, [
        urllib.error.URLError("connexion refusée"),
        _FausseReponse(_enveloppe("OK_APRES_REPRISE")),
    ])
    sortie = interroger_modele("un prompt", hote=HOTE)
    assert sortie == "OK_APRES_REPRISE"
    assert len(appels) == 2  # a repris une fois, puis réussi


def test_erreur_reseau_persistante_leve_erreur_reseau(monkeypatch) -> None:
    appels = _brancher(monkeypatch, [
        urllib.error.URLError("connexion refusée"),
        urllib.error.URLError("connexion refusée"),
    ])
    with pytest.raises(ErreurReseau):
        interroger_modele("un prompt", hote=HOTE)
    assert len(appels) == 2  # tentative + une seule reprise, puis abandon


def test_reprise_false_ne_retente_pas_sur_erreur_reseau(monkeypatch) -> None:
    # Appel local déterministe : reprendre à l'identique ne peut pas réussir.
    # reprise=False fait remonter l'erreur au premier échec, sans seconde tentative.
    appels = _brancher(monkeypatch, [urllib.error.URLError("connexion refusée")])
    with pytest.raises(ErreurReseau):
        interroger_modele("un prompt", hote=HOTE, reprise=False)
    assert len(appels) == 1  # aucune reprise


def test_reprise_false_ne_retente_pas_sur_delai_depasse(monkeypatch) -> None:
    # Sans reprise, le pire cas est un seul `delai_s` (et non deux) : c'est ce que
    # la classification exige pour tenir son budget (voir ADR-0004).
    appels = _brancher(monkeypatch, [TimeoutError("trop long")])
    with pytest.raises(DelaiDepasse):
        interroger_modele("un prompt", hote=HOTE, delai_s=0.1, reprise=False)
    assert len(appels) == 1  # aucune reprise


def test_erreur_5xx_donne_lieu_a_une_reprise(monkeypatch) -> None:
    # 5xx = panne serveur possiblement passagère : on reprend, comme pour le réseau.
    appels = _brancher(monkeypatch, [
        _erreur_http(503, b"overloaded"),
        _FausseReponse(_enveloppe("OK_APRES_503")),
    ])
    sortie = interroger_modele("un prompt", hote=HOTE)
    assert sortie == "OK_APRES_503"
    assert len(appels) == 2


def test_erreur_5xx_persistante_leve_erreur_serveur(monkeypatch) -> None:
    appels = _brancher(monkeypatch, [_erreur_http(500, b"boom"), _erreur_http(500, b"boom")])
    with pytest.raises(ErreurServeur):
        interroger_modele("un prompt", hote=HOTE)
    assert len(appels) == 2


def test_modele_absent_4xx_sans_reprise(monkeypatch) -> None:
    # 4xx = la faute vient de l'appel (modèle inexistant) : aucune reprise.
    appels = _brancher(monkeypatch, [_erreur_http(404, b'{"error":"model not found"}')])
    with pytest.raises(ModeleIndisponible):
        interroger_modele("un prompt", hote=HOTE)
    assert len(appels) == 1  # aucune reprise


def test_requete_invalide_4xx_est_aussi_modele_indisponible(monkeypatch) -> None:
    appels = _brancher(monkeypatch, [_erreur_http(400, b'{"error":"bad request"}')])
    with pytest.raises(ModeleIndisponible):
        interroger_modele("un prompt", hote=HOTE)
    assert len(appels) == 1


def test_le_contenu_nest_jamais_journalise(monkeypatch, caplog) -> None:
    # Sur le modèle de test_mapping_stays_in_memory (backend/app/masking) : aucune
    # valeur sensible ne doit apparaître dans les journaux. On passe par une
    # reprise (warning) puis un succès (info) pour couvrir les deux cas de log.
    caplog.set_level(logging.DEBUG)
    prompt = "PROMPT_SECRET_sahar_bougares"
    systeme = "SYSTEME_SECRET_consigne_de_classification"
    reponse = "REPONSE_SECRETE_du_modele"
    _brancher(monkeypatch, [
        urllib.error.URLError("connexion refusée"),
        _FausseReponse(_enveloppe(reponse)),
    ])

    sortie = interroger_modele(prompt, systeme=systeme, modele="qwen2.5:7b", hote=HOTE)
    assert sortie == reponse

    journaux = caplog.text
    assert prompt not in journaux, "le prompt a fuité dans les journaux"
    assert systeme not in journaux, "la consigne système a fuité dans les journaux"
    assert reponse not in journaux, "la réponse a fuité dans les journaux"
    # Ce qui EST autorisé : le nom du modèle (métadonnée, pas du contenu).
    assert "qwen2.5:7b" in journaux


# --- interroger_modele_valide : validation centralisée par schéma (pydantic) ---
class _Classification(BaseModel):
    category: str
    severity: str
    reason: str


def test_sortie_conforme_est_validee_et_renvoyee(monkeypatch) -> None:
    contenu = json.dumps({"category": "contact", "severity": "high", "reason": "e-mail exposé"})
    _brancher(monkeypatch, [_FausseReponse(_enveloppe(contenu))])
    resultat = interroger_modele_valide("un prompt", _Classification, hote=HOTE)
    assert isinstance(resultat, _Classification)
    assert resultat.category == "contact"
    assert resultat.severity == "high"


def test_sortie_json_valide_mais_non_conforme_leve(monkeypatch) -> None:
    # JSON bien formé mais il manque severity et reason : le schéma doit rejeter.
    contenu = json.dumps({"category": "contact"})
    _brancher(monkeypatch, [_FausseReponse(_enveloppe(contenu))])
    with pytest.raises(SortieNonConforme):
        interroger_modele_valide("un prompt", _Classification, hote=HOTE)


def test_sortie_non_json_leve(monkeypatch) -> None:
    _brancher(monkeypatch, [_FausseReponse(_enveloppe("ceci n'est pas du JSON"))])
    with pytest.raises(SortieNonConforme):
        interroger_modele_valide("un prompt", _Classification, hote=HOTE)


def test_valide_transmet_reprise_false(monkeypatch) -> None:
    # `reprise=False` doit bien être transmis à interroger_modele : une erreur
    # réseau ne doit déclencher aucune seconde tentative.
    appels = _brancher(monkeypatch, [urllib.error.URLError("connexion refusée")])
    with pytest.raises(ErreurReseau):
        interroger_modele_valide("un prompt", _Classification, hote=HOTE, reprise=False)
    assert len(appels) == 1  # aucune reprise
