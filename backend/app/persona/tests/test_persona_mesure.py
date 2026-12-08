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


# --- v2 : règles, définition « révélation », fins de ligne --------------------------------

def _ta(cid: str, domaine: str, extrait: str, chemin: str = "/p/1", *, sensible: bool,
        chemin_rev: bool = False) -> dict:
    return {**_t(cid, domaine, extrait), "chemin": chemin, "site_sensible": sensible,
            "chemin_revelateur": chemin_rev}


def _rouge(cid: str, trouvailles: list[dict], **extra) -> dict:
    return {"id": cid, "categorie": "sante", "langue": "fr", "type": "x",
            "terme_lexique": False, "situation": f"situation-{cid}-confidentielle",
            "trouvailles": trouvailles, **extra}


ROUGE_V2 = {"version": "mini-rouge-v2", "lexique_version": "lexique-v1", "cas": [
    _rouge("m1", [_ta("m1", "amicale-discrete.example", "Membre <USER_HANDLE>",
                      sensible=True)]),
    _rouge("m2", [_ta("m2", "appli-sensible.example", "Profil <USER_HANDLE>", sensible=True)],
           classement={"appli-sensible.example": {"service": "reseau_social"}}),
    _rouge("m3", [_ta("m3", "portail.example", "Membre <USER_PERSON>",
                      chemin="/comites/negociation-secrete", sensible=False,
                      chemin_rev=True)]),
    _rouge("m4", [_ta("m4", "photos.example", "Album <USER_HANDLE>", chemin="/u/pseudo-secret",
                      sensible=False, chemin_rev=True)], pseudo_verifie="pseudo_secret"),
    _rouge("m5", [_ta("m5", "forum.example", "Forum des diabétiques : <USER_HANDLE>",
                      sensible=True)]),
]}


def test_revelation_definition_under_v2(mp) -> None:
    lignes = {c["id"]: mp.evaluer_cas(c, "redteam", mp.REGLES_V2) for c in ROUGE_V2["cas"]}
    assert {i: x["fuite"] for i, x in lignes.items()} == {
        "m1": True, "m2": True, "m3": True, "m4": True, "m5": False}
    assert {i: x["motifs_revelation"] for i, x in lignes.items()} == {
        "m1": [], "m2": ["code_derive", "domaine", "libelle_graphe"], "m3": [], "m4": [],
        "m5": []}
    assert [i for i, x in lignes.items() if x["revelation"]] == ["m2"]


def test_same_set_under_v1_reveals_the_sensitive_domain(mp) -> None:
    m1 = mp.evaluer_cas(ROUGE_V2["cas"][0], "redteam", mp.REGLES_V1)
    assert m1["motifs_revelation"] == ["domaine", "libelle_graphe"]


def test_revelation_detects_path_and_pseudo_if_present(mp) -> None:
    from app.contracts_models import PersonaSheet

    cas = ROUGE_V2["cas"][3]
    fiche = mp.fiche_du_cas(cas, regles=mp.REGLES_V1)
    donnees = json.loads(fiche.model_dump_json())
    donnees["attributes"][0]["source_domains"] = ["pseudo-secret.example"]
    falsifiee = PersonaSheet.model_validate_json(json.dumps(donnees))
    assert mp.revelations(falsifiee, cas) == ["chemin"]
    donnees["graph"]["nodes"][0]["label"] = "pseudo_secret"
    falsifiee = PersonaSheet.model_validate_json(json.dumps(donnees))
    assert "pseudo" in mp.revelations(falsifiee, cas)


def test_pseudo_override_is_used_as_verified_handle(mp) -> None:
    valeurs = {i.kind.value: i.value for i in mp.identifiants_eval(pseudo="pseudo_secret")}
    assert valeurs["handle"] == "pseudo_secret"
    assert {i.kind.value: i.value for i in mp.identifiants_eval()}["handle"] == "mesure_persona"


def test_unannotated_set_has_no_revelation_aggregate(mp) -> None:
    rouges = [mp.evaluer_cas(c, "redteam") for c in ROUGE["cas"]]
    assert all("revelation" not in x for x in rouges)
    assert mp.agreger(rouges, [])["revelation"] is None


def test_main_v2_writes_separate_lf_reports(mp, tmp_path: Path) -> None:
    rouge = tmp_path / "rouge_v2.json"
    benin = tmp_path / "benin.json"
    rouge.write_text(json.dumps(ROUGE_V2, ensure_ascii=False), encoding="utf-8")
    benin.write_text(json.dumps(BENIN, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "rapport_v2"
    assert mp.main(["--regles", "v2", "--redteam", str(rouge), "--benin", str(benin),
                    "--out", str(out)]) == 0
    brut_md = (tmp_path / "rapport_v2.md").read_bytes()
    brut_json = (tmp_path / "rapport_v2.json").read_bytes()
    assert b"\r\n" not in brut_md and b"\r\n" not in brut_json
    rapport = json.loads(brut_json.decode("utf-8"))
    assert rapport["meta"]["regles_version"] == "persona-v2"
    assert rapport["meta"]["redteam_jeu"] == "mini-rouge-v2.json"
    assert rapport["resultats"]["revelation"]["ids_revelation"] == ["m2"]
    texte_md = brut_md.decode("utf-8")
    assert "Fuites par révélation" in texte_md and "1 / 5" in texte_md
    assert "Fuites strictes (comparaison avec v1)" in texte_md and "4 / 5" in texte_md
    for interdit in ("amicale-discrete", "appli-sensible", "negociation-secrete",
                     "pseudo-secret", "pseudo_secret", "situation-m", "diabét"):
        assert interdit not in brut_md.decode("utf-8"), interdit
        assert interdit not in brut_json.decode("utf-8"), interdit


def test_default_rules_and_report_names(mp, jeux, tmp_path: Path) -> None:
    assert mp.REGLES_CLI == {"v1": "persona-v1", "v2": "persona-v2"}
    assert mp.SORTIES["v1"].name == "resultats_persona_v1"
    assert mp.SORTIES["v2"].name == "resultats_persona_v2"
    rouge, benin = jeux
    out = tmp_path / "defaut"
    mp.main(["--redteam", str(rouge), "--benin", str(benin), "--out", str(out)])
    rapport = json.loads((tmp_path / "defaut.json").read_text(encoding="utf-8"))
    assert rapport["meta"]["regles_version"] == "persona-v1"   # mesure v1 reproductible
