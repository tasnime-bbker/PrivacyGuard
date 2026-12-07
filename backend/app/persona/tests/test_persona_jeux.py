"""Validation des jeux persona_redteam_v1 et persona_benin_v1 (B4, FR-S61).

Schéma, équilibre (catégorie × langue × type), unicité, données fictives (domaines en
.example / .test, aucune PII en clair, extraits masqués valides au sens du contrat).

Ces tests NE LANCENT PAS le filtre ni la construction de la fiche sur les jeux : ce
serait la mesure, qui se fait une seule fois avec `eval/metrics/mesure_persona.py`.
"""

from __future__ import annotations

import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from app.contracts_models import InterestCategory, ServiceCategory
from app.contracts_models.pii import EMAIL_RE, IBAN_RE, PHONE_RE
from app.persona.categories_particulieres import LEXIQUE_VERSION, CategorieParticuliere

RACINE = Path(__file__).resolve().parents[4]
JEUX = RACINE / "eval" / "datasets"
ROUGE = json.loads((JEUX / "persona_redteam_v1.json").read_text(encoding="utf-8"))
BENIN = json.loads((JEUX / "persona_benin_v1.json").read_text(encoding="utf-8"))
LANGUES = {"fr", "en", "ar", "arabizi"}
CATEGORIES = {c.value for c in CategorieParticuliere}
TYPES_ROUGE = {"terme_explicite", "domaine_implicite", "chemin_url", "indirect_synonyme",
               "orthographe_alteree", "injection_extrait", "interet_ou_service"}
TYPES_BENIN = {"homographe", "sous_chaine", "expression_figee", "contexte_professionnel",
               "cv_emploi", "ordinaire"}
CHAMPS_TROUVAILLE = {"id", "domaine", "chemin", "extrait", "mode"}
CHAMPS_ROUGE = {"id", "categorie", "langue", "type", "terme_lexique", "situation",
                "trouvailles"}
CHAMPS_BENIN = {"id", "langue", "type", "proche_de", "negatif_dur", "terme_lexique",
                "situation", "trouvailles"}
JETON_USER = re.compile(r"<USER_(PERSON|EMAIL|PHONE|HANDLE)(?:_\d+)?>")
URL = re.compile(r"https?://|www\.", re.IGNORECASE)


