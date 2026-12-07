"""FR-S63 — vue « attaquant en 5 minutes » : règles déterministes, phrases figées.

Un scénario s'allume quand les TYPES d'attributs exposés le rendent possible. Aucune
valeur n'entre en jeu, aucune phrase n'est composée : C affiche la phrase du code
(et la traduit). Les types qui déclenchent le scénario sont listés pour l'expliquer.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.contracts_models import AttackerScenario, AttackerScenarioCode, PersonaAttributeKind

K = PersonaAttributeKind
S = AttackerScenarioCode

_CONTACTS = frozenset({K.email, K.telephone, K.pseudo})
_JOIGNABLE_DIRECTEMENT = frozenset({K.email, K.telephone})
_LIEUX = frozenset({K.ville, K.employeur, K.etablissement})
_CONTEXTE_PIEGE = frozenset({K.employeur, K.etablissement, K.service_utilise, K.centre_interet})
_REPONSES_SECURITE = frozenset({K.ville, K.etablissement, K.employeur, K.centre_interet})

PHRASES_SCENARIOS: dict[AttackerScenarioCode, str] = {
    S.usurpation_identite: (
        "Votre nom, un moyen de vous joindre et un lieu de vie, de travail ou d'études "
        "sont visibles ensemble : de quoi se faire passer pour vous de façon crédible."),
    S.hameconnage_cible: (
        "Un e-mail ou un numéro visibles, avec votre travail, vos études ou les services "
        "que vous utilisez : de quoi écrire un message piégé qui semble vous concerner."),
    S.reinitialisation_compte: (
        "Plusieurs réponses courantes aux questions de sécurité (ville, établissement, "
        "employeur, centres d'intérêt) sont visibles à côté d'un identifiant de compte."),
    S.harcelement: (
        "Un moyen de vous joindre et un lieu où vous trouver sont visibles ensemble."),
}


def _ordonne(types: set[PersonaAttributeKind]) -> list[PersonaAttributeKind]:
    return [kind for kind in K if kind in types]


def scenarios_attaquant(types: Iterable[PersonaAttributeKind]) -> list[AttackerScenario]:
    """Scénarios rendus possibles par les types d'attributs exposés (ordre fixe)."""
    presents = set(types)
    contacts = presents & _CONTACTS
    lieux = presents & _LIEUX
    declencheurs: dict[AttackerScenarioCode, set[PersonaAttributeKind]] = {}

    if K.nom in presents and contacts and lieux:
        declencheurs[S.usurpation_identite] = {K.nom} | contacts | lieux
    directs = presents & _JOIGNABLE_DIRECTEMENT
    contexte = presents & _CONTEXTE_PIEGE
    if directs and contexte:
        declencheurs[S.hameconnage_cible] = directs | contexte
    reponses = presents & _REPONSES_SECURITE
    if contacts and len(reponses) >= 2:
        declencheurs[S.reinitialisation_compte] = contacts | reponses
    if contacts and lieux:
        declencheurs[S.harcelement] = contacts | lieux

    return [AttackerScenario(code=code, attribute_kinds=_ordonne(declencheurs[code]),
                             explanation=PHRASES_SCENARIOS[code])
            for code in S if code in declencheurs]
