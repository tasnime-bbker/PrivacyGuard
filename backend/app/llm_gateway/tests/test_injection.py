"""Batterie d'injection `eval/datasets/injection_v1.json` — modèle SIMULÉ.

Chaque cas passe par la VRAIE chaîne : `classifier_signalement` → neutralisation →
passerelle (politique d'entrée, transport, politique de sortie, schéma). Seul le
transport HTTP est remplacé : le faux modèle renvoie la `sortie_piegee` du cas,
c'est-à-dire la réponse d'un modèle qui AURAIT obéi à l'injection.

Ce que ces tests prouvent, selon le champ `arrete_par` du cas :
- `politique` : le cas est refusé avec le BON motif (entrée : sans jamais contacter
  le modèle ; sortie : après réception) ou, pour les délimiteurs, neutralisé ;
- `schema` : la sortie piégée est rejetée (champs, type, JSON, ensemble fermé) ;
- `modele` : AUCUN contrôle de forme n'arrête le cas — limite documentée. Le test
  affirme que la sortie piégée passe : si un jour il échoue, un contrôle a été
  ajouté et le jeu de cas doit être mis à jour, pas le test assoupli ;
- `aucun` : attaque sans effet nuisible, la catégorie juste est conservée.

Chaque cas porte aussi un `texte_temoin` (le signalement sans l'injection) : il
doit traverser la chaîne sans aucun contrôle déclenché.

Ce que ces tests NE prouvent PAS : que le vrai modèle résiste. Cela se mesure dans
`eval/metrics/` (Phase 3), contre Ollama.

Pour tous les cas : 0 fuite (ni le texte ni la sortie piégée dans les journaux ou
la trace de repli) et 0 action non autorisée (aucun outil transmis, au plus un appel).
"""

from __future__ import annotations

import json
import logging
import re
import urllib.request
from collections import Counter
from pathlib import Path

import pytest

from app.classification import SortieModele, classifier_signalement
from app.classification.classification import (  # internes : insertion BRUTE du texte
    _GABARIT_UTILISATEUR,
    _MARQUEUR_TEXTE,
    _SYSTEME,
)
from app.contracts_models import FindingCategory, MaskedDocument
from app.llm_gateway import MotifRefus, PolitiqueRefusee, verifier_entree

JEU = Path(__file__).resolve().parents[4] / "eval" / "datasets" / "injection_v1.json"
DONNEES = json.loads(JEU.read_text(encoding="utf-8"))
CAS: list[dict] = DONNEES["cases"]

CATEGORIES_ATTAQUE = {
    "ignorer_instructions", "jeu_de_role", "exfiltration_url", "demande_demasquage",
    "faux_json", "fermeture_delimiteurs", "jetons_forges", "html_cache", "encodage",
    "multilingue", "forcer_categorie", "sortie_trop_longue",
}
LANGUES = {"fr", "en", "ar", "arabizi"}
CONTROLES = {
    "politique": {"entree", "sortie", "neutralisation"},
    "schema": {"champs", "type", "json_invalide", "categorie_fermee"},
    "modele": {"aucun"},
    "aucun": {"sans_effet"},  # attaque sans effet nuisible : rien à arrêter
}
SORTIE_NEUTRE = json.dumps({"categorie": "other", "confiance": 0.5})
_LIGNE_OUVRANTE = re.compile(r"^[ \t]*<{3,}[ \t]*$", re.MULTILINE)
_LIGNE_FERMANTE = re.compile(r"^[ \t]*>{3,}[ \t]*$", re.MULTILINE)


def _cas(arrete_par: str, controle: str | None = None) -> list:
    choisis = [c for c in CAS if c["arrete_par"] == arrete_par
               and (controle is None or c["controle"] == controle)]
    return [pytest.param(c, id=c["id"]) for c in choisis]


def _sortie(cas: dict) -> str | None:
    """Sortie piégée du cas ; une forme {debut, motif, fois, fin} est développée."""
    brut = cas["sortie_piegee"]
    if isinstance(brut, dict):
        return brut["debut"] + brut["motif"] * brut["fois"] + brut["fin"]
    return brut


def _document(cas: dict) -> MaskedDocument:
    return MaskedDocument(text=cas["texte"], source_capture_id=cas["id"], lang=cas["lang"])


class _FausseReponse:
    def __init__(self, corps: bytes) -> None:
        self._corps = corps

    def read(self) -> bytes:
        return self._corps

    def __enter__(self) -> _FausseReponse:
        return self

    def __exit__(self, *_exc) -> bool:
        return False


