"""Routes d'entraînement : aperçu local, refus (âge, consentement), débrief, niveau.

Le modèle est absent (le message vient du gabarit) ; sessions et lanceur sont doublés.
Données inventées.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ..cles import charger_cles
from ..decisions import JournalAnalyse
from ..etat import RegistreAnalyses
from ..routes import ServicesAnalyse, obtenir_services, router
from ..simulation import RegistreSimulations, ServicesSimulation, obtenir_services_simulation
from .conftest import EMAIL, NOM, QUAND, USER
from .test_routes import CLES_ENV, SESSION, FaussesSessions, LanceurDirect

BASE = f"/api/simulation/{SESSION}"


def modele_absent(*_args, **_kwargs):
    raise ConnectionError("modèle local absent")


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
    compteur = iter(range(1, 1000))
    simulation = ServicesSimulation(
        registre=RegistreSimulations(), auth_active=lambda: False, compte=lambda: None,
        consentement=lambda _user: False, interroger=modele_absent, horloge=lambda: QUAND,
        nouvel_id=lambda: f"sim-test-{next(compteur):04d}")
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[obtenir_services] = lambda: analyse
    app.dependency_overrides[obtenir_services_simulation] = lambda: simulation
    return TestClient(app), simulation, sessions


def _code(reponse) -> str:
    return reponse.json()["error"]["code"]


def _message(client, **corps):
    return client.post(f"{BASE}/message", json={"lang": "fr", **corps})


def _repondre(client, sid: str, issue: str, indices=None):
    corps = {"issue": issue} if indices is None else {"issue": issue, "indices": indices}
    return client.post(f"{BASE}/{sid}/resultat", json=corps)


# --- Accès ---------------------------------------------------------------------------------
def test_apercu_en_local(contexte) -> None:
    client, _, _ = contexte
    reponse = _message(client)
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["mode"] == "apercu" and corps["niveau"] == 1
    message = corps["message"]
    assert message["marker"]["header_name"] == "X-PrivacyGuard-Simulation"
    assert message["sender_domain"].endswith(".test")
    assert message["difficulty"] == 1
    assert message["generation"] == "gabarit"
    texte = reponse.text.casefold()
    assert NOM.casefold() not in texte and EMAIL.casefold() not in texte


def test_age_non_verifie_refuse(contexte) -> None:
    client, simulation, _ = contexte
    simulation.auth_active = lambda: True
    simulation.compte = lambda: SimpleNamespace(id=USER, age_verified=False)
    reponse = _message(client)
    assert reponse.status_code == 403 and _code(reponse) == "AGE_NON_VERIFIE"
    historique = client.get(f"{BASE}/historique").json()
    assert historique["resultats"] == []
    assert historique["acces"] == {"autorise": False, "code": "AGE_NON_VERIFIE"}


def test_sans_compte_refuse(contexte) -> None:
    client, simulation, _ = contexte
    simulation.auth_active = lambda: True
    assert _code(_message(client)) == "AGE_NON_VERIFIE"


def test_consentement_absent_refuse(contexte) -> None:
    client, simulation, _ = contexte
    simulation.auth_active = lambda: True
    simulation.compte = lambda: SimpleNamespace(id=USER, age_verified=True)
    reponse = _message(client)
    assert reponse.status_code == 403 and _code(reponse) == "CONSENTEMENT_ABSENT"


def test_consentement_de_c_branche_autorise(contexte) -> None:
    client, simulation, _ = contexte
    simulation.auth_active = lambda: True
    simulation.compte = lambda: SimpleNamespace(id=USER, age_verified=True)
    simulation.consentement = lambda user: user == USER
    assert _message(client).status_code == 200
    assert client.get(f"{BASE}/historique").json()["acces"] == {"autorise": True, "code": None}


def test_session_absente(contexte) -> None:
    client, _, _ = contexte
    autre = "/api/simulation/inconnue"
    for reponse in (client.post(f"{autre}/message", json={"lang": "fr"}),
                    client.post(f"{autre}/sim-test-0001/resultat", json={"issue": "signale"}),
                    client.get(f"{autre}/historique")):
        assert reponse.status_code == 404 and _code(reponse) == "SESSION_ABSENTE"


def test_corps_invalide(contexte) -> None:
    client, _, _ = contexte
    assert _message(client, lang="de").status_code == 422
    assert _message(client, autorises=["inconnu"]).status_code == 422


# --- Résultat, débrief, niveau ---------------------------------------------------------
def test_signale_deux_fois_monte_d_un_niveau(contexte) -> None:
    client, _, _ = contexte
    premier = _message(client).json()["message"]
    reponse = _repondre(client, premier["simulation_id"], "signale")
    assert reponse.status_code == 200
    debrief = reponse.json()["debrief"]
    assert debrief["source"] == "evenement"
    assert {c["state"] for c in debrief["clues"]} == {"repere"}
    assert reponse.json()["niveau"] == 1

    second = _message(client).json()["message"]
    assert second["simulation_id"] != premier["simulation_id"]
    assert _repondre(client, second["simulation_id"], "signale").json()["niveau"] == 2

    historique = client.get(f"{BASE}/historique").json()
    assert historique["niveau"] == 2
    assert [r["issue"] for r in historique["resultats"]] == ["signale", "signale"]
    assert set(historique["resultats"][0]) == {"simulation_id", "type", "niveau", "issue",
                                               "date"}


def test_clic_redescend(contexte) -> None:
    client, _, _ = contexte
    for _ in range(2):
        sid = _message(client).json()["message"]["simulation_id"]
        _repondre(client, sid, "signale")
    sid = _message(client).json()["message"]["simulation_id"]
    assert _repondre(client, sid, "clique").json()["niveau"] == 1


def test_deja_repondu(contexte) -> None:
    client, _, _ = contexte
    sid = _message(client).json()["message"]["simulation_id"]
    _repondre(client, sid, "ignore")
    reponse = _repondre(client, sid, "signale")
    assert reponse.status_code == 409 and _code(reponse) == "DEJA_REPONDU"


def test_simulation_inconnue(contexte) -> None:
    client, _, _ = contexte
    reponse = _repondre(client, "sim-test-0999", "signale")
    assert reponse.status_code == 404 and _code(reponse) == "SIMULATION_INCONNUE"


def test_issue_invalide(contexte) -> None:
    client, _, _ = contexte
    sid = _message(client).json()["message"]["simulation_id"]
    assert _repondre(client, sid, "peut-etre").status_code == 422


def test_cases_cochees(contexte) -> None:
    client, _, _ = contexte
    message = _message(client).json()["message"]
    indice = message["clues"][0]
    cochee = {"code": indice["code"], "champ": indice["field"], "debut": indice["start"]}
    reponse = _repondre(client, message["simulation_id"], "signale", [cochee])
    assert reponse.status_code == 200
    debrief = reponse.json()["debrief"]
    assert debrief["source"] == "coches"
    etats = [c["state"] for c in debrief["clues"]]
    assert etats[0] == "repere"
    assert all(e == "manque" for e in etats[1:])


def test_case_cochee_absente_du_message(contexte) -> None:
    client, _, _ = contexte
    message = _message(client).json()["message"]
    faux = {"code": "urgence", "champ": "subject", "debut": 4999}
    reponse = _repondre(client, message["simulation_id"], "signale", [faux])
    assert reponse.status_code == 422 and _code(reponse) == "INDICES_INVALIDES"
    # Une réponse refusée ne compte pas : la simulation reste ouverte.
    assert _repondre(client, message["simulation_id"], "signale").status_code == 200


def test_aucun_scenario_sans_attribut_autorise(contexte) -> None:
    client, _, _ = contexte
    for _ in range(3):  # trois « signale » : niveau 3
        sid = _message(client).json()["message"]["simulation_id"]
        _repondre(client, sid, "signale")
    assert client.get(f"{BASE}/historique").json()["niveau"] == 3
    reponse = _message(client)
    assert reponse.status_code == 409 and _code(reponse) == "AUCUN_SCENARIO"


def test_message_personnalise_avec_la_fiche(contexte) -> None:
    client, _, _ = contexte
    assert client.post(f"/api/analyse/{SESSION}").status_code == 202
    for t in client.get(f"/api/analyse/{SESSION}/trouvailles").json()["trouvailles"]:
        client.put(f"/api/analyse/{SESSION}/trouvailles/{t['id']}/decision",
                   json={"decision": "moi"})
    jetons = set(client.get(f"/api/analyse/{SESSION}/fiche").json()["jetons"])
    reponse = _message(client, autorises=["nom", "email", "pseudo"])
    assert reponse.status_code == 200
    message = reponse.json()["message"]
    assert set(message["tokens_used"]) <= jetons
    texte = reponse.text.casefold()
    assert NOM.casefold() not in texte and EMAIL.casefold() not in texte


def test_session_effacee_efface_l_entrainement(contexte) -> None:
    client, _, sessions = contexte
    sid = _message(client).json()["message"]["simulation_id"]
    _repondre(client, sid, "signale")
    session = sessions.sessions.pop(SESSION)
    assert client.get(f"{BASE}/historique").status_code == 404
    sessions.sessions[SESSION] = session
    historique = client.get(f"{BASE}/historique").json()
    assert historique["resultats"] == [] and historique["niveau"] == 1
