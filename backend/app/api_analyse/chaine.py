"""Chaîne d'analyse : captures de la collecte → trouvailles masquées.

Pour chaque capture, dans cet ordre :
1. texte vide → ignoré ;
2. identité (`resoudre_entite_amont`) : un homonyme rejeté s'arrête là ; une capture
   qui ne porte que le nom (`nom_seul`) continue, « à revoir » et sans poids ;
3. masquage, portillon compris : sans donnée de l'utilisateur, rien ne part. Pour
   `nom_seul`, le masqueur dédié traite aussi chaque mot du nom ;
4. contrôle `MaskedDocument` : un texte encore en clair est bloqué avant le modèle ;
   pour `nom_seul`, un mot du nom resté en clair l'est aussi (garde-fou) ;
5. classement : d'abord les règles déterministes (`regles.py`), sans appel au modèle ;
   sinon le modèle (repli déterministe sur `other`) ;
6. gravité (`scorer_risque`), puis `Finding` du contrat.

Bilan : vides + ecartees_identite + sans_donnee_utilisateur + bloquees + classees
= captures ; `nom_seul` compte, parmi les classées, celles qui ne portent que le nom ;
`regles`, celles classées par une règle (sans modèle).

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
    ErScore,
    Finding,
    FindingStatus,
    MaskedDocument,
    VerifiedIdentifier,
)
from app.er import DecisionEr, JournalDecisions, ProfilUtilisateur
from app.integration import (
    PROBA_NOM_SEUL_CONFIRME,
    SIGNAL_NOM_SEUL,
    CaptureAmont,
    contient_mot_du_nom,
    resoudre_entite_amont,
)
from app.risk import scorer_risque

from .regles import ClasseurParRegles, classer_par_regles, homonyme_probable, rubrique_par_defaut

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
    rubrique: str = "autre"        # rubrique de l'espace (voir regles.RUBRIQUES)
    regle: str | None = None       # code de la règle qui a classé, None : le modèle
    homonyme_probable: bool = False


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
    nom_seul: int = 0
    regles: int = 0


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


def est_nom_seul(finding: Finding) -> bool:
    return SIGNAL_NOM_SEUL in finding.er.signals


def avec_statut(finding: Finding, statut: FindingStatus) -> Finding:
    """Nouveau statut ; une trouvaille `nom_seul` confirmée prend la probabilité 0,85."""
    maj: dict[str, object] = {"status": statut}
    if statut is FindingStatus.confirmed and est_nom_seul(finding):
        maj["er"] = ErScore(probability=PROBA_NOM_SEUL_CONFIRME, signals=dict(finding.er.signals))
    return finding.model_copy(update=maj)


def analyser(
    captures: Sequence[CaptureAmont],
    identifiants: Sequence[VerifiedIdentifier],
    profil: ProfilUtilisateur,
    *,
    user_id: str,
    masquer: Masqueur,
    classer: Classeur,
    progression: Progression | None = None,
    masquer_nom_seul: Masqueur | None = None,
    regles: ClasseurParRegles | None = classer_par_regles,
) -> ResultatAnalyse:
    """Applique la chaîne à toutes les captures ; rend les trouvailles et le bilan.

    `masquer_nom_seul` masque les captures `nom_seul` (chaque mot du nom en plus) ; à
    défaut, `masquer` sert pour toutes. `regles` classe avant le modèle (None : aucune).
    """
    compte = {"vides": 0, "ecartees_identite": 0, "sans_donnee_utilisateur": 0,
              "bloquees": 0, "classees": 0, "replis": 0, "nom_seul": 0, "regles": 0}
    masqueurs = (masquer, masquer_nom_seul or masquer)
    trouvailles: list[TrouvailleAnalysee] = []
    total = len(captures)
    for indice, amont in enumerate(captures, start=1):
        trouvaille = _traiter(amont, identifiants, profil, user_id, masqueurs, classer, compte,
                              regles)
        if trouvaille is not None:
            trouvailles.append(trouvaille)
        if progression is not None:
            progression(indice, total)
    if progression is not None and total == 0:
        progression(0, 0)
    return ResultatAnalyse(trouvailles=trouvailles, bilan=Bilan(captures=total, **compte))


def _traiter(amont: CaptureAmont, identifiants: Sequence[VerifiedIdentifier],
             profil: ProfilUtilisateur, user_id: str, masqueurs: tuple[Masqueur, Masqueur],
             classer: Classeur, compte: dict[str, int],
             regles: ClasseurParRegles | None = None) -> TrouvailleAnalysee | None:
    capture = amont.capture
    if not capture.raw_text.strip():
        compte["vides"] += 1
        return None
    entite = resoudre_entite_amont(amont, profil)
    if entite.decision is DecisionEr.rejete:
        compte["ecartees_identite"] += 1
        return None
    nom_seul = SIGNAL_NOM_SEUL in entite.er.signals
    masque = masqueurs[nom_seul](capture.raw_text, identifiants, capture.lang)
    if masque is None:
        compte["sans_donnee_utilisateur"] += 1
        return None
    if nom_seul and contient_mot_du_nom(masque.texte, profil.names):
        compte["bloquees"] += 1  # garde-fou : un mot du nom resté en clair ne part pas
        return None
    try:
        document = MaskedDocument(text=masque.texte, source_capture_id=capture.id,
                                  lang=capture.lang)
    except ValidationError:
        compte["bloquees"] += 1
        return None
    regle = regles(amont) if regles is not None else None
    if regle is not None:  # la règle suffit : rien ne part vers le modèle
        classement = ResultatClassification(categorie=regle.categorie, confiance=0.9,
                                            repli=False, raison=f"regle : {regle.code}")
    else:
        classement = classer(document)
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
    compte["classees"] += 1  # une seule fois, la trouvaille construite
    compte["replis"] += classement.repli
    compte["nom_seul"] += nom_seul
    compte["regles"] += regle is not None
    retrouves = tuple(sorted(set(masque.retrouves)))
    types = {identifiants[i].kind for i in retrouves if 0 <= i < len(identifiants)}
    return TrouvailleAnalysee(
        finding=finding, fetched_at=capture.fetched_at, publiee_le=amont.published_at,
        identifiants=retrouves,
        rubrique=regle.rubrique if regle else rubrique_par_defaut(classement.categorie,
                                                                  masque.texte),
        regle=regle.code if regle else None,
        homonyme_probable=homonyme_probable(amont, nom_seul=nom_seul, types_retrouves=types))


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
        sortie.append(replace(t, finding=avec_statut(t.finding, statut)))
    return sortie
