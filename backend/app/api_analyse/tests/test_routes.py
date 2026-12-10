"""Routes de l'espace d'analyse, sur une petite application de test (sans main.py).

Sessions, lanceur, masqueur et classeur sont doublés ; données inventées.
"""

from __future__ import annotations

import base64

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ..cles import CleManquante, charger_cles
from ..decisions import JournalAnalyse
from ..etat import RegistreAnalyses
from ..routes import ServicesAnalyse, obtenir_services, router
from ..travailleur import executer, lire_sortie
from .conftest import EMAIL, NOM, PSEUDO, QUAND, USER, FauxClasseur, faux_masqueur

SESSION = "s-route-1"
CLES_ENV = {"ANALYSE_ENCRYPTION_KEY": base64.urlsafe_b64encode(b"\x01" * 32).decode(),
            "PERSONA_HMAC_KEY": base64.urlsafe_b64encode(b"\x02" * 32).decode()}


class FaussesSessions:
    def __init__(self, sessions: dict[str, dict]) -> None:
        self.sessions = sessions
        self.en_cours = False
        self.instantanes = {}

    def session(self, session_id: str):
        return self.sessions.get(session_id)

    def existe(self, session_id: str) -> bool:
        return session_id in self.sessions

    def proprietaire(self, session: dict) -> str:
        return USER

    def collecte_en_cours(self, session: dict) -> bool:
        return self.en_cours

    def instantane(self, session_id: str, session: dict) -> dict:
        return self.instantanes[session_id]


class LanceurDirect:
    """Exécute la chaîne tout de suite, dans le processus, avec les doubles."""

    def __init__(self, classeur=None) -> None:
        self.classeur = classeur or FauxClasseur()
        self.entrees = []

    def lancer(self, entree, *, progression, fin) -> None:
        self.entrees.append(entree)
        fin(lire_sortie(executer(entree, masquer=faux_masqueur, classer=self.classeur,
                                 progression=progression)), None)


class LanceurEnAttente:
    def lancer(self, entree, *, progression, fin) -> None:
        self.fin = fin


class LanceurEnEchec:
    def lancer(self, entree, *, progression, fin) -> None:
        fin(None, "MASQUAGE_INDISPONIBLE")


@pytest.fixture
def contexte(tmp_path, instantane, candidats):
    sessions = FaussesSessions({SESSION: {
        "identity": {"name": NOM, "email": EMAIL, "phone": None},
        "selected_candidates": candidats}})
    sessions.instantanes[SESSION] = instantane
    services = ServicesAnalyse(
        registre=RegistreAnalyses(), sessions=sessions, lanceur=LanceurDirect(),
        journal=JournalAnalyse(tmp_path / "decisions.jsonl"),
        cles=lambda: charger_cles(CLES_ENV), horloge=lambda: QUAND,
        masquage_disponible=lambda: True)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[obtenir_services] = lambda: services
    return TestClient(app), services, sessions


def _lancer(client) -> None:
    assert client.post(f"/api/analyse/{SESSION}").status_code == 202


def _code(reponse) -> str:
    return reponse.json()["error"]["code"]


# --- Lancement ---------------------------------------------------------------------------
def test_session_absente(contexte) -> None:
    client, _, _ = contexte
    for methode, chemin in [("post", "/api/analyse/x"), ("get", "/api/analyse/x/etat"),
                            ("get", "/api/analyse/x/trouvailles"),
                            ("get", "/api/analyse/x/fiche"), ("get", "/api/analyse/x/risque")]:
        reponse = getattr(client, methode)(chemin)
        assert reponse.status_code == 404
        assert _code(reponse) == "SESSION_ABSENTE"


def test_etat_avant_lancement(contexte) -> None:
    client, _, _ = contexte
    assert client.get(f"/api/analyse/{SESSION}/etat").json()["etat"] == "non_lancee"
    reponse = client.get(f"/api/analyse/{SESSION}/trouvailles")
    assert reponse.status_code == 409 and _code(reponse) == "ANALYSE_NON_LANCEE"


def test_collecte_en_cours_refusee(contexte) -> None:
    client, _, sessions = contexte
    sessions.en_cours = True
    reponse = client.post(f"/api/analyse/{SESSION}")
    assert reponse.status_code == 409 and _code(reponse) == "COLLECTE_EN_COURS"


def test_masquage_indisponible_refuse_avant_tout_envoi(contexte) -> None:
    client, services, _ = contexte
    services.masquage_disponible = lambda: False
    reponse = client.post(f"/api/analyse/{SESSION}")
    assert reponse.status_code == 503 and _code(reponse) == "MASQUAGE_INDISPONIBLE"
    assert services.lanceur.entrees == []


