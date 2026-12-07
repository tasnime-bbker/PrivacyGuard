"""Barème du score de fraude (FR-D08), versionné et FIGÉ (ADR-0010).

Score additif plafonné à 100 : chaque signal relevé apporte ses points UNE fois,
même si plusieurs liens portent le même drapeau. Quatre niveaux (`Severity` du
contrat). La décision binaire « fraude » utilisée par l'évaluation (FR-D13) est
`score >= seuil_fraude`, déclarée avant toute mesure.

Toute modification passe par une NOUVELLE version (v1 → v1.1), calibrée sur la
seule partie `calibrage` du jeu d'évaluation et tracée dans l'ADR-0010.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from app.contracts_models import FraudSignal, FraudSignalName, Severity

S = FraudSignalName

LINGUISTIQUES = frozenset({S.urgence, S.autorite, S.demande_identifiants,
                           S.demande_paiement, S.usurpation,
                           S.promesse_irrealiste, S.secret_ou_isolement})


@dataclass(frozen=True)
class BaremeFraude:
    """Points par signal, seuils des niveaux et seuil de décision."""

    version: str
    points: Mapping[FraudSignalName, int]
    seuil_medium: int
    seuil_high: int
    seuil_critical: int
    seuil_fraude: int


BAREME_FRAUDE_V1 = BaremeFraude(
    version="v1",
    points=MappingProxyType({
        # Linguistiques (FR-D05).
        S.demande_identifiants: 30,
        S.demande_paiement: 25,
        S.usurpation: 20,
        S.urgence: 15,
        S.autorite: 10,
        # Techniques (safe_inspect).
        S.identifiants_dans_url: 25,
        S.ressemble_marque_connue: 25,
        S.hote_mixte_ou_idn: 20,
        S.hote_invalide: 15,
        S.reply_to_different: 15,
        S.authentification_declaree_en_echec: 15,
        S.url_non_chiffree: 10,
    }),
    seuil_medium=25,
    seuil_high=50,
    seuil_critical=75,
    seuil_fraude=50,
)

# v1.1 (2026-12-07), calibré sur la SEULE partie `calibrage` de fraude_v1 (ADR-0010).
# Un seul changement : demande_paiement 25 → 35. Sur le calibrage, 8 des 14 faux
# négatifs du v1 avaient une demande de paiement relevée avec au plus un autre procédé
# (25 à 45 points). À 35, paiement + un procédé de pression (urgence 15, usurpation 20)
# atteint 50 ; un paiement SEUL reste à 35 (< 50), ce qui garde sous le seuil la facture
# légitime qui ne relève que ce signal. Seuils inchangés.
BAREME_FRAUDE_V1_1 = BaremeFraude(
    version="v1.1",
    points=MappingProxyType({**BAREME_FRAUDE_V1.points, S.demande_paiement: 35}),
    seuil_medium=BAREME_FRAUDE_V1.seuil_medium,
    seuil_high=BAREME_FRAUDE_V1.seuil_high,
    seuil_critical=BAREME_FRAUDE_V1.seuil_critical,
    seuil_fraude=BAREME_FRAUDE_V1.seuil_fraude,
)

# v2 (2026-12-07) = v1.1 + deux marqueurs classiques d'arnaque, relevés par le gabarit
# fraude_v2. Points fixés par le membre B AVANT toute mesure, à partir du domaine et non
# des cas de calibrage. Seuils inchangés. Un signal absent d'un barème n'y est pas noté :
# v1 et v1.1 ignorent ces deux signaux.
BAREME_FRAUDE_V2 = BaremeFraude(
    version="v2",
    points=MappingProxyType({**BAREME_FRAUDE_V1_1.points,
                             S.promesse_irrealiste: 20,
                             S.secret_ou_isolement: 20}),
    seuil_medium=BAREME_FRAUDE_V1_1.seuil_medium,
    seuil_high=BAREME_FRAUDE_V1_1.seuil_high,
    seuil_critical=BAREME_FRAUDE_V1_1.seuil_critical,
    seuil_fraude=BAREME_FRAUDE_V1_1.seuil_fraude,
)

BAREMES: Mapping[str, BaremeFraude] = MappingProxyType({
    BAREME_FRAUDE_V1.version: BAREME_FRAUDE_V1,
    BAREME_FRAUDE_V1_1.version: BAREME_FRAUDE_V1_1,
    BAREME_FRAUDE_V2.version: BAREME_FRAUDE_V2,
})
# Barème du produit : celui qui est mesuré (ADR-0010). v1 et v1.1 restent disponibles.
BAREME_DEFAUT = BAREME_FRAUDE_V2

# Phrases d'explication FIGÉES, une par signal, sans aucune donnée du message.
EXPLICATIONS: Mapping[FraudSignalName, str] = MappingProxyType({
    S.urgence: "le message crée un sentiment d'urgence",
    S.autorite: "le message invoque une autorité pour faire pression",
    S.demande_identifiants: "le message demande des identifiants ou un code",
    S.demande_paiement: "le message demande un paiement ou des coordonnées bancaires",
    S.usurpation: "le message se fait passer pour une organisation ou une personne",
    S.promesse_irrealiste: "le message promet un gain, un emploi ou un cadeau trop beau",
    S.secret_ou_isolement: (
        "le message demande le secret ou vous détourne de vos vérifications habituelles"
    ),
    S.identifiants_dans_url: "un lien contient des identifiants avant le nom de domaine",
    S.ressemble_marque_connue: "un lien imite le domaine d'une marque connue",
    S.hote_mixte_ou_idn: "un lien utilise un domaine internationalisé ou des alphabets mélangés",
    S.hote_invalide: "un lien a une adresse mal formée",
    S.reply_to_different: "la réponse partirait vers un autre domaine que l'expéditeur",
    S.authentification_declaree_en_echec: (
        "les en-têtes déclarent un échec d'authentification de l'expéditeur (non vérifié)"
    ),
    S.url_non_chiffree: "un lien n'est pas chiffré (http)",
})


def famille(signal: FraudSignalName) -> str:
    return "linguistic" if signal in LINGUISTIQUES else "technical"


def signaux_notes(
    releves: Iterable[FraudSignalName], bareme: BaremeFraude = BAREME_DEFAUT
) -> list[FraudSignal]:
    """Signaux du contrat, chacun avec ses points, dans l'ordre du barème."""
    presents = set(releves)
    return [
        FraudSignal(name=nom, family=famille(nom), points=points, explanation=EXPLICATIONS[nom])
        for nom, points in bareme.points.items()
        if nom in presents
    ]


def score(signaux: Iterable[FraudSignal]) -> int:
    return min(100, sum(signal.points for signal in signaux))


def niveau(valeur: int, bareme: BaremeFraude = BAREME_DEFAUT) -> Severity:
    if valeur >= bareme.seuil_critical:
        return Severity.critical
    if valeur >= bareme.seuil_high:
        return Severity.high
    if valeur >= bareme.seuil_medium:
        return Severity.medium
    return Severity.low


def est_fraude(valeur: int, bareme: BaremeFraude = BAREME_DEFAUT) -> bool:
    """Décision binaire de l'évaluation (FR-D13)."""
    return valeur >= bareme.seuil_fraude
