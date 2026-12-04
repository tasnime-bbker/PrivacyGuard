"""mask() / unmask() : réversibilité, jetons, reproductibilité, table en mémoire.

Ces tests n'utilisent pas GLiNER : la réversibilité et la non-persistance de la
table ne dépendent pas de la couche neuronale, et on garde les tests rapides et
déterministes.
"""

from __future__ import annotations

import logging

from app.masking import mask, unmask


def test_roundtrip_on_all_captures(captures, user_identifiers) -> None:
    # mask puis unmask restitue le texte d'origine à l'identique, sur les 220 captures.
    for capture, _ in captures:
        text = capture["raw_text"]
        masked, mapping = mask(text, user_identifiers, lang=capture["lang"], use_gliner=False)
        assert unmask(masked, mapping) == text, f"round-trip cassé sur {capture['id']}"


def test_token_scheme_user_vs_other(user_identifiers) -> None:
    text = (
        "Sahar Bougares, 20 123 456, sahar.bougares@example.com ; "
        "un homonyme joignable au 21 655 443."
    )
    masked, mapping = mask(text, user_identifiers, lang="fr", use_gliner=False)
    # Données de l'utilisateur : jetons <USER_...> (sans indice pour le premier).
    assert "<USER_PERSON>" in masked
    assert "<USER_PHONE>" in masked
    assert "<USER_EMAIL>" in masked
    # Donnée d'un tiers (téléphone différent) : jeton <OTHER_..._1>.
    assert "<OTHER_PHONE_1>" in masked
    # La table restitue bien les valeurs d'origine.
    assert unmask(masked, mapping) == text


def test_token_numbering_follows_appearance(user_identifiers) -> None:
    # Deux tiers distincts du même type : numérotés 1 puis 2 dans l'ordre d'apparition.
    text = "Autres numéros : 21 655 443 puis 24 550 022."
    masked, _ = mask(text, user_identifiers, lang="fr", use_gliner=False)
    assert masked.index("<OTHER_PHONE_1>") < masked.index("<OTHER_PHONE_2>")


def test_reproducible(user_identifiers) -> None:
    text = "Sahar Bougares, 20 123 456, et un autre au 21 655 443."
    first = mask(text, user_identifiers, lang="fr", use_gliner=False)
    second = mask(text, user_identifiers, lang="fr", use_gliner=False)
    assert first == second


def test_mapping_stays_in_memory(tmp_path, monkeypatch, caplog, user_identifiers) -> None:
    # La table de correspondance ne doit apparaître ni sur le disque, ni dans les
    # journaux, ni dans le texte masqué.
    monkeypatch.chdir(tmp_path)
    caplog.set_level(logging.DEBUG)
    text = "Sahar Bougares, 20 123 456, sahar.bougares@example.com."
    masked, mapping = mask(text, user_identifiers, lang="fr", use_gliner=False)

    assert mapping  # non vide
    assert list(tmp_path.iterdir()) == []  # aucun fichier écrit
    log_text = caplog.text
    for value in mapping.values():
        assert value not in log_text, "une valeur réelle a fuité dans les journaux"
        assert value not in masked, "une valeur réelle est restée dans le texte masqué"
