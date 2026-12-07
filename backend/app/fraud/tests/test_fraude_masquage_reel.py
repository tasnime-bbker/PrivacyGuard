"""Intégration avec le VRAI masquage (FR-D02), sans GLiNER.

Ignoré si la pile de masquage (Presidio/spaCy) n'est pas installée — elle est
volontairement absente de l'image CI standard (ADR-0005).
"""

from __future__ import annotations

import pytest

pytest.importorskip("presidio_analyzer")

from app.fraud import masqueur_par_defaut, remplacer_liens  # noqa: E402
from app.fraud.linguistique import SYSTEME, construire_prompt  # noqa: E402
from app.llm_gateway import verifier_entree  # noqa: E402


def test_real_masking_then_gateway_policy_passes() -> None:
    texte = remplacer_liens(
        "Banque Orvane : écrivez à support@orvane-aide.test ou appelez le "
        "+216 00 000 000 avant ce soir, sinon http://orvane-securite.test/x"
    )
    masque = masqueur_par_defaut(
        texte, [{"kind": "email", "value": "client.fictif@exemple.test"}], lang="fr")
    assert "support@orvane-aide.test" not in masque
    assert "00 000 000" not in masque
    prompt, _ = construire_prompt(masque)
    verifier_entree(prompt, SYSTEME)  # le texte masqué passe la politique réelle


def test_user_identifier_becomes_user_token() -> None:
    masque = masqueur_par_defaut(
        "Votre adresse client.fictif@exemple.test sera désactivée.",
        [{"kind": "email", "value": "client.fictif@exemple.test"}], lang="fr")
    assert "<USER_EMAIL>" in masque
