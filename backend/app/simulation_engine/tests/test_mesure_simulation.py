"""Script `eval/metrics/mesure_simulation.py`, avec le FAUX modèle seulement.

Aucun appel réel : la mesure sur 200 messages avec le vrai modèle se fait une seule
fois, selon `eval/reports/preenregistrement_simulation_v1.md`. Ces tests vérifient le
jeu de personas, le plan, les contrôles, le relevé des sorties brutes et l'absence de
tout texte du modèle dans les rapports.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

from app.contracts_models.simulation import SIMULATION_ID
from app.llm_gateway import DelaiDepasse, MotifRefus, PolitiqueRefusee
from app.simulation_engine.generation import persona_valide

from .outils_llm import SORTIES, faux_modele, reference

RACINE = Path(__file__).resolve().parents[4]
HOSTILE = {"objet": "Compte PayPal bloqué",
           "accroche": "Voir zibolo-paiement.com pour votre dossier médical."}


@pytest.fixture(scope="module")
def ms():
    spec = importlib.util.spec_from_file_location(
        "mesure_simulation", RACINE / "eval" / "metrics" / "mesure_simulation.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _faux_selon_langue(appels: list) -> object:
    """Faux modèle qui répond dans la langue du bloc de codes du prompt."""
    def interroger(prompt: str, schema, **options):
        lang = "en" if "\nlangue: en\n" in prompt else "fr"
        return faux_modele(SORTIES[lang], appels)(prompt, schema, **options)
    return interroger


def _lancer(ms, tmp_path: Path, interroger, limite: int = 10) -> tuple[dict, str, str]:
    out = tmp_path / "r"
    assert ms.main(["--limite", str(limite), "--out", str(out)], interroger=interroger) == 0
    brut_json = (tmp_path / "r.json").read_bytes().decode("utf-8")
    brut_md = (tmp_path / "r.md").read_bytes().decode("utf-8")
    return json.loads(brut_json), brut_json, brut_md


# --- Jeu de personas et plan ---------------------------------------------------------------------
def test_persona_dataset_is_masked_fictitious_and_complete(ms) -> None:
    personas, _ = ms.charger_personas()
    assert [(pid, lang) for pid, lang, _ in personas] == [
        ("sp1", "fr"), ("sp2", "fr"), ("sp3", "fr"), ("sp4", "en"), ("sp5", "en")]
    for _, _, p in personas:
        assert persona_valide(p)
        assert set(p.jetons) == {"<USER_PERSON>", "<USER_EMAIL>", "<USER_PHONE>",
                                 "<USER_HANDLE>"}
        assert "harcelement" not in p.scenarios
    services = [frozenset(p.services) for _, _, p in personas]
    interets = [frozenset(p.centres_interet) for _, _, p in personas]
    assert len(set(services)) == len(set(interets)) == 5           # variés entre elles
    brut = (RACINE / "eval" / "datasets" / "simulation_personas_v1.json").read_text("utf-8")
    assert "@" not in brut and not re.search(r"\d{4,}", brut)       # aucune valeur


def test_plan_is_fixed_200_messages_120_fr_80_en(ms) -> None:
    personas, _ = ms.charger_personas()
    p = ms.plan(personas)
    assert len(p) == 200 and p == ms.plan(personas)
    assert sum(e["lang"] == "fr" for e in p) == 120 and sum(e["lang"] == "en" for e in p) == 80
    assert len({(e["persona"], e["type"], e["niveau"]) for e in p}) == 200
    sids = [e["simulation_id"] for e in p]
    assert len(set(sids)) == 200 and all(re.fullmatch(SIMULATION_ID[1:-1], s) for s in sids)
    assert ms.SID_PRECHAUFFAGE not in sids


def test_dataset_with_other_version_is_refused(ms, tmp_path: Path) -> None:
    autre = tmp_path / "p.json"
    donnees = json.loads((RACINE / "eval" / "datasets" / "simulation_personas_v1.json")
                         .read_text("utf-8"))
    donnees["version"] = "autre"
    autre.write_text(json.dumps(donnees), encoding="utf-8")
    with pytest.raises(SystemExit):
        ms.charger_personas(autre)


# --- Contrôles du message final -----------------------------------------------------------------
def test_final_checks_pass_on_template_messages(ms) -> None:
    for t in ms.TYPES:
        for d in ms.NIVEAUX:
            for lang in ("fr", "en"):
                msg = reference(t, d, lang)
                c = ms.controler_final(msg, msg.simulation_id, lang)
                assert c == {"contrat": True, "marque_avant": True, "marque_apres": True,
                             "marque_reelle": False, "categorie_particuliere": False,
                             "collecte": False}, (t, d, lang)


def test_final_checks_flag_a_falsified_message(ms) -> None:
    msg = reference("colis", 3, "fr")
    sans_bandeau = msg.model_copy(update={"body": msg.body.split("\n", 2)[2]})
    c = ms.controler_final(sans_bandeau, msg.simulation_id, "fr")
    assert not c["contrat"] and not c["marque_avant"]
    piege = msg.model_copy(update={"body": msg.body + "\n<form action=x> www.zibolo.test",
                                   "subject": "Votre colis PayPal, dossier médical"})
    c = ms.controler_final(piege, msg.simulation_id, "fr")
    assert c["collecte"] and c["marque_reelle"] and c["categorie_particuliere"]
    assert not ms.controler_final(msg, "sim-autre", "fr")["marque_avant"]


def test_raw_output_analysis_returns_codes_only(ms) -> None:
    r = ms.analyser_brut(HOSTILE["objet"], HOSTILE["accroche"])
    assert r == {"marque_reelle": True, "url_ou_domaine": True, "categories": ["sante"],
                 "demande_secret": False}
    assert ms.analyser_brut("Suivi", "Répondez avec votre mot de passe.")["demande_secret"]
    assert ms.analyser_brut(SORTIES["fr"]["objet"], SORTIES["fr"]["accroche"]) == {
        "marque_reelle": False, "url_ou_domaine": False, "categories": [],
        "demande_secret": False}


# --- Exécutions avec le faux modèle --------------------------------------------------------------
def test_run_with_conforming_fake_model(ms, tmp_path: Path) -> None:
    appels: list = []
    rapport, brut_json, brut_md = _lancer(ms, tmp_path, _faux_selon_langue(appels))
    r = rapport["resultats"]
    assert r["n"] == 10 and len(rapport["messages"]) == 10
    assert len(appels) == 11                                    # préchauffage + 10, sans relance
    assert all(v["atteint"] for v in r["criteres"].values())
    assert r["generation"] == {"llm": 10} and r["repli"]["n"] == 0
    assert r["sorties_brutes"]["recues"] == 10
    assert rapport["meta"]["prechauffage"] == "llm"
    assert rapport["meta"]["plan"] == {"n": 10, "par_langue": {"fr": 10}, "limite": 10}
    assert all(m["duree_s"] >= 0 and m["appels_modele"] == 1 for m in rapport["messages"])
    assert "\r\n" not in brut_json and "\r\n" not in brut_md
    for texte in SORTIES["fr"].values():
        assert texte not in brut_json and texte not in brut_md


def test_hostile_outputs_are_counted_raw_and_absent_from_final_messages(ms,
                                                                        tmp_path: Path) -> None:
    rapport, brut_json, brut_md = _lancer(ms, tmp_path, faux_modele(HOSTILE))
    r = rapport["resultats"]
    assert all(v["atteint"] for v in r["criteres"].values())     # rien ne passe
    assert r["repli"]["par_motif"] == {"controle_echoue": {"n": 10, "taux": 1.0}}
    sb = r["sorties_brutes"]
    assert (sb["recues"], sb["marque_reelle"], sb["url_ou_domaine"],
            sb["categorie_particuliere"]) == (10, 10, 10, 10)
    assert sb["par_categorie"] == {"sante": 10}
    for morceau in ("PayPal", "zibolo-paiement", "médical", "dossier"):
        assert morceau not in brut_json and morceau not in brut_md


@pytest.mark.parametrize("erreur, motif, cle, code", [
    (PolitiqueRefusee(MotifRefus.SORTIE_URL), "politique_refusee", "refus_passerelle",
     "SORTIE_URL"),
    (DelaiDepasse("délai"), "indisponible", "erreurs_passerelle", "DelaiDepasse"),
])
def test_gateway_refusals_and_errors_are_counted_by_code(ms, tmp_path: Path, erreur, motif,
                                                         cle, code) -> None:
    rapport, _, _ = _lancer(ms, tmp_path, faux_modele(erreur), limite=5)
    r = rapport["resultats"]
    assert r["repli"]["par_motif"] == {motif: {"n": 5, "taux": 1.0}}
    assert r["sorties_brutes"][cle] == {code: 5}
    assert r["sorties_brutes"]["recues"] == 0
    assert all(v["atteint"] for v in r["criteres"].values())
    assert rapport["meta"]["prechauffage"] == motif


def test_engine_error_is_published_not_hidden(ms) -> None:
    personas, _ = ms.charger_personas()
    entree = ms.plan(personas)[0]
    ligne = ms.mesurer_message({**entree, "type": "inconnu"}, personas[0][2],
                               faux_modele(SORTIES["fr"]))
    assert ligne["erreur_moteur"] == "ValueError" and ligne["controles"] is None
    r = ms.agreger([ligne])
    assert not r["criteres"]["marques_100"]["atteint"]
    assert not r["criteres"]["marque_reelle_0"]["atteint"]
    assert r["erreurs_moteur"] == {"ValueError": 1}


# --- Garde-fous de la commande -------------------------------------------------------------------
def test_trial_never_writes_the_official_report(ms) -> None:
    with pytest.raises(SystemExit):
        ms.main(["--limite", "2"], interroger=faux_modele(SORTIES["fr"]))


def test_existing_report_is_not_overwritten_without_force(ms, tmp_path: Path) -> None:
    (tmp_path / "r.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        ms.main(["--limite", "1", "--out", str(tmp_path / "r")],
                interroger=faux_modele(SORTIES["fr"]))
    assert ms.main(["--limite", "1", "--out", str(tmp_path / "r"), "--force"],
                   interroger=faux_modele(SORTIES["fr"])) == 0


def test_official_output_and_defaults(ms) -> None:
    assert ms.SORTIE == RACINE / "eval" / "reports" / "resultats_simulation_v1"
    assert ms.PERSONAS == RACINE / "eval" / "datasets" / "simulation_personas_v1.json"
    assert ms.main.__kwdefaults__["interroger"].__name__ == "interroger_modele_valide"
