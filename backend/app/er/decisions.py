"""Mémoire des réponses utilisateur aux signalements « à revoir ».

Pourquoi : un signalement en bande « à revoir » est tranché par l'utilisateur. Sa
réponse doit être **conservée** pour qu'au scan suivant la **même page** ne lui soit
pas resoumise. Clé de déduplication : `(user_id, content_hash)` — `content_hash` est
déjà porté par `RawCapture` (empreinte du contenu), donc deux captures au contenu
identique partagent la même réponse.

Ce qui est conservé : `user_id`, `content_hash`, la décision (confirmé/rejeté) et un
horodatage — **aucune donnée personnelle en clair** (même discipline que le reste de
l'ER). Ces réponses sont, à terme, des **données étiquetées par de vrais utilisateurs**
(voir ADR-0007) : la condition qui permettrait un jour de remplacer le barème par un
modèle ajusté. Le barème est le point de départ d'une boucle, pas un pis-aller.

Périmètre : l'abstraction `JournalDecisions` et une implémentation de référence sur
**fichier** (JSON Lines) vivent ici (lot B). Le stockage durable final (base de données
du produit) relève d'un autre lot ; il lui suffira d'implémenter le même protocole.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.contracts_models import RawCapture

from .resolver import DecisionEr

_HEX64 = r"^[0-9a-f]{64}$"


class ReponseUtilisateur(BaseModel):
    """Réponse d'un utilisateur à un signalement « à revoir » — sans PII."""

    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1)
    content_hash: str = Field(pattern=_HEX64)
    decision: DecisionEr      # résolution de l'utilisateur : confirmé ou rejeté
    horodatage: datetime

    @field_validator("decision")
    @classmethod
    def _confirme_ou_rejete(cls, value: DecisionEr) -> DecisionEr:
        # « à revoir » n'est pas une réponse : l'utilisateur tranche dans un sens.
        if value is DecisionEr.a_revoir:
            raise ValueError("une réponse utilisateur doit être 'confirme' ou 'rejete'")
        return value

    @field_validator("horodatage")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("horodatage naïf refusé : fournir un instant conscient du fuseau (UTC)")
        return value.astimezone(UTC)


class JournalDecisions(Protocol):
    """Contrat minimal d'un magasin de réponses utilisateur (déduplication des scans)."""

    def enregistrer(self, reponse: ReponseUtilisateur) -> None:
        """Conserve une réponse (une réponse plus récente prime sur une ancienne)."""
        ...

    def reponse_connue(self, user_id: str, content_hash: str) -> ReponseUtilisateur | None:
        """Rend la réponse déjà donnée pour `(user_id, content_hash)`, ou `None`."""
        ...


class JournalDecisionsMemoire:
    """Implémentation en mémoire (tests, usage éphémère). Dernière réponse conservée."""

    def __init__(self) -> None:
        self._par_cle: dict[tuple[str, str], ReponseUtilisateur] = {}

    def enregistrer(self, reponse: ReponseUtilisateur) -> None:
        self._par_cle[(reponse.user_id, reponse.content_hash)] = reponse

    def reponse_connue(self, user_id: str, content_hash: str) -> ReponseUtilisateur | None:
        return self._par_cle.get((user_id, content_hash))


class JournalDecisionsFichier:
    """Implémentation de référence sur fichier JSON Lines (une réponse par ligne).

    Ajout en fin de fichier ; à la lecture, la **dernière** réponse pour une clé prime
    (l'utilisateur peut changer d'avis). Suffit au local et aux tests ; le produit
    branchera sa base en implémentant le même protocole `JournalDecisions`.
    """

    def __init__(self, chemin: Path) -> None:
        self._chemin = chemin

    def enregistrer(self, reponse: ReponseUtilisateur) -> None:
        self._chemin.parent.mkdir(parents=True, exist_ok=True)
        with self._chemin.open("a", encoding="utf-8") as fichier:
            fichier.write(reponse.model_dump_json() + "\n")

    def reponse_connue(self, user_id: str, content_hash: str) -> ReponseUtilisateur | None:
        if not self._chemin.exists():
            return None
        trouvee: ReponseUtilisateur | None = None
        for ligne in self._chemin.read_text(encoding="utf-8").splitlines():
            ligne = ligne.strip()
            if not ligne:
                continue
            reponse = ReponseUtilisateur.model_validate_json(ligne)
            if reponse.user_id == user_id and reponse.content_hash == content_hash:
                trouvee = reponse  # la dernière gagne
        return trouvee


def deja_tranche(
    capture: RawCapture, user_id: str, journal: JournalDecisions
) -> ReponseUtilisateur | None:
    """Réponse déjà donnée pour cette page (même contenu), ou `None`.

    Point d'intégration : **avant** de produire un signalement « à revoir » pour une
    capture, l'appelant vérifie ceci ; si une réponse existe, il la réutilise au lieu
    de resoumettre la page à l'utilisateur.
    """
    return journal.reponse_connue(user_id, capture.content_hash)
