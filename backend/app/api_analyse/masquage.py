"""Branchement du masquage réel (Presidio + spaCy, SANS GLiNER).

Le masquage n'est importé qu'à l'appel : le backend et la CI démarrent sans ses
dépendances (voir `backend/requirements-masquage.txt`). GLiNER reste désactivé ici
(`use_gliner=False`, réglage mesuré dans `resultats_integration_v2`) : son chargement
peut planter sous Windows.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
from collections.abc import Callable, Sequence

from app.contracts_models import VerifiedIdentifier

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


def masqueur_reel(texte: str, identifiants: Sequence[VerifiedIdentifier],
                  lang: str) -> Masquage | None:
    """Portillon d'occurrence puis masquage ; None si aucune donnée de l'utilisateur."""
    from app.masking.masking import mask, occurrence_gate

    correspondances = occurrence_gate(texte, identifiants)
    if correspondances is None:
        return None
    langue = lang if lang in _LANGUES else "fr"
    masque, _table = mask(texte, identifiants, lang=langue, use_gliner=False)
    trouves = {(m.kind, m.value) for m in correspondances}
    retrouves = tuple(i for i, ident in enumerate(identifiants)
                      if (ident.kind.value, ident.value) in trouves)
    return Masquage(texte=masque, retrouves=retrouves)
