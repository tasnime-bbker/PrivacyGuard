"""Corrélation avec l'exposition connue de l'utilisateur (FR-D07).

Le masquage marque les données de l'utilisateur par des jetons `<USER_T>`. Si le
message cite, par exemple, `<USER_PHONE>`, et qu'une trouvaille CONFIRMÉE expose
aussi un `<USER_PHONE>`, cette trouvaille est une source probable de la donnée
utilisée par l'expéditeur.

Information seulement : aucun point de score (barème v1, décision du 2026-12-07) —
un message légitime cite aussi les données de l'utilisateur.

La fiche persona (B) est encore un squelette : la source des trouvailles est une
interface injectable (`SourceExposition`). Seuls l'identifiant de la trouvaille,
sa catégorie et le TYPE de donnée sortent d'ici, jamais une valeur.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.contracts_models import (
    CaptureMode,
    ExposureMatch,
    Finding,
    FindingCategory,
    FindingStatus,
)

_JETON_USER = re.compile(r"<USER_(PERSON|EMAIL|PHONE|HANDLE|IBAN|ADDRESS)(?:_\d+)?>")

# Ordre de vraisemblance de la source : une fuite ou un courtier de données d'abord.
_PRIORITE_MODE = {
    CaptureMode.breach_api: 0,
    CaptureMode.search_api: 1,
    CaptureMode.public_page: 1,
    CaptureMode.export_import: 2,
    CaptureMode.oauth: 2,
}
_PRIORITE_CATEGORIE = {
    FindingCategory.leaked_password: 0,
    FindingCategory.contact: 1,
    FindingCategory.identity: 2,
    FindingCategory.old_account: 3,
    FindingCategory.photo: 4,
    FindingCategory.other: 5,
}


class SourceExposition(Protocol):
    """Fournit les trouvailles de l'utilisateur (persona, base, ou stub)."""

    def trouvailles(self) -> Sequence[Finding]: ...


@dataclass(frozen=True)
class ExpositionFixe:
    """Source fixée à l'appel (en attendant la fiche persona) ; vide par défaut."""

    liste: tuple[Finding, ...] = ()

    def trouvailles(self) -> Sequence[Finding]:
        return self.liste


AUCUNE_EXPOSITION = ExpositionFixe()


def types_cites(texte_masque: str) -> set[str]:
    """Types de données de l'utilisateur cités (jetons USER) dans un texte masqué."""
    return {m.group(1) for m in _JETON_USER.finditer(texte_masque)}


def correler(texte_masque: str, source: SourceExposition) -> list[ExposureMatch]:
    """Couples (trouvaille confirmée, type de donnée) communs au message.

    Triés par vraisemblance : mode de capture (fuite d'abord), puis catégorie, puis
    identifiant — ordre déterministe ; le premier élément est la source la plus
    probable.
    """
    cites = types_cites(texte_masque)
    if not cites:
        return []
    paires: list[tuple[tuple[int, int, str, str], ExposureMatch]] = []
    for trouvaille in source.trouvailles():
        if trouvaille.status is not FindingStatus.confirmed:
            continue
        for type_donnee in sorted(cites & types_cites(trouvaille.masked_excerpt)):
            cle = (_PRIORITE_MODE.get(trouvaille.source.mode, 3),
                   _PRIORITE_CATEGORIE.get(trouvaille.category, 5), trouvaille.id, type_donnee)
            paires.append((cle, ExposureMatch(finding_id=trouvaille.id,
                                              category=trouvaille.category,
                                              identifier_type=type_donnee)))
    return [match for _, match in sorted(paires, key=lambda p: p[0])]
