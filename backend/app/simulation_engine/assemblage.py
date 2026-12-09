"""Assemblage local d'un message de simulation au moment de l'envoi (FR-P06).

`assembler` est appelé par A ou C, juste avant la livraison, avec les valeurs
réelles en mémoire (jamais stockées, jamais transmises à B6, jamais à un modèle).
Il remplace l'emplacement `{lien_entrainement}` par l'adresse de la page
d'entraînement, puis chaque jeton `<USER_…>` par sa valeur, en une seule passe.

Refus (`AssemblageRefuse`, avec un `motif` codé ; le message d'erreur ne cite
JAMAIS une valeur) :
- `jeton_tiers` : une valeur de tiers `<OTHER_…>` est fournie ;
- `jeton_inconnu` : une clé n'est pas un jeton de l'utilisateur ;
- `lien_invalide` : le lien n'est pas une adresse http(s) sans espace ;
- `jeton_manquant` : un jeton du message n'a pas de valeur ;
- `valeur_invalide` : valeur vide ou contenant un caractère de contrôle (retour à
  la ligne compris : il permettrait d'injecter un en-tête dans l'objet) ;
- `jeton_restant` : il reste un jeton après remplacement.

Rien n'est journalisé ni affiché. Le message d'origine n'est pas modifié. Les
plages des indices sont recalculées sur le texte assemblé, pour le débrief annoté.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from app.contracts_models.simulation import (
    ANY_TOKEN,
    PERSONA_TOKEN,
    SIMULATION_HEADER,
    TRAINING_LINK_PLACEHOLDER,
    ClueCode,
    ClueField,
    SimulationMessage,
)

LIEN = re.compile(r"https?://[^\s<>\"'{}]+")
_A_REMPLACER = re.compile(re.escape(TRAINING_LINK_PLACEHOLDER) + "|" + PERSONA_TOKEN.pattern)


class MotifAssemblage(StrEnum):
    jeton_tiers = "jeton_tiers"
    jeton_inconnu = "jeton_inconnu"
    lien_invalide = "lien_invalide"
    jeton_manquant = "jeton_manquant"
    valeur_invalide = "valeur_invalide"
    jeton_restant = "jeton_restant"


class AssemblageRefuse(ValueError):
    """Assemblage refusé ; `motif` dit pourquoi, sans aucune valeur."""

    def __init__(self, motif: MotifAssemblage) -> None:
        self.motif = motif
        super().__init__(f"assemblage refusé : {motif.value}")


@dataclass(frozen=True)
class IndiceAssemble:
    code: ClueCode
    field: ClueField
    start: int
    end: int


@dataclass(frozen=True)
class MessageAssemble:
    """Message prêt à livrer ; ne doit être ni journalisé ni stocké en clair."""

    en_tetes: dict[str, str]
    expediteur_nom: str
    expediteur_domaine: str
    objet: str
    corps: str
    indices: tuple[IndiceAssemble, ...]

    def __repr__(self) -> str:   # jamais de valeur dans une trace
        return f"MessageAssemble(en_tetes={self.en_tetes!r}, …)"


def _valeur_valide(valeur: object) -> bool:
    return (isinstance(valeur, str) and bool(valeur.strip())
            and not any(unicodedata.category(c) in ("Cc", "Zl", "Zp") for c in valeur))


def _remplacer(texte: str, remplacements: Mapping[str, str]) -> tuple[str, list[tuple[int, int]]]:
    """Remplace en une passe ; renvoie le texte et les décalages (position, delta)."""
    morceaux: list[str] = []
    decalages: list[tuple[int, int]] = []
    precedent = 0
    delta = 0
    for m in _A_REMPLACER.finditer(texte):
        nouveau = remplacements[m.group()]
        morceaux += [texte[precedent:m.start()], nouveau]
        delta += len(nouveau) - (m.end() - m.start())
        decalages.append((m.end(), delta))
        precedent = m.end()
    morceaux.append(texte[precedent:])
    return "".join(morceaux), decalages


def _deplacer(position: int, decalages: list[tuple[int, int]]) -> int:
    delta = 0
    for fin, d in decalages:
        if fin <= position:
            delta = d
    return position + delta


def assembler(message: SimulationMessage, valeurs: Mapping[str, str], lien: str) -> MessageAssemble:
    """Message assemblé (jetons et lien remplacés) ; voir le module pour les refus."""
    for cle in valeurs:
        if isinstance(cle, str) and cle.startswith("<OTHER_"):
            raise AssemblageRefuse(MotifAssemblage.jeton_tiers)
    if any(not isinstance(cle, str) or not PERSONA_TOKEN.fullmatch(cle) for cle in valeurs):
        raise AssemblageRefuse(MotifAssemblage.jeton_inconnu)
    if not isinstance(lien, str) or not LIEN.fullmatch(lien):
        raise AssemblageRefuse(MotifAssemblage.lien_invalide)
    if any(j not in valeurs for j in message.tokens_used):
        raise AssemblageRefuse(MotifAssemblage.jeton_manquant)
    if any(not _valeur_valide(valeurs[j]) for j in message.tokens_used):
        raise AssemblageRefuse(MotifAssemblage.valeur_invalide)

    remplacements = {j: valeurs[j] for j in message.tokens_used}
    remplacements[TRAINING_LINK_PLACEHOLDER] = lien
    objet, dec_objet = _remplacer(message.subject, remplacements)
    corps, dec_corps = _remplacer(message.body, remplacements)
    if ANY_TOKEN.search(objet) or ANY_TOKEN.search(corps):
        raise AssemblageRefuse(MotifAssemblage.jeton_restant)

    decalages = {ClueField.subject: dec_objet, ClueField.body: dec_corps}
    indices = tuple(
        IndiceAssemble(code=c.code, field=c.field,
                       start=_deplacer(c.start, decalages.get(c.field, [])),
                       end=_deplacer(c.end, decalages.get(c.field, [])))
        for c in message.clues)
    return MessageAssemble(
        en_tetes={SIMULATION_HEADER: message.simulation_id},
        expediteur_nom=message.sender_display,
        expediteur_domaine=message.sender_domain,
        objet=objet,
        corps=corps,
        indices=indices,
    )
