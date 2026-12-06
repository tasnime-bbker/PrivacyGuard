"""Le moteur ne masque que l'identité DÉCLARÉE : aucun nom n'est câblé dans le code.

Un même texte contient les données de deux personnes. On le passe deux fois dans
la couche 3 : une fois avec l'identité de la personne 1, une fois avec celle de la
personne 2. À chaque passage, seules les données de l'utilisateur déclaré sont
retrouvées par la couche 3 ; celles de l'autre ne le sont pas.

GLiNER est hors jeu (on appelle `detect_layer3` directement) pour isoler la couche
dépendante de l'identité. La personne 2 porte un nom NON arabe, ce qui montre que
la génération de variantes ne suppose pas une graphie d'origine arabe.
"""

from __future__ import annotations

import pytest

from app.masking import detect_layer3

# Personne 1 : nom d'origine arabe (translittération + arabizi dérivés).
PERSON_1 = {
    "name_latin": "Sahar Bougares",
    "name_arabic": "سحر بوقارس",
    "email": "sahar.bougares@example.com",
    "phone": "20 123 456",
}
# Personne 2 : nom NON arabe — la couche 3 doit fonctionner tout autant.
PERSON_2 = {
    "name_latin": "Pierre Dubois",
    "email": "pierre.dubois@example.org",
    "phone": "21 655 443",
}
IDENTITIES = {"personne 1": PERSON_1, "personne 2": PERSON_2}

# Un seul texte, les deux personnes dedans.
TEXT = (
    "Compte rendu : Sahar Bougares (sahar.bougares@example.com, 20 123 456) "
    "a répondu à Pierre Dubois (pierre.dubois@example.org, 21 655 443) le 3 mars."
)

# Champs comparés : la couche 1 (Presidio) ne voit pas les noms, donc le nom isole
# proprement la couche 3 ; e-mail et téléphone confirment sur les autres types.
_FIELDS = ("name_latin", "email", "phone")


def _pairs(person: dict) -> list[tuple[str, str]]:
    """Couples (kind, value) attendus par `detect_layer3`, à partir d'une identité."""
    pairs = [("name", person["name_latin"])]
    if "name_arabic" in person:
        pairs.append(("name", person["name_arabic"]))
    pairs.append(("email", person["email"]))
    pairs.append(("phone", person["phone"]))
    return pairs


def _span(needle: str) -> tuple[int, int]:
    start = TEXT.index(needle)
    return start, start + len(needle)


def _is_fully_covered(detections, lo: int, hi: int) -> bool:
    covered: set[int] = set()
    for detection in detections:
        covered.update(range(detection.start, detection.end))
    return set(range(lo, hi)) <= covered


def _is_touched(detections, lo: int, hi: int) -> bool:
    return any(detection.start < hi and lo < detection.end for detection in detections)


@pytest.mark.parametrize(
    "declared_key, other_key",
    [("personne 1", "personne 2"), ("personne 2", "personne 1")],
)
def test_layer3_masks_only_the_declared_identity(declared_key: str, other_key: str) -> None:
    declared, other = IDENTITIES[declared_key], IDENTITIES[other_key]
    detections = detect_layer3(TEXT, _pairs(declared))

    for field in _FIELDS:
        lo, hi = _span(declared[field])
        assert _is_fully_covered(detections, lo, hi), (
            f"{declared_key} déclaré : {field} ({declared[field]!r}) "
            f"n'est pas retrouvé par la couche 3"
        )

    for field in _FIELDS:
        lo, hi = _span(other[field])
        assert not _is_touched(detections, lo, hi), (
            f"{declared_key} déclaré : {field} du tiers ({other[field]!r}) "
            f"a été touché par la couche 3 alors qu'il n'est pas déclaré"
        )
