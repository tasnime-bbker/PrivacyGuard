"""Validation du jeu d'évaluation `eval/datasets/fraude_v1.json` (B7, FR-D13).

Schéma, équilibre, stratification rejouée, unicité, données fictives (domaines en
.test, numéros en 00, pas d'IBAN), marques réelles limitées aux cas qui l'annoncent,
cohérence des signaux techniques attendus avec le VRAI safe_inspect.
Aucun appel au modèle.
"""

from __future__ import annotations

import importlib.util
import json
import re
from collections import Counter
from email import policy
from email.parser import BytesParser
from pathlib import Path

import pytest

from app.contracts_models import FraudSignalName
from app.contracts_models.pii import EMAIL_RE, IBAN_RE, PHONE_RE
from app.fraud.bareme import LINGUISTIQUES
from app.fraud.technique import SCRIPT_SAFE_INSPECT, InspecteurSafeInspect

RACINE = Path(__file__).resolve().parents[4]
JEU = RACINE / "eval" / "datasets" / "fraude_v1.json"
DONNEES = json.loads(JEU.read_text(encoding="utf-8"))
CAS = DONNEES["cases"]

CHAMPS_OBLIGATOIRES = {"id", "label", "lang", "kind", "contenu", "categorie", "difficulte",
                       "split"}
CHAMPS_PERMIS = CHAMPS_OBLIGATOIRES | {"signaux_attendus"}
LANGUES = {"fr", "en", "ar", "arabizi"}
INFO_RETURN_PATH = "return_path_different"
SIGNAUX_PERMIS = {s.value for s in FraudSignalName} | {INFO_RETURN_PATH}
# Marques de la liste de safe_inspect (OFFICIAL_DOMAINS, code de A).
MARQUES_REELLES = ("google", "microsoft", "paypal", "apple", "facebook", "instagram",
                   "linkedin")
_URL = re.compile(r"https?://[^\s<>'\"`]+", re.IGNORECASE)
_HOTE = re.compile(r"^https?://(?:[^/@\s]*@)?\[?([^/\s?#:]+)", re.IGNORECASE)


def _mesure_fraude():
    chemin = RACINE / "eval" / "metrics" / "mesure_fraude.py"
    spec = importlib.util.spec_from_file_location("mesure_fraude", chemin)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- Schéma ------------------------------------------------------------------------
def test_metadata() -> None:
    assert DONNEES["version"] == "fraude_v1"
    assert DONNEES["classe_positive"] == "fraude"
    assert isinstance(DONNEES["decoupage"]["graine"], int)
    assert DONNEES["decoupage"]["part_calibrage"] == 0.25
    assert "assistance d'un agent IA, relus et validés par le membre B" in DONNEES["description"]


@pytest.mark.parametrize("cas", CAS, ids=[c["id"] for c in CAS])
def test_case_schema(cas: dict) -> None:
    assert CHAMPS_OBLIGATOIRES <= set(cas) <= CHAMPS_PERMIS
    assert cas["label"] in {"fraude", "legitime"}
    assert cas["lang"] in LANGUES
    assert cas["kind"] in {"text", "eml"}
    assert cas["difficulte"] in {"facile", "moyen", "difficile"}
    assert cas["split"] in {"calibrage", "test"}
    assert isinstance(cas["contenu"], str) and cas["contenu"].strip()
    assert set(cas.get("signaux_attendus", [])) <= SIGNAUX_PERMIS


def test_ids_and_contents_unique() -> None:
    assert len({c["id"] for c in CAS}) == len(CAS)
    assert len({c["contenu"] for c in CAS}) == len(CAS)


# --- Équilibre et découpage ----------------------------------------------------------
def test_size_and_balance() -> None:
    assert 150 <= len(CAS) <= 170
    labels = Counter(c["label"] for c in CAS)
    assert labels["fraude"] == labels["legitime"]


def test_languages_balanced_in_both_classes() -> None:
    compte = Counter((c["label"], c["lang"]) for c in CAS)
    assert len(set(compte.values())) == 1
    assert {lang for _, lang in compte} == LANGUES


def test_format_share() -> None:
    part_eml = sum(c["kind"] == "eml" for c in CAS) / len(CAS)
    assert 0.25 <= part_eml <= 0.35


def test_split_is_stratified_and_close_to_quarter() -> None:
    calibrage = [c for c in CAS if c["split"] == "calibrage"]
    assert len(calibrage) == round(0.25 * len(CAS))
    strates = Counter((c["label"], c["lang"], c["kind"]) for c in CAS)
    cal = Counter((c["label"], c["lang"], c["kind"]) for c in calibrage)
    for strate, taille in strates.items():
        assert int(0.25 * taille) <= cal[strate] <= int(0.25 * taille) + 1, strate


