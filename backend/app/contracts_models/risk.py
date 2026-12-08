"""Contrat I-11, partie risque : évaluation d'exposition d'un utilisateur (B5).

Exigences : FR-S70 (score global 0-100 et 5 scénarios), FR-S71 (risque d'une
trouvaille = sensibilité × visibilité × fraîcheur × confiance ER × exploitabilité,
agrégé avec saturation), FR-S72 (trouvailles contributrices et leurs poids), FR-S74
(plan d'action trié par gain puis effort).

Le contrat ne contient **aucun texte libre** : des codes fermés, des nombres et des
identifiants opaques de trouvailles. Les phrases montrées à l'utilisateur sont
traduites par C à partir des codes. Les validateurs garantissent la cohérence
interne d'une évaluation (parts qui somment au score, actions triées, risque
recalculable) ; le barème lui-même vit dans `app.risk.bareme_exposition`.

Noms de champs en anglais, valeurs de codes et commentaires en français.
"""

from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field, field_validator, model_validator

from .models import _STRICT, _require_utc
from .pii import contains_cleartext_pii


# --- Énumérations (listes FERMÉES) ------------------------------------------
class RiskScenario(StrEnum):
    """Les 5 scénarios d'exploitation de FR-S70, dans l'ordre du contrat."""

    usurpation = "usurpation"
    phishing_cible = "phishing_cible"
    harcelement = "harcelement"
    reputation = "reputation"
    fraude_financiere = "fraude_financiere"


SCENARIO_ORDER: tuple[RiskScenario, ...] = tuple(RiskScenario)


class RiskLevel(StrEnum):
    """Niveau lisible d'un score entier."""

    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


# Seuils de niveau (bornes basses incluses) : low < 25 ≤ medium < 50 ≤ high < 75 ≤
# critical. Quatre bandes égales de 25 points : aucun étalonnage disponible avant la
# mesure, on prend le découpage le plus simple à expliquer. Le barème y renvoie.
LEVEL_THRESHOLDS: tuple[tuple[int, RiskLevel], ...] = (
    (75, RiskLevel.critical),
    (50, RiskLevel.high),
    (25, RiskLevel.medium),
    (0, RiskLevel.low),
)

# Score entier maximal : la saturation 1 - Π(1 - r) n'atteint jamais 1, et le risque
# d'une trouvaille est plafonné à 0,99 ; un score de 100 affirmerait une certitude.
MAX_SCORE = 99
MAX_FINDING_RISK = 0.99


def risk_level_for(score: int) -> RiskLevel:
    """Niveau d'un score entier (0 à 99)."""
    for seuil, niveau in LEVEL_THRESHOLDS:
        if score >= seuil:
            return niveau
    raise ValueError("score négatif")


class RiskStatus(StrEnum):
    """État de l'évaluation."""

    ok = "ok"  # évaluation complète (fiche persona fournie)
    partiel = "partiel"  # sans fiche persona : seuls les types de catégorie comptent
    vide = "vide"  # aucune trouvaille retenue : score 0


class RiskDataType(StrEnum):
    """Type de donnée exposée, qui porte la sensibilité et l'exploitabilité."""

    # Issus de la catégorie de la trouvaille (FindingCategory)
    mot_de_passe = "mot_de_passe"
    identite = "identite"
    photo = "photo"
    coordonnee = "coordonnee"
    ancien_compte = "ancien_compte"
    autre = "autre"
    # Issus de la fiche persona (PersonaAttributeKind)
    nom = "nom"
    email = "email"
    telephone = "telephone"
    pseudo = "pseudo"
    ville = "ville"
    employeur = "employeur"
    etablissement = "etablissement"
    centre_interet = "centre_interet"
    service_utilise = "service_utilise"


# Les six types qui viennent de la catégorie : une trouvaille en porte exactement un.
CATEGORY_DATA_TYPES = frozenset({
    RiskDataType.mot_de_passe, RiskDataType.identite, RiskDataType.photo,
    RiskDataType.coordonnee, RiskDataType.ancien_compte, RiskDataType.autre,
})


class RiskActionCode(StrEnum):
    """Actions de réduction (FR-S74), vocabulaire fermé."""

    changer_mot_de_passe = "changer_mot_de_passe"
    demander_dereferencement = "demander_dereferencement"
    supprimer_compte = "supprimer_compte"
    demander_effacement = "demander_effacement"


class RiskEffort(StrEnum):
    """Effort demandé à l'utilisateur, ordonné."""

    faible = "faible"
    moyen = "moyen"
    eleve = "eleve"


EFFORT_ORDER: dict[RiskEffort, int] = {
    RiskEffort.faible: 0, RiskEffort.moyen: 1, RiskEffort.eleve: 2,
}


class ContributionErStatus(StrEnum):
    """Statut ER d'une trouvaille retenue (Q3) : confirmée ou à revoir, rien d'autre."""

    confirmed = "confirmed"
    to_review = "to_review"


