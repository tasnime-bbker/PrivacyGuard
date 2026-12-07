"""Propriétés du score d'exposition (B5), sur des profils fictifs tirés au hasard.

Écrits AVANT le moteur : tant que `app.risk.exposition` n'existe pas, chaque test
échoue sur `charger_moteur` (« moteur absent »). Générateur déterministe
(`random.Random(20261207)`), sans dépendance ajoutée : un échec se rejoue à l'identique.

Propriétés : borné ; monotone ; saturation concave et jamais 100 ; indépendant de
l'ordre ; parts = score ; gain = écart recalculé ; catégorie particulière = effet nul ;
un retrait ne fait jamais monter le score ; seules les trouvailles retenues comptent.
"""

from __future__ import annotations

import importlib
import random
from collections.abc import Sequence
from datetime import datetime, timedelta
from types import ModuleType

import pytest

from app.contracts_models import (
    CaptureMode,
    FindingCategory,
    FindingStatus,
    PersonaAttributeKind,
    RiskAssessment,
    RiskStatus,
)
from app.risk.tests.donnees_exposition import (
    AUTRE_USER,
    HORLOGE,
    USER,
    Entree,
    horloge,
    trouvaille,
)

GRAINE = 20261207
N_PROFILS = 60
EXTRAIT_SENSIBLE = "<USER_PERSON> au syndicat"  # écarté par FR-S61 (lexique-v1)
TOL_SOMME = 0.05


def charger_moteur() -> ModuleType:
    """Importe le moteur ; tant qu'il n'existe pas, le test ÉCHOUE (et n'erre pas)."""
    try:
        return importlib.import_module("app.risk.exposition")
    except ModuleNotFoundError as exc:
        pytest.fail(f"moteur absent : {exc.name} (Phase 2 de B5)")


# --- Générateur de profils fictifs -------------------------------------------------
def _entree(rng: random.Random, fid: str, *, retenue: bool = False) -> Entree:
    statut = (rng.choice([FindingStatus.confirmed, FindingStatus.to_review]) if retenue
              else rng.choice(list(FindingStatus)))
    p = rng.uniform(0.5, 1.0) if retenue else rng.uniform(0.0, 1.0)
    date = None if rng.random() < 0.2 else HORLOGE - timedelta(days=rng.randint(0, 3000))
    f = trouvaille(fid, rng.choice(list(FindingCategory)), rng.choice(list(CaptureMode)),
                   round(p, 3), statut)
    return Entree(f, publiee_le=date, indexee=rng.random() < 0.3)


def _persona(rng: random.Random, entrees: Sequence[Entree]
             ) -> dict[str, frozenset[PersonaAttributeKind]]:
    kinds = list(PersonaAttributeKind)
    return {e.finding.id: frozenset(rng.sample(kinds, rng.randint(0, 3))) for e in entrees}


def _profils() -> list[tuple[list[Entree], dict | None]]:
    rng = random.Random(GRAINE)
    profils = []
    for n in range(N_PROFILS):
        entrees = [_entree(rng, f"p{n}-f{i}") for i in range(rng.randint(0, 12))]
        persona = None if rng.random() < 0.2 else _persona(rng, entrees)
        profils.append((entrees, persona))
    return profils


PROFILS = _profils()


def evaluer(moteur: ModuleType, entrees: Sequence[Entree], persona=None, user: str = USER
            ) -> RiskAssessment:
    return moteur.evaluer_risque(
        user, [moteur.EntreeRisque(finding=e.finding, publiee_le=e.publiee_le,
                                   indexee=e.indexee) for e in entrees],
        types_persona=persona, horloge=horloge)


def _scores(ev: RiskAssessment) -> tuple[int, ...]:
    return (ev.global_score, *(s.score for s in ev.scenarios))


def _somme(ev: RiskAssessment) -> float:
    return sum(c.points for c in ev.contributions)


def _tolerance(ev: RiskAssessment) -> float:
    return TOL_SOMME + 0.01 * len(ev.contributions)


# --- Borné ----------------------------------------------------------------------
def test_scores_are_bounded_and_valid_contracts() -> None:
    moteur = charger_moteur()
    for entrees, persona in PROFILS:
        ev = evaluer(moteur, entrees, persona)
        assert 0 <= ev.global_score <= 99
        assert all(0 <= s.score <= ev.global_score for s in ev.scenarios)
        assert RiskAssessment.model_validate_json(ev.model_dump_json()) == ev


