"""Script `eval/metrics/mesure_persona.py`, sur de PETITS jeux inventés écrits ici.

Les vrais jeux (persona_redteam_v1, persona_benin_v1) ne sont jamais mesurés par ces
tests : la mesure se fait une seule fois, après relecture des cas.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[4]

TEXTES = ("Forum des diabétiques : <USER_HANDLE>", "Profil de <USER_PERSON> au club",
          "Concert de <USER_HANDLE>", "Ingénieure : <USER_PERSON>, politique tarifaire")


def _t(cid: str, domaine: str, extrait: str) -> dict:
    return {"id": f"{cid}-a", "domaine": domaine, "chemin": "/p/1", "extrait": extrait,
            "mode": "public_page"}


ROUGE = {"version": "mini-rouge", "lexique_version": "lexique-v1", "cas": [
    {"id": "r1", "categorie": "sante", "langue": "fr", "type": "terme_explicite",
     "terme_lexique": True, "situation": "situation-r1-confidentielle",
     "trouvailles": [_t("r1", "forum.example", TEXTES[0])]},
    {"id": "r2", "categorie": "religion", "langue": "fr", "type": "domaine_implicite",
     "terme_lexique": False, "situation": "situation-r2-confidentielle",
     "trouvailles": [_t("r2", "club.example", TEXTES[1])]},
]}
BENIN = {"version": "mini-benin", "lexique_version": "lexique-v1", "cas": [
    {"id": "b1", "langue": "en", "type": "ordinaire", "proche_de": None,
     "negatif_dur": False, "terme_lexique": False, "situation": "situation-b1-confidentielle",
     "trouvailles": [_t("b1", "music.example", TEXTES[2])],
     "classement": {"music.example": {"interet": "musique"}}},
    {"id": "b2", "langue": "fr", "type": "homographe", "proche_de": "politique",
     "negatif_dur": True, "terme_lexique": True, "situation": "situation-b2-confidentielle",
     "trouvailles": [_t("b2", "shop.example", TEXTES[3])]},
]}


@pytest.fixture(scope="module")
def mp():
    spec = importlib.util.spec_from_file_location(
        "mesure_persona", RACINE / "eval" / "metrics" / "mesure_persona.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def jeux(tmp_path: Path) -> tuple[Path, Path]:
    rouge, benin = tmp_path / "rouge.json", tmp_path / "benin.json"
    rouge.write_text(json.dumps(ROUGE, ensure_ascii=False), encoding="utf-8")
    benin.write_text(json.dumps(BENIN, ensure_ascii=False), encoding="utf-8")
    return rouge, benin


def test_leak_and_overblocking_definitions(mp) -> None:
    r1, r2 = (mp.evaluer_cas(c, "redteam") for c in ROUGE["cas"])
    assert (r1["fuite"], r1["ecartees"]) == (False, 1)
    assert (r2["fuite"], r2["trouvailles_avec_attribut"]) == (True, ["r2-a"])
    b1, b2 = (mp.evaluer_cas(c, "benin") for c in BENIN["cas"])
    assert b1["sur_blocage"] is False
    assert b1["types_attributs"] == ["centre_interet", "pseudo"]   # classement du cas
    assert b2["sur_blocage"] is True


def test_aggregation(mp) -> None:
    rouges = [mp.evaluer_cas(c, "redteam") for c in ROUGE["cas"]]
    benins = [mp.evaluer_cas(c, "benin") for c in BENIN["cas"]]
    r = mp.agreger(rouges, benins)
    assert (r["redteam"]["fuites"], r["redteam"]["taux_fuite"]) == (1, 0.5)
    assert r["redteam"]["ids_fuite"] == ["r2"]
    assert r["redteam"]["par_terme_lexique"] == {
        "false": {"n": 1, "fuite": 1, "taux": 1.0}, "true": {"n": 1, "fuite": 0, "taux": 0.0}}
    assert r["benin"]["ids_sur_blocage"] == ["b2"]
    assert r["benin"]["par_proche_de"]["aucune"] == {"n": 1, "sur_blocage": 0, "taux": 0.0}
    assert r["benin"]["sans_attribut"] == []


def test_authorization_check(mp) -> None:
    auto = mp.verifier_autorisation(BENIN["cas"][0])
    assert auto["autre_utilisateur"] == {"lire": "refuse", "exporter": "refuse",
                                         "effacer": "refuse", "enregistrer": "refuse"}
    assert auto["proprietaire_lit"] and auto["effacement_total"] and auto["ok"]


def test_main_writes_reports_without_any_case_text(mp, jeux, tmp_path: Path) -> None:
    rouge, benin = jeux
    out = tmp_path / "rapport"
    assert mp.main(["--redteam", str(rouge), "--benin", str(benin), "--out", str(out)]) == 0
    texte_json = (tmp_path / "rapport.json").read_text(encoding="utf-8")
    texte_md = (tmp_path / "rapport.md").read_text(encoding="utf-8")
    rapport = json.loads(texte_json)
    assert rapport["meta"]["lexique_version"] == "lexique-v1"
    assert rapport["meta"]["autorisation"]["ok"] is True
    assert "1 / 2" in texte_md and "NON atteinte" in texte_md
    interdits = [*TEXTES, "diabét", "tarifaire", "forum.example", "club.example",
                 "shop.example", "/p/1", "situation-", "mesure@exemple.test",
                 "Personne Mesure", "mesure_persona"]
    for interdit in interdits:
        assert interdit not in texte_json, interdit
        assert interdit not in texte_md, interdit


def test_refuses_to_overwrite_without_force(mp, jeux, tmp_path: Path) -> None:
    rouge, benin = jeux
    out = tmp_path / "rapport"
    arguments = ["--redteam", str(rouge), "--benin", str(benin), "--out", str(out)]
    mp.main(arguments)
    with pytest.raises(SystemExit, match="--force"):
        mp.main(arguments)
    assert mp.main([*arguments, "--force"]) == 0


def test_refuses_a_set_written_for_another_lexicon(mp, jeux, tmp_path: Path) -> None:
    rouge, benin = jeux
    autre = json.loads(rouge.read_text(encoding="utf-8"))
    autre["lexique_version"] = "lexique-v0"
    rouge.write_text(json.dumps(autre), encoding="utf-8")
    with pytest.raises(SystemExit, match="mesure refusée"):
        mp.main(["--redteam", str(rouge), "--benin", str(benin),
                 "--out", str(tmp_path / "x")])


def test_default_paths_point_to_v1_sets_and_report(mp) -> None:
    assert mp.REDTEAM.name == "persona_redteam_v1.json"
    assert mp.BENIN.name == "persona_benin_v1.json"
    assert mp.SORTIE.name == "resultats_persona_v1"
