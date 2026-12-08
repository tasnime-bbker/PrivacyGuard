"""Chaîne d'analyse : captures de la collecte → trouvailles masquées.

Pour chaque capture, dans cet ordre :
1. texte vide → ignoré ;
2. identité (`resoudre_entite_amont`) : un homonyme rejeté s'arrête là ;
3. masquage, portillon compris : sans donnée de l'utilisateur, rien ne part ;
4. contrôle `MaskedDocument` : un texte encore en clair est bloqué avant le modèle ;
5. classement (modèle local, repli déterministe sur `other`) ;
6. gravité (`scorer_risque`), puis `Finding` du contrat.

Le masqueur et le classeur sont injectés : les tests tournent sans Presidio ni modèle.
Le chemin d'URL n'est jamais gardé dans la trouvaille (minimisation) : seule la racine
du domaine reste.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol

from pydantic import ValidationError

from app.classification.classification import ResultatClassification
from app.contracts_models import (
    CaptureSource,
    Finding,
    FindingStatus,
    MaskedDocument,
    VerifiedIdentifier,
)
from app.er import DecisionEr, JournalDecisions, ProfilUtilisateur
from app.integration import CaptureAmont, resoudre_entite_amont
from app.risk import scorer_risque

LONGUEUR_EXTRAIT = 280
_JETON_COUPE = re.compile(r"<[A-Z0-9_]*$")


@dataclass(frozen=True)
class Masquage:
    """Texte masqué et indices des identifiants retrouvés (jamais leurs valeurs)."""

    texte: str
    retrouves: tuple[int, ...]


class Masqueur(Protocol):
    def __call__(self, texte: str, identifiants: Sequence[VerifiedIdentifier],
                 lang: str) -> Masquage | None: ...


Classeur = Callable[[MaskedDocument], ResultatClassification]
Progression = Callable[[int, int], None]


@dataclass(frozen=True)
class TrouvailleAnalysee:
    """Une trouvaille et ce que la fiche et le risque reçoivent en plus d'elle."""

    finding: Finding
    fetched_at: datetime
    publiee_le: datetime | None
    identifiants: tuple[int, ...]  # indices dans la liste des identifiants vérifiés


@dataclass(frozen=True)
class Bilan:
    """Comptes de la chaîne, sans aucun contenu."""

    captures: int = 0
    vides: int = 0
    ecartees_identite: int = 0
    sans_donnee_utilisateur: int = 0
    bloquees: int = 0
    classees: int = 0
    replis: int = 0


@dataclass(frozen=True)
class ResultatAnalyse:
    trouvailles: list[TrouvailleAnalysee]
    bilan: Bilan


_STATUT = {DecisionEr.confirme: FindingStatus.confirmed,
           DecisionEr.a_revoir: FindingStatus.to_review}


def extrait(texte: str) -> str:
    """Texte masqué sur une ligne, borné, sans jeton coupé en fin."""
    plat = " ".join(texte.split())
    if len(plat) <= LONGUEUR_EXTRAIT:
        return plat
    coupe = _JETON_COUPE.sub("", plat[:LONGUEUR_EXTRAIT]).rstrip()
    return coupe + "…"


def identifiant_trouvaille(capture_id: str) -> str:
    return f"t-{capture_id}"


def analyser(
    captures: Sequence[CaptureAmont],
    identifiants: Sequence[VerifiedIdentifier],
    profil: ProfilUtilisateur,
    *,
    user_id: str,
    masquer: Masqueur,
    classer: Classeur,
    progression: Progression | None = None,
) -> ResultatAnalyse:
    """Applique la chaîne à toutes les captures ; rend les trouvailles et le bilan."""
    compte = {"vides": 0, "ecartees_identite": 0, "sans_donnee_utilisateur": 0,
              "bloquees": 0, "classees": 0, "replis": 0}
    trouvailles: list[TrouvailleAnalysee] = []
    total = len(captures)
    for indice, amont in enumerate(captures, start=1):
        trouvaille = _traiter(amont, identifiants, profil, user_id, masquer, classer, compte)
        if trouvaille is not None:
            trouvailles.append(trouvaille)
        if progression is not None:
            progression(indice, total)
    if progression is not None and total == 0:
        progression(0, 0)
    return ResultatAnalyse(trouvailles=trouvailles, bilan=Bilan(captures=total, **compte))


def _traiter(amont: CaptureAmont, identifiants: Sequence[VerifiedIdentifier],
             profil: ProfilUtilisateur, user_id: str, masquer: Masqueur, classer: Classeur,
             compte: dict[str, int]) -> TrouvailleAnalysee | None:
    capture = amont.capture
    if not capture.raw_text.strip():
        compte["vides"] += 1
        return None
    entite = resoudre_entite_amont(amont, profil)
    if entite.decision is DecisionEr.rejete:
        compte["ecartees_identite"] += 1
        return None
    masque = masquer(capture.raw_text, identifiants, capture.lang)
    if masque is None:
        compte["sans_donnee_utilisateur"] += 1
        return None
    try:
        document = MaskedDocument(text=masque.texte, source_capture_id=capture.id,
                                  lang=capture.lang)
    except ValidationError:
        compte["bloquees"] += 1
        return None
    classement = classer(document)
    compte["classees"] += 1
    if classement.repli:
        compte["replis"] += 1
    page_active = capture.http_status == 200 and capture.source.mode.value == "public_page"
    risque = scorer_risque(classement.categorie, classement.confiance, entite,
                           source_fuite=amont.alimente_source_fuite, page_active=page_active)
    if risque is None:  # pragma: no cover - une capture rejetée s'est arrêtée plus haut
        compte["ecartees_identite"] += 1
        return None
    domaine = capture.source.domain
    try:
        finding = Finding(
            id=identifiant_trouvaille(capture.id),
            user_id=user_id,
            capture_id=capture.id,
            source=CaptureSource(url=f"https://{domaine}/", domain=domaine,
                                 mode=capture.source.mode),
            capture_hash=capture.content_hash,
            masked_excerpt=extrait(masque.texte),
            category=classement.categorie,
            severity=risque.severity,
            er=entite.er,
            status=_STATUT[entite.decision],
        )
    except ValidationError:
        compte["bloquees"] += 1
        return None
    return TrouvailleAnalysee(finding=finding, fetched_at=capture.fetched_at,
                              publiee_le=amont.published_at,
                              identifiants=tuple(sorted(set(masque.retrouves))))


def appliquer_journal(trouvailles: Sequence[TrouvailleAnalysee], journal: JournalDecisions,
                      *, user_id: str) -> list[TrouvailleAnalysee]:
    """Reprend les réponses déjà données par l'utilisateur pour le même contenu."""
    sortie = []
    for t in trouvailles:
        reponse = journal.reponse_connue(user_id, t.finding.capture_hash)
        if reponse is None:
            sortie.append(t)
            continue
        statut = (FindingStatus.confirmed if reponse.decision is DecisionEr.confirme
                  else FindingStatus.rejected)
        sortie.append(replace(t, finding=t.finding.model_copy(update={"status": statut})))
    return sortie
