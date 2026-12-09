"""Travailleur d'analyse (sous-processus) : entrée et sortie JSON, rien en clair en sortie."""

from __future__ import annotations

import io
import json

import pytest

from ..masquage import masquage_disponible
from ..travailleur import CODE_MASQUAGE_INDISPONIBLE, entree_travailleur, executer, lire_sortie
from ..travailleur import main as principal
from .conftest import QUAND, USER, FauxClasseur, faux_masqueur


def _entree(instantane, identifiants) -> dict:
    return entree_travailleur(user_id=USER, instantane=instantane, identifiants=identifiants,
                              date_ingestion=QUAND)


def test_aller_retour_sans_perte(instantane, identifiants) -> None:
    sortie = executer(_entree(instantane, identifiants), masquer=faux_masqueur,
                      classer=FauxClasseur())
    resultat = lire_sortie(json.loads(json.dumps(sortie)))
    assert resultat.trouvailles
    assert resultat.bilan.classees == len(resultat.trouvailles)
    assert all(t.finding.user_id == USER for t in resultat.trouvailles)


def test_la_sortie_ne_contient_aucune_valeur_en_clair(instantane, identifiants) -> None:
    sortie = json.dumps(executer(_entree(instantane, identifiants), masquer=faux_masqueur,
                                 classer=FauxClasseur()), ensure_ascii=False).casefold()
    for ident in identifiants:
        assert ident.value.casefold() not in sortie


def test_progression_transmise(instantane, identifiants) -> None:
    vus = []
    executer(_entree(instantane, identifiants), masquer=faux_masqueur, classer=FauxClasseur(),
             progression=lambda f, t: vus.append((f, t)))
    assert vus and vus[-1][0] == vus[-1][1]


def test_sortie_mal_formee_refusee() -> None:
    with pytest.raises(ValueError):
        lire_sortie({"bilan": {}})
    with pytest.raises(ValueError):
        lire_sortie({"trouvailles": "x", "bilan": {}})


def test_sortie_avec_une_valeur_en_clair_refusee(instantane, identifiants) -> None:
    sortie = executer(_entree(instantane, identifiants), masquer=faux_masqueur,
                      classer=FauxClasseur())
    sortie["trouvailles"][0]["finding"]["masked_excerpt"] = "écrire à x.y@exemple.test"
    with pytest.raises(ValueError):
        lire_sortie(sortie)


def test_principal_sans_masquage_repond_un_code_explicite(instantane, identifiants) -> None:
    flux_sortie = io.StringIO()
    code = principal(io.StringIO(json.dumps(_entree(instantane, identifiants))), flux_sortie,
                     io.StringIO(), disponible=lambda: False)
    assert code == CODE_MASQUAGE_INDISPONIBLE
    assert json.loads(flux_sortie.getvalue()) == {"erreur": "MASQUAGE_INDISPONIBLE"}


def test_principal_ecrit_la_progression_et_le_resultat(instantane, identifiants) -> None:
    flux_sortie, flux_progression = io.StringIO(), io.StringIO()
    code = principal(io.StringIO(json.dumps(_entree(instantane, identifiants))), flux_sortie,
                     flux_progression, disponible=lambda: True,
                     masquer=faux_masqueur, classer=FauxClasseur())
    assert code == 0
    assert lire_sortie(json.loads(flux_sortie.getvalue())).trouvailles
    lignes = [json.loads(ligne) for ligne in flux_progression.getvalue().splitlines()]
    assert lignes and set(lignes[-1]) == {"faits", "total"}


def test_principal_entree_invalide() -> None:
    flux_sortie = io.StringIO()
    code = principal(io.StringIO("pas du json"), flux_sortie, io.StringIO(),
                     disponible=lambda: True, masquer=faux_masqueur, classer=FauxClasseur())
    assert code != 0
    assert json.loads(flux_sortie.getvalue()) == {"erreur": "ENTREE_INVALIDE"}


def test_masquage_disponible_selon_les_paquets_et_modeles() -> None:
    assert masquage_disponible(trouver=lambda nom: None, modele_installe=lambda nom: True) is False
    assert masquage_disponible(trouver=lambda nom: object(),
                               modele_installe=lambda nom: False) is False
    assert masquage_disponible(trouver=lambda nom: object(),
                               modele_installe=lambda nom: True) is True