def test_cles_manquantes(contexte) -> None:
    client, services, _ = contexte

    def sans_cle():
        raise CleManquante("ANALYSE_ENCRYPTION_KEY")

    services.cles = sans_cle
    reponse = client.post(f"/api/analyse/{SESSION}")
    assert reponse.status_code == 503 and _code(reponse) == "CLES_MANQUANTES"
    assert "ANALYSE_ENCRYPTION_KEY" in reponse.json()["error"]["message"]


def test_analyse_en_cours_puis_doublon_refuse(contexte) -> None:
    client, services, _ = contexte
    services.lanceur = LanceurEnAttente()
    _lancer(client)
    etat = client.get(f"/api/analyse/{SESSION}/etat").json()
    assert etat["etat"] == "en_cours"
    reponse = client.post(f"/api/analyse/{SESSION}")
    assert reponse.status_code == 409 and _code(reponse) == "ANALYSE_EN_COURS"
    assert _code(client.get(f"/api/analyse/{SESSION}/trouvailles")) == "ANALYSE_EN_COURS"


def test_echec_du_travailleur_signale(contexte) -> None:
    client, services, _ = contexte
    services.lanceur = LanceurEnEchec()
    _lancer(client)
    etat = client.get(f"/api/analyse/{SESSION}/etat").json()
    assert etat["etat"] == "echouee" and etat["erreur"] == "MASQUAGE_INDISPONIBLE"
    reponse = client.get(f"/api/analyse/{SESSION}/trouvailles")
    assert reponse.status_code == 409 and _code(reponse) == "ANALYSE_ECHOUEE"


def test_entree_du_travailleur(contexte) -> None:
    client, services, _ = contexte
    _lancer(client)
    entree = services.lanceur.entrees[0]
    assert entree["user_id"] == USER
    valeurs = {i["value"] for i in entree["identifiants"]}
    assert {NOM, EMAIL, PSEUDO} <= valeurs


# --- Résultats ---------------------------------------------------------------------------
def test_etat_termine_avec_bilan(contexte) -> None:
    client, _, _ = contexte
    _lancer(client)
    etat = client.get(f"/api/analyse/{SESSION}/etat").json()
    assert etat["etat"] == "terminee"
    assert etat["classement"] == "ok"
    assert etat["trouvailles"] >= 1
    assert etat["faits"] == etat["total"]


def test_classement_degrade_sans_modele_local(contexte) -> None:
    client, services, _ = contexte
    services.lanceur = LanceurDirect(FauxClasseur(repli=True))
    _lancer(client)
    assert client.get(f"/api/analyse/{SESSION}/etat").json()["classement"] == "degrade"


def test_trouvailles_sans_valeur_en_clair_ni_url(contexte) -> None:
    client, _, _ = contexte
    _lancer(client)
    reponse = client.get(f"/api/analyse/{SESSION}/trouvailles")
    assert reponse.status_code == 200
    corps = reponse.text.casefold()
    for valeur in (NOM, EMAIL, PSEUDO):
        assert valeur.casefold() not in corps
    trouvailles = reponse.json()["trouvailles"]
    assert trouvailles
    assert set(trouvailles[0]) == {"id", "domaine", "mode", "categorie", "gravite",
                                   "probabilite", "statut", "extrait", "observee_le",
                                   "publiee_le", "agent", "rubrique", "regle",
                                   "homonyme_probable"}
    assert "url" not in corps


def test_decision_moi_puis_pas_moi(contexte) -> None:
    client, services, _ = contexte
    _lancer(client)
    trouvailles = client.get(f"/api/analyse/{SESSION}/trouvailles").json()["trouvailles"]
    cible = next(t for t in trouvailles if t["statut"] == "to_review")
    chemin = f"/api/analyse/{SESSION}/trouvailles/{cible['id']}/decision"
    reponse = client.put(chemin, json={"decision": "moi"})
    assert reponse.status_code == 200 and reponse.json()["statut"] == "confirmed"
    assert client.put(chemin, json={"decision": "pas_moi"}).json()["statut"] == "rejected"
    assert len(client.get(f"/api/analyse/{SESSION}/risque").json()["historique"]) == 3


