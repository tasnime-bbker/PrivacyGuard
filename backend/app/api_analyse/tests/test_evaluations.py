"""Route « Qualité et preuves » : lecture de `eval/reports` par un registre fermé.

Les rapports des tests sont inventés, dans un dossier temporaire. Un test vérifie aussi
que le registre réel correspond aux vrais rapports du dépôt.
"""

from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ..evaluations import (
    DOSSIER_RAPPORTS,
    REGISTRE,
    Critere,
    Rapport,
    ServicesEvaluations,
    lire_rapports,
    obtenir_services_evaluations,
)
from ..routes import router

SECRET_DES_CAS = "contenu-des-cas-jamais-montre"

REG = (
    Rapport(id="exemple", titre="Mesure inventée", module="Exemple",
            fichier="resultats_exemple", criteres=(
                Critere("Rappel (%)", ("resultats", "rappel", "pct"), ">=", 98.0, "%"),
                Critere("Fuites", ("resultats", "fuites"), "<=", 0.0, "nombre"),
                Critere("Durée médiane (s)", ("resultats", "duree"), None, None, "s"),
                Critere("Part confirmée", ("resultats", "confirmes"), ">=", 0.8, "ratio",
                        diviseur=("resultats", "total")),
                Critere("Autorisation", ("meta", "autorisation_ok"), "==", 1.0, "booleen"),
                Critere("Absent", ("resultats", "nulle_part"), ">=", 1.0, "nombre"),
            )),
    Rapport(id="manquant", titre="Rapport absent", module="Exemple",
            fichier="resultats_manquant", criteres=()),
)


def _ecrire(dossier, nom: str, donnees: dict, texte: str | None = None) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / f"{nom}.json").write_text(json.dumps(donnees), encoding="utf-8")
    if texte is not None:
        (dossier / f"{nom}.md").write_text(texte, encoding="utf-8")


@pytest.fixture
def dossier(tmp_path):
    racine = tmp_path / "reports"
    _ecrire(racine, "resultats_exemple", {
        "meta": {"date": "2026-12-01 10:00", "autorisation_ok": True},
        "resultats": {"rappel": {"pct": 99.1}, "fuites": 2, "duree": 0.4, "confirmes": 93,
                      "total": 116},
        "cas": [{"texte": SECRET_DES_CAS}],
        "messages": [{"corps": SECRET_DES_CAS}],
    }, "# Mesure inventée\n\nRésumé lisible.\n")
    return racine


@pytest.fixture
def client(dossier):
    services = ServicesEvaluations(dossier=dossier, registre=REG)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[obtenir_services_evaluations] = lambda: services
    return TestClient(app), services


def _code(reponse) -> str:
    return reponse.json()["error"]["code"]


def test_liste_et_criteres(client) -> None:
    c, _ = client
    reponse = c.get("/api/evaluations")
    assert reponse.status_code == 200
    rapports = reponse.json()["rapports"]
    assert [r["id"] for r in rapports] == ["exemple"]      # le rapport absent est omis
    r = rapports[0]
    assert r["titre"] == "Mesure inventée" and r["date"] == "2026-12-01 10:00"
    criteres = {k["libelle"]: k for k in r["criteres"]}
    assert criteres["Rappel (%)"] == {
        "libelle": "Rappel (%)", "valeur": 99.1, "comparaison": ">=", "objectif": 98.0,
        "unite": "%", "atteint": True}
    assert criteres["Fuites"]["atteint"] is False
    assert criteres["Durée médiane (s)"]["atteint"] is None
    assert criteres["Durée médiane (s)"]["objectif"] is None
    assert criteres["Part confirmée"]["valeur"] == pytest.approx(93 / 116)
    assert criteres["Part confirmée"]["atteint"] is True
    assert criteres["Autorisation"]["valeur"] == 1.0
    assert criteres["Autorisation"]["atteint"] is True
    assert criteres["Absent"]["valeur"] is None and criteres["Absent"]["atteint"] is None


def test_le_detail_des_cas_ne_sort_jamais(client) -> None:
    c, _ = client
    assert SECRET_DES_CAS not in c.get("/api/evaluations").text


def test_dossier_absent_liste_vide(client, tmp_path) -> None:
    c, services = client
    services.dossier = tmp_path / "absent"
    reponse = c.get("/api/evaluations")
    assert reponse.status_code == 200 and reponse.json() == {"rapports": []}


def test_json_illisible_omis(client, dossier) -> None:
    c, _ = client
    (dossier / "resultats_exemple.json").write_text("{pas du json", encoding="utf-8")
    assert c.get("/api/evaluations").json() == {"rapports": []}


def test_texte_d_un_rapport(client) -> None:
    c, _ = client
    reponse = c.get("/api/evaluations/exemple")
    assert reponse.status_code == 200
    assert reponse.json() == {"id": "exemple", "titre": "Mesure inventée",
                              "texte": "# Mesure inventée\n\nRésumé lisible.\n"}


@pytest.mark.parametrize("ident", ["inconnu", "..secret", "resultats_exemple"])
def test_rapport_hors_registre(client, ident) -> None:
    c, _ = client
    reponse = c.get(f"/api/evaluations/{ident}")
    assert reponse.status_code == 404 and _code(reponse) == "RAPPORT_INCONNU"


def test_chemin_avec_separateur_refuse(client) -> None:
    c, _ = client
    reponse = c.get("/api/evaluations/..%2Fresultats_exemple.json")
    assert reponse.status_code == 404
    assert "Résumé lisible" not in reponse.text and "rappel" not in reponse.text


def test_texte_absent(client) -> None:
    c, _ = client
    reponse = c.get("/api/evaluations/manquant")
    assert reponse.status_code == 404 and _code(reponse) == "RAPPORT_ABSENT"


def test_registre_reel_correspond_aux_rapports_du_depot() -> None:
    """Chaque rapport du registre existe et chaque critère se lit (aucune valeur None)."""
    assert len({r.id for r in REGISTRE}) == len(REGISTRE)
    for rapport in REGISTRE:
        assert (DOSSIER_RAPPORTS / f"{rapport.fichier}.json").is_file(), rapport.id
        assert (DOSSIER_RAPPORTS / f"{rapport.fichier}.md").is_file(), rapport.id
    lus = {r["id"]: r for r in lire_rapports(DOSSIER_RAPPORTS, REGISTRE)}
    assert set(lus) == {r.id for r in REGISTRE}
    for rapport in lus.values():
        assert rapport["criteres"], rapport["id"]
        for critere in rapport["criteres"]:
            assert critere["valeur"] is not None, (rapport["id"], critere["libelle"])
