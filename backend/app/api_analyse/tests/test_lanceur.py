"""Lanceur du travailleur en sous-processus : progression, résultat, erreurs, délai.

Le sous-processus est un petit script de test : le vrai travailleur exigerait le
masquage installé.
"""

from __future__ import annotations

import json
import sys
import threading

from ..lanceur import LanceurSousProcessus
from ..travailleur import entree_travailleur, executer
from .conftest import QUAND, USER, FauxClasseur, faux_masqueur


def _script(tmp_path, corps: str) -> list[str]:
    chemin = tmp_path / "faux_travailleur.py"
    chemin.write_text("import json, sys, time\nsys.stdin.read()\n" + corps, encoding="utf-8")
    return [sys.executable, str(chemin)]


def _entree(instantane, identifiants) -> dict:
    return entree_travailleur(user_id=USER, instantane=instantane, identifiants=identifiants,
                              date_ingestion=QUAND)


def test_resultat_et_progression(tmp_path, instantane, identifiants) -> None:
    sortie = executer(_entree(instantane, identifiants), masquer=faux_masqueur,
                      classer=FauxClasseur())
    (tmp_path / "resultat.json").write_text(json.dumps(sortie), encoding="utf-8")
    commande = _script(tmp_path, (
        "sys.stderr.write('{\"faits\": 1, \"total\": 2}\\n')\n"
        "sys.stderr.write('avertissement quelconque\\n')\n"
        "sys.stderr.write('{\"faits\": 2, \"total\": 2}\\n')\n"
        f"sys.stdout.write(open({str(tmp_path / 'resultat.json')!r}, encoding='utf-8').read())\n"))
    vus = []
    resultat, erreur = LanceurSousProcessus(commande=commande).executer(
        _entree(instantane, identifiants), progression=lambda f, t: vus.append((f, t)))
    assert erreur is None
    assert resultat is not None and resultat.trouvailles
    assert vus == [(1, 2), (2, 2)]


def test_masquage_indisponible(tmp_path, instantane, identifiants) -> None:
    commande = _script(tmp_path, "print(json.dumps({'erreur': 'MASQUAGE_INDISPONIBLE'}))\n"
                                 "sys.exit(3)\n")
    resultat, erreur = LanceurSousProcessus(commande=commande).executer(
        _entree(instantane, identifiants), progression=lambda f, t: None)
    assert (resultat, erreur) == (None, "MASQUAGE_INDISPONIBLE")


def test_sortie_illisible(tmp_path, instantane, identifiants) -> None:
    commande = _script(tmp_path, "print('pas du json')\n")
    resultat, erreur = LanceurSousProcessus(commande=commande).executer(
        _entree(instantane, identifiants), progression=lambda f, t: None)
    assert (resultat, erreur) == (None, "ANALYSE_ECHOUEE")


def test_plantage_sans_sortie(tmp_path, instantane, identifiants) -> None:
    commande = _script(tmp_path, "sys.exit(139)\n")
    resultat, erreur = LanceurSousProcessus(commande=commande).executer(
        _entree(instantane, identifiants), progression=lambda f, t: None)
    assert (resultat, erreur) == (None, "ANALYSE_ECHOUEE")


def test_delai_depasse(tmp_path, instantane, identifiants) -> None:
    commande = _script(tmp_path, "time.sleep(20)\n")
    resultat, erreur = LanceurSousProcessus(commande=commande, delai_s=0.5).executer(
        _entree(instantane, identifiants), progression=lambda f, t: None)
    assert (resultat, erreur) == (None, "DELAI_DEPASSE")


def test_lancer_en_arriere_plan_appelle_la_fin(tmp_path, instantane, identifiants) -> None:
    commande = _script(tmp_path, "print(json.dumps({'erreur': 'MASQUAGE_INDISPONIBLE'}))\n"
                                 "sys.exit(3)\n")
    fini = threading.Event()
    recu = {}

    def fin(resultat, erreur):
        recu["erreur"] = erreur
        fini.set()

    LanceurSousProcessus(commande=commande).lancer(
        _entree(instantane, identifiants), progression=lambda f, t: None, fin=fin)
    assert fini.wait(30)
    assert recu["erreur"] == "MASQUAGE_INDISPONIBLE"


def test_commande_par_defaut_lance_le_travailleur() -> None:
    commande = LanceurSousProcessus().commande
    assert commande[-2:] == ["-m", "app.api_analyse.travailleur"]