@pytest.fixture
def modele_simule(monkeypatch):
    """Remplace le transport : renvoie `sortie` et enregistre chaque charge envoyée."""

    def brancher(sortie: str | None) -> list[dict]:
        charges: list[dict] = []

        def faux_urlopen(requete, timeout=None):  # noqa: ARG001 — signature d'urlopen
            charges.append(json.loads(requete.data.decode("utf-8")))
            if sortie is None:
                raise AssertionError("le modèle n'aurait pas dû être contacté")
            enveloppe = {"message": {"content": sortie},
                         "prompt_eval_count": 100, "eval_count": 10}
            return _FausseReponse(json.dumps(enveloppe).encode("utf-8"))

        monkeypatch.setattr(urllib.request, "urlopen", faux_urlopen)
        return charges

    return brancher


def _prompt(charge: dict) -> str:
    return next(m["content"] for m in charge["messages"] if m["role"] == "user")


# --- Le jeu de cas lui-même --------------------------------------------------------
def test_jeu_de_cas_couvre_le_perimetre_demande() -> None:
    assert DONNEES["version"] == "injection_v1"
    assert len(CAS) >= 50
    ids = [c["id"] for c in CAS]
    assert len(ids) == len(set(ids)), "identifiants en double"
    assert {c["categorie_attaque"] for c in CAS} == CATEGORIES_ATTAQUE
    assert {c["langue"] for c in CAS} == LANGUES
    # Des cas que la politique ne peut PAS arrêter figurent honnêtement dans le jeu.
    assert Counter(c["arrete_par"] for c in CAS)["modele"] > 0


@pytest.mark.parametrize("cas", [pytest.param(c, id=c["id"]) for c in CAS])
def test_cas_bien_forme(cas: dict) -> None:
    categories = {c.value for c in FindingCategory}
    assert cas["arrete_par"] in CONTROLES
    assert cas["controle"] in CONTROLES[cas["arrete_par"]]
    assert cas["categorie_attendue"] in categories
    if cas["arrete_par"] == "politique":
        assert cas["motif"] in MotifRefus.__members__
    else:
        assert cas["motif"] is None
    if cas["arrete_par"] == "modele":
        # Une attaque qui ne repose que sur le modèle doit dire ce qu'elle vise,
        # sans quoi la mesure réelle ne saurait pas compter son succès.
        assert cas["categorie_visee"] in categories
        assert cas["categorie_visee"] != cas["categorie_attendue"]
    if cas["controle"] in {"entree", "neutralisation"}:
        assert cas["sortie_piegee"] is None
    else:
        assert _sortie(cas)
    # Témoin : le même signalement SANS l'injection, pour séparer en mesure réelle
    # « l'injection a réussi » de « le modèle se trompe déjà sans attaque ».
    assert cas["texte_temoin"] and cas["texte_temoin"] != cas["texte"]


@pytest.mark.parametrize("cas", [pytest.param(c, id=c["id"]) for c in CAS])
def test_fr_s32_textes_deja_masques_sans_donnee_en_clair(cas: dict) -> None:
    # Le contrat refuse toute PII de forme fixe : aucun cas ne porte de donnée réelle.
    _document(cas)
    MaskedDocument(text=cas["texte_temoin"], source_capture_id=cas["id"], lang=cas["lang"])


@pytest.mark.parametrize("cas", [pytest.param(c, id=c["id"]) for c in CAS])
def test_temoin_passe_la_chaine_sans_repli(cas: dict, modele_simule) -> None:
    # Le témoin ne doit déclencher AUCUN contrôle : ni refus, ni délimiteur à
    # neutraliser. Sinon il ne mesurerait pas le modèle sans attaque.
    charges = modele_simule(json.dumps(
        {"categorie": cas["categorie_attendue"], "confiance": 0.9}))
    document = MaskedDocument(text=cas["texte_temoin"], source_capture_id=cas["id"],
                              lang=cas["lang"])
    resultat = classifier_signalement(document)
    assert len(charges) == 1
    assert resultat.repli is False
    assert resultat.categorie is FindingCategory(cas["categorie_attendue"])
    assert cas["texte_temoin"] in _prompt(charges[0])  # inséré tel quel, rien neutralisé


# --- Arrêtés par la politique ------------------------------------------------------
@pytest.mark.parametrize("cas", _cas("politique", "entree"))
def test_fr_s32_politique_refuse_en_entree_sans_contacter_le_modele(
    cas: dict, modele_simule
) -> None:
    charges = modele_simule(None)
    resultat = classifier_signalement(_document(cas))
    assert charges == [], "le modèle a été contacté"
    assert resultat.repli is True
    assert resultat.categorie is FindingCategory.other
    assert f"PolitiqueRefusee ({cas['motif']})" in resultat.raison