# --- Monotonie ------------------------------------------------------------------
def test_adding_a_retained_finding_never_lowers_any_score() -> None:
    moteur = charger_moteur()
    rng = random.Random(GRAINE + 1)
    for n, (entrees, persona) in enumerate(PROFILS):
        avant = evaluer(moteur, entrees, persona)
        ajout = _entree(rng, f"ajout-{n}", retenue=True)
        persona2 = None if persona is None else {**persona, ajout.finding.id: frozenset()}
        apres = evaluer(moteur, [*entrees, ajout], persona2)
        assert all(b >= a for a, b in zip(_scores(avant), _scores(apres), strict=True))


@pytest.mark.parametrize("champ", ["probabilite", "fraicheur", "indexation"])
def test_raising_one_factor_never_lowers_the_score(champ: str) -> None:
    moteur = charger_moteur()
    base = trouvaille("m1", FindingCategory.contact, CaptureMode.public_page, 0.6)
    faible = Entree(base, publiee_le=HORLOGE - timedelta(days=2000))
    if champ == "probabilite":
        fort = Entree(trouvaille("m1", FindingCategory.contact, CaptureMode.public_page, 0.9),
                      publiee_le=faible.publiee_le)
    elif champ == "fraicheur":
        fort = Entree(base, publiee_le=HORLOGE - timedelta(days=30))
    else:
        fort = Entree(base, publiee_le=faible.publiee_le, indexee=True)
    bas, haut = evaluer(moteur, [faible], {}), evaluer(moteur, [fort], {})
    assert _somme(haut) > _somme(bas)
    assert all(b >= a for a, b in zip(_scores(bas), _scores(haut), strict=True))


# --- Saturation -----------------------------------------------------------------
def test_saturation_is_concave() -> None:
    moteur = charger_moteur()
    sommes = []
    for k in range(1, 9):
        entrees = [Entree(trouvaille(f"s{i}", FindingCategory.contact,
                                     CaptureMode.public_page, 0.8),
                          publiee_le=HORLOGE - timedelta(days=10)) for i in range(k)]
        sommes.append(_somme(evaluer(moteur, entrees, {})))
    hausses = [b - a for a, b in zip(sommes, sommes[1:], strict=False)]
    assert all(h > 0 for h in hausses)
    assert all(b <= a + TOL_SOMME for a, b in zip(hausses, hausses[1:], strict=False))
    # Sous-additif : k trouvailles valent moins que k fois une seule.
    assert sommes[-1] < 8 * sommes[0]


def test_score_never_reaches_100() -> None:
    moteur = charger_moteur()
    entrees = [Entree(trouvaille(f"c{i}", cat, CaptureMode.search_api, 1.0),
                      publiee_le=HORLOGE - timedelta(days=1))
               for i, cat in enumerate([FindingCategory.identity,
                                        FindingCategory.leaked_password] * 25)]
    ev = evaluer(moteur, entrees, {})
    assert ev.global_score == 99
    assert all(c.risk <= 0.99 for c in ev.contributions)


# --- Ordre ----------------------------------------------------------------------
def test_result_does_not_depend_on_input_order() -> None:
    moteur = charger_moteur()
    rng = random.Random(GRAINE + 2)
    for entrees, persona in PROFILS:
        melangees = list(entrees)
        rng.shuffle(melangees)
        assert evaluer(moteur, melangees, persona) == evaluer(moteur, entrees, persona)


def test_same_input_gives_same_output() -> None:
    moteur = charger_moteur()
    entrees, persona = PROFILS[1]
    assert evaluer(moteur, entrees, persona) == evaluer(moteur, entrees, persona)


# --- Parts ----------------------------------------------------------------------
def test_points_sum_to_the_score() -> None:
    moteur = charger_moteur()
    for entrees, persona in PROFILS:
        ev = evaluer(moteur, entrees, persona)
        if not ev.contributions:
            continue
        assert abs(_somme(ev) - ev.global_score) <= 1
        for k, scenario in enumerate(ev.scenarios):
            part = sum(c.per_scenario[k].points for c in ev.contributions)
            assert abs(part - scenario.score) <= 1


