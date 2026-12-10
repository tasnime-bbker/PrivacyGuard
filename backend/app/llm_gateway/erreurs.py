"""Exceptions de la passerelle LLM.

Isolées dans ce module pour que la politique (`politique.py`) puisse dériver ses
propres erreurs d'`ErreurPasserelle` sans import circulaire avec `passerelle.py`.
`passerelle.py` les réexporte : les chemins d'import existants restent valides.
"""

from __future__ import annotations


class ErreurPasserelle(RuntimeError):
    """Base de toutes les erreurs de la passerelle."""


class ModeleIndisponible(ErreurPasserelle):
    """Ollama répond par une erreur 4xx (modèle absent, requête invalide). Aucune reprise."""


class ErreurServeur(ErreurPasserelle):
    """Ollama répond par une erreur 5xx, y compris après l'unique reprise."""


class DelaiDepasse(ErreurPasserelle):
    """Délai d'attente dépassé, y compris après l'unique reprise."""


class ErreurReseau(ErreurPasserelle):
    """Connexion à Ollama impossible, y compris après l'unique reprise."""


class SortieNonConforme(ErreurPasserelle):
    """La sortie du modèle n'est pas un JSON conforme au schéma attendu. Aucune relance."""


class FournisseurMalConfigure(ErreurPasserelle):
    """Fournisseur externe activé (`LLM_PROVIDER`) mais configuration incomplète ou
    invalide. Le message nomme les variables en cause, jamais leur valeur (ADR-0014)."""


class ImageNonPriseEnCharge(ErreurPasserelle):
    """Envoi d'image refusé : hors fournisseur externe autorisé, type ou base64 invalide,
    ou image trop lourde. Rien n'est envoyé (ADR-0014)."""


class LimiteDebitAtteinte(ErreurPasserelle):
    """Fournisseur externe : HTTP 429 (limite de débit) toujours renvoyé après les
    nouvelles tentatives permises. Ni le corps de la réponse ni la clé (ADR-0014)."""
