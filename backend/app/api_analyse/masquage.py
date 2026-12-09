"""Branchement du masquage réel (Presidio + spaCy, SANS GLiNER).

Le masquage n'est importé qu'à l'appel : le backend et la CI démarrent sans ses
dépendances (voir `backend/requirements-masquage.txt`). GLiNER reste désactivé ici
(`use_gliner=False`, réglage mesuré dans `resultats_integration_v2`) : son chargement
peut planter sous Windows.

`masqueur_nom_seul` sert aux captures qui ne portent que le nom (règle `nom_seul`) :
chaque mot du nom vérifié devient un identifiant de plus, pour le portillon comme pour
le masquage. Un prénom seul est ainsi masqué ; `app.masking` n'est pas modifié.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
from collections.abc import Callable, Sequence

from app.contracts_models import IdentifierKind, VerifiedIdentifier
from app.integration import mots_du_nom

from .chaine import Masquage

PAQUETS = ("presidio_analyzer", "spacy", "rapidfuzz")
MODELES = ("fr_core_news_md", "en_core_web_md")
_LANGUES = ("fr", "en")


def _modele_spacy(nom: str) -> bool:
    """Le modèle est-il installé ? Lu dans les métadonnées : spaCy n'est pas importé."""
    try:
        importlib.metadata.distribution(nom)
    except importlib.metadata.PackageNotFoundError:
        return False
    return True


def masquage_disponible(
    *,
    trouver: Callable[[str], object] = importlib.util.find_spec,
    modele_installe: Callable[[str], bool] = _modele_spacy,
) -> bool:
    """Vrai si les paquets et les modèles spaCy du masquage sont installés."""
    if any(trouver(paquet) is None for paquet in PAQUETS):
        return False
    return all(modele_installe(modele) for modele in MODELES)


Portillon = Callable[..., object]
MasqueTexte = Callable[..., tuple[str, object]]


def _masquer(texte: str, etendus: Sequence[tuple[int, VerifiedIdentifier]], lang: str,
             portillon: Portillon | None, masque: MasqueTexte | None) -> Masquage | None:
    """Portillon puis masquage sur `etendus` (indice d'origine, identifiant)."""
    if portillon is None or masque is None:
        from app.masking.masking import mask, occurrence_gate
        portillon = portillon or occurrence_gate
        masque = masque or mask
    identifiants = [ident for _, ident in etendus]
    correspondances = portillon(texte, identifiants)
    if correspondances is None:
        return None
    langue = lang if lang in _LANGUES else "fr"
    texte_masque, _table = masque(texte, identifiants, lang=langue, use_gliner=False)
    trouves = {(m.kind, m.value) for m in correspondances}
    retrouves = {origine for origine, ident in etendus
                 if (ident.kind.value, ident.value) in trouves}
    return Masquage(texte=texte_masque, retrouves=tuple(sorted(retrouves)))


def masqueur_reel(texte: str, identifiants: Sequence[VerifiedIdentifier], lang: str, *,
                  portillon: Portillon | None = None,
                  masque: MasqueTexte | None = None) -> Masquage | None:
    """Portillon d'occurrence puis masquage ; None si aucune donnée de l'utilisateur."""
    return _masquer(texte, list(enumerate(identifiants)), lang, portillon, masque)


def masqueur_nom_seul(texte: str, identifiants: Sequence[VerifiedIdentifier], lang: str, *,
                      portillon: Portillon | None = None,
                      masque: MasqueTexte | None = None) -> Masquage | None:
    """Comme `masqueur_reel`, avec chaque mot du nom vérifié comme identifiant de plus.

    Un mot retrouvé est rattaché à l'indice du nom dont il vient : les indices rendus
    désignent toujours des identifiants vérifiés.
    """
    etendus = list(enumerate(identifiants))
    for origine, ident in enumerate(identifiants):
        if ident.kind is not IdentifierKind.name:
            continue
        for mot in mots_du_nom([ident.value]):
            if all(mot != autre.value for _, autre in etendus):
                etendus.append((origine, ident.model_copy(update={"value": mot})))
    return _masquer(texte, etendus, lang, portillon, masque)
