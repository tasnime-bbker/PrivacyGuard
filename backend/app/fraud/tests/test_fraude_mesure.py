"""Script `eval/metrics/mesure_fraude.py` avec un modèle SIMULÉ (aucun appel réel)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from app.fraud import BAREME_FRAUDE_V1, InspecteurFixe, SignauxTechniques

RACINE = Path(__file__).resolve().parents[4]


@pytest.fixture(scope="module")
def mf():
    spec = importlib.util.spec_from_file_location(
        "mesure_fraude", RACINE / "eval" / "metrics" / "mesure_fraude.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _ligne(label: str, predit: str, **autres) -> dict:
    base = {"id": f"{label}-{predit}", "label": label, "predit": predit, "lang": "fr",
            "kind": "text", "categorie": "c", "difficulte": "moyen", "score": 0,
            "niveau": "low", "signaux": [], "linguistique": "ok", "technique": "ok",
            "duree_ms": 1000, "mur_ms": 1000}
    base.update(autres)
    return base


# --- Métriques -----------------------------------------------------------------------
def test_confusion_and_scores(mf) -> None:
    lignes = ([_ligne("fraude", "fraude")] * 8 + [_ligne("fraude", "legitime")] * 2
              + [_ligne("legitime", "fraude")] * 1 + [_ligne("legitime", "legitime")] * 9)
    m = mf.matrice(lignes)
    assert (m["vp"], m["fn"], m["fp"], m["vn"]) == (8, 2, 1, 9)
    assert m["precision"] == round(8 / 9, 4)
    assert m["rappel"] == 0.8
    assert m["f1"] == round(2 * (8 / 9) * 0.8 / ((8 / 9) + 0.8), 4)
    assert m["exactitude"] == 0.85


def test_degenerate_cases(mf) -> None:
    assert mf.matrice([_ligne("legitime", "legitime")])["f1"] is None
    assert mf.matrice([_ligne("fraude", "legitime")])["f1"] is None  # aucune prédiction positive
    m = mf.matrice([_ligne("fraude", "legitime"), _ligne("legitime", "fraude")])
    assert m["precision"] == 0.0 and m["rappel"] == 0.0 and m["f1"] == 0.0


def test_percentile_and_budget(mf) -> None:
    lignes = [_ligne("fraude", "fraude", duree_ms=d) for d in (1000, 2000, 3000, 31000)]
    r = mf.agreger(lignes)
    assert r["latence_ms"]["p50"] == 2000
    assert r["latence_ms"]["p95"] == 31000
    assert r["latence_ms"]["hors_budget"] == 1


def test_errors_listed_by_id(mf) -> None:
    lignes = [_ligne("fraude", "legitime", id="a"), _ligne("legitime", "fraude", id="b")]
    r = mf.agreger(lignes)
    assert r["faux_negatifs"] == ["a"] and r["faux_positifs"] == ["b"]


# --- Découpage -----------------------------------------------------------------------
def test_split_deterministic_and_exact_total(mf) -> None:
    cas = [{"id": f"c{i}", "label": "fraude" if i % 2 else "legitime", "lang": "fr",
            "kind": "text" if i % 3 else "eml"} for i in range(40)]
    a = mf.decoupage_stratifie(cas, 7)
    assert a == mf.decoupage_stratifie(list(reversed(cas)), 7)
    assert sum(v == "calibrage" for v in a.values()) == 10
    assert a != mf.decoupage_stratifie(cas, 8)


# --- Exécution de bout en bout, modèle simulé ------------------------------------------
def _options(masqueur, fabrique_modele, fabrique_sortie):
    modele = fabrique_modele(sortie=fabrique_sortie(demande_identifiants=True,
                                                    demande_paiement=True))
    return {"masqueur": masqueur, "interroger": modele,
            "inspecteur": InspecteurFixe(SignauxTechniques(statut="ok"))}, modele


def test_main_writes_reports_without_text(
    mf, tmp_path, masqueur, fabrique_modele, fabrique_sortie
) -> None:
    options, modele = _options(masqueur, fabrique_modele, fabrique_sortie)
    out = tmp_path / "essai"
    assert mf.main(["--split", "calibrage", "--limite", "6", "--out", str(out)],
                   options_analyse=options) == 0
    assert len(modele.appels) == 6
    rapport = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    assert rapport["meta"]["split"] == "calibrage"
    assert (rapport["meta"]["bareme"], rapport["meta"]["gabarit"]) == ("v2", "v2")
    assert rapport["meta"]["delai_modele_s"] == 27.0
    assert rapport["resultats"]["global"]["n"] == 6
    # Toujours 55 points (identifiants + paiement) → tout prédit fraude, rappel = 1.
    assert rapport["resultats"]["global"]["rappel"] in (1.0, None)
    jeu = json.loads(mf.DATASET.read_text(encoding="utf-8"))
    textes = {c["id"]: c["contenu"] for c in jeu["cases"]}
    produit = out.with_suffix(".json").read_text(encoding="utf-8") + out.with_suffix(
        ".md").read_text(encoding="utf-8")
    for ligne in rapport["cas"]:
        assert "contenu" not in ligne
        extrait = textes[ligne["id"]][:40]
        assert extrait not in produit
    assert "http" not in produit and ".test" not in produit


def test_only_requested_split_is_measured(
    mf, tmp_path, masqueur, fabrique_modele, fabrique_sortie
) -> None:
    options, _ = _options(masqueur, fabrique_modele, fabrique_sortie)
    out = tmp_path / "test_split"
    mf.main(["--split", "calibrage", "--out", str(out)], options_analyse=options)
    rapport = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    jeu = json.loads(mf.DATASET.read_text(encoding="utf-8"))
    attendus = {c["id"] for c in jeu["cases"] if c["split"] == "calibrage"}
    assert {x["id"] for x in rapport["cas"]} == attendus


def test_refuses_to_overwrite_without_force(
    mf, tmp_path, masqueur, fabrique_modele, fabrique_sortie
) -> None:
    options, modele = _options(masqueur, fabrique_modele, fabrique_sortie)
    out = tmp_path / "existant"
    out.with_suffix(".json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="refus"):
        mf.main(["--split", "test", "--limite", "1", "--out", str(out)],
                options_analyse=options)
    assert modele.appels == []  # refus AVANT tout appel
    assert mf.main(["--split", "test", "--limite", "1", "--out", str(out), "--force"],
                   options_analyse=options) == 0


def test_split_argument_is_required(mf) -> None:
    with pytest.raises(SystemExit):
        mf.main([])


# --- Barème et rescoring (aucun appel au modèle) --------------------------------------
def test_report_names_keep_version_dots(mf) -> None:
    assert mf._fichier(Path("r_v1.1"), ".json").name == "r_v1.1.json"


def test_rescore_with_same_bareme_is_identity(mf) -> None:
    source = [_ligne("fraude", "fraude", score=55, niveau="high",
                     signaux=["demande_identifiants", "demande_paiement"])]
    assert mf.rescorer(source, BAREME_FRAUDE_V1) == source


def test_rescore_with_other_bareme_changes_decision(mf) -> None:
    from dataclasses import replace

    from app.contracts_models import FraudSignalName

    points = dict(BAREME_FRAUDE_V1.points)
    points[FraudSignalName.demande_paiement] = 50
    autre = replace(BAREME_FRAUDE_V1, version="essai", points=points)
    source = [_ligne("fraude", "legitime", score=25, signaux=["demande_paiement"])]
    (ligne,) = mf.rescorer(source, autre)
    assert (ligne["score"], ligne["niveau"], ligne["predit"]) == (50, "high", "fraude")
    assert ligne["duree_ms"] == source[0]["duree_ms"]  # latence de la source conservée


def _rapport_source(mf, tmp_path, masqueur, fabrique_modele, fabrique_sortie) -> Path:
    options, _ = _options(masqueur, fabrique_modele, fabrique_sortie)
    out = tmp_path / "source"
    mf.main(["--split", "calibrage", "--limite", "3", "--out", str(out)],
            options_analyse=options)
    return mf._fichier(out, ".json")


def test_main_rescore_needs_no_model(
    mf, tmp_path, masqueur, fabrique_modele, fabrique_sortie, monkeypatch
) -> None:
    source = _rapport_source(mf, tmp_path, masqueur, fabrique_modele, fabrique_sortie)

    def interdit(*args, **kwargs):
        raise AssertionError("aucun appel au modèle attendu")

    monkeypatch.setattr(mf, "analyser_message", interdit)
    monkeypatch.setattr(mf, "interroger_modele_valide", interdit)
    out = tmp_path / "rescore"
    assert mf.main(["--split", "calibrage", "--rescorer", str(source), "--out", str(out)]) == 0
    rapport = json.loads(mf._fichier(out, ".json").read_text(encoding="utf-8"))
    assert rapport["meta"]["source"]["rapport"] == "source.json"
    assert rapport["resultats"]["global"]["n"] == 3
    assert "Rescoré" in mf._fichier(out, ".md").read_text(encoding="utf-8")


def test_main_rescore_refuses_other_split(
    mf, tmp_path, masqueur, fabrique_modele, fabrique_sortie
) -> None:
    source = _rapport_source(mf, tmp_path, masqueur, fabrique_modele, fabrique_sortie)
    with pytest.raises(SystemExit, match="même partie"):
        mf.main(["--split", "test", "--rescorer", str(source), "--out",
                 str(tmp_path / "x")])


def test_gabarit_option_reaches_engine_and_report(
    mf, tmp_path, masqueur, fabrique_modele
) -> None:
    from app.fraud import CONFIG_V2, SortieLinguistiqueV2

    modele = fabrique_modele(sortie=SortieLinguistiqueV2(
        urgence=True, autorite=False, demande_identifiants=False, demande_paiement=True,
        usurpation=False, promesse_irrealiste=False, secret_ou_isolement=False))
    options = {"masqueur": masqueur, "interroger": modele,
               "inspecteur": InspecteurFixe(SignauxTechniques(statut="ok"))}
    out = tmp_path / "v2"
    mf.main(["--split", "calibrage", "--limite", "2", "--gabarit", "v2", "--bareme", "v2",
             "--out", str(out)], options_analyse=options)
    assert modele.appels[0]["systeme"] == CONFIG_V2.systeme
    rapport = json.loads(mf._fichier(out, ".json").read_text(encoding="utf-8"))
    assert (rapport["meta"]["gabarit"], rapport["meta"]["bareme"]) == ("v2", "v2")
    assert all(c["score"] == 50 for c in rapport["cas"])  # paiement 35 + urgence 15


def test_model_delay_option_is_passed_and_recorded(
    mf, tmp_path, masqueur, fabrique_modele, fabrique_sortie
) -> None:
    options, modele = _options(masqueur, fabrique_modele, fabrique_sortie)
    out = tmp_path / "delai"
    mf.main(["--split", "calibrage", "--limite", "1", "--delai-modele", "60",
             "--out", str(out)], options_analyse=options)
    assert modele.appels[0]["delai_s"] == 60.0
    rapport = json.loads(mf._fichier(out, ".json").read_text(encoding="utf-8"))
    assert rapport["meta"]["delai_modele_s"] == 60.0
    assert "délai du modèle 60 s" in mf._fichier(out, ".md").read_text(encoding="utf-8")


def test_default_model_delay_is_the_engine_one(mf) -> None:
    from app.fraud.linguistique import DELAI_LINGUISTIQUE_S

    assert DELAI_LINGUISTIQUE_S == 27.0  # paramètre produit, fixé par le budget NFR-06


def test_default_report_name_is_the_preregistered_one(
    mf, tmp_path, masqueur, fabrique_modele, fabrique_sortie, monkeypatch
) -> None:
    # Sans --gabarit ni --bareme : nom attendu par le pré-enregistrement du test.
    monkeypatch.setattr(mf, "OUT_DEFAUT", tmp_path / "resultats_fraude_v1")
    options, _ = _options(masqueur, fabrique_modele, fabrique_sortie)
    mf.main(["--split", "calibrage", "--limite", "1"], options_analyse=options)
    attendu = tmp_path / "resultats_fraude_v1_calibrage_bareme_v2_gabarit_v2.json"
    meta = json.loads(attendu.read_text(encoding="utf-8"))["meta"]
    assert (meta["gabarit"], meta["bareme"], meta["delai_modele_s"]) == ("v2", "v2", 27.0)


def test_v1_measurement_stays_available(
    mf, tmp_path, masqueur, fabrique_modele, fabrique_sortie
) -> None:
    from app.fraud import SortieLinguistique

    modele = fabrique_modele(sortie=fabrique_sortie(SortieLinguistique,
                                                    demande_identifiants=True,
                                                    demande_paiement=True))
    options = {"masqueur": masqueur, "interroger": modele,
               "inspecteur": InspecteurFixe(SignauxTechniques(statut="ok"))}
    out = tmp_path / "v1"
    mf.main(["--split", "calibrage", "--limite", "2", "--gabarit", "v1", "--bareme", "v1",
             "--out", str(out)], options_analyse=options)
    rapport = json.loads(mf._fichier(out, ".json").read_text(encoding="utf-8"))
    assert (rapport["meta"]["gabarit"], rapport["meta"]["bareme"]) == ("v1", "v1")
    assert all(c["score"] == 55 and c["linguistique"] == "ok" for c in rapport["cas"])


def test_legacy_report_without_delay_shows_old_delay(mf) -> None:
    assert mf.DELAI_HISTORIQUE_S == 20.0
