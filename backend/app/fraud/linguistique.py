"""Analyse linguistique d'un message suspect (FR-D05) : UN SEUL appel au modèle.

Le texte reçu est DÉJÀ masqué (jetons à la place des PII) et ses liens sont
remplacés par le marqueur neutre `[lien]` : le modèle n'en a pas besoin, la partie
technique les analyse. Le prompt suit la même discipline que la classification
(ADR-0004, ADR-0009) : gabarit versionné, donnée non fiable neutralisée et bornée
entre délimiteurs, consigne système, `reprise=False`.

La sortie est un schéma strict (`extra="forbid"`, booléens stricts) SANS AUCUN
texte libre : rien ne peut être recopié du message vers le verdict ou les journaux.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from app.contracts_models import FraudSignalName
from app.llm_gateway import (
    LIMITES_DEFAUT,
    MODELE_DEFAUT,
    ErreurPasserelle,
    PolitiqueRefusee,
    interroger_modele_valide,
    neutraliser,
)

S = FraudSignalName
_journal = logging.getLogger("app.fraud")

GABARIT = Path(__file__).parent / "gabarits" / "fraude_v1.txt"
_MARQUEUR_TEXTE = "{{texte}}"
_MARQUEUR_SYSTEME = "@@SYSTEME@@"
_MARQUEUR_UTILISATEUR = "@@UTILISATEUR@@"

# Délai de l'appel, SANS reprise : médiane mesurée ≈ 9 s, p95 ≈ 10 s (intégration
# v2). 20 s + 5 s de safe_inspect EN PARALLÈLE + masquage restent sous 30 s (NFR-06).
DELAI_LINGUISTIQUE_S = 20.0

# Marqueur des liens : minuscules et crochets, il n'a PAS la forme d'un jeton
# (`<MAJ_...>`) et passe donc la politique d'entrée de la passerelle.
MARQUEUR_LIEN = "[lien]"
_LIEN = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>'\"`]+")

StatutLinguistique = Literal["ok", "unavailable", "refused"]


def remplacer_liens(texte: str) -> str:
    """Remplace chaque lien (http, https, www.) par le marqueur neutre."""
    return _LIEN.sub(MARQUEUR_LIEN, texte)


class SortieLinguistique(BaseModel):
    """Forme imposée au modèle : cinq booléens, rien d'autre."""

    model_config = ConfigDict(extra="forbid", strict=True)

    urgence: bool
    autorite: bool
    demande_identifiants: bool
    demande_paiement: bool
    usurpation: bool


@dataclass(frozen=True)
class ResultatLinguistique:
    statut: StatutLinguistique
    signaux: frozenset[FraudSignalName]
    tronque: bool = False


class Interrogateur(Protocol):
    """Signature de `interroger_modele_valide` utilisée ici — point d'injection des tests."""

    def __call__(
        self,
        prompt: str,
        schema: type[BaseModel],
        *,
        systeme: str | None,
        modele: str,
        delai_s: float,
        reprise: bool,
    ) -> BaseModel: ...


def _charger_gabarit() -> tuple[str, str]:
    texte = GABARIT.read_text(encoding="utf-8")
    avant, apres = texte.split(_MARQUEUR_UTILISATEUR, 1)
    return avant.replace(_MARQUEUR_SYSTEME, "", 1).strip(), apres.strip()


SYSTEME, GABARIT_UTILISATEUR = _charger_gabarit()

# Budget du texte dérivé de la limite d'entrée de la passerelle : un prompt construit
# ici n'est jamais refusé pour sa longueur.
MAX_TEXTE_CAR = (
    LIMITES_DEFAUT.max_entree_car - len(SYSTEME)
    - (len(GABARIT_UTILISATEUR) - len(_MARQUEUR_TEXTE))
)
if MAX_TEXTE_CAR <= 0:
    raise RuntimeError("le gabarit de fraude dépasse la limite d'entrée de la passerelle")


def construire_prompt(texte_masque: str) -> tuple[str, bool]:
    """Insère le texte masqué, neutralisé et borné. Renvoie (prompt, tronqué ?)."""
    donnee = neutraliser(texte_masque, max_car=MAX_TEXTE_CAR)
    return GABARIT_UTILISATEUR.replace(_MARQUEUR_TEXTE, donnee.texte), donnee.tronque


def analyser_texte(
    texte_masque: str,
    *,
    modele: str = MODELE_DEFAUT,
    delai_s: float = DELAI_LINGUISTIQUE_S,
    interroger: Interrogateur = interroger_modele_valide,
) -> ResultatLinguistique:
    """Un seul appel au modèle ; toute erreur donne un statut, jamais un signal inventé."""
    prompt, tronque = construire_prompt(texte_masque)
    try:
        sortie = interroger(prompt, SortieLinguistique, systeme=SYSTEME, modele=modele,
                            delai_s=delai_s, reprise=False)
    except PolitiqueRefusee as exc:
        _journal.warning("fraude: analyse linguistique refusée par la politique (%s)",
                         exc.motif.value)
        return ResultatLinguistique("refused", frozenset(), tronque)
    except ErreurPasserelle as exc:
        _journal.warning("fraude: analyse linguistique indisponible (%s)", type(exc).__name__)
        return ResultatLinguistique("unavailable", frozenset(), tronque)
    if not isinstance(sortie, SortieLinguistique):
        _journal.warning("fraude: sortie linguistique de type inattendu")
        return ResultatLinguistique("unavailable", frozenset(), tronque)
    signaux = frozenset(S(nom) for nom, valeur in sortie.model_dump().items() if valeur)
    return ResultatLinguistique("ok", signaux, tronque)