# --- Types numériques --------------------------------------------------------
Unit = Annotated[float, Field(ge=0.0, le=1.0)]
FindingRisk = Annotated[float, Field(ge=0.0, le=MAX_FINDING_RISK)]
Points = Annotated[float, Field(ge=0.0, le=100.0)]
Score = Annotated[int, Field(ge=0, le=MAX_SCORE)]

# Tolérances : le risque est stocké sans arrondi (recalculable) ; parts et gains sont
# arrondis au centième ; le score est un entier.
_RISK_TOL = 1e-6
_SUM_TOL = 1.0


def _no_cleartext(value: str, champ: str) -> str:
    leak = contains_cleartext_pii(value)
    if leak:
        raise ValueError(f"{champ} contient une donnée en clair : refusé")
    return value


# UUID canonique (identifiant de compte, utilisateur local nul compris). Le motif de
# téléphone franchit les tirets et prendrait certains UUID pour un numéro.
_UUID_RE = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


def _opaque_user_id(value: str) -> str:
    if _UUID_RE.fullmatch(value):
        return value
    return _no_cleartext(value, "user_id")


def _ordered_scenarios(scenarios: list, champ: str) -> None:
    codes = tuple(item.scenario for item in scenarios)
    if codes != SCENARIO_ORDER:
        raise ValueError(f"{champ} : exactement les 5 scénarios, dans l'ordre du contrat")


# --- Objets imbriqués --------------------------------------------------------
class ScenarioScore(BaseModel):
    """Score d'un scénario (FR-S70)."""

    model_config = _STRICT

    scenario: RiskScenario
    score: Score
    level: RiskLevel

    @model_validator(mode="after")
    def _level_matches(self) -> ScenarioScore:
        if self.level != risk_level_for(self.score):
            raise ValueError("level ne correspond pas au score")
        return self


class ScenarioContribution(BaseModel):
    """Risque d'une trouvaille pour un scénario : le type le plus exploitable."""

    model_config = _STRICT

    scenario: RiskScenario
    data_type: RiskDataType
    sensitivity: Unit
    exploitability: Unit
    risk: FindingRisk
    points: Points


class RiskContribution(BaseModel):
    """Trouvaille retenue, ses facteurs et sa part du score (FR-S71, FR-S72)."""

    model_config = _STRICT

    finding_id: str = Field(min_length=1, max_length=128)
    er_status: ContributionErStatus
    er_confidence: float = Field(ge=0.5, le=1.0)
    visibility: float = Field(gt=0.0, le=1.0)
    freshness: float = Field(gt=0.0, le=1.0)
    freshness_known: bool
    data_types: list[RiskDataType] = Field(min_length=1)
    # Entrée dominante (risque maximal parmi les scénarios), recopiée de per_scenario.
    scenario: RiskScenario
    data_type: RiskDataType
    sensitivity: Unit
    exploitability: Unit
    risk: FindingRisk
    points: Points
    per_scenario: list[ScenarioContribution] = Field(min_length=5, max_length=5)

    @field_validator("finding_id")
    @classmethod
    def _opaque_id(cls, value: str) -> str:
        return _no_cleartext(value, "finding_id")

    @model_validator(mode="after")
    def _coherent(self) -> RiskContribution:
        if len(set(self.data_types)) != len(self.data_types):
            raise ValueError("data_types en double")
        if sum(1 for t in self.data_types if t in CATEGORY_DATA_TYPES) != 1:
            raise ValueError("data_types : exactement un type issu de la catégorie")
        if not self.freshness_known and self.freshness != 1.0:
            raise ValueError("fraîcheur inconnue : freshness doit valoir 1,0 (Q4)")
        _ordered_scenarios(self.per_scenario, "per_scenario")
        facteur = self.visibility * self.freshness * self.er_confidence
        for item in self.per_scenario:
            if item.data_type not in self.data_types:
                raise ValueError("per_scenario.data_type absent de data_types")
            attendu = min(MAX_FINDING_RISK, item.sensitivity * item.exploitability * facteur)
            if abs(item.risk - attendu) > _RISK_TOL:
                raise ValueError("per_scenario.risk ≠ sensibilité × exploitabilité × "
                                 "visibilité × fraîcheur × confiance ER")
        dominant = max(self.per_scenario, key=lambda item: item.risk)  # 1er en cas d'égalité
        if (self.scenario, self.data_type) != (dominant.scenario, dominant.data_type):
            raise ValueError("scenario / data_type : doivent être ceux du risque maximal")
        if (self.sensitivity, self.exploitability, self.risk) != (
                dominant.sensitivity, dominant.exploitability, dominant.risk):
            raise ValueError("facteurs dominants différents de per_scenario")
        return self


class ScenarioGain(BaseModel):
    """Baisse du score d'un scénario si l'action est faite."""

    model_config = _STRICT

    scenario: RiskScenario
    gain: Points


