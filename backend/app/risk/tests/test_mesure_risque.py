"""Script `eval/metrics/mesure_risque.py`, sur de PETITS jeux inventés écrits ici.

Le vrai jeu (`risque_profils_v1`) n'est jamais mesuré par ces tests : sa mesure se
fait après l'annotation humaine, une fois pour le calibrage et une fois pour le test.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[4]


@pytest.fixture(scope="module")
def mr():
    spec = importlib.util.spec_from_file_location(
        "mesure_risque", RACINE / "eval" / "metrics" / "mesure_risque.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _trouvaille(pid: str, rang: int, categorie: str, mode: str, statut: str = "confirmed",
                proba: float = 0.95, types: tuple[str, ...] = ()) -> dict:
    fid = f"{pid}-f{rang}"
    return {"lieu": "mini", "publiee_le": "2026-09-01T00:00:00+00:00", "indexee": False,
            "types_persona": list(types), "finding": {
                "id": fid, "user_id": f"user-fictif-{pid}", "capture_id": f"cap-{fid}",
                "source": {"url": f"https://site-{fid}.exemple.test/p",
                           "domain": f"site-{fid}.exemple.test", "mode": mode},
                "capture_hash": hashlib.sha256(fid.encode()).hexdigest(),
                "masked_excerpt": "Mention de <USER_PERSON> sur une page de test",
                "category": categorie, "severity": "low",
                "er": {"probability": proba, "signals": {}}, "status": statut}}


def _profil(mr, pid: str, trouvailles: list[dict], fiche: bool = True) -> dict:
    profil = {"id": pid, "split": "test", "fiche_persona": fiche,
              "user_id": f"user-fictif-{pid}", "trouvailles": trouvailles}
    profil["actions_possibles"] = mr.actions_possibles(profil)
    return profil


@pytest.fixture
def mini(mr) -> dict:
    fort = _profil(mr, "m1", [_trouvaille("m1", 1, "leaked_password", "breach_api",
                                          types=("email",))])
    faible = _profil(mr, "m2", [_trouvaille("m2", 1, "other", "public_page")])
    moyen = _profil(mr, "m3", [_trouvaille("m3", 1, "contact", "search_api",
                                           types=("email",)),
                               _trouvaille("m3", 2, "photo", "public_page", "rejected", 0.2)])
    return {"version": "mini", "bareme_cible": "exposition-v1",
            "horloge": "2026-12-07T12:00:00+00:00", "profils": [fort, faible, moyen],
            "paires": [{"id": "t-1", "split": "test", "a": "m1", "b": "m2", "jumeaux": False},
                       {"id": "t-2", "split": "test", "a": "m2", "b": "m3", "jumeaux": True},
                       {"id": "t-3", "split": "test", "a": "m1", "b": "m3",
                        "jumeaux": False}]}


# --- Métriques --------------------------------------------------------------------------------
def test_pairwise_agreement(mr) -> None:
    humain = {"p1": "A", "p2": "B", "p3": "egal", "p4": "A"}
    moteur = {"p1": "A", "p2": "A", "p3": "egal", "p4": "A"}
    r = mr.accord_paires(humain, moteur)
    assert (r["n"], r["accords"], r["taux"]) == (4, 3, 0.75)
    assert (r["n_sans_egal"], r["accords_sans_egal"]) == (3, 2)
    assert r["desaccords"] == ["p2"]


def test_kendall_tau_b_with_ties(mr) -> None:
    humain = {"p1": "A", "p2": "B", "p3": "egal", "p4": "A"}
    moteur = {"p1": "A", "p2": "A", "p3": "egal", "p4": "A"}
    # C = 2 (p1, p4), D = 1 (p2), un ex æquo de chaque côté : (2 − 1) / √(3 × 3)
    assert mr.tau_b(humain, moteur) == pytest.approx(1 / 3, abs=1e-4)
    assert mr.tau_b({"p": "A"}, {"p": "A"}) == 1.0
    assert mr.tau_b({"p": "egal"}, {"p": "A"}) is None


def test_cohen_kappa(mr) -> None:
    premier = dict(zip("abcdef", ["A", "A", "A", "B", "B", "B"], strict=True))
    second = dict(zip("abcdef", ["A", "A", "B", "B", "B", "A"], strict=True))
    # observé 4/6, attendu 0,5 × 0,5 + 0,5 × 0,5 = 0,5 : κ = (0,667 − 0,5) / 0,5
    r = mr.kappa_cohen(premier, second)
    assert (r["n"], r["accord_observe"]) == (6, 0.6667)
    assert r["kappa"] == pytest.approx(1 / 3, abs=1e-4)
    assert mr.kappa_cohen(premier, premier)["kappa"] == 1.0
    assert mr.kappa_cohen({"x": "A"}, {"y": "A"})["n"] == 0


def test_top_k(mr) -> None:
    choix = {"p1": "a2", "p2": "a1", "p3": "a4"}
    classements = {"p1": ["a2", "a1"], "p2": ["a3", "a2", "a1"], "p3": ["a1", "a2", "a3"]}
    assert mr.top_k(choix, classements, 1)["reussis"] == 1
    assert mr.top_k(choix, classements, 3)["reussis"] == 2


def test_engine_direction(mr) -> None:
    assert [mr.sens_moteur(*s) for s in ((40, 20), (20, 40), (30, 30))] == ["A", "B", "egal"]


# --- Lecture des feuilles ---------------------------------------------------------------------
@pytest.mark.parametrize("separateur", [";", ","])
def test_reads_sheets_with_bom_and_either_separator(mr, tmp_path: Path, separateur: str) -> None:
    feuille = tmp_path / "f.csv"
    feuille.write_text(
        separateur.join(["id_paire", "profil_A", "profil_B", "plus_expose"]) + "\n"
        + separateur.join(["t-1", '"texte A"', '"texte B"', "a"]) + "\n"
        + separateur.join(["t-2", '"x"', '"y"', "Égal"]) + "\n", encoding="utf-8-sig")
    assert mr.lire_paires(feuille) == {"t-1": "A", "t-2": "egal"}


@pytest.mark.parametrize("valeur", ["", "C", "peut-être"])
def test_refuses_missing_or_unknown_label(mr, tmp_path: Path, valeur: str) -> None:
    feuille = tmp_path / "f.csv"
    feuille.write_text(f"id_paire;profil_A;profil_B;plus_expose\nt-1;x;y;{valeur}\n",
                       encoding="utf-8")
    with pytest.raises(ValueError):
        mr.lire_paires(feuille)


def test_reads_action_sheet(mr, tmp_path: Path) -> None:
    feuille = tmp_path / "a.csv"
    feuille.write_text("id_profil;profil;actions_possibles;premiere_action\nm1;x;y; A2 \n",
                       encoding="utf-8")
    assert mr.lire_actions(feuille) == {"m1": "a2"}


# --- Actions possibles ------------------------------------------------------------------------
def test_possible_actions_follow_bareme_rules_without_gain(mr, mini: dict) -> None:
    fort, faible, moyen = mini["profils"]
    assert [(a["id"], a["code"]) for a in fort["actions_possibles"]] == [
        ("a1", "changer_mot_de_passe")]
    assert [a["code"] for a in faible["actions_possibles"]] == ["demander_effacement"]
    # La trouvaille rejetée n'a pas d'action ; la trouvaille indexée en a deux.
    assert [(a["code"], a["finding_id"]) for a in moyen["actions_possibles"]] == [
        ("demander_dereferencement", "m3-f1"), ("demander_effacement", "m3-f1")]
    assert all("gain" not in a for p in mini["profils"] for a in p["actions_possibles"])


# --- Mesure de bout en bout (mini-jeu) ------------------------------------------------------------
def test_measure_on_mini_set(mr, mini: dict) -> None:
    annotations = {"t-1": "A", "t-2": "B", "t-3": "A"}
    actions = {"m1": "a1", "m2": "a1", "m3": "a1"}
    second = {"t-1": "A", "t-2": "A"}
    r = mr.mesurer(mini, "test", annotations, actions, second)
    assert r["accord_paires"]["taux"] == 1.0 and r["tau_b"] == 1.0
    assert r["accord_paires_jumeaux"]["n"] == 1
    assert r["scores"]["m1"] > r["scores"]["m3"] > r["scores"]["m2"]
    assert r["action_top1"]["taux"] == pytest.approx(2 / 3, abs=1e-4)  # m3 : a2 d'abord
    assert r["action_top3"]["taux"] == 1.0
    assert r["kappa_cohen"]["n"] == 2
    assert r["statuts"] == {"m1": "ok", "m2": "ok", "m3": "ok"}


def test_without_persona_sheet_the_engine_gets_none(mr, mini: dict) -> None:
    profil = dict(mini["profils"][0], fiche_persona=False)
    _, types = mr.entrees_du_profil(profil)
    assert types is None
    _, types = mr.entrees_du_profil(mini["profils"][0])
    assert {k.value for k in types["m1-f1"]} == {"email"}


def test_to_review_finding_brings_no_persona_type(mr) -> None:
    profil = {"fiche_persona": True, "trouvailles": [
        _trouvaille("r", 1, "contact", "search_api", "to_review", 0.6, ("email",))]}
    _, types = mr.entrees_du_profil(profil)
    assert types == {}   # comme la fiche persona de B4 : confirmées seulement


def test_measure_refuses_missing_annotation_and_bad_split(mr, mini: dict) -> None:
    with pytest.raises(ValueError):
        mr.mesurer(mini, "test", {"t-1": "A"})
    with pytest.raises(ValueError):
        mr.mesurer(mini, "tout", {"t-1": "A", "t-2": "A", "t-3": "A"})


def test_report_has_no_profile_text_and_is_not_overwritten(mr, mini: dict,
                                                           tmp_path: Path) -> None:
    r = mr.mesurer(mini, "test", {"t-1": "A", "t-2": "B", "t-3": "egal"})
    prefixe = tmp_path / "rapport"
    chemins = mr.ecrire_rapport(r, prefixe)
    contenu = "".join(c.read_text(encoding="utf-8") for c in chemins)
    assert "exemple.test" not in contenu and "<USER_" not in contenu
    assert b"\r\n" not in chemins[1].read_bytes()
    assert json.loads(chemins[0].read_text(encoding="utf-8"))["accord_paires"]["n"] == 3
    with pytest.raises(FileExistsError):
        mr.ecrire_rapport(r, prefixe)
    mr.ecrire_rapport(r, prefixe, force=True)


# --- Contrôle des jumeaux (mini-jeu) -----------------------------------------------------------
def _jumeaux_mini(mr) -> dict:
    def pair(pid_a: str, pid_b: str, facteur: str, sens: str, ancien_b: bool, fiche_b: bool):
        ta = _trouvaille(pid_a, 1, "contact", "search_api", types=("email",))
        tb = _trouvaille(pid_b, 1, "contact", "search_api", types=("email",))
        if ancien_b:
            tb["publiee_le"] = "2019-01-01T00:00:00+00:00"
        a, b = _profil(mr, pid_a, [ta]), _profil(mr, pid_b, [tb], fiche=fiche_b)
        a["jumeau"] = {"avec": pid_b, "role": "A", "facteur": facteur, "sens_attendu": sens}
        b["jumeau"] = {"avec": pid_a, "role": "B", "facteur": facteur, "sens_attendu": sens}
        return [a, b]

    profils = (pair("j1", "j2", "fraicheur", "B moins exposé : plus ancienne", True, True)
               + pair("j3", "j4", "fiche_persona", "égal dans la réalité", False, False))
    return {"version": "mini-jumeaux", "bareme_cible": "exposition-v1",
            "horloge": "2026-12-07T12:00:00+00:00", "profils": profils, "paires": []}


def test_expected_direction_is_read_from_the_text(mr) -> None:
    assert mr.sens_attendu("B plus exposé : une fuite en plus") == "B"
    assert mr.sens_attendu("B moins exposé : plus ancienne") == "A"
    assert mr.sens_attendu("Égal dans la réalité") == "egal"
    with pytest.raises(ValueError):
        mr.sens_attendu("peut-être")


def test_twin_control_on_mini_set(mr) -> None:
    r = mr.controle_jumeaux(_jumeaux_mini(mr))
    assert (r["n"], r["accords"], r["desaccords"]) == (2, 1, ["fiche_persona"])
    fraicheur, fiche = r["paires"]
    assert (fraicheur["attendu"], fraicheur["moteur"]) == ("A", "A")
    assert fraicheur["score_a"] > fraicheur["score_b"]
    # Sans fiche, le moteur ne voit plus l'email : score plus bas, statut partiel.
    assert (fiche["attendu"], fiche["moteur"], fiche["statut_b"]) == ("egal", "A", "partiel")
    assert "pas une validation humaine" in r["nature"]


def test_twin_control_command_writes_report_without_profile_text(mr, tmp_path: Path) -> None:
    jeu = tmp_path / "jeu.json"
    jeu.write_text(json.dumps(_jumeaux_mini(mr)), encoding="utf-8")
    prefixe = tmp_path / "jumeaux"
    assert mr.main(["--jumeaux", "--jeu", str(jeu), "--out", str(prefixe)]) == 0
    md = prefixe.with_suffix(".md").read_text(encoding="utf-8")
    assert "1 / 2" in md and "fiche_persona" in md
    assert "exemple.test" not in md and "plus ancienne" not in md
    with pytest.raises(FileExistsError):
        mr.main(["--jumeaux", "--jeu", str(jeu), "--out", str(prefixe)])


def test_measure_command_still_requires_split_and_annotations(mr) -> None:
    with pytest.raises(SystemExit):
        mr.main(["--split", "test"])
