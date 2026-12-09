"""Identifiants de l'utilisateur, tirés de sa session de collecte.

On ne retient que ce que l'utilisateur a lui-même fourni ou confirmé :
- le nom, l'e-mail et le téléphone saisis pour la vérification (`saisie_utilisateur`) ;
- le pseudo et le nom affiché des comptes qu'il a confirmés comme siens
  (`compte_confirme`).

Les attributs simplement collectés (employeur, ville d'un profil…) ne deviennent PAS
des identifiants : ils n'ont été ni saisis ni confirmés par l'utilisateur.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime
from urllib.parse import urlparse

from app.contracts_models import IdentifierKind, VerifiedIdentifier
from app.er import ProfilUtilisateur

METHODE_SAISIE = "saisie_utilisateur"
METHODE_COMPTE = "compte_confirme"

# Segments d'URL qui ne sont jamais un pseudo.
_GENERIQUES = frozenset({"in", "posts", "feed", "people", "profile.php", "pub", "user"})


def pseudo_depuis_url(url: object) -> str | None:
    """Dernier segment non générique du chemin d'un profil, ou None."""
    if not isinstance(url, str):
        return None
    try:
        segments = [s for s in urlparse(url).path.split("/") if s]
    except ValueError:
        return None
    for segment in reversed(segments):
        if segment.casefold() not in _GENERIQUES and len(segment) > 2:
            return segment
    return None


def identifiants_session(
    identite: Mapping[str, object],
    candidats: Iterable[object],
    *,
    user_id: str,
    verifie_le: datetime,
) -> list[VerifiedIdentifier]:
    """Identifiants vérifiés de l'utilisateur, sans doublon (casse ignorée)."""
    vus: set[tuple[IdentifierKind, str]] = set()
    sortie: list[VerifiedIdentifier] = []

    def ajouter(kind: IdentifierKind, valeur: object, methode: str) -> None:
        if not isinstance(valeur, str) or not valeur.strip():
            return
        valeur = " ".join(valeur.split())
        cle = (kind, valeur.casefold())
        if cle in vus:
            return
        vus.add(cle)
        sortie.append(VerifiedIdentifier(user_id=user_id, kind=kind, value=valeur,
                                         verified_at=verifie_le, method=methode))

    ajouter(IdentifierKind.name, identite.get("name"), METHODE_SAISIE)
    ajouter(IdentifierKind.email, identite.get("email"), METHODE_SAISIE)
    ajouter(IdentifierKind.phone, identite.get("phone"), METHODE_SAISIE)
    for candidat in candidats:
        if not isinstance(candidat, Mapping):
            continue
        ajouter(IdentifierKind.name, candidat.get("display_name"), METHODE_COMPTE)
        ajouter(IdentifierKind.handle, pseudo_depuis_url(candidat.get("profile")), METHODE_COMPTE)
    return sortie


def profil_entite(identifiants: Iterable[VerifiedIdentifier]) -> ProfilUtilisateur:
    """Profil de comparaison du barème d'identité."""
    return ProfilUtilisateur.depuis_identifiants(list(identifiants))
