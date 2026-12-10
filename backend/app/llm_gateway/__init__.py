"""Passerelle vers le modèle de langage local — seule porte du projet vers un LLM.

Modèle local par défaut (Ollama, qwen2.5:7b, voir `docs/adr/0002-choix-du-modele-local.md`),
aucun outil pendant l'analyse. L'entrée transmise DOIT déjà être masquée
(responsabilité de l'appelant, via `backend/app/masking`). La passerelle applique en
plus une POLITIQUE de défense en profondeur (`politique.py`, ADR-0009) : refus des
PII de forme fixe et des jetons hors format, longueurs bornées, structure des
délimiteurs, aucune URL en sortie, destination cloud fermée sans consentement,
métrage des tokens et du coût. B2, B4, B6 et B7 appellent cette passerelle.

Option de démo (ADR-0014) : `LLM_PROVIDER=openai_compatible` + appel marqué
`fournisseur_externe_autorise=True` (voir `avec_fournisseur_externe`) → API externe
compatible OpenAI, texte masqué exigé. Par défaut : Ollama local, rien ne change.

Chemin sensible. Propriétaires : A, B (2 approbations).
"""

from .erreurs import (
    DelaiDepasse,
    ErreurPasserelle,
    ErreurReseau,
    ErreurServeur,
    FournisseurMalConfigure,
    ImageNonPriseEnCharge,
    LimiteDebitAtteinte,
    ModeleIndisponible,
    SortieNonConforme,
)
from .fournisseur import fournisseur_externe_actif
from .passerelle import (
    DELAI_DEFAUT_S,
    FORMAT_DEFAUT,
    GRAINE_DEFAUT,
    HOTE_DEFAUT,
    MODELE_DEFAUT,
    TEMPERATURE_DEFAUT,
    avec_fournisseur_externe,
    interroger_modele,
    interroger_modele_image,
    interroger_modele_valide,
)
from .politique import (
    CARACTERES_INVISIBLES,
    LIMITES_DEFAUT,
    PORTEE_CLOUD_LLM,
    CompteurConsommation,
    Consommation,
    Destination,
    DestinationNonConfiguree,
    DonneeNeutralisee,
    FournisseurConsentement,
    LimitesPolitique,
    MotifRefus,
    PolitiqueRefusee,
    consentement_refuse,
    forme_de_controle,
    neutraliser,
    verifier_entree,
    verifier_sortie,
)

__version__ = "0.2.0"

__all__ = [
    "CARACTERES_INVISIBLES",
    "DELAI_DEFAUT_S",
    "FORMAT_DEFAUT",
    "GRAINE_DEFAUT",
    "HOTE_DEFAUT",
    "LIMITES_DEFAUT",
    "MODELE_DEFAUT",
    "PORTEE_CLOUD_LLM",
    "TEMPERATURE_DEFAUT",
    "CompteurConsommation",
    "Consommation",
    "DelaiDepasse",
    "Destination",
    "DestinationNonConfiguree",
    "DonneeNeutralisee",
    "ErreurPasserelle",
    "ErreurReseau",
    "ErreurServeur",
    "FournisseurConsentement",
    "FournisseurMalConfigure",
    "ImageNonPriseEnCharge",
    "LimiteDebitAtteinte",
    "LimitesPolitique",
    "ModeleIndisponible",
    "MotifRefus",
    "PolitiqueRefusee",
    "SortieNonConforme",
    "avec_fournisseur_externe",
    "consentement_refuse",
    "forme_de_controle",
    "fournisseur_externe_actif",
    "interroger_modele",
    "interroger_modele_image",
    "interroger_modele_valide",
    "neutraliser",
    "verifier_entree",
    "verifier_sortie",
]