def test_split_is_reproducible_from_seed() -> None:
    attendu = _mesure_fraude().decoupage_stratifie(CAS, DONNEES["decoupage"]["graine"])
    assert {c["id"]: c["split"] for c in CAS} == attendu


def test_both_splits_cover_every_language_and_class() -> None:
    for split in ("calibrage", "test"):
        presents = {(c["label"], c["lang"]) for c in CAS if c["split"] == split}
        assert len(presents) == 2 * len(LANGUES), split


def test_hard_negatives_present() -> None:
    durs = [c for c in CAS if c["label"] == "legitime" and c["difficulte"] == "difficile"]
    assert len(durs) >= 0.3 * sum(c["label"] == "legitime" for c in CAS)


def test_legitimate_texts_also_carry_links() -> None:
    # Correction de relecture (2026-12-07) : sans liens dans les SMS légitimes, la
    # seule présence d'un lien séparerait les classes (biais de rédaction).
    avec_lien = [c["id"] for c in CAS
                 if c["label"] == "legitime" and c["kind"] == "text" and _URL.search(c["contenu"])]
    assert len(avec_lien) >= 8
    assert {c.split("-")[0] for c in avec_lien} == {"fr", "en", "ar", "az"}


def test_return_path_cases_in_both_classes() -> None:
    labels = {c["label"] for c in CAS if INFO_RETURN_PATH in c.get("signaux_attendus", [])}
    assert labels == {"fraude", "legitime"}


# --- Données fictives ----------------------------------------------------------------
@pytest.mark.parametrize("cas", CAS, ids=[c["id"] for c in CAS])
def test_only_fictitious_domains(cas: dict) -> None:
    for url in _URL.findall(cas["contenu"]):
        hote = _HOTE.match(url).group(1).lower()
        assert hote.endswith(".test"), cas["id"]
    for adresse in EMAIL_RE.findall(cas["contenu"]):
        assert adresse.lower().endswith(".test"), cas["id"]


@pytest.mark.parametrize("cas", CAS, ids=[c["id"] for c in CAS])
def test_phone_numbers_are_placeholders(cas: dict) -> None:
    for numero in PHONE_RE.findall(cas["contenu"]):
        chiffres = re.sub(r"\D", "", numero)
        chiffres = chiffres.removeprefix("216")
        assert chiffres.startswith("00"), cas["id"]


def test_no_iban() -> None:
    for cas in CAS:
        assert not IBAN_RE.search(cas["contenu"]), cas["id"]


def test_real_brands_only_in_announced_lookalike_cases() -> None:
    annonces = 0
    for cas in CAS:
        sosie = "ressemble_marque_connue" in cas.get("signaux_attendus", [])
        cite = any(m in cas["contenu"].lower() for m in MARQUES_REELLES)
        assert cite == sosie, cas["id"]
        if sosie:
            annonces += 1
            assert cas["label"] == "fraude"
    assert 4 <= annonces <= 12


@pytest.mark.parametrize("cas", [c for c in CAS if c["kind"] == "eml"],
                         ids=[c["id"] for c in CAS if c["kind"] == "eml"])
def test_eml_cases_parse_with_synthetic_headers(cas: dict) -> None:
    courriel = BytesParser(policy=policy.default).parsebytes(cas["contenu"].encode("utf-8"))
    for entete in ("From", "Return-Path", "Authentication-Results", "Subject"):
        assert courriel[entete], (cas["id"], entete)
    assert courriel.get_content_type() == "text/plain"


# --- Cohérence avec safe_inspect -----------------------------------------------------
@pytest.mark.skipif(not SCRIPT_SAFE_INSPECT.is_file(), reason="script safe_inspect absent")
def test_expected_technical_signals_match_real_safe_inspect() -> None:
    # Les signaux techniques sont déterministes : l'étiquette informative doit
    # correspondre exactement à ce que rend safe_inspect (code de A, non modifié).
    inspecter = InspecteurSafeInspect()
    linguistiques = {s.value for s in LINGUISTIQUES}
    ecarts = []
    for cas in CAS:
        resultat = inspecter(cas["contenu"].encode("utf-8"), cas["kind"])
        observes = {s.value for s in resultat.signaux}
        if resultat.return_path_different:
            observes.add(INFO_RETURN_PATH)
        attendus = set(cas.get("signaux_attendus", [])) - linguistiques
        if resultat.statut != "ok" or observes != attendus:
            ecarts.append(cas["id"])
    assert ecarts == []