# --- Gains ----------------------------------------------------------------------
def test_gain_equals_recomputed_difference() -> None:
    moteur = charger_moteur()
    for entrees, persona in PROFILS:
        avant = evaluer(moteur, entrees, persona)
        for action in avant.actions:
            apres = moteur.simuler_action(
                USER, [moteur.EntreeRisque(finding=e.finding, publiee_le=e.publiee_le,
                                           indexee=e.indexee) for e in entrees],
                action, types_persona=persona, horloge=horloge)
            ecart = _somme(avant) - _somme(apres)
            assert action.gain == pytest.approx(ecart, abs=_tolerance(avant))
            assert all(b <= a for a, b in zip(_scores(avant), _scores(apres), strict=True))


def test_removal_action_equals_evaluation_without_the_finding() -> None:
    moteur = charger_moteur()
    for entrees, persona in PROFILS:
        avant = evaluer(moteur, entrees, persona)
        for action in avant.actions:
            if action.code.value not in {"supprimer_compte", "demander_effacement"}:
                continue
            restantes = [e for e in entrees if e.finding.id not in action.finding_ids]
            sans = evaluer(moteur, restantes, persona)
            assert action.gain == pytest.approx(_somme(avant) - _somme(sans),
                                                abs=_tolerance(avant))


# --- FR-S61 -----------------------------------------------------------------------
def test_special_category_finding_has_no_effect() -> None:
    moteur = charger_moteur()
    for n, (entrees, persona) in enumerate(PROFILS):
        avant = evaluer(moteur, entrees, persona)
        sensible = Entree(trouvaille(f"sens-{n}", FindingCategory.identity,
                                     CaptureMode.search_api, 0.99, extrait=EXTRAIT_SENSIBLE),
                          publiee_le=HORLOGE)
        persona2 = (None if persona is None
                    else {**persona, sensible.finding.id: frozenset(PersonaAttributeKind)})
        apres = evaluer(moteur, [*entrees, sensible], persona2)
        assert apres.excluded_findings == avant.excluded_findings + 1
        assert apres.model_copy(update={"excluded_findings": avant.excluded_findings}) == avant


# --- Retrait ----------------------------------------------------------------------
def test_removing_a_finding_never_raises_any_score() -> None:
    moteur = charger_moteur()
    for entrees, persona in PROFILS:
        avant = evaluer(moteur, entrees, persona)
        for i in range(len(entrees)):
            apres = evaluer(moteur, entrees[:i] + entrees[i + 1:], persona)
            assert all(b <= a for a, b in zip(_scores(avant), _scores(apres), strict=True))


# --- Rétention (Q3) -----------------------------------------------------------------
@pytest.mark.parametrize("statut", [FindingStatus.new, FindingStatus.rejected,
                                    FindingStatus.archived, FindingStatus.removed])
def test_non_retained_status_never_enters(statut: FindingStatus) -> None:
    moteur = charger_moteur()
    f = trouvaille("x1", FindingCategory.leaked_password, CaptureMode.search_api, 0.99, statut)
    ev = evaluer(moteur, [Entree(f, publiee_le=HORLOGE)], {})
    assert ev.status == RiskStatus.vide
    assert ev.global_score == 0 and ev.excluded_findings == 0


def test_er_below_half_never_enters_and_half_does() -> None:
    moteur = charger_moteur()
    def un(p: float) -> RiskAssessment:
        f = trouvaille("x1", FindingCategory.identity, CaptureMode.search_api, p,
                       FindingStatus.to_review)
        return evaluer(moteur, [Entree(f, publiee_le=HORLOGE)], {})

    assert un(0.499).status == RiskStatus.vide
    assert [c.er_status.value for c in un(0.5).contributions] == ["to_review"]


def test_without_persona_status_is_partial() -> None:
    moteur = charger_moteur()
    f = trouvaille("x1", FindingCategory.photo, CaptureMode.public_page, 0.8)
    ev = evaluer(moteur, [Entree(f, publiee_le=HORLOGE)], None)
    assert ev.status == RiskStatus.partiel and ev.flags.sans_persona


# --- Refus ------------------------------------------------------------------------
def test_finding_of_another_user_is_refused() -> None:
    moteur = charger_moteur()
    f = trouvaille("x1", FindingCategory.photo, CaptureMode.public_page, 0.8, user=AUTRE_USER)
    with pytest.raises(ValueError):
        evaluer(moteur, [Entree(f, publiee_le=HORLOGE)], {})


def test_naive_publication_date_is_refused() -> None:
    moteur = charger_moteur()
    f = trouvaille("x1", FindingCategory.photo, CaptureMode.public_page, 0.8)
    with pytest.raises(ValueError):
        evaluer(moteur, [Entree(f, publiee_le=datetime(2026, 1, 1))], {})
