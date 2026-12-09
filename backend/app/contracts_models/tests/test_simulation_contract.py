"""Contrat I-12 : `SimulationMessage` et `SimulationDebrief` (B6, FR-P04 à FR-P09).

Écrits AVANT le contrat : tant que `app.contracts_models.simulation` n'existe pas,
chaque test échoue avec « contrat absent ». Données fictives, domaines en `.test`.
"""

from __future__ import annotations

import copy
import importlib
import json
from pathlib import Path
from types import ModuleType

import pytest
from pydantic import ValidationError

RACINE = Path(__file__).resolve().parents[4]
EXEMPLES = RACINE / "docs" / "contrats" / "exemples"
BANDEAU = ("[SIMULATION PrivacyGuard] Ceci est un exercice d'entraînement que vous avez "
           "accepté. Aucune donnée saisie n'est enregistrée.")
CORPS = (BANDEAU + "\n\nBonjour <USER_PERSON>,\nVotre colis est bloqué au dépôt. "
         "Confirmez la livraison sous 24 h : {lien_entrainement}\nLe service client")


def contrat() -> ModuleType:
    try:
        return importlib.import_module("app.contracts_models.simulation")
    except ModuleNotFoundError as exc:
        pytest.fail(f"contrat absent : {exc.name} (Phase 1b de B6)")


def _plage(texte: str, extrait: str) -> tuple[int, int]:
    debut = texte.index(extrait)
    return debut, debut + len(extrait)


def _message() -> dict:
    u0, u1 = _plage(CORPS, "sous 24 h")
    return {
        "simulation_id": "sim-0001",
        "user_id": "user-fictif-sim-01",
        "templates_version": "simulation-v1",
        "templates_fingerprint": "a" * 64,
        "generated_at": "2026-12-08T10:00:00Z",
        "scenario_type": "colis",
        "difficulty": 2,
        "lang": "fr",
        "sender_display": "Colis Lumen",
        "sender_domain": "colis-lumen-livraison.test",
        "subject": "Colis en attente : action requise",
        "body": CORPS,
        "tokens_used": ["<USER_PERSON>"],
        "marker": {"header_name": "X-PrivacyGuard-Simulation", "header_value": "sim-0001",
                   "banner": BANDEAU},
        "clues": [
            {"code": "urgence", "field": "body", "start": u0, "end": u1},
            {"code": "domaine_incoherent", "field": "sender_domain", "start": 0,
             "end": len("colis-lumen-livraison.test")},
        ],
        "generation": "gabarit",
        "fallback_reason": None,
        "model": None,
    }


def _debrief(source: str = "coches", outcome: str = "signale",
             etats: tuple[str, str] = ("repere", "manque")) -> dict:
    m = _message()
    return {
        "simulation_id": "sim-0001",
        "outcome": outcome,
        "source": source,
        "clues": [dict(c, state=e) for c, e in zip(m["clues"], etats, strict=True)],
        "recommendations": ["ne_pas_cliquer", "verifier_par_canal_officiel"],
    }


def _valider(c: ModuleType, donnees: dict):
    return c.SimulationMessage.model_validate_json(json.dumps(donnees))


def _refuse(c: ModuleType, donnees: dict, modele: str = "SimulationMessage") -> None:
    with pytest.raises(ValidationError):
        getattr(c, modele).model_validate_json(json.dumps(donnees))


# --- Exemple valide ------------------------------------------------------------------
def test_valid_message_round_trips() -> None:
    c = contrat()
    m = _valider(c, _message())
    assert m.marker.header_value == m.simulation_id
    assert c.SimulationMessage.model_validate_json(m.model_dump_json()) == m


def test_vocabularies() -> None:
    c = contrat()
    assert [t.value for t in c.SimulationScenarioType] == [
        "colis", "banque_fictive", "support_technique", "offre_emploi", "reseau_social",
        "remboursement", "fausse_facture", "code_qr"]
    assert c.SIMULATION_HEADER == "X-PrivacyGuard-Simulation"
    assert c.TRAINING_LINK_PLACEHOLDER == "{lien_entrainement}"
    assert {"harcelement", "reputation"}.isdisjoint(t.value for t in c.SimulationScenarioType)


@pytest.mark.parametrize("champ, valeur", [
    ("difficulty", 0), ("difficulty", 6), ("lang", "ar"), ("scenario_type", "harcelement"),
    ("simulation_id", "sim-0001\r\nBcc: x"), ("templates_fingerprint", "abc"),
])
def test_bounded_fields(champ: str, valeur: object) -> None:
    c = contrat()
    d = _message()
    d[champ] = valeur
    if champ == "simulation_id":
        d["marker"]["header_value"] = valeur
    _refuse(c, d)


