"""Pseudonymes contenant une variante connue de l'utilisateur (couche 3).

Un pseudo comme « sahar_bz » ou « sbougares » contient le prénom ou le nom de
l'utilisateur, mais la recherche par frontière de mot de la couche 3 le ratait :
le nom est collé à d'autres caractères, sans frontière. La règle corrigée masque
le JETON ENTIER, car un pseudo tout entier est identifiant (et non du sur-masquage).

Tests sans GLiNER : la correction est déterministe et relève de la couche 3.
"""

from __future__ import annotations

import pytest

from app.masking import masked_spans

# Les quatre pseudos relevés dans la liste d'échecs du rapport de rappel.
PSEUDO_CASES = ["sahar_bz", "sbougares", "sahar.b.sfax", "sahar93"]


def _masked_positions(text: str, identifiers) -> set[int]:
    """Ensemble des indices de caractères couverts par un empan masqué."""
    covered: set[int] = set()
    for span in masked_spans(text, identifiers, lang="fr", use_gliner=False):
        covered.update(range(span.start, span.end))
    return covered


@pytest.mark.parametrize("pseudo", PSEUDO_CASES)
def test_pseudo_with_user_variant_is_fully_masked(user_identifiers, pseudo: str) -> None:
    text = f"Signalé par {pseudo} sur le forum."
    start = text.index(pseudo)
    positions = set(range(start, start + len(pseudo)))
    covered = _masked_positions(text, user_identifiers)
    # Le pseudo doit être masqué ENTIÈREMENT (aucun caractère ne doit fuir).
    leaking = positions - covered
    assert not leaking, f"caractères non masqués dans {pseudo!r} : {sorted(leaking)}"


def test_plain_first_name_is_not_turned_into_a_handle(user_identifiers) -> None:
    # Le prénom seul reste un nom : la règle pseudo ne doit pas transformer en
    # pseudonyme un simple mot (pas de chiffre, pas de séparateur, pas de collage).
    text = "Sahara est un désert, pas un pseudo."
    covered = _masked_positions(text, user_identifiers)
    start = text.index("Sahara")
    assert not set(range(start, start + len("Sahara"))) & covered
