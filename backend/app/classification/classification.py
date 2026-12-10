"""Classification des signalements (chantier B2).

Prend un `MaskedDocument` (texte déjà masqué : jetons à la place des PII) et produit
une catégorie de `FindingCategory` + un score de confiance, par UN SEUL appel au
modèle local via la passerelle (`app.llm_gateway`). Aucun client HTTP ici : la
passerelle est la seule porte vers le modèle.

Le gabarit de prompt est VERSIONNÉ (`gabarits/classification_vN.txt`) : chaque version
est figée, la constante `GABARIT` désigne celle en vigueur (v2), et on re-mesure l'effet
d'un changement dans `eval/` sans toucher au code de ce module. Il isole la donnée non
fiable entre délimiteurs et pose une consigne système (défense d'injection de prompt
annoncée en ADR-0004). Avant insertion, la donnée est NEUTRALISÉE (aucune séquence
de délimiteur ne peut fermer le bloc) et bornée au budget dérivé de la limite
d'entrée de la passerelle : tronquée explicitement plutôt que refusée (ADR-0009).

Repli déterministe : toute sortie non exploitable — erreur passerelle (y compris un
refus de la politique, dont le motif codé est tracé), schéma non conforme, ou
catégorie inconnue — donne la catégorie `other` avec une confiance nulle et laisse
une trace. Jamais de boucle de relance (contrainte ADR-0002).

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.contracts_models import FindingCategory, MaskedDocument
from app.llm_gateway import (
    LIMITES_DEFAUT,
    MODELE_DEFAUT,
    ErreurPasserelle,
    PolitiqueRefusee,
    avec_fournisseur_externe,
    interroger_modele_valide,
    neutraliser,
)

_journal = logging.getLogger("classification")

# Gabarit de prompt VERSIONNÉ, lu une seule fois au chargement du module.
# v2 (2026-12-05) : la catégorie dépend de ce qui est exposé, pas du support ; v1 est
# conservé tel quel comme trace de la définition initiale (voir README, journal).
GABARIT = Path(__file__).parent / "gabarits" / "classification_v2.txt"

# Marqueur du texte à insérer (remplacement LITTÉRAL, pas str.format : le texte
# masqué peut contenir des accolades issues des données).
_MARQUEUR_TEXTE = "{{texte}}"
_MARQUEUR_SYSTEME = "@@SYSTEME@@"
_MARQUEUR_UTILISATEUR = "@@UTILISATEUR@@"

# Délai plus serré que le défaut de la passerelle (60 s) et SANS reprise : l'appel
# est local et déterministe (température 0, graine fixe), une reprise ne ferait que
# redoubler le pire délai sans chance de succès (ADR-0004). Pire cas = 25 s, dans
# le budget du cahier des charges.
DELAI_CLASSIFICATION_S = 25.0

# Catégories autorisées (valeurs de l'énum du contrat). FindingCategory inclut `other`.
_CATEGORIES = {categorie.value for categorie in FindingCategory}
_REPLI = FindingCategory.other


class SortieModele(BaseModel):
    """Forme attendue de la sortie du modèle (imposée à Ollama, validée par la passerelle).

    `categorie` est une CHAÎNE LIBRE à dessein : on distingue ainsi « le modèle a
    inventé une catégorie » (catégorie inconnue) de « le modèle a mal formé sa
    réponse » (schéma non respecté). Ce sont deux défauts différents, à mesurer
    séparément (B8) ; l'énum les confondrait.

    `extra="forbid"` (FR-S33) : un champ hors schéma est refusé, et le schéma imposé
    à Ollama porte `additionalProperties: false`.
    """

    model_config = ConfigDict(extra="forbid")

    categorie: str
    confiance: float = Field(ge=0.0, le=1.0)


@dataclass(frozen=True)
class ResultatClassification:
    """Résultat de classification d'un signalement."""

    categorie: FindingCategory  # toujours valide ; `other` en repli
    confiance: float            # 0.0 en repli
    repli: bool                 # True si repli déterministe
    raison: str | None = None   # motif du repli (pour la trace), sinon None
    tronque: bool = False       # True si le texte a été tronqué au budget d'entrée