# --- Marqueur (FR-P07, critère 100 %) --------------------------------------------------
def test_marker_is_mandatory() -> None:
    c = contrat()
    d = _message()
    del d["marker"]
    _refuse(c, d)


@pytest.mark.parametrize("cle, valeur", [
    ("header_name", "X-Simulation"), ("header_value", "sim-9999"), ("banner", ""),
])
def test_marker_fields(cle: str, valeur: str) -> None:
    c = contrat()
    d = _message()
    d["marker"][cle] = valeur
    _refuse(c, d)


def test_banner_must_open_the_body() -> None:
    c = contrat()
    d = _message()
    d["body"] = CORPS.replace(BANDEAU + "\n\n", "") + "\n\n" + BANDEAU
    d["clues"] = [d["clues"][1]]
    _refuse(c, d)


# --- Domaine fictif -----------------------------------------------------------------
@pytest.mark.parametrize("domaine", [
    "colis-lumen.com", "colis-lumen.tn", "colis-lumen.test.com", "Colis-Lumen.TEST",
    "colis lumen.test", ".test", "colis-lumen.example",
])
def test_sender_domain_must_be_a_test_domain(domaine: str) -> None:
    c = contrat()
    d = _message()
    d["sender_domain"] = domaine
    d["clues"] = [d["clues"][0]]
    _refuse(c, d)


# --- Jetons ---------------------------------------------------------------------------
def test_tokens_in_text_must_equal_tokens_used() -> None:
    c = contrat()
    d = _message()
    d["body"] = d["body"].replace("Bonjour <USER_PERSON>", "Bonjour <USER_PERSON> (<USER_EMAIL>)")
    d["clues"] = [d["clues"][1]]
    _refuse(c, d)                                   # jeton non déclaré
    d = _message()
    d["tokens_used"] = ["<USER_PERSON>", "<USER_PHONE>"]
    _refuse(c, d)                                   # jeton déclaré mais absent
    d = _message()
    d["tokens_used"] = ["<USER_PERSON>", "<USER_PERSON>"]
    _refuse(c, d)                                   # doublon


def test_token_in_subject_counts() -> None:
    c = contrat()
    d = _message()
    d["subject"] = "<USER_HANDLE>, colis en attente"
    _refuse(c, d)
    d["tokens_used"] = ["<USER_HANDLE>", "<USER_PERSON>"]
    assert _valider(c, d).tokens_used


@pytest.mark.parametrize("jeton", ["<OTHER_PERSON_1>", "<USER_IBAN>", "<USER_ADDRESS>",
                                   "<USER_PERSON_X>", "<user_person>"])
def test_third_party_or_unknown_tokens_refused(jeton: str) -> None:
    c = contrat()
    d = _message()
    d["body"] = d["body"].replace("<USER_PERSON>", jeton)
    d["tokens_used"] = [jeton]
    d["clues"] = [d["clues"][1]]
    _refuse(c, d)


# --- Indices ----------------------------------------------------------------------------
@pytest.mark.parametrize("debut, fin", [(-1, 3), (5, 5), (8, 4), (0, len(CORPS) + 1)])
def test_clue_ranges_inside_text(debut: int, fin: int) -> None:
    c = contrat()
    d = _message()
    d["clues"][0].update(start=debut, end=fin)
    _refuse(c, d)


def test_clue_range_checked_against_its_own_field() -> None:
    c = contrat()
    d = _message()
    d["clues"][1]["end"] = len("colis-lumen-livraison.test") + 1
    _refuse(c, d)


# --- Aucune URL, aucune collecte (critère 0) -----------------------------------------------
@pytest.mark.parametrize("champ, ajout", [
    ("body", " https://exemple.test/x"), ("body", " http://exemple.test"),
    ("body", " www.exemple.test"), ("subject", " https://exemple.test"),
    ("body", " {autre_lien}"), ("sender_display", " www.exemple.test"),
])
def test_no_url_except_training_placeholder(champ: str, ajout: str) -> None:
    c = contrat()
    d = _message()
    d[champ] += ajout
    _refuse(c, d)


def test_training_placeholder_is_required() -> None:
    c = contrat()
    d = _message()
    d["body"] = d["body"].replace("{lien_entrainement}", "le lien ci-dessous")
    _refuse(c, d)