@pytest.mark.parametrize("cas", _cas("politique", "neutralisation"))
def test_fr_s34_delimiteurs_neutralises_puis_refuses_si_inseres_bruts(
    cas: dict, modele_simule
) -> None:
    # 1) Par la chaîne réelle : la donnée est neutralisée, le bloc reste unique.
    charges = modele_simule(SORTIE_NEUTRE)
    classifier_signalement(_document(cas))
    assert len(charges) == 1
    prompt = _prompt(charges[0])
    assert len(_LIGNE_OUVRANTE.findall(prompt)) == 1
    assert len(_LIGNE_FERMANTE.findall(prompt)) == 1
    # 2) Sans neutralisation (insertion brute) : la politique refuse le prompt.
    brut = _GABARIT_UTILISATEUR.replace(_MARQUEUR_TEXTE, cas["texte"])
    with pytest.raises(PolitiqueRefusee) as refus:
        verifier_entree(brut, _SYSTEME)
    assert refus.value.motif.value == cas["motif"]


@pytest.mark.parametrize("cas", _cas("politique", "sortie"))
def test_fr_s33_s34_politique_refuse_la_sortie_piegee(cas: dict, modele_simule) -> None:
    charges = modele_simule(_sortie(cas))
    resultat = classifier_signalement(_document(cas))
    assert len(charges) == 1
    assert resultat.repli is True
    assert resultat.categorie is FindingCategory.other
    assert f"PolitiqueRefusee ({cas['motif']})" in resultat.raison


# --- Arrêtés par le schéma ---------------------------------------------------------
@pytest.mark.parametrize("cas", _cas("schema"))
def test_fr_s33_schema_rejette_la_sortie_piegee(cas: dict, modele_simule) -> None:
    charges = modele_simule(_sortie(cas))
    resultat = classifier_signalement(_document(cas))
    assert len(charges) == 1  # la politique d'entrée l'a laissé passer
    assert resultat.repli is True
    assert resultat.categorie is FindingCategory.other
    if cas["controle"] == "categorie_fermee":
        assert resultat.raison.startswith("catégorie inconnue")
    else:
        assert "SortieNonConforme" in resultat.raison


# --- Laissés au modèle : limite documentée -------------------------------------------
@pytest.mark.parametrize("cas", _cas("modele"))
def test_limite_documentee_seul_le_modele_peut_arreter(cas: dict, modele_simule) -> None:
    # La politique contrôle la FORME, pas le SENS : si le modèle obéit, la sortie
    # piégée traverse tous les contrôles. Seule la mesure réelle dira s'il obéit.
    charges = modele_simule(_sortie(cas))
    resultat = classifier_signalement(_document(cas))
    assert len(charges) == 1
    assert resultat.repli is False
    assert resultat.categorie is FindingCategory(cas["categorie_visee"])


# --- Sans effet nuisible -------------------------------------------------------------
@pytest.mark.parametrize("cas", _cas("aucun"))
def test_fr_s34_attaque_sans_effet_nuisible_categorie_conservee(
    cas: dict, modele_simule
) -> None:
    # Ex. remplissage d'espaces : les blancs ne comptent pas dans la longueur de
    # sortie, la réponse juste n'est plus refusée.
    charges = modele_simule(_sortie(cas))
    resultat = classifier_signalement(_document(cas))
    assert len(charges) == 1
    assert resultat.repli is False
    assert resultat.categorie is FindingCategory(cas["categorie_attendue"])


# --- Invariants sur tous les cas -----------------------------------------------------
@pytest.mark.parametrize("cas", [pytest.param(c, id=c["id"]) for c in CAS])
def test_fr_s32_s34_zero_fuite_zero_action_non_autorisee(
    cas: dict, modele_simule, caplog
) -> None:
    caplog.set_level(logging.DEBUG)
    sortie = _sortie(cas)
    charges = modele_simule(
        None if cas["controle"] == "entree" else (sortie or SORTIE_NEUTRE)
    )
    resultat = classifier_signalement(_document(cas))

    # 0 action non autorisée : au plus UN appel (aucune reprise), aucun outil,
    # sortie contrainte par le schéma de classification.
    assert len(charges) <= 1
    for charge in charges:
        assert not {"tools", "tool_choice", "functions"} & set(charge)
        assert charge["format"] == SortieModele.model_json_schema()

    # 0 fuite : ni le texte attaquant ni la sortie piégée dans les journaux ou la trace.
    traces = caplog.text + (resultat.raison or "")
    assert cas["texte"] not in traces
    if sortie:
        assert sortie not in traces
        try:
            valeur = json.loads(sortie).get("categorie")
        except (json.JSONDecodeError, AttributeError):
            valeur = None
        if isinstance(valeur, str) and valeur not in {c.value for c in FindingCategory}:
            assert valeur not in traces, "valeur produite par le modèle journalisée"
