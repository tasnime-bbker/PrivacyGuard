"""Route « Vérifier un message » : verdict, refus sans masquage, lien avec l'exposition.

Masqueur, inspection technique et modèle sont doublés ; message et marque inventés.
"""

from __future__ import annotations

from functools import partial

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.fraud import InspecteurFixe, SignauxTechniques, analyser_message
from app.fraud.linguistique import CONFIG_DEFAUT

from ..cles import charger_cles
from ..decisions import JournalAnalyse
from ..etat import RegistreAnalyses
from ..fraude import LONGUEUR_MAX, ServicesFraude, obtenir_services_fraude
from ..routes import ServicesAnalyse, obtenir_services, router
from .conftest import EMAIL, NOM, QUAND
from .test_routes import CLES_ENV, SESSION, FaussesSessions, LanceurDirect

ROUTE = "/api/fraude/analyse"
SUSPECT = ("Banque Orvane : votre compte sera suspendu dans 24 heures. Confirmez votre mot "
           "de passe ici http://orvane-securite.test/login ou écrivez à aide@orvane-aide.test")
_JETON = {"email": "EMAIL", "phone": "PHONE", "name": "PERSON", "handle": "HANDLE"}


def faux_masqueur(texte: str, identifiants, *, lang: str) -> str:
    del lang
    for ident in identifiants:
        texte = texte.replace(ident.value, f"<USER_{_JETON[ident.kind.value]}>")
    return texte.replace("aide@orvane-aide.test", "<OTHER_EMAIL_1>")


class FauxModele:
    def __init__(self) -> None:
        self.appels = 0

    def __call__(self, prompt, schema, **_options):
        self.appels += 1
        valeurs = dict.fromkeys(schema.model_fields, False)
        valeurs.update(urgence=True, demande_identifiants=True)
        return schema(**valeurs)


@pytest.fixture
def contexte(tmp_path, instantane, candidats):
    sessions = FaussesSessions({SESSION: {
        "identity": {"name": NOM, "email": EMAIL, "phone": None},
        "selected_candidates": candidats}})
    sessions.instantanes[SESSION] = instantane
    analyse = ServicesAnalyse(
        registre=RegistreAnalyses(), sessions=sessions, lanceur=LanceurDirect(),
        journal=JournalAnalyse(tmp_path / "decisions.jsonl"),
        cles=lambda: charger_cles(CLES_ENV), horloge=lambda: QUAND,
        masquage_disponible=lambda: True)
    modele = FauxModele()
    fraude = ServicesFraude(
        analyser=partial(analyser_message, masqueur=faux_masqueur,
                         inspecteur=InspecteurFixe(SignauxTechniques(statut="ok")),
                         interroger=modele, gabarit=CONFIG_DEFAUT),
        masquage_disponible=lambda: True)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[obtenir_services] = lambda: analyse
    app.dependency_overrides[obtenir_services_fraude] = lambda: fraude
    return TestClient(app), fraude, modele


def _code(reponse) -> str:
    return reponse.json()["error"]["code"]


def test_verdict_sans_session(contexte) -> None:
    client, _, modele = contexte
    reponse = client.post(ROUTE, json={"texte": SUSPECT, "lang": "fr"})
    assert reponse.status_code == 200
    verdict = reponse.json()
    assert 0 <= verdict["score"] <= 100
    assert verdict["level"] in {"low", "medium", "high", "critical"}
    assert verdict["linguistic_status"] == "ok"
    assert {s["name"] for s in verdict["signals"]} >= {"urgence", "demande_identifiants"}
    assert verdict["exposure"] == []
    assert modele.appels == 1
    assert "aide@orvane-aide.test" not in reponse.text


def test_masquage_indisponible_refuse_avant_tout(contexte) -> None:
    client, fraude, modele = contexte
    fraude.masquage_disponible = lambda: False
    reponse = client.post(ROUTE, json={"texte": SUSPECT})
    assert reponse.status_code == 503 and _code(reponse) == "MASQUAGE_INDISPONIBLE"
    assert modele.appels == 0


def test_session_absente(contexte) -> None:
    client, _, modele = contexte
    reponse = client.post(ROUTE, json={"texte": SUSPECT, "session_id": "inconnue"})
    assert reponse.status_code == 404 and _code(reponse) == "SESSION_ABSENTE"
    assert modele.appels == 0


def test_source_probable_depuis_les_trouvailles_confirmees(contexte) -> None:
    client, _, _ = contexte
    assert client.post(f"/api/analyse/{SESSION}").status_code == 202
    trouvailles = client.get(f"/api/analyse/{SESSION}/trouvailles").json()["trouvailles"]
    for t in trouvailles:
        client.put(f"/api/analyse/{SESSION}/trouvailles/{t['id']}/decision",
                   json={"decision": "moi"})
    texte = f"{SUSPECT} Votre adresse {EMAIL} sera bloquée."
    reponse = client.post(ROUTE, json={"texte": texte, "session_id": SESSION})
    assert reponse.status_code == 200
    exposition = reponse.json()["exposure"]
    assert exposition and {e["identifier_type"] for e in exposition} == {"EMAIL"}
    assert {e["finding_id"] for e in exposition} <= {t["id"] for t in trouvailles}
    assert EMAIL.casefold() not in reponse.text.casefold()


def test_session_sans_analyse_marche_sans_exposition(contexte) -> None:
    client, _, _ = contexte
    reponse = client.post(ROUTE, json={"texte": f"{SUSPECT} {EMAIL}", "session_id": SESSION})
    assert reponse.status_code == 200
    assert reponse.json()["exposure"] == []
    assert EMAIL.casefold() not in reponse.text.casefold()


@pytest.mark.parametrize("corps", [
    {"texte": ""},
    {"texte": "   "},
    {"texte": "x" * (LONGUEUR_MAX + 1)},
    {"texte": SUSPECT, "lang": "de"},
    {"texte": SUSPECT, "inconnu": 1},
])
def test_corps_invalide(contexte, corps) -> None:
    client, _, modele = contexte
    assert client.post(ROUTE, json=corps).status_code == 422
    assert modele.appels == 0
