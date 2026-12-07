"""Cas de référence du score d'exposition (B5) : données ENTIÈREMENT INVENTÉES.

Les dix cas et leurs résultats attendus sont ceux de
`eval/reports/cas_reference_risque_v1.md`, calculés à la main avec le barème
exposition-v1 (chaque multiplication y est écrite). Domaines en `.test`, extraits
masqués, identifiants opaques : aucune donnée réelle.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.contracts_models import (
    CaptureMode,
    CaptureSource,
    ErScore,
    Finding,
    FindingCategory,
    FindingStatus,
    PersonaAttributeKind,
    Severity,
)

USER = "user-fictif-risque-1"
AUTRE_USER = "user-fictif-risque-2"
HORLOGE = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
EXTRAIT_NEUTRE = "Mention de <USER_PERSON> sur une page de test"

_C = FindingCategory
_M = CaptureMode
_K = PersonaAttributeKind


def horloge() -> datetime:
    return HORLOGE


def trouvaille(
    fid: str,
    categorie: FindingCategory,
    mode: CaptureMode,
    probabilite: float,
    statut: FindingStatus = FindingStatus.confirmed,
    *,
    extrait: str = EXTRAIT_NEUTRE,
    user: str = USER,
) -> Finding:
    """Trouvaille fictive (domaine en .test, extrait déjà masqué)."""
    domaine = f"site-{fid}.exemple.test"
    return Finding(
        id=fid,
        user_id=user,
        capture_id=f"cap-{fid}",
        source=CaptureSource(url=f"https://{domaine}/page", domain=domaine, mode=mode),
        capture_hash="0" * 64,
        masked_excerpt=extrait,
        category=categorie,
        severity=Severity.low,
        er=ErScore(probability=probabilite),
        status=statut,
    )


@dataclass(frozen=True)
class Entree:
    """Une trouvaille du cas, avec ce que le moteur reçoit en plus (date, indexation)."""

    finding: Finding
    publiee_le: datetime | None = None
    indexee: bool = False


@dataclass(frozen=True)
class ContributionAttendue:
    risques: tuple[float, float, float, float, float]  # usurp, phish, harc, rép, fraude
    scenario: str
    data_type: str
    points: float
    er_status: str = "confirmed"
    freshness: float = 1.0
    freshness_known: bool = True


@dataclass(frozen=True)
class ActionAttendue:
    code: str
    finding_id: str
    effort: str
    gain: float
    gains_par_scenario: tuple[float, float, float, float, float]


@dataclass(frozen=True)
class CasReference:
    id: str
    titre: str
    entrees: tuple[Entree, ...]
    types_persona: dict[str, frozenset[PersonaAttributeKind]] | None
    statut: str
    score: int
    niveau: str
    scores_scenarios: tuple[int, int, int, int, int]
    contributions: dict[str, ContributionAttendue] = field(default_factory=dict)
    actions: tuple[ActionAttendue, ...] = ()
    fraicheur_inconnue: int = 0
    exclues: int = 0


def _d(annee: int, mois: int, jour: int) -> datetime:
    return datetime(annee, mois, jour, tzinfo=UTC)


_R03_IDS = tuple(f"f{i:02d}" for i in range(1, 11))

CAS_REFERENCE: tuple[CasReference, ...] = (
    CasReference(
        id="R01", titre="profil vide",
        entrees=(), types_persona={}, statut="vide",
        score=0, niveau="low", scores_scenarios=(0, 0, 0, 0, 0),
    ),
    CasReference(
        id="R02", titre="une fuite de mot de passe seule",
        entrees=(Entree(trouvaille("f1", _C.leaked_password, _M.breach_api, 0.9),
                        publiee_le=_d(2026, 3, 1)),),
        types_persona={"f1": frozenset({_K.email})}, statut="ok",
        score=63, niveau="high", scores_scenarios=(63, 38, 25, 38, 50),
        contributions={"f1": ContributionAttendue(
            (0.63, 0.378, 0.252, 0.378, 0.504), "usurpation", "mot_de_passe", 63.0)},
        actions=(ActionAttendue("changer_mot_de_passe", "f1", "faible", 37.8,
                                (50.4, 12.6, 12.6, 32.76, 35.28)),),
    ),
    CasReference(
        id="R03", titre="beaucoup de trouvailles faibles (saturation)",
        entrees=tuple(Entree(trouvaille(fid, _C.other, _M.public_page, 0.75),
                             publiee_le=_d(2026, 6, 1)) for fid in _R03_IDS),
        types_persona={fid: frozenset({_K.pseudo}) for fid in _R03_IDS}, statut="ok",
        score=48, niveau="medium", scores_scenarios=(48, 35, 48, 42, 19),
        contributions={fid: ContributionAttendue(
            (0.063, 0.042, 0.063, 0.0525, 0.021), "usurpation", "pseudo", 4.78)
            for fid in _R03_IDS},
        actions=tuple(ActionAttendue("demander_effacement", fid, "eleve", 3.51,
                                     (3.51, 2.85, 3.51, 3.23, 1.73)) for fid in _R03_IDS),
    ),
    CasReference(
        id="R04", titre="une trouvaille à revoir (et deux qui n'entrent pas)",
        entrees=(
            Entree(trouvaille("f1", _C.contact, _M.public_page, 0.62, FindingStatus.to_review),
                   publiee_le=_d(2024, 6, 1)),
            Entree(trouvaille("f2", _C.identity, _M.search_api, 0.45, FindingStatus.to_review),
                   publiee_le=_d(2026, 6, 1)),
            Entree(trouvaille("f3", _C.leaked_password, _M.breach_api, 0.95,
                              FindingStatus.rejected), publiee_le=_d(2026, 6, 1)),
        ),
        types_persona={}, statut="ok",
        score=11, niveau="low", scores_scenarios=(6, 11, 11, 3, 7),
        contributions={"f1": ContributionAttendue(
            (0.055552, 0.111104, 0.111104, 0.027776, 0.06944), "phishing_cible",
            "coordonnee", 11.11, er_status="to_review", freshness=0.8)},
        actions=(ActionAttendue("demander_effacement", "f1", "eleve", 11.11,
                                (5.56, 11.11, 11.11, 2.78, 6.94)),),
    ),
    CasReference(
        id="R05", titre="une trouvaille écartée par FR-S61",
        entrees=(
            Entree(trouvaille("f1", _C.contact, _M.public_page, 0.92,
                              extrait="<USER_PERSON> au syndicat"),
                   publiee_le=_d(2026, 9, 1)),
            Entree(trouvaille("f2", _C.contact, _M.search_api, 0.9),
                   publiee_le=_d(2026, 1, 15)),
        ),
        types_persona={"f2": frozenset({_K.email})}, statut="ok",
        score=36, niveau="medium", scores_scenarios=(18, 36, 29, 7, 22),
        contributions={"f2": ContributionAttendue(
            (0.18, 0.36, 0.288, 0.072, 0.216), "phishing_cible", "email", 36.0)},
        actions=(
            ActionAttendue("demander_effacement", "f2", "eleve", 36.0,
                           (18.0, 36.0, 28.8, 7.2, 21.6)),
            ActionAttendue("demander_dereferencement", "f2", "faible", 10.8,
                           (5.4, 10.8, 8.64, 2.16, 6.48)),
        ),
        exclues=1,
    ),
    CasReference(
        id="R06", titre="date de publication inconnue",
        entrees=(Entree(trouvaille("f1", _C.other, _M.public_page, 0.85)),),
        types_persona={"f1": frozenset({_K.employeur})}, statut="ok",
        score=21, niveau="low", scores_scenarios=(12, 21, 12, 17, 14),
        contributions={"f1": ContributionAttendue(
            (0.119, 0.2142, 0.119, 0.1666, 0.1428), "phishing_cible", "employeur", 21.42,
            freshness_known=False)},
        actions=(ActionAttendue("demander_effacement", "f1", "eleve", 21.42,
                                (11.9, 21.42, 11.9, 16.66, 14.28)),),
        fraicheur_inconnue=1,
    ),
    CasReference(
        id="R07", titre="effet d'une action (classement et départage par l'effort)",
        entrees=(
            Entree(trouvaille("f1", _C.old_account, _M.public_page, 0.9),
                   publiee_le=_d(2025, 9, 1), indexee=True),
            Entree(trouvaille("f2", _C.photo, _M.search_api, 0.7),
                   publiee_le=_d(2023, 1, 10)),
        ),
        types_persona={"f1": frozenset({_K.pseudo}), "f2": frozenset({_K.nom})}, statut="ok",
        score=21, niveau="low", scores_scenarios=(19, 11, 18, 21, 8),
        contributions={
            "f1": ContributionAttendue((0.0864, 0.0576, 0.0864, 0.0864, 0.0432),
                                       "usurpation", "ancien_compte", 8.05, freshness=0.8),
            "f2": ContributionAttendue((0.1176, 0.0504, 0.1008, 0.1344, 0.0336),
                                       "reputation", "photo", 12.86, freshness=0.6),
        },
        actions=(
            ActionAttendue("demander_effacement", "f2", "eleve", 12.28,
                           (10.74, 4.75, 9.21, 12.28, 3.21)),
            ActionAttendue("supprimer_compte", "f1", "moyen", 7.48,
                           (7.62, 5.47, 7.77, 7.48, 4.17)),
            ActionAttendue("demander_effacement", "f1", "eleve", 7.48,
                           (7.62, 5.47, 7.77, 7.48, 4.17)),
            ActionAttendue("demander_dereferencement", "f2", "faible", 3.68,
                           (3.22, 1.42, 2.76, 3.68, 0.96)),
            ActionAttendue("demander_dereferencement", "f1", "faible", 2.24,
                           (2.29, 1.64, 2.33, 2.24, 1.25)),
        ),
    ),
    CasReference(
        id="R08", titre="sans fiche persona (statut partiel)",
        entrees=(Entree(trouvaille("f1", _C.identity, _M.search_api, 0.9),
                        publiee_le=_d(2026, 10, 1)),),
        types_persona=None, statut="partiel",
        score=90, niveau="critical", scores_scenarios=(90, 54, 36, 27, 90),
        contributions={"f1": ContributionAttendue(
            (0.9, 0.54, 0.36, 0.27, 0.9), "usurpation", "identite", 90.0)},
        actions=(
            ActionAttendue("demander_effacement", "f1", "eleve", 90.0,
                           (90.0, 54.0, 36.0, 27.0, 90.0)),
            ActionAttendue("demander_dereferencement", "f1", "faible", 27.0,
                           (27.0, 16.2, 10.8, 8.1, 27.0)),
        ),
    ),
    CasReference(
        id="R09", titre="trouvaille ancienne et dominante par scénario",
        entrees=(
            Entree(trouvaille("f1", _C.contact, _M.public_page, 0.9),
                   publiee_le=_d(2021, 5, 1)),
            Entree(trouvaille("f2", _C.contact, _M.search_api, 0.95),
                   publiee_le=_d(2025, 8, 1)),
        ),
        types_persona={"f1": frozenset({_K.telephone}), "f2": frozenset({_K.email})},
        statut="ok",
        score=49, niveau="medium", scores_scenarios=(29, 45, 44, 11, 33),
        contributions={
            "f1": ContributionAttendue((0.15876, 0.21168, 0.2646, 0.05292, 0.18522),
                                       "harcelement", "telephone", 22.40, freshness=0.6),
            "f2": ContributionAttendue((0.152, 0.304, 0.2432, 0.0608, 0.1824),
                                       "phishing_cible", "email", 26.41, freshness=0.8),
        },
        actions=(
            ActionAttendue("demander_effacement", "f2", "eleve", 22.36,
                           (12.79, 23.96, 17.88, 5.76, 14.86)),
            ActionAttendue("demander_effacement", "f1", "eleve", 18.42,
                           (13.46, 14.73, 20.02, 4.97, 15.14)),
            ActionAttendue("demander_dereferencement", "f2", "faible", 6.71,
                           (3.84, 7.19, 5.37, 1.73, 4.46)),
        ),
    ),
    CasReference(
        id="R10", titre="plafond : deux trouvailles critiques, jamais 100",
        entrees=(
            Entree(trouvaille("f1", _C.identity, _M.search_api, 1.0),
                   publiee_le=_d(2026, 11, 1)),
            Entree(trouvaille("f2", _C.leaked_password, _M.search_api, 1.0),
                   publiee_le=_d(2026, 11, 1)),
        ),
        types_persona={}, statut="ok",
        score=99, niveau="critical", scores_scenarios=(99, 84, 64, 72, 99),
        contributions={
            "f1": ContributionAttendue((0.99, 0.6, 0.4, 0.3, 0.99),
                                       "usurpation", "identite", 49.99),
            "f2": ContributionAttendue((0.99, 0.6, 0.4, 0.6, 0.8),
                                       "usurpation", "mot_de_passe", 49.99),
        },
        actions=(
            ActionAttendue("changer_mot_de_passe", "f2", "faible", 0.99,
                           (0.99, 24.0, 24.0, 42.0, 0.8)),
            ActionAttendue("demander_effacement", "f1", "eleve", 0.99,
                           (0.99, 24.0, 24.0, 12.0, 19.8)),
            ActionAttendue("demander_effacement", "f2", "eleve", 0.99,
                           (0.99, 24.0, 24.0, 42.0, 0.8)),
            ActionAttendue("demander_dereferencement", "f1", "faible", 0.29,
                           (0.29, 7.2, 7.2, 3.6, 5.8)),
            ActionAttendue("demander_dereferencement", "f2", "faible", 0.29,
                           (0.29, 7.2, 7.2, 12.6, 0.24)),
        ),
    ),
)
