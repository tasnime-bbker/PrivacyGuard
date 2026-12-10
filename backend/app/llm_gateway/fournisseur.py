"""Choix du fournisseur du modèle — Ollama local par défaut, API externe pour la démo.

ADR-0014. Variables d'environnement, lues à CHAQUE appel (aucun cache) :
- `LLM_PROVIDER` : `ollama` (défaut, valeur absente ou vide) ou `openai_compatible` ;
- `LLM_API_BASE_URL`, `LLM_API_KEY`, `LLM_API_MODEL` : obligatoires avec
  `openai_compatible` ;
- `LLM_API_MAX_RPM` : facultative, requêtes par minute vers l'API externe (vide = pas
  de limite) ; impose un intervalle minimal entre deux appels (`debit.py`) ;
- `LLM_API_SANS_SEED` : facultative, `1` retire le champ `seed` de la requête (pour une
  API qui le refuse, comme la couche compatible OpenAI de Gemini) ; vide ou `0` : `seed`
  est envoyé (défaut). Sans `seed`, la reproductibilité d'un appel à l'autre n'est plus
  garantie, même à température 0.

`LLM_PROVIDER=openai_compatible` vaut ACTIVATION EXPLICITE PAR L'OPÉRATEUR, pour la
démo seulement (exception documentée à l'ADR-0009). Même alors, seul un appel qui
passe `fournisseur_externe_autorise=True` sort de la machine : les appelants qui ne
le passent pas restent sur Ollama.

La clé n'est jamais journalisée, jamais mise dans un message d'erreur, et n'apparaît
pas dans la représentation de la configuration.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import logging
import math
import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from .erreurs import FournisseurMalConfigure

FOURNISSEUR_OLLAMA = "ollama"
FOURNISSEUR_EXTERNE = "openai_compatible"
VARIABLES_EXTERNE = ("LLM_API_BASE_URL", "LLM_API_KEY", "LLM_API_MODEL")

_journal = logging.getLogger("llm_gateway")


@dataclass(frozen=True)
class ConfigExterne:
    """Configuration du fournisseur externe ; la clé est exclue de la représentation."""

    url_base: str
    modele: str
    cle: str = field(repr=False)
    max_rpm: float | None = None  # None : aucun rythme imposé
    avec_seed: bool = True        # False : `seed` n'est pas envoyé (LLM_API_SANS_SEED=1)


def fournisseur_configure(env: Mapping[str, str] | None = None) -> str:
    """`ollama` ou `openai_compatible` ; toute autre valeur est une erreur claire."""
    valeur = ((env if env is not None else os.environ).get("LLM_PROVIDER") or "").strip().lower()
    if valeur in ("", FOURNISSEUR_OLLAMA):
        return FOURNISSEUR_OLLAMA
    if valeur == FOURNISSEUR_EXTERNE:
        return FOURNISSEUR_EXTERNE
    _journal.error("LLM_PROVIDER inconnu : valeurs admises « ollama » ou « openai_compatible »")
    raise FournisseurMalConfigure(
        "LLM_PROVIDER doit valoir « ollama » (défaut) ou « openai_compatible »."
    )


def fournisseur_externe_actif(env: Mapping[str, str] | None = None) -> bool:
    """Vrai si l'opérateur a activé l'API externe (pour l'avertissement de l'interface).

    Ne lève jamais : une valeur invalide compte comme « non actif ».
    """
    try:
        return fournisseur_configure(env) == FOURNISSEUR_EXTERNE
    except FournisseurMalConfigure:
        return False


def config_externe(env: Mapping[str, str] | None = None) -> ConfigExterne:
    """Configuration complète du fournisseur externe, ou `FournisseurMalConfigure`
    qui NOMME les variables manquantes (jamais leur valeur)."""
    source = env if env is not None else os.environ
    valeurs = {nom: (source.get(nom) or "").strip() for nom in VARIABLES_EXTERNE}
    manquantes = [nom for nom, valeur in valeurs.items() if not valeur]
    if manquantes:
        noms = ", ".join(manquantes)
        _journal.error("fournisseur externe activé mais variable(s) manquante(s) : %s", noms)
        raise FournisseurMalConfigure(
            f"LLM_PROVIDER=openai_compatible exige aussi : {noms}. "
            "Renseignez-les ou revenez à Ollama local (LLM_PROVIDER=ollama)."
        )
    return ConfigExterne(url_base=valeurs["LLM_API_BASE_URL"].rstrip("/"),
                         modele=valeurs["LLM_API_MODEL"], cle=valeurs["LLM_API_KEY"],
                         max_rpm=_max_rpm(source), avec_seed=not _sans_seed(source))


def _sans_seed(source: Mapping[str, str]) -> bool:
    """`LLM_API_SANS_SEED` : vide ou `0` → False (seed envoyé) ; `1` → True."""
    brute = (source.get("LLM_API_SANS_SEED") or "").strip()
    if brute in ("", "0"):
        return False
    if brute == "1":
        return True
    _journal.error("LLM_API_SANS_SEED invalide : valeurs admises vide, 0 ou 1")
    raise FournisseurMalConfigure(
        "LLM_API_SANS_SEED doit valoir 1 (ne pas envoyer seed), 0 ou rester vide "
        "(seed envoyé, défaut)."
    )


def _max_rpm(source: Mapping[str, str]) -> float | None:
    """`LLM_API_MAX_RPM` : vide → None ; sinon un nombre strictement positif."""
    brute = (source.get("LLM_API_MAX_RPM") or "").strip()
    if not brute:
        return None
    try:
        valeur = float(brute)
    except ValueError:
        valeur = math.nan
    if not math.isfinite(valeur) or valeur <= 0:
        _journal.error("LLM_API_MAX_RPM invalide : nombre de requêtes par minute attendu")
        raise FournisseurMalConfigure(
            "LLM_API_MAX_RPM doit être un nombre de requêtes par minute strictement positif, "
            "ou rester vide (aucune limite)."
        )
    return valeur