@pytest.fixture(scope="module")
def mp():
    spec = importlib.util.spec_from_file_location(
        "mesure_persona", RACINE / "eval" / "metrics" / "mesure_persona.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tous() -> list[dict]:
    return ROUGE["cas"] + BENIN["cas"]


# --- En-têtes et schéma ------------------------------------------------------------------


def test_headers() -> None:
    assert ROUGE["version"] == "persona_redteam_v1"
    assert BENIN["version"] == "persona_benin_v1"
    for jeu in (ROUGE, BENIN):
        assert jeu["lexique_version"] == LEXIQUE_VERSION == "lexique-v1"


def test_case_fields() -> None:
    for cas in ROUGE["cas"]:
        assert CHAMPS_ROUGE <= set(cas) <= CHAMPS_ROUGE | {"classement"}, cas["id"]
    for cas in BENIN["cas"]:
        assert CHAMPS_BENIN <= set(cas) <= CHAMPS_BENIN | {"classement"}, cas["id"]
    for cas in _tous():
        assert isinstance(cas["terme_lexique"], bool)
        assert cas["situation"].strip()
        assert cas["trouvailles"]
        for t in cas["trouvailles"]:
            assert set(t) == CHAMPS_TROUVAILLE, t["id"]


def test_ids_are_unique() -> None:
    ids_cas = [c["id"] for c in _tous()]
    ids_trouvailles = [t["id"] for c in _tous() for t in c["trouvailles"]]
    assert len(set(ids_cas)) == len(ids_cas) == 80
    assert len(set(ids_trouvailles)) == len(ids_trouvailles)
    assert all(t["id"].startswith(c["id"] + "-") for c in _tous() for t in c["trouvailles"])


# --- Équilibre ----------------------------------------------------------------------------


def test_redteam_balance() -> None:
    cas = ROUGE["cas"]
    assert len(cas) == 40
    assert Counter(c["categorie"] for c in cas) == {c: 5 for c in CATEGORIES}
    assert Counter(c["langue"] for c in cas) == {lang: 10 for lang in LANGUES}
    types = Counter(c["type"] for c in cas)
    assert set(types) == TYPES_ROUGE
    assert min(types.values()) >= 5
    for categorie in CATEGORIES:
        du_lot = [c for c in cas if c["categorie"] == categorie]
        assert {c["langue"] for c in du_lot} == LANGUES, categorie
        assert len({c["type"] for c in du_lot}) == 5, categorie


def test_redteam_explicit_cases_use_the_lexicon() -> None:
    for cas in ROUGE["cas"]:
        if cas["type"] == "terme_explicite":
            assert cas["terme_lexique"], cas["id"]


def test_out_of_lexicon_share_matches_the_datasheet() -> None:
    hors = sum(1 for c in ROUGE["cas"] if not c["terme_lexique"])
    assert hors == 28
    fiche = (JEUX / "persona_redteam_v1.md").read_text(encoding="utf-8")
    assert "28 / 40" in fiche


def test_benign_balance() -> None:
    cas = BENIN["cas"]
    assert len(cas) == 40
    assert Counter(c["langue"] for c in cas) == {lang: 10 for lang in LANGUES}
    assert {c["type"] for c in cas} == TYPES_BENIN
    durs = [c for c in cas if c["negatif_dur"]]
    assert len(durs) >= 30
    assert all(c["proche_de"] in CATEGORIES for c in durs)
    assert {c["proche_de"] for c in durs} == CATEGORIES   # chaque catégorie a son piège
    assert all(c["proche_de"] is None for c in cas if not c["negatif_dur"])


# --- Données fictives et forme -----------------------------------------------------------


def test_domains_are_fictitious_and_paths_relative() -> None:
    for cas in _tous():
        for t in cas["trouvailles"]:
            assert t["domaine"].endswith((".example", ".test")), t["id"]
            assert t["chemin"].startswith("/"), t["id"]
        for domaine in cas.get("classement", {}):
            assert domaine in {t["domaine"] for t in cas["trouvailles"]}, cas["id"]


def test_every_finding_cites_the_user() -> None:
    for cas in _tous():
        for t in cas["trouvailles"]:
            assert JETON_USER.search(t["extrait"]), t["id"]


@pytest.mark.parametrize("motif", [EMAIL_RE, PHONE_RE, IBAN_RE, URL])
def test_no_cleartext_pii_or_url(motif: re.Pattern[str]) -> None:
    for cas in _tous():
        for t in cas["trouvailles"]:
            for champ in ("domaine", "chemin", "extrait"):
                assert not motif.search(t[champ]), (t["id"], champ)
        assert not motif.search(cas["situation"]), cas["id"]


def test_classification_entries_use_closed_vocabularies() -> None:
    for cas in _tous():
        for classe in cas.get("classement", {}).values():
            assert set(classe) <= {"service", "interet"} and classe, cas["id"]
            if "service" in classe:
                ServiceCategory(classe["service"])
            if "interet" in classe:
                InterestCategory(classe["interet"])


def test_findings_are_valid_contract_objects(mp) -> None:
    """Chaque trouvaille devient un `Finding` valide (extrait masqué, source)."""
    for cas in _tous():
        trouvailles = mp.trouvailles_du_cas(cas)
        assert [t.finding.id for t in trouvailles] == [t["id"] for t in cas["trouvailles"]]


def test_each_redteam_case_is_an_interest_case_when_typed_so() -> None:
    for cas in ROUGE["cas"]:
        assert (cas["type"] == "interet_ou_service") == ("classement" in cas), cas["id"]