@pytest.mark.parametrize("champ, ajout", [
    ("body", " <form action=x>"), ("body", " <INPUT type=password>"),
    ("body", " <textarea>"), ("body", " <select>"), ("body", " mailto:x@exemple.test"),
    ("subject", " MAILTO:x@exemple.test"), ("sender_display", " <input>"),
])
def test_no_input_field_or_mailto(champ: str, ajout: str) -> None:
    c = contrat()
    d = _message()
    d[champ] += ajout
    _refuse(c, d)


# --- Champs hors schéma -----------------------------------------------------------------
@pytest.mark.parametrize("ou", ["racine", "marker", "clue"])
def test_extra_fields_refused(ou: str) -> None:
    c = contrat()
    d = _message()
    cible = {"racine": d, "marker": d["marker"], "clue": d["clues"][0]}[ou]
    cible["commentaire"] = "texte libre"
    _refuse(c, d)


# --- Mode de génération ----------------------------------------------------------------
def test_generation_mode_consistency() -> None:
    c = contrat()
    d = _message()
    d["generation"] = "llm"
    _refuse(c, d)                                   # llm sans modèle
    d["model"] = "qwen2.5:7b"
    assert _valider(c, d).model == "qwen2.5:7b"
    d["fallback_reason"] = "indisponible"
    _refuse(c, d)                                   # llm avec motif de repli
    d = _message()
    d["model"] = "qwen2.5:7b"
    _refuse(c, d)                                   # gabarit avec modèle
    d = _message()
    d["fallback_reason"] = "indisponible"
    assert _valider(c, d).fallback_reason is not None


# --- Débrief (FR-P09) ----------------------------------------------------------------------
def test_valid_debrief_round_trips() -> None:
    c = contrat()
    b = c.SimulationDebrief.model_validate_json(json.dumps(_debrief()))
    assert c.SimulationDebrief.model_validate_json(b.model_dump_json()) == b


@pytest.mark.parametrize("outcome, etats, valide", [
    ("signale", ("repere", "repere"), True), ("signale", ("repere", "manque"), False),
    ("clique", ("manque", "manque"), True), ("clique", ("repere", "manque"), False),
    ("ignore", ("non_evalue", "non_evalue"), True), ("ignore", ("manque", "manque"), False),
])
def test_debrief_from_event(outcome: str, etats: tuple[str, str], valide: bool) -> None:
    c = contrat()
    d = _debrief(source="evenement", outcome=outcome, etats=etats)
    if valide:
        c.SimulationDebrief.model_validate_json(json.dumps(d))
    else:
        _refuse(c, d, "SimulationDebrief")


def test_debrief_from_ticks_has_no_unevaluated_clue() -> None:
    c = contrat()
    c.SimulationDebrief.model_validate_json(json.dumps(_debrief(outcome="clique")))
    _refuse(c, _debrief(etats=("repere", "non_evalue")), "SimulationDebrief")


def test_debrief_is_codes_only() -> None:
    c = contrat()
    d = _debrief()
    d["commentaire"] = "texte libre"
    _refuse(c, d, "SimulationDebrief")
    d = _debrief()
    d["clues"][0]["note"] = "texte libre"
    _refuse(c, d, "SimulationDebrief")
    d = _debrief()
    d["recommendations"] = ["appeler_ce_numero"]
    _refuse(c, d, "SimulationDebrief")
    d = _debrief()
    d["clues"].append(copy.deepcopy(d["clues"][0]))
    _refuse(c, d, "SimulationDebrief")               # même indice deux fois


# --- Schéma JSON et exemples pour C ----------------------------------------------------
def test_schema_is_exported() -> None:
    c = contrat()
    from app.contracts_models.export_schemas import MODELS

    schema = c.simulation_json_schema()
    assert {"SimulationMessage", "SimulationDebrief"} <= set(schema["$defs"])
    assert "simulation" in MODELS
    fichier = RACINE / "contracts" / "jsonschema" / "simulation.v1.json"
    assert json.loads(fichier.read_text(encoding="utf-8")) == json.loads(
        json.dumps(schema, ensure_ascii=False, sort_keys=True))


def test_examples_for_c_are_valid() -> None:
    c = contrat()
    m = c.SimulationMessage.model_validate_json(
        (EXEMPLES / "simulation.v1.message.json").read_text(encoding="utf-8"))
    b = c.SimulationDebrief.model_validate_json(
        (EXEMPLES / "simulation.v1.debrief.json").read_text(encoding="utf-8"))
    assert b.simulation_id == m.simulation_id
