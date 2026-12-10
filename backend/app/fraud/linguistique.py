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
    avec_fournisseur_externe,
    interroger_modele_valide,
    neutraliser,
)

S = FraudSignalName
_journal = logging.getLogger("app.fraud")

GABARIT = Path(__file__).parent / "gabarits" / "fraude_v1.txt"
_MARQUEUR_TEXTE = "{{texte}}"
_MARQUEUR_SYSTEME = "@@SYSTEME@@"
_MARQUEUR_UTILISATEUR = "@@UTILISATEUR@@"

# Délai de l'appel, SANS reprise, fixé par le BUDGET NFR-06 (< 30 s de bout en bout) :
# 30 s − 27 s laissent 3 s au masquage, à l'extraction et au barème ; safe_inspect
# (5 s au plus) tourne EN PARALLÈLE de l'appel et ne s'ajoute pas. Le gabarit v2 sur CPU
# a un p95 mesuré ≈ 24,7 s sur le calibrage (délai 60 s) : 20 s coupait trop d'appels.
DELAI_LINGUISTIQUE_S = 27.0

# Marqueur des liens : minuscules et crochets, il n'a PAS la forme d'un jeton
# (`<MAJ_...>`) et passe donc la politique d'entrée de la passerelle.
MARQUEUR_LIEN = "[lien]"
_LIEN = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>'\"`]+")

StatutLinguistique = Literal["ok", "unavailable", "refused"]


def remplacer_liens(texte: str) -> str:
    """Remplace chaque lien (http, https, www.) par le marqueur neutre."""
    return _LIEN.sub(MARQUEUR_LIEN, texte)


class SortieLinguistique(BaseModel):
    """Forme imposée au modèle par le gabarit v1 : cinq booléens, rien d'autre."""

    model_config = ConfigDict(extra="forbid", strict=True)

    urgence: bool
    autorite: bool
    demande_identifiants: bool
    demande_paiement: bool
    usurpation: bool


class SortieLinguistiqueV2(SortieLinguistique):
    """Gabarit v2 : les cinq booléens du v1 + deux marqueurs d'arnaque."""

    promesse_irrealiste: bool
    secret_ou_isolement: bool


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


@dataclass(frozen=True)
class ConfigLinguistique:
    """Un gabarit versionné et le schéma de sortie qui lui correspond."""

    version: str
    gabarit: Path
    schema: type[SortieLinguistique]
    systeme: str
    gabarit_utilisateur: str
    max_texte_car: int

    @classmethod
    def charger(cls, version: str, gabarit: Path,
                schema: type[SortieLinguistique]) -> ConfigLinguistique:
        texte = gabarit.read_text(encoding="utf-8")
        avant, apres = texte.split(_MARQUEUR_UTILISATEUR, 1)
        systeme = avant.replace(_MARQUEUR_SYSTEME, "", 1).strip()
        utilisateur = apres.strip()
        # Budget du texte dérivé de la limite d'entrée de la passerelle : un prompt
        # construit ici n'est jamais refusé pour sa longueur.
        budget = (LIMITES_DEFAUT.max_entree_car - len(systeme)
                  - (len(utilisateur) - len(_MARQUEUR_TEXTE)))
        if budget <= 0:
            raise RuntimeError(f"le gabarit {gabarit.name} dépasse la limite d'entrée")
        return cls(version, gabarit, schema, systeme, utilisateur, budget)

    def construire_prompt(self, texte_masque: str) -> tuple[str, bool]:
        """Insère le texte masqué, neutralisé et borné. Renvoie (prompt, tronqué ?)."""
        donnee = neutraliser(texte_masque, max_car=self.max_texte_car)
        return self.gabarit_utilisateur.replace(_MARQUEUR_TEXTE, donnee.texte), donnee.tronque


CONFIG_V1 = ConfigLinguistique.charger("v1", GABARIT, SortieLinguistique)
CONFIG_V2 = ConfigLinguistique.charger(
    "v2", Path(__file__).parent / "gabarits" / "fraude_v2.txt", SortieLinguistiqueV2)
CONFIGS = {CONFIG_V1.version: CONFIG_V1, CONFIG_V2.version: CONFIG_V2}
# Gabarit du produit : celui qui est mesuré (ADR-0010). v1 reste disponible et testé.
CONFIG_DEFAUT = CONFIG_V2

# Noms historiques (gabarit v1), conservés pour les appelants existants.
SYSTEME = CONFIG_V1.systeme
GABARIT_UTILISATEUR = CONFIG_V1.gabarit_utilisateur
MAX_TEXTE_CAR = CONFIG_V1.max_texte_car
construire_prompt = CONFIG_V1.construire_prompt


# Partie B : fournisseur externe permis si l'opérateur l'active (ADR-0014) ;
# sans `LLM_PROVIDER=openai_compatible`, c'est Ollama local comme avant.
_INTERROGER_PAR_DEFAUT = avec_fournisseur_externe(interroger_modele_valide)


def analyser_texte(
    texte_masque: str,
    *,
    modele: str = MODELE_DEFAUT,
    delai_s: float = DELAI_LINGUISTIQUE_S,
    interroger: Interrogateur = _INTERROGER_PAR_DEFAUT,
    config: ConfigLinguistique = CONFIG_DEFAUT,
) -> ResultatLinguistique:
    """Un seul appel au modèle ; toute erreur donne un statut, jamais un signal inventé."""
    prompt, tronque = config.construire_prompt(texte_masque)
    try:
        sortie = interroger(prompt, config.schema, systeme=config.systeme, modele=modele,
                            delai_s=delai_s, reprise=False)
    except PolitiqueRefusee as exc:
        _journal.warning("fraude: analyse linguistique refusée par la politique (%s)",
                         exc.motif.value)
        return ResultatLinguistique("refused", frozenset(), tronque)
    except ErreurPasserelle as exc:
        _journal.warning("fraude: analyse linguistique indisponible (%s)", type(exc).__name__)
        return ResultatLinguistique("unavailable", frozenset(), tronque)
    if type(sortie) is not config.schema:
        _journal.warning("fraude: sortie linguistique de type inattendu")
        return ResultatLinguistique("unavailable", frozenset(), tronque)
    signaux = frozenset(S(nom) for nom, valeur in sortie.model_dump().items() if valeur)
    return ResultatLinguistique("ok", signaux, tronque)
