"""Jeu `risque_profils_v1` et script `preparer_risque_v1.py` : forme seulement, AUCUN score.

Ces tests ne calculent jamais de score sur le jeu : le moteur est même remplacé par
un piège pendant la préparation. La mesure ne se fait qu'après l'annotation humaine.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

from app.contracts_models import Finding
from app.persona.categories_particulieres import detecter_trouvaille

RACINE = Path(__file__).resolve().parents[4]
JEU = RACINE / "eval" / "datasets" / "risque_profils_v1.json"
INTERDITS = re.compile(
    r"score|risque|visibilit|sensibilit|fraîcheur|fraicheur|exploit|probab|confiance|"
    r"barème|%|\d[.,]\d|exemple\.test|rp-\d|<USER_", re.IGNORECASE)


@pytest.fixture(scope="module")
def pr():
    sys.path.insert(0, str(RACINE / "eval" / "metrics"))
    spec = importlib.util.spec_from_file_location(
        "preparer_risque_v1", RACINE / "eval" / "metrics" / "preparer_risque_v1.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def jeu() -> dict:
    return json.loads(JEU.read_text(encoding="utf-8"))


# --- Préparation sans moteur ------------------------------------------------------------------
def test_preparation_never_calls_the_engine(pr, monkeypatch, tmp_path: Path) -> None:
    import app.risk
    import app.risk.exposition

    def piege(*args, **kwargs):
        raise AssertionError("aucun score avant l'annotation")

    monkeypatch.setattr(app.risk.exposition, "evaluer_risque", piege)
    monkeypatch.setattr(app.risk, "evaluer_risque", piege)
    monkeypatch.setattr(app.risk.exposition, "simuler_action", piege)
    pr.ecrire_feuilles(pr.construire_jeu(), tmp_path)


def test_committed_set_is_reproducible(pr, jeu: dict) -> None:
    assert pr.construire_jeu() == jeu


# --- Composition -----------------------------------------------------------------------------
def test_sizes_and_split(jeu: dict, pr) -> None:
    profils = jeu["profils"]
    assert len(profils) == 48
    assert Counter(p["split"] for p in profils) == {"calibrage": 16, "test": 32}
    par_strate = Counter((pr.strate(p), p["split"]) for p in profils)
    for s in ("etudiant", "salarie", "expose", "cas_limite", "jumeaux"):
        assert par_strate[(s, "calibrage")] >= 2 and par_strate[(s, "test")] >= 4, s


def test_archetypes_edge_cases_and_twins(jeu: dict) -> None:
    profils = jeu["profils"]
    assert Counter(p["archetype"] for p in profils if p["famille"] == "archetype") == {
        "etudiant": 8, "salarie": 8, "expose": 8}
    assert set(p["cas_limite"] for p in profils if p["famille"] == "cas_limite") == {
        "mdp_seul", "beaucoup_faibles", "ancienne", "a_revoir", "sans_fiche_persona"}
    jumeaux = [p for p in profils if p["famille"] == "jumeaux"]
    assert len(jumeaux) == 16
    par_id = {p["id"]: p for p in profils}
    for p in jumeaux:
        autre = par_id[p["jumeau"]["avec"]]
        assert autre["jumeau"]["avec"] == p["id"]
        assert autre["split"] == p["split"]   # une paire jumelle ne se coupe pas
        assert autre["jumeau"]["facteur"] == p["jumeau"]["facteur"]
    assert len({p["jumeau"]["facteur"] for p in jumeaux}) == 8


def test_findings_are_valid_fictitious_and_outside_fr_s61(jeu: dict) -> None:
    for p in jeu["profils"]:
        assert p["user_id"].startswith("user-fictif-")
        for t in p["trouvailles"]:
            f = Finding.model_validate_json(json.dumps(t["finding"]))
            assert f.user_id == p["user_id"]
            assert f.source.domain.endswith(".exemple.test")
            assert detecter_trouvaille(f) is None


def test_every_profile_has_actions_numbered_in_order(jeu: dict) -> None:
    for p in jeu["profils"]:
        ids = [a["id"] for a in p["actions_possibles"]]
        assert ids == [f"a{i}" for i in range(1, len(ids) + 1)] and ids, p["id"]


# --- Paires -----------------------------------------------------------------------------------
def test_pairs(jeu: dict) -> None:
    paires = jeu["paires"]
    split = {p["id"]: p["split"] for p in jeu["profils"]}
    assert Counter(p["split"] for p in paires) == {"calibrage": 40, "test": 80}
    assert len({p["id"] for p in paires}) == 120
    assert len({frozenset((p["a"], p["b"])) for p in paires}) == 120
    assert all(p["a"] != p["b"] and split[p["a"]] == split[p["b"]] == p["split"]
               for p in paires)
    assert sum(p["jumeaux"] for p in paires) == 8   # toutes les paires jumelles
    seconds = [p for p in paires if p["second_annotateur"]]
    assert len(seconds) == 30 and all(p["split"] == "test" for p in seconds)


# --- Feuilles ----------------------------------------------------------------------------------
def _lignes(chemin: Path) -> list[dict[str, str]]:
    with chemin.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def test_sheets(pr, jeu: dict, tmp_path: Path) -> None:
    principale, action, second = pr.ecrire_feuilles(jeu, tmp_path)
    lignes = _lignes(principale)
    assert [ligne["id_paire"] for ligne in lignes] == [p["id"] for p in jeu["paires"]]
    assert list(lignes[0]) == ["id_paire", "profil_A", "profil_B", "plus_expose"]
    assert all(ligne["plus_expose"] == "" for ligne in lignes)
    ids_second = [ligne["id_paire"] for ligne in _lignes(second)]
    assert len(ids_second) == 30 and set(ids_second) <= {ligne["id_paire"] for ligne in lignes}
    actions = _lignes(action)
    assert len(actions) == 48 and all(ligne["premiere_action"] == "" for ligne in actions)
    with pytest.raises(FileExistsError):
        pr.ecrire_feuilles(jeu, tmp_path)


def test_descriptions_carry_no_factor_score_or_identifier(pr, jeu: dict) -> None:
    for p in jeu["profils"]:
        texte = pr.decrire_profil(p) + "\n" + pr.decrire_actions(p)
        assert not INTERDITS.search(texte), (p["id"], INTERDITS.search(texte).group())
        assert texte.count("\n") >= len(p["trouvailles"]) - 1


def test_persona_twins_look_identical_to_the_annotator(pr, jeu: dict) -> None:
    par_id = {p["id"]: p for p in jeu["profils"]}
    for p in jeu["profils"]:
        if p["jumeau"] and p["jumeau"]["facteur"] == "fiche_persona":
            autre = par_id[p["jumeau"]["avec"]]
            assert pr.decrire_profil(p) == pr.decrire_profil(autre)
            assert p["fiche_persona"] != autre["fiche_persona"]


def test_split_is_deterministic(pr) -> None:
    profils = pr.generer_profils()
    assert pr.decoupage_stratifie(profils) == pr.decoupage_stratifie(profils)
    assert pr.decoupage_stratifie(profils, 1) != pr.decoupage_stratifie(profils)