def test_decision_retenue_au_lancement_suivant(contexte) -> None:
    client, _, _ = contexte
    _lancer(client)
    trouvailles = client.get(f"/api/analyse/{SESSION}/trouvailles").json()["trouvailles"]
    cible = next(t for t in trouvailles if t["statut"] == "to_review")
    client.put(f"/api/analyse/{SESSION}/trouvailles/{cible['id']}/decision",
               json={"decision": "pas_moi"})
    _lancer(client)
    apres = client.get(f"/api/analyse/{SESSION}/trouvailles").json()["trouvailles"]
    assert next(t for t in apres if t["id"] == cible["id"])["statut"] == "rejected"


def test_decision_invalide_ou_inconnue(contexte) -> None:
    client, _, _ = contexte
    _lancer(client)
    chemin = f"/api/analyse/{SESSION}/trouvailles"
    assert client.put(f"{chemin}/inconnue/decision", json={"decision": "moi"}).status_code == 404
    premier = client.get(chemin).json()["trouvailles"][0]["id"]
    assert client.put(f"{chemin}/{premier}/decision", json={"decision": "peut-etre"}
                      ).status_code == 422


def test_fiche_exige_une_confirmation(contexte) -> None:
    client, _, _ = contexte
    _lancer(client)
    trouvailles = client.get(f"/api/analyse/{SESSION}/trouvailles").json()["trouvailles"]
    for t in trouvailles:
        client.put(f"/api/analyse/{SESSION}/trouvailles/{t['id']}/decision",
                   json={"decision": "pas_moi"})
    reponse = client.get(f"/api/analyse/{SESSION}/fiche")
    assert reponse.status_code == 409 and _code(reponse) == "AUCUNE_CONFIRMATION"


def test_fiche_masquee(contexte) -> None:
    client, _, _ = contexte
    _lancer(client)
    for t in client.get(f"/api/analyse/{SESSION}/trouvailles").json()["trouvailles"]:
        client.put(f"/api/analyse/{SESSION}/trouvailles/{t['id']}/decision",
                   json={"decision": "moi"})
    reponse = client.get(f"/api/analyse/{SESSION}/fiche")
    assert reponse.status_code == 200
    fiche = reponse.json()
    assert "<USER_EMAIL>" in fiche["jetons"]
    assert {"jetons", "attributs_sans_jeton", "centres_interet", "services", "relations",
            "scenarios", "attributs", "graphe", "trouvailles_ecartees",
            "construite_le"} == set(fiche)
    corps = reponse.text.casefold()
    for valeur in (NOM, EMAIL, PSEUDO):
        assert valeur.casefold() not in corps
    assert "identifier_ref" not in corps


def test_risque_simuler_puis_fait(contexte) -> None:
    client, _, _ = contexte
    _lancer(client)
    for t in client.get(f"/api/analyse/{SESSION}/trouvailles").json()["trouvailles"]:
        client.put(f"/api/analyse/{SESSION}/trouvailles/{t['id']}/decision",
                   json={"decision": "moi"})
    risque = client.get(f"/api/analyse/{SESSION}/risque").json()
    depart = risque["evaluation"]
    assert depart["actions"]
    nb_historique = len(risque["historique"])

    simule = client.post(f"/api/analyse/{SESSION}/risque/simuler",
                         json={"rangs": [a["rank"] for a in depart["actions"]]})
    assert simule.status_code == 200
    assert simule.json()["global_score"] <= depart["global_score"]
    assert len(client.get(f"/api/analyse/{SESSION}/risque").json()["historique"]) == nb_historique

    fait = client.post(f"/api/analyse/{SESSION}/actions/1/fait")
    assert fait.status_code == 200
    apres = client.get(f"/api/analyse/{SESSION}/risque").json()
    assert len(apres["historique"]) == nb_historique + 1
    assert len(apres["actions_faites"]) == 1
    assert apres["evaluation"]["global_score"] <= depart["global_score"]


def test_rang_inconnu(contexte) -> None:
    client, _, _ = contexte
    _lancer(client)
    assert client.post(f"/api/analyse/{SESSION}/actions/999/fait").status_code == 404
    reponse = client.post(f"/api/analyse/{SESSION}/risque/simuler", json={"rangs": [999]})
    assert reponse.status_code == 404 and _code(reponse) == "ACTION_INCONNUE"
    assert client.post(f"/api/analyse/{SESSION}/risque/simuler",
                       json={"rangs": []}).status_code == 422


def test_session_effacee_par_a_efface_l_analyse(contexte) -> None:
    client, services, sessions = contexte
    _lancer(client)
    del sessions.sessions[SESSION]
    assert client.get(f"/api/analyse/{SESSION}/etat").status_code == 404
    sessions.sessions[SESSION] = {"identity": {"name": NOM, "email": EMAIL}}
    assert client.get(f"/api/analyse/{SESSION}/etat").json()["etat"] == "non_lancee"
