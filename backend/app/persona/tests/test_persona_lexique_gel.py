"""Gel de lexique-v1 (B4 Phase 2) : lexique, exceptions et domaines bloqués.

Ce test ÉCHOUE si l'un des trois change. Ne pas mettre à jour l'empreinte : créer une
nouvelle version (`lexique-v2`), l'annoncer, et la mesurer sur de nouveaux jeux. Les
jeux persona_redteam_v1 et persona_benin_v1 ont été écrits contre lexique-v1.
"""

from __future__ import annotations

from app.persona.categories_particulieres import LEXIQUE_VERSION, empreinte_lexique

EMPREINTE_LEXIQUE_V1 = "04a339dd4829391603d135a56daa6286d836a5339947dee5164bff1fcb6b3907"


def test_lexicon_version_is_v1() -> None:
    assert LEXIQUE_VERSION == "lexique-v1"


def test_lexicon_v1_is_frozen() -> None:
    assert empreinte_lexique() == EMPREINTE_LEXIQUE_V1, (
        "lexique, exceptions ou domaines bloqués modifiés : créer lexique-v2, "
        "ne pas changer l'empreinte de lexique-v1")


def test_fingerprint_is_deterministic() -> None:
    assert empreinte_lexique() == empreinte_lexique()
