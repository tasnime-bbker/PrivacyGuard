"""L'ER lit du texte en clair : vérifier qu'aucune PII n'en sort.

Sur le modèle de `test_mapping_stays_in_memory` (masking) : aucune valeur en clair ne
doit apparaître dans les journaux, ni dans les explications rendues à l'interface, ni
dans les clés de `signals` ; et la résolution n'écrit aucun fichier.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import logging

from app.er import resoudre_entite


def test_aucune_pii_en_clair_dans_journaux_ni_explications(
    profil_cible, faire_capture, caplog, tmp_path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    caplog.set_level(logging.DEBUG)

    # Valeurs en clair qui ne doivent JAMAIS fuiter (e-mail, téléphone sous ses deux
    # formes, pseudo, adresse).
    secrets = [
        "sahar.bougares@example.com",
        "20 123 456",
        "20123456",
        "sahar_fst",
        "12 rue de Carthage",
    ]
    raw = (
        "Fiche : Sahar Bougares, sahar.bougares@example.com, 20 123 456, "
        "@sahar_fst, 12 rue de Carthage, Tunis."
    )
    cap = faire_capture(raw)

    resultat = resoudre_entite(cap, profil_cible)

    # (1) journaux
    journal = caplog.text
    for secret in secrets:
        assert secret not in journal, f"valeur en clair fuitée dans les journaux : {secret!r}"

    # (2) explications destinées à l'interface
    for contribution in resultat.contributions:
        for secret in secrets:
            assert secret not in contribution.explication

    # (3) clés de signals = noms de critères, jamais des valeurs
    for cle in resultat.er.signals:
        for secret in secrets:
            assert secret not in cle

    # (4) aucun fichier écrit pendant la résolution
    assert list(tmp_path.iterdir()) == []
