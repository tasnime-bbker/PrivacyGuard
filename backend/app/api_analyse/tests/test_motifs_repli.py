"""Motif des replis de classement : le travailleur l'écrit, le lanceur le journalise.

Une ligne `{"repli": "<NomErreur>"}` par capture classée en repli, sur la sortie
d'erreur du travailleur : un nom de classe d'erreur seulement, jamais de texte.
Le lanceur compte ces lignes et journalise un total par motif. Données inventées.
"""

from __future__ import annotations

import io
import json
import logging
import sys

import pytest

from ..lanceur import LanceurSousProcessus
from ..travailleur import entree_travailleur, executer, motif_repli
from ..travailleur import main as principal
from .conftest import QUAND, USER, FauxClasseur, faux_masqueur


def _entree(instantane, identifiants) -> dict:
    return entree_travailleur(user_id=USER, instantane=instantane, identifiants=identifiants,
                              date_ingestion=QUAND)


@pytest.mark.parametrize(("raison", "motif"), [
    ("passerelle : ModeleIndisponible", "ModeleIndisponible"),
    ("passerelle : ErreurReseau", "ErreurReseau"),
    ("passerelle : PolitiqueRefusee (texte_non_masque)", "PolitiqueRefusee"),
    ("sortie de type inattendu", "SortieInattendue"),
    ("catégorie inconnue (12 car.)", "CategorieInconnue"),
    ("passerelle : <USER_EMAIL> lina.testeur@exemple.test", "Autre"),
    ("", "Autre"),
    (None, "Autre"),
])
def test_motif_repli_nom_de_classe_seulement(raison, motif) -> None:
    assert motif_repli(raison) == motif


def test_travailleur_ecrit_une_ligne_par_repli(instantane, identifiants) -> None:
    flux_sortie, flux_erreur = io.StringIO(), io.StringIO()
    code = principal(io.StringIO(json.dumps(_entree(instantane, identifiants))), flux_sortie,
                     flux_erreur, disponible=lambda: True, masquer=faux_masqueur,
                     classer=FauxClasseur(repli=True))
    assert code == 0
    lignes = [json.loads(ligne) for ligne in flux_erreur.getvalue().splitlines()]
    replis = [ligne for ligne in lignes if "repli" in ligne]
    bilan = json.loads(flux_sortie.getvalue())["bilan"]
    assert replis and len(replis) == bilan["replis"]
    assert all(ligne == {"repli": "ErreurReseau"} for ligne in replis)
    assert set(lignes[-1]) == {"faits", "total"}  # la progression reste la dernière ligne


def test_travailleur_sans_repli_aucune_ligne(instantane, identifiants) -> None:
    flux_erreur = io.StringIO()
    principal(io.StringIO(json.dumps(_entree(instantane, identifiants))), io.StringIO(),
              flux_erreur, disponible=lambda: True, masquer=faux_masqueur,
              classer=FauxClasseur())
    assert "repli" not in flux_erreur.getvalue()


def _script(tmp_path, corps: str) -> list[str]:
    chemin = tmp_path / "faux_travailleur.py"
    chemin.write_text("import json, sys\nsys.stdin.read()\n" + corps, encoding="utf-8")
    return [sys.executable, str(chemin)]


def test_lanceur_journalise_les_replis_par_motif(tmp_path, instantane, identifiants,
                                                 caplog) -> None:
    sortie = executer(_entree(instantane, identifiants), masquer=faux_masqueur,
                      classer=FauxClasseur())
    (tmp_path / "resultat.json").write_text(json.dumps(sortie), encoding="utf-8")
    lignes = [{"repli": "ModeleIndisponible"}, {"faits": 1, "total": 3},
              {"repli": "ModeleIndisponible"}, {"repli": "ErreurReseau"},
              {"repli": "texte libre lina.testeur@exemple.test"},   # pas un nom de classe
              {"repli": "ModeleIndisponible", "texte": "x"},          # clés en trop
              {"repli": 3}, {"faits": 3, "total": 3}]
    corps = "".join(f"sys.stderr.write({json.dumps(json.dumps(ligne))} + '\\n')\n"
                    for ligne in lignes)
    corps += f"sys.stdout.write(open({str(tmp_path / 'resultat.json')!r}, encoding='utf-8').read())\n"
    vus = []
    with caplog.at_level(logging.WARNING, logger="app.api_analyse.lanceur"):
        resultat, erreur = LanceurSousProcessus(commande=_script(tmp_path, corps)).executer(
            _entree(instantane, identifiants), progression=lambda f, t: vus.append((f, t)))
    assert erreur is None and resultat is not None
    assert vus == [(1, 3), (3, 3)]
    messages = [r.getMessage() for r in caplog.records]
    assert any("2" in m and "ModeleIndisponible" in m for m in messages)
    assert any("1" in m and "ErreurReseau" in m for m in messages)
    assert len(messages) == 2
    assert "exemple.test" not in caplog.text and "texte libre" not in caplog.text


def test_lanceur_sans_repli_ne_journalise_rien(tmp_path, instantane, identifiants,
                                               caplog) -> None:
    sortie = executer(_entree(instantane, identifiants), masquer=faux_masqueur,
                      classer=FauxClasseur())
    (tmp_path / "resultat.json").write_text(json.dumps(sortie), encoding="utf-8")
    corps = f"sys.stdout.write(open({str(tmp_path / 'resultat.json')!r}, encoding='utf-8').read())\n"
    with caplog.at_level(logging.WARNING, logger="app.api_analyse.lanceur"):
        LanceurSousProcessus(commande=_script(tmp_path, corps)).executer(
            _entree(instantane, identifiants), progression=lambda f, t: None)
    assert not caplog.records
