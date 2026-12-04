"""Garantie de non-fuite : chaque sortie de mask() passe le validateur du contrat.

On construit un MaskedDocument à partir de chaque masquage des 220 captures. Le
validateur anti-fuite de contracts_models refuse tout e-mail ou téléphone en
clair ; s'il refuse, c'est qu'une donnée a fuité. Les e-mails et téléphones sont
couverts par la couche 1 (déterministe), donc GLiNER n'est pas requis ici.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.contracts_models import MaskedDocument
from app.masking import mask


def test_every_masked_capture_builds_a_masked_document(captures, user_identifiers) -> None:
    failures = []
    for capture, _ in captures:
        masked, mapping = mask(
            capture["raw_text"], user_identifiers, lang=capture["lang"], use_gliner=False
        )
        try:
            MaskedDocument(
                text=masked,
                tokens=sorted(mapping),
                source_capture_id=capture["id"],
                lang=capture["lang"],
            )
        except ValidationError as exc:  # pragma: no cover - chemin d'échec
            failures.append((capture["id"], str(exc).splitlines()[0]))
    assert not failures, f"fuite détectée sur {len(failures)} capture(s) : {failures[:5]}"


def test_masked_document_rejects_a_cleartext_leak() -> None:
    # Contrôle du garde lui-même : un e-mail en clair doit être refusé.
    with pytest.raises(ValidationError):
        MaskedDocument(
            text="Contact : vrai.nom@example.com",
            tokens=[],
            source_capture_id="cap_test",
            lang="fr",
        )