class Interrogateur(Protocol):
    """Signature attendue de la fonction d'interrogation — point d'injection des tests.

    La passerelle réelle (`interroger_modele_valide`) la satisfait ; les tests
    passent un faux qui ne contacte aucun modèle.
    """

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
    """Lit le gabarit versionné → (consigne_systeme, gabarit_utilisateur)."""
    texte = GABARIT.read_text(encoding="utf-8")
    if _MARQUEUR_UTILISATEUR in texte:
        avant, apres = texte.split(_MARQUEUR_UTILISATEUR, 1)
        systeme = avant.replace(_MARQUEUR_SYSTEME, "", 1).strip()
        return systeme, apres.strip()
    return "", texte.strip()


_SYSTEME, _GABARIT_UTILISATEUR = _charger_gabarit()

# Budget du texte DÉRIVÉ de la limite d'entrée de la passerelle (prompt + consigne) :
# un prompt construit ici n'est jamais refusé pour sa longueur. Échoue au
# chargement si le gabarit lui-même dépasse la limite.
_MAX_TEXTE_CAR = (
    LIMITES_DEFAUT.max_entree_car
    - len(_SYSTEME)
    - (len(_GABARIT_UTILISATEUR) - len(_MARQUEUR_TEXTE))
)
if _MAX_TEXTE_CAR <= 0:
    raise RuntimeError("le gabarit de classification dépasse la limite d'entrée de la passerelle")


def _construire_prompt(texte_masque: str) -> tuple[str, bool]:
    """Insère le texte masqué, NEUTRALISÉ et borné, dans le gabarit utilisateur.

    Renvoie (prompt, tronqué ?).
    """
    donnee = neutraliser(texte_masque, max_car=_MAX_TEXTE_CAR)
    return _GABARIT_UTILISATEUR.replace(_MARQUEUR_TEXTE, donnee.texte), donnee.tronque


def _replier(
    raison: str, document: MaskedDocument, *, tronque: bool = False
) -> ResultatClassification:
    """Repli déterministe sur `other` (confiance nulle) + trace — jamais le texte."""
    _journal.warning(
        "repli de classification vers `other` (%s) pour la capture %s",
        raison, document.source_capture_id,
    )
    return ResultatClassification(
        categorie=_REPLI, confiance=0.0, repli=True, raison=raison, tronque=tronque
    )


# Partie B : fournisseur externe permis si l'opérateur l'active (ADR-0014) ;
# sans `LLM_PROVIDER=openai_compatible`, c'est Ollama local comme avant.
_INTERROGER_PAR_DEFAUT = avec_fournisseur_externe(interroger_modele_valide)


def classifier_signalement(
    document: MaskedDocument,
    *,
    modele: str = MODELE_DEFAUT,
    delai_s: float = DELAI_CLASSIFICATION_S,
    interroger: Interrogateur = _INTERROGER_PAR_DEFAUT,
) -> ResultatClassification:
    """Classe un signalement (document masqué) en une catégorie + un score de confiance.

    UN SEUL appel au modèle, `reprise=False`, via la passerelle. Toute sortie non
    exploitable (erreur passerelle, schéma non conforme, catégorie inconnue) déclenche
    un repli déterministe sur `other` (confiance nulle) avec une trace. Aucune boucle
    de relance.
    """
    prompt, tronque = _construire_prompt(document.text)
    try:
        sortie = interroger(
            prompt,
            SortieModele,
            systeme=_SYSTEME or None,
            modele=modele,
            delai_s=delai_s,
            reprise=False,
        )
    except PolitiqueRefusee as exc:
        # Refus de la politique (ADR-0009) : le MOTIF CODÉ entre dans la trace (jamais
        # le contenu), pour compter les refus par type en évaluation.
        return _replier(f"passerelle : PolitiqueRefusee ({exc.motif.value})", document,
                        tronque=tronque)
    except ErreurPasserelle as exc:
        # Couvre délai dépassé, erreur réseau/serveur, modèle indisponible ET sortie
        # non conforme au schéma (SortieNonConforme) : tous mènent au même repli.
        return _replier(f"passerelle : {type(exc).__name__}", document, tronque=tronque)

    if not isinstance(sortie, SortieModele):  # garde-fou ; ne devrait pas arriver
        return _replier("sortie de type inattendu", document, tronque=tronque)
    if sortie.categorie not in _CATEGORIES:
        # Jamais la valeur elle-même : elle est produite par le modèle, et une
        # injection pourrait y recopier du texte vers les journaux. Longueur seule.
        return _replier(f"catégorie inconnue ({len(sortie.categorie)} car.)", document,
                        tronque=tronque)

    return ResultatClassification(
        categorie=FindingCategory(sortie.categorie),
        confiance=sortie.confiance,
        repli=False,
        tronque=tronque,
    )
