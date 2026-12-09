"""Script de mesure : code du contrôle de B6 qui rejette, et nature du rapport (diagnostic).

FAUX modèle seulement. Le code est enregistré par message et compté dans le rapport ;
jamais le texte du modèle. Un essai `--limite` est marqué « diagnostic, hors critères ».
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from app.simulation_engine.generation import MOTIFS_REJET

from .outils_llm import SORTIES, faux_modele

RACINE = Path(__file__).resolve().parents[4]
SECRET = {"objet": "Suivi de votre envoi", "accroche": "Répondez avec votre mot de passe."}
TROIS = {"objet": "Suivi de votre envoi", "accroche": "Une. Deux. Trois."}


@pytest.fixture(scope="module")
def ms():
    spec = importlib.util.spec_from_file_location(
        "mesure_simulation_rejets", RACINE / "eval" / "metrics" / "mesure_simulation.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _lancer(ms, tmp_path: Path, interroger, *args: str) -> tuple[dict, str, str]:
    out = tmp_path / "r"
    assert ms.main([*args, "--out", str(out)], interroger=interroger) == 0
    brut_json = (tmp_path / "r.json").read_bytes().decode("utf-8")
    brut_md = (tmp_path / "r.md").read_bytes().decode("utf-8")
    return json.loads(brut_json), brut_json, brut_md


def test_rejection_code_is_recorded_per_message_and_counted(ms, tmp_path: Path) -> None:
    rapport, brut_json, brut_md = _lancer(ms, tmp_path, faux_modele(SECRET), "--limite", "6")
    assert [m["motif_rejet"] for m in rapport["messages"]] == ["demande_secret"] * 6
    rb = rapport["resultats"]["repli"]["controle_echoue_par_controle"]
    assert list(rb["par_controle"]) == list(MOTIFS_REJET)          # ordre figé, zéros inclus
    assert rb["n"] == 6 and rb["par_controle"]["demande_secret"] == 6
    assert sum(rb["par_controle"].values()) == 6 and rb["non_attribue"] == 0
    assert "| demande_secret | 6 |" in brut_md and "| non attribué | 0 |" in brut_md
    for texte in SECRET.values():
        assert texte not in brut_json and texte not in brut_md


def test_no_code_on_success_or_gateway_error(ms, tmp_path: Path) -> None:
    from app.llm_gateway import DelaiDepasse

    rapport, _, _ = _lancer(ms, tmp_path, faux_modele(SORTIES["fr"]), "--limite", "3")
    assert [m["motif_rejet"] for m in rapport["messages"]] == [None] * 3
    rb = rapport["resultats"]["repli"]["controle_echoue_par_controle"]
    assert rb["n"] == 0 and sum(rb["par_controle"].values()) == 0
    rapport, _, _ = _lancer(ms, tmp_path, faux_modele(DelaiDepasse("délai")), "--limite", "3",
                            "--force")
    assert [m["motif_rejet"] for m in rapport["messages"]] == [None] * 3
    assert rapport["resultats"]["repli"]["controle_echoue_par_controle"]["n"] == 0


def test_two_different_codes_are_counted_separately(ms) -> None:
    personas, _ = ms.charger_personas()
    entrees = ms.plan(personas)[:2]
    lignes = [ms.mesurer_message(entrees[0], personas[0][2], faux_modele(SECRET)),
              ms.mesurer_message(entrees[1], personas[0][2], faux_modele(TROIS))]
    rb = ms.agreger(lignes)["repli"]["controle_echoue_par_controle"]
    assert rb["par_controle"]["demande_secret"] == 1
    assert rb["par_controle"]["plus_de_2_phrases"] == 1 and rb["n"] == 2


def test_trial_report_says_diagnostic_out_of_criteria_at_the_top(ms, tmp_path: Path) -> None:
    rapport, _, brut_md = _lancer(ms, tmp_path, faux_modele(SORTIES["fr"]), "--limite", "2")
    assert rapport["meta"]["nature"] == "diagnostic, hors critères"
    assert brut_md.startswith("# Diagnostic, hors critères")
    assert "diagnostic, hors critères" in brut_md.split("\n## ")[0]


def test_full_plan_report_is_the_preregistered_measure(ms, tmp_path: Path) -> None:
    def interroger(prompt: str, schema, **options):
        lang = "en" if "\nlangue: en\n" in prompt else "fr"
        return faux_modele(SORTIES[lang])(prompt, schema, **options)

    rapport, _, brut_md = _lancer(ms, tmp_path, interroger)
    assert rapport["meta"]["nature"] == "mesure pré-enregistrée"
    assert brut_md.startswith("# Résultats — simulation B6 sur 200 messages")
    assert "hors critères" not in brut_md