class RiskAction(BaseModel):
    """Action recommandée (FR-S74) : gain recalculé, effort, trouvailles visées."""

    model_config = _STRICT

    rank: int = Field(ge=1)
    code: RiskActionCode
    finding_ids: list[str] = Field(min_length=1)
    effort: RiskEffort
    gain: float = Field(gt=0.0, le=100.0)
    gains_by_scenario: list[ScenarioGain] = Field(min_length=5, max_length=5)

    @model_validator(mode="after")
    def _coherent(self) -> RiskAction:
        if len(set(self.finding_ids)) != len(self.finding_ids):
            raise ValueError("finding_ids en double")
        _ordered_scenarios(self.gains_by_scenario, "gains_by_scenario")
        return self


class RiskFlags(BaseModel):
    """Indicateurs de qualité de l'évaluation."""

    model_config = _STRICT

    fraicheur_inconnue: int = Field(ge=0)  # trouvailles sans date de publication (Q4)
    sans_persona: bool  # aucune fiche persona fournie : statut partiel


def _action_key(action: RiskAction) -> tuple:
    return (-action.gain, EFFORT_ORDER[action.effort], action.code.value,
            tuple(action.finding_ids))


# --- Modèle principal --------------------------------------------------------
class RiskAssessment(BaseModel):
    """Évaluation d'exposition d'un utilisateur (I-11, partie risque, GET /risk)."""

    model_config = _STRICT

    user_id: str = Field(min_length=1)
    assessed_at: datetime
    bareme_version: str = Field(pattern=r"^exposition-v\d+(\.\d+)?$")
    status: RiskStatus
    global_score: Score
    level: RiskLevel
    scenarios: list[ScenarioScore] = Field(min_length=5, max_length=5)
    contributions: list[RiskContribution]
    actions: list[RiskAction]
    flags: RiskFlags
    excluded_findings: int = Field(ge=0)  # écartées par FR-S61 (aucun motif)

    @field_validator("user_id")
    @classmethod
    def _opaque_user(cls, value: str) -> str:
        return _opaque_user_id(value)

    @field_validator("assessed_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return _require_utc(value)

    @model_validator(mode="after")
    def _scores(self) -> RiskAssessment:
        if self.level != risk_level_for(self.global_score):
            raise ValueError("level ne correspond pas à global_score")
        _ordered_scenarios(self.scenarios, "scenarios")
        for item in self.scenarios:
            # r(i, s) ≤ max_s r(i, s) pour chaque trouvaille : aucun scénario ne
            # dépasse le global.
            if item.score > self.global_score:
                raise ValueError("un score de scénario dépasse global_score")
        return self

    @model_validator(mode="after")
    def _status(self) -> RiskAssessment:
        if self.status == RiskStatus.vide:
            if self.contributions or self.actions:
                raise ValueError("statut vide : aucune contribution ni action")
            if self.global_score or any(item.score for item in self.scenarios):
                raise ValueError("statut vide : tous les scores valent 0")
        elif not self.contributions:
            raise ValueError("aucune contribution : le statut doit être vide")
        if self.status == RiskStatus.partiel and not self.flags.sans_persona:
            raise ValueError("statut partiel : flags.sans_persona attendu")
        if self.status == RiskStatus.ok and self.flags.sans_persona:
            raise ValueError("flags.sans_persona : le statut doit être partiel")
        inconnues = sum(1 for c in self.contributions if not c.freshness_known)
        if self.flags.fraicheur_inconnue != inconnues:
            raise ValueError("flags.fraicheur_inconnue ≠ nombre de fraîcheurs inconnues")
        return self

    @model_validator(mode="after")
    def _contributions(self) -> RiskAssessment:
        ids = [c.finding_id for c in self.contributions]
        if len(set(ids)) != len(ids):
            raise ValueError("finding_id en double dans contributions")
        if not self.contributions:
            return self
        total = sum(c.points for c in self.contributions)
        if abs(total - self.global_score) > _SUM_TOL:
            raise ValueError("la somme des parts doit égaler global_score à ±1")
        for k, item in enumerate(self.scenarios):
            part = sum(c.per_scenario[k].points for c in self.contributions)
            if abs(part - item.score) > _SUM_TOL:
                raise ValueError(f"parts du scénario {item.scenario.value} ≠ score à ±1")
        return self

    @model_validator(mode="after")
    def _actions(self) -> RiskAssessment:
        connus = {c.finding_id for c in self.contributions}
        vues: set[tuple[str, tuple[str, ...]]] = set()
        for position, action in enumerate(self.actions, start=1):
            if action.rank != position:
                raise ValueError("rangs d'action : 1, 2, 3… sans trou")
            if not set(action.finding_ids) <= connus:
                raise ValueError("action sur une trouvaille absente des contributions")
            if action.gain > self.global_score + _SUM_TOL:
                raise ValueError("gain supérieur au score")
            cle = (action.code.value, tuple(sorted(action.finding_ids)))
            if cle in vues:
                raise ValueError("action en double (même code, mêmes trouvailles)")
            vues.add(cle)
        cles = [_action_key(a) for a in self.actions]
        if cles != sorted(cles):
            raise ValueError("actions non triées (gain décroissant, puis effort croissant)")
        return self
