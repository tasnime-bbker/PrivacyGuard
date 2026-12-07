"""Sélection des types de scénario possibles pour un utilisateur (FR-P04), sans modèle.

Entrées : la persona MASQUÉE de B4 (jetons et codes, aucune valeur), les types
d'attributs que l'utilisateur a cochés (FR-P03), le niveau de difficulté et, en
option, les scores par scénario de B5.

Un type est retenu si :
1. chaque jeton de son gabarit, à ce niveau, est PRÉSENT dans la persona et
   AUTORISÉ (son type d'attribut est coché) ;
2. sa condition est remplie :
   - remboursement : service `commerce_en_ligne` ;
   - réseau social : service `reseau_social`, `messagerie` ou `partage_photo` ;
   - offre d'emploi : employeur ou établissement, ou service `emploi` ou
     `reseau_professionnel` ;
   - colis, banque fictive, support technique, fausse facture, code QR : aucune.
   Un service ne compte que si `service_utilise` est coché ; un employeur ou un
   établissement que si son type est coché.

Tri : score B5 du scénario lié, décroissant, puis ordre de FR-P04. Chaque type est
lié à usurpation, phishing ciblé ou fraude financière ; harcèlement et réputation
ne servent jamais, pas plus que les relations, les centres d'intérêt ou les
scénarios « attaquant » de la persona (Q8). Les catégories particulières sont
exclues en amont (FR-S61, fiche de B4) et contrôlées en aval sur chaque message.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from app.contracts_models import (
    PersonaAttributeKind,
    RiskAssessment,
    RiskScenario,
    ServiceCategory,
    SimulationScenarioType,
)
from app.persona.vue_masquee import JETON_DU_TYPE, PersonaMasquee

from .gabarits import NIVEAUX, charger_gabarits

T = SimulationScenarioType
K = PersonaAttributeKind
S = ServiceCategory

ORDRE_FIXE: tuple[SimulationScenarioType, ...] = tuple(SimulationScenarioType)
TYPE_VERS_SCENARIO: dict[SimulationScenarioType, RiskScenario] = {
    T.colis: RiskScenario.fraude_financiere,
    T.banque_fictive: RiskScenario.fraude_financiere,
    T.support_technique: RiskScenario.usurpation,
    T.offre_emploi: RiskScenario.phishing_cible,
    T.reseau_social: RiskScenario.usurpation,
    T.remboursement: RiskScenario.fraude_financiere,
    T.fausse_facture: RiskScenario.fraude_financiere,
    T.code_qr: RiskScenario.phishing_cible,
}
TYPE_DU_JETON: dict[str, PersonaAttributeKind] = {
    f"<USER_{jeton}>": kind for kind, jeton in JETON_DU_TYPE.items()}

SERVICES_REQUIS: dict[SimulationScenarioType, frozenset[ServiceCategory]] = {
    T.remboursement: frozenset({S.commerce_en_ligne}),
    T.reseau_social: frozenset({S.reseau_social, S.messagerie, S.partage_photo}),
    T.offre_emploi: frozenset({S.emploi, S.reseau_professionnel}),
}
ATTRIBUTS_SUFFISANTS: dict[SimulationScenarioType, frozenset[PersonaAttributeKind]] = {
    T.offre_emploi: frozenset({K.employeur, K.etablissement}),
}


def scores_depuis_evaluation(evaluation: RiskAssessment) -> dict[RiskScenario, int]:
    """Scores par scénario d'une évaluation B5."""
    return {s.scenario: s.score for s in evaluation.scenarios}


def _condition(t: SimulationScenarioType, persona: PersonaMasquee,
               autorises: frozenset[PersonaAttributeKind]) -> bool:
    if t not in SERVICES_REQUIS:
        return True
    services = set(persona.services) if K.service_utilise in autorises else set()
    attributs = {k for k in persona.attributs_sans_jeton if k in autorises}
    return bool(services & SERVICES_REQUIS[t]
                or attributs & ATTRIBUTS_SUFFISANTS.get(t, frozenset()))


def selectionner(
    persona: PersonaMasquee,
    autorises: Iterable[PersonaAttributeKind],
    difficulte: int,
    *,
    scores: Mapping[RiskScenario, int] | None = None,
) -> list[SimulationScenarioType]:
    """Types de scénario utilisables, triés ; liste vide si aucun."""
    if not isinstance(persona, PersonaMasquee):
        raise TypeError("seule une PersonaMasquee (jetons et codes) est acceptée")
    if isinstance(difficulte, bool) or difficulte not in NIVEAUX:
        raise ValueError("niveau de difficulté hors de 1 à 5")
    coches = frozenset(PersonaAttributeKind(a) for a in autorises)
    utilisables = {j for j in persona.jetons if TYPE_DU_JETON.get(j) in coches}
    gabarits = charger_gabarits("fr")   # mêmes jetons en FR et en EN (vérifié par test)
    retenus = [t for t in ORDRE_FIXE
               if gabarits.jetons_requis(t, difficulte) <= utilisables
               and _condition(t, persona, coches)]
    poids = scores or {}
    return sorted(retenus, key=lambda t: (-poids.get(TYPE_VERS_SCENARIO[t], 0),
                                          ORDRE_FIXE.index(t)))
