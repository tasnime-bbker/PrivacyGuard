"""Score d'exposition d'un utilisateur (B5, FR-S70 à FR-S72, FR-S74), barème exposition-v1.

Calcul déterministe, **sans modèle**, à partir des trouvailles de l'utilisateur :

1. **Rétention** (Q3) : statut `confirmed` ou `to_review` et p_ER ≥ 0,50 ; puis le
   filtre FR-S61 de B4 (`detecter_trouvaille`) écarte toute trouvaille qui relève
   d'une catégorie particulière. Elle n'est comptée que dans `excluded_findings`,
   sans motif.
2. **Risque par scénario** :
   r(i, s) = min(0,99, max_t [sens(t) × expl(s, t)] × visibilité × fraîcheur × p_ER).
   Les types t sont celui de la catégorie, puis ceux de la fiche persona. En cas
   d'égalité, le premier type l'emporte. Risque global : r(i) = max_s r(i, s), et en
   cas d'égalité le premier scénario l'emporte.
3. **Agrégation avec saturation** : S = 100 × (1 − Π(1 − r_i)^α). Score entier =
   min(99, ⌊S + 0,5⌋).
4. **Parts** : S × w_i / Σw, avec w_i = −α ln(1 − r_i), au centième par la méthode
   des plus forts restes. Les parts somment exactement à S arrondi au centième.
5. **Actions** (FR-S74) : chaque action applicable est simulée. Son gain vaut
   S avant − S après, sans arrondi, puis arrondi au centième. Seuls les gains > 0
   sont gardés. Tri : gain décroissant, effort croissant, code, trouvaille.

C'est un **score**, pas une probabilité : 63 ne veut pas dire « 63 % de chances
d'être usurpé ». Le barème (`bareme_exposition.py`) n'est jamais modifié ici.
Aucun journal : le module ne manipule que des identifiants opaques et des nombres.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from app.contracts_models import (
    EFFORT_ORDER,
    MAX_SCORE,
    CaptureMode,
    ContributionErStatus,
    Finding,
    FindingStatus,
    PersonaAttributeKind,
    PersonaSheet,
    RiskAction,
    RiskAssessment,
    RiskContribution,
    RiskDataType,
    RiskFlags,
    RiskScenario,
    RiskStatus,
    ScenarioContribution,
    ScenarioGain,
    ScenarioScore,
    risk_level_for,
)
from app.persona.categories_particulieres import detecter_trouvaille

from .bareme_exposition import BAREME_EXPOSITION_V1, BaremeExposition, EffetAction, RegleAction

_SCENARIOS: tuple[RiskScenario, ...] = tuple(RiskScenario)
_ORDRE_TYPES = {t: i for i, t in enumerate(RiskDataType)}
# Garde d'arrondi : S < 100 en théorie (r ≤ 0,99), mais le calcul flottant peut rendre
# 100,0 quand une dizaine de trouvailles sont au plafond. Les parts se répartissent
# donc au plus sur 99,99, le plus grand centième strictement inférieur à 100.
_S_MAX_PARTS = 99.99


@dataclass(frozen=True)
class EntreeRisque:
    """Une trouvaille et ce que le moteur reçoit en plus d'elle.

    `publiee_le` : date de publication de la source, si on la connaît (proposition
    `published_at` à A) ; sinon la fraîcheur vaut 1,0 et l'indicateur est levé.
    `indexee` : une `public_page` dont on sait qu'elle est indexée (visibilité 1,0).
    """

    finding: Finding
    publiee_le: datetime | None = None
    indexee: bool = False


@dataclass(frozen=True)
class _Retenue:
    """Trouvaille retenue, avec ses facteurs (après une éventuelle action simulée)."""

    finding_id: str
    mode: CaptureMode
    er_status: ContributionErStatus
    p_er: float
    visibilite: float
    fraicheur: float
    fraicheur_connue: bool
    types: tuple[RiskDataType, ...]
    neutralises: frozenset[RiskDataType] = frozenset()


@dataclass(frozen=True)
class _Calcul:
    """Risques par trouvaille (dans l'ordre de sortie) et S global et par scénario."""

    retenues: tuple[_Retenue, ...]
    par_scenario: tuple[tuple[ScenarioContribution, ...], ...]  # sans les parts
    s_global: float
    s_scenarios: tuple[float, ...]


# --- Facteurs -------------------------------------------------------------------------
def _fraicheur(publiee_le: datetime | None, maintenant: datetime,
               bareme: BaremeExposition) -> tuple[float, bool]:
    if publiee_le is None:
        return bareme.fraicheur_inconnue, False
    age = (maintenant - publiee_le).days
    for limite, valeur in bareme.tranches_fraicheur:
        if age < limite:
            return valeur, True
    return bareme.fraicheur_ancienne, True


def _visibilite(entree: EntreeRisque, bareme: BaremeExposition) -> float:
    mode = entree.finding.source.mode
    if entree.indexee and mode == CaptureMode.public_page:
        return bareme.visibilite_indexee
    return bareme.visibilite_par_mode[mode]


def _types(finding: Finding, kinds: Collection[PersonaAttributeKind],
           bareme: BaremeExposition) -> tuple[RiskDataType, ...]:
    """Type de la catégorie d'abord, puis ceux de la fiche persona, dans l'ordre fixé."""
    premier = bareme.type_par_categorie[finding.category]
    autres = sorted({bareme.type_par_attribut[k] for k in kinds} - {premier},
                    key=_ORDRE_TYPES.__getitem__)
    return (premier, *autres)


def _verifier(user_id: str, entrees: Sequence[EntreeRisque],
              maintenant: datetime) -> None:
    if maintenant.tzinfo is None:
        raise ValueError("horloge naïve refusée : fournir un instant UTC")
    vus: set[str] = set()
    for entree in entrees:
        if entree.finding.user_id != user_id:
            raise ValueError("trouvaille d'un autre utilisateur refusée")
        if entree.publiee_le is not None and entree.publiee_le.tzinfo is None:
            raise ValueError("date de publication naïve refusée : fournir un instant UTC")
        if entree.finding.id in vus:
            raise ValueError("trouvaille en double refusée")
        vus.add(entree.finding.id)


def _retenir(entrees: Sequence[EntreeRisque],
             types_persona: Mapping[str, Collection[PersonaAttributeKind]] | None,
             maintenant: datetime, bareme: BaremeExposition
             ) -> tuple[list[_Retenue], int]:
    """Q3 puis FR-S61. Rend les trouvailles retenues et le nombre d'écartées."""
    retenues: list[_Retenue] = []
    exclues = 0
    for entree in entrees:
        f = entree.finding
        if f.status not in bareme.statuts_retenus or f.er.probability < bareme.seuil_er:
            continue
        if detecter_trouvaille(f) is not None:
            exclues += 1  # aucune part, aucune action, aucun motif
            continue
        fraicheur, connue = _fraicheur(entree.publiee_le, maintenant, bareme)
        kinds = () if types_persona is None else types_persona.get(f.id, ())
        retenues.append(_Retenue(
            finding_id=f.id,
            mode=f.source.mode,
            er_status=(ContributionErStatus.confirmed if f.status == FindingStatus.confirmed
                       else ContributionErStatus.to_review),
            p_er=f.er.probability,
            visibilite=_visibilite(entree, bareme),
            fraicheur=fraicheur,
            fraicheur_connue=connue,
            types=_types(f, kinds, bareme),
        ))
    return retenues, exclues


# --- Calcul -----------------------------------------------------------------------------
def _risques(r: _Retenue, bareme: BaremeExposition) -> tuple[ScenarioContribution, ...]:
    facteur = r.visibilite * r.fraicheur * r.p_er
    sortie = []
    for scenario in _SCENARIOS:
        meilleur: tuple[float, RiskDataType, float, float] | None = None
        for t in r.types:
            sens = 0.0 if t in r.neutralises else bareme.sensibilite[t]
            expl = bareme.exploitabilite[t][scenario]
            if meilleur is None or sens * expl > meilleur[0]:
                meilleur = (sens * expl, t, sens, expl)
        assert meilleur is not None  # une trouvaille a toujours un type de catégorie
        produit, t, sens, expl = meilleur
        sortie.append(ScenarioContribution(
            scenario=scenario, data_type=t, sensitivity=sens, exploitability=expl,
            risk=min(bareme.plafond_risque, produit * facteur), points=0.0))
    return tuple(sortie)


def _dominant(items: Sequence[ScenarioContribution]) -> ScenarioContribution:
    return max(items, key=lambda item: item.risk)  # max garde le premier à égalité


def _saturation(risques: Sequence[float], alpha: float) -> float:
    reste = 1.0
    for r in risques:
        reste *= (1.0 - r) ** alpha
    return 100.0 * (1.0 - reste)


def _calculer(retenues: Sequence[_Retenue], bareme: BaremeExposition) -> _Calcul:
    paires = [(r, _risques(r, bareme)) for r in retenues]
    # Ordre de sortie indépendant de l'ordre d'entrée : risque global décroissant, puis id.
    paires.sort(key=lambda p: (-_dominant(p[1]).risk, p[0].finding_id))
    par_scenario = tuple(items for _, items in paires)
    s_global = _saturation([_dominant(items).risk for items in par_scenario], bareme.alpha)
    s_scenarios = tuple(
        _saturation([items[k].risk for items in par_scenario], bareme.alpha)
        for k in range(len(_SCENARIOS)))
    return _Calcul(tuple(r for r, _ in paires), par_scenario, s_global, s_scenarios)


def _score(s: float) -> int:
    return min(MAX_SCORE, math.floor(s + 0.5))


def _parts(s: float, risques: Sequence[float], bareme: BaremeExposition) -> list[float]:
    """Parts au centième (plus forts restes) : elles somment exactement à S arrondi."""
    poids = [-bareme.alpha * math.log1p(-r) for r in risques]
    total_poids = sum(poids)
    if total_poids <= 0.0:
        return [0.0] * len(risques)
    echelle = 10 ** bareme.decimales_parts
    total = round(min(s, _S_MAX_PARTS) * echelle)
    bruts = [total * w / total_poids for w in poids]
    entiers = [math.floor(b) for b in bruts]
    reste = total - sum(entiers)
    # Les centièmes restants vont aux plus forts restes ; à égalité, ordre de sortie.
    ordre = sorted(range(len(bruts)), key=lambda i: (-(bruts[i] - entiers[i]), i))
    for i in ordre[:reste]:
        entiers[i] += 1
    return [e / echelle for e in entiers]


# --- Actions -----------------------------------------------------------------------------
def _applicable(regle: RegleAction, r: _Retenue) -> bool:
    if regle.si_types & set(r.types):
        return True
    if r.mode in regle.si_modes:
        return True
    return regle.si_visibilite is not None and r.visibilite == regle.si_visibilite


def _appliquer(retenues: Sequence[_Retenue], regle: RegleAction,
               cibles: Collection[str]) -> list[_Retenue]:
    apres = []
    for r in retenues:
        if r.finding_id not in cibles:
            apres.append(r)
        elif regle.effet == EffetAction.retrait:
            continue
        elif regle.effet == EffetAction.neutraliser_type:
            assert regle.type_neutralise is not None
            apres.append(replace(r, neutralises=r.neutralises | {regle.type_neutralise}))
        else:
            assert regle.visibilite_apres is not None
            apres.append(replace(r, visibilite=regle.visibilite_apres))
    return apres


def _gain(avant: float, apres: float, decimales: int) -> float:
    return max(0.0, round(avant - apres, decimales)) + 0.0  # jamais -0,0


def _actions(calcul: _Calcul, bareme: BaremeExposition) -> list[RiskAction]:
    candidates = []
    for r in calcul.retenues:
        for code, regle in bareme.actions.items():
            if not _applicable(regle, r):
                continue
            apres = _calculer(_appliquer(calcul.retenues, regle, {r.finding_id}), bareme)
            gain = _gain(calcul.s_global, apres.s_global, bareme.decimales_parts)
            if gain <= 0.0:
                continue
            gains = [ScenarioGain(scenario=s, gain=_gain(avant, ap, bareme.decimales_parts))
                     for s, avant, ap in zip(_SCENARIOS, calcul.s_scenarios,
                                             apres.s_scenarios, strict=True)]
            candidates.append((code, regle, r.finding_id, gain, gains))
    candidates.sort(key=lambda c: (-c[3], EFFORT_ORDER[c[1].effort], c[0].value, c[2]))
    return [RiskAction(rank=rang, code=code, finding_ids=[fid], effort=regle.effort,
                       gain=gain, gains_by_scenario=gains)
            for rang, (code, regle, fid, gain, gains) in enumerate(candidates, start=1)]


# --- Évaluation ---------------------------------------------------------------------------
def _evaluation(user_id: str, maintenant: datetime, retenues: Sequence[_Retenue],
                exclues: int, sans_persona: bool, bareme: BaremeExposition
                ) -> RiskAssessment:
    calcul = _calculer(retenues, bareme)
    items = calcul.par_scenario
    parts_globales = _parts(calcul.s_global, [_dominant(x).risk for x in items], bareme)
    parts_scenarios = [_parts(calcul.s_scenarios[k], [x[k].risk for x in items], bareme)
                       for k in range(len(_SCENARIOS))]
    contributions = []
    for i, (r, x) in enumerate(zip(calcul.retenues, items, strict=True)):
        dominant = _dominant(x)
        contributions.append(RiskContribution(
            finding_id=r.finding_id,
            er_status=r.er_status,
            er_confidence=r.p_er,
            visibility=r.visibilite,
            freshness=r.fraicheur,
            freshness_known=r.fraicheur_connue,
            data_types=list(r.types),
            scenario=dominant.scenario,
            data_type=dominant.data_type,
            sensitivity=dominant.sensitivity,
            exploitability=dominant.exploitability,
            risk=dominant.risk,
            points=parts_globales[i],
            per_scenario=[item.model_copy(update={"points": parts_scenarios[k][i]})
                          for k, item in enumerate(x)],
        ))
    global_score = _score(calcul.s_global)
    if not contributions:
        statut = RiskStatus.vide
    else:
        statut = RiskStatus.partiel if sans_persona else RiskStatus.ok
    return RiskAssessment(
        user_id=user_id,
        assessed_at=maintenant,
        bareme_version=bareme.version,
        status=statut,
        global_score=global_score,
        level=risk_level_for(global_score),
        scenarios=[ScenarioScore(scenario=s, score=_score(v), level=risk_level_for(_score(v)))
                   for s, v in zip(_SCENARIOS, calcul.s_scenarios, strict=True)],
        contributions=contributions,
        actions=_actions(calcul, bareme),
        flags=RiskFlags(
            fraicheur_inconnue=sum(1 for r in calcul.retenues if not r.fraicheur_connue),
            sans_persona=sans_persona),
        excluded_findings=exclues,
    )


def evaluer_risque(
    user_id: str,
    entrees: Sequence[EntreeRisque],
    *,
    types_persona: Mapping[str, Collection[PersonaAttributeKind]] | None,
    horloge: Callable[[], datetime],
    bareme: BaremeExposition = BAREME_EXPOSITION_V1,
) -> RiskAssessment:
    """Évalue l'exposition de `user_id` (contrat I-11, partie risque).

    `types_persona` : types d'attribut de la fiche persona par trouvaille
    (`types_depuis_persona`) ; `None` = pas de fiche, statut `partiel`.
    Lève `ValueError` pour une trouvaille d'un autre utilisateur, un doublon ou une
    date naïve.
    """
    maintenant = horloge()
    _verifier(user_id, entrees, maintenant)
    retenues, exclues = _retenir(entrees, types_persona, maintenant, bareme)
    return _evaluation(user_id, maintenant, retenues, exclues, types_persona is None, bareme)


def simuler_action(
    user_id: str,
    entrees: Sequence[EntreeRisque],
    action: RiskAction,
    *,
    types_persona: Mapping[str, Collection[PersonaAttributeKind]] | None,
    horloge: Callable[[], datetime],
    bareme: BaremeExposition = BAREME_EXPOSITION_V1,
) -> RiskAssessment:
    """Évaluation après l'action (effet du barème appliqué à ses trouvailles)."""
    maintenant = horloge()
    _verifier(user_id, entrees, maintenant)
    retenues, exclues = _retenir(entrees, types_persona, maintenant, bareme)
    connus = {r.finding_id for r in retenues}
    if not set(action.finding_ids) <= connus:
        raise ValueError("action sur une trouvaille non retenue")
    apres = _appliquer(retenues, bareme.actions[action.code], set(action.finding_ids))
    return _evaluation(user_id, maintenant, apres, exclues, types_persona is None, bareme)


def simuler_actions(
    user_id: str,
    entrees: Sequence[EntreeRisque],
    actions: Sequence[RiskAction],
    *,
    types_persona: Mapping[str, Collection[PersonaAttributeKind]] | None,
    horloge: Callable[[], datetime],
    bareme: BaremeExposition = BAREME_EXPOSITION_V1,
) -> RiskAssessment:
    """Évaluation après plusieurs actions, appliquées dans l'ordre donné.

    Une action qui vise une trouvaille déjà retirée par une action précédente est
    sans effet. Une action qui vise une trouvaille jamais retenue est refusée.
    """
    maintenant = horloge()
    _verifier(user_id, entrees, maintenant)
    retenues, exclues = _retenir(entrees, types_persona, maintenant, bareme)
    connus = {r.finding_id for r in retenues}
    for action in actions:
        if not set(action.finding_ids) <= connus:
            raise ValueError("action sur une trouvaille non retenue")
        presentes = {r.finding_id for r in retenues}
        cibles = set(action.finding_ids) & presentes
        if cibles:
            retenues = _appliquer(retenues, bareme.actions[action.code], cibles)
    return _evaluation(user_id, maintenant, retenues, exclues, types_persona is None, bareme)


def types_depuis_persona(fiche: PersonaSheet) -> dict[str, frozenset[PersonaAttributeKind]]:
    """Types d'attribut de la fiche persona, par trouvaille qui les prouve."""
    par_trouvaille: dict[str, set[PersonaAttributeKind]] = {}
    for attribut in fiche.attributes:
        for fid in attribut.finding_ids:
            par_trouvaille.setdefault(fid, set()).add(attribut.kind)
    return {fid: frozenset(kinds) for fid, kinds in par_trouvaille.items()}


__all__ = [
    "EntreeRisque",
    "evaluer_risque",
    "simuler_action",
    "simuler_actions",
    "types_depuis_persona",
]
