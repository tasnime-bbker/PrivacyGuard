"""Passerelle vers le modèle de langage local — seule porte du projet vers un LLM.

Modèle local par défaut (Ollama, qwen2.5:7b, voir `docs/adr/0002-choix-du-modele-local.md`),
aucun outil pendant l'analyse. L'entrée transmise DOIT déjà être masquée
(responsabilité de l'appelant) ; la sortie renvoyée est BRUTE, et la valider
contre un schéma JSON strict est aussi le rôle de l'appelant. B2, B4, B6 et B7
appellent cette passerelle.

Chemin sensible. Propriétaires : A, B (2 approbations).
"""

from .passerelle import (
    DELAI_DEFAUT_S,
    FORMAT_DEFAUT,
    GRAINE_DEFAUT,
    HOTE_DEFAUT,
    MODELE_DEFAUT,
    TEMPERATURE_DEFAUT,
    DelaiDepasse,
    ErreurPasserelle,
    ErreurReseau,
    ErreurServeur,
    ModeleIndisponible,
    SortieNonConforme,
    interroger_modele,
    interroger_modele_valide,
)

__version__ = "0.1.0"

__all__ = [
    "DELAI_DEFAUT_S",
    "FORMAT_DEFAUT",
    "GRAINE_DEFAUT",
    "HOTE_DEFAUT",
    "MODELE_DEFAUT",
    "TEMPERATURE_DEFAUT",
    "DelaiDepasse",
    "ErreurPasserelle",
    "ErreurReseau",
    "ErreurServeur",
    "ModeleIndisponible",
    "SortieNonConforme",
    "interroger_modele",
    "interroger_modele_valide",
]
