"""Gabarits de simulation (FR-P04) : un fichier JSON par langue, version et empreinte figées.

8 types × 5 niveaux × FR/EN. Le niveau 1 n'a aucun jeton ; chaque indice est un
extrait exact du texte ; aucun lien, aucun champ de saisie, aucune marque réelle,
aucune catégorie particulière (détecteur FR-S61 de B4).
"""

from __future__ import annotations

import json
import re
import shutil
from collections import Counter
from pathlib import Path
from string import Template

import pytest

from app.persona.categories_particulieres import detecter_texte

from .outils import JETONS_PERSONA, LANGUES, NIVEAUX, TYPES, charger

# Empreintes GELÉES à la création des fichiers (Phase 1b), comme le barème B5 :
# ne jamais les mettre à jour pour faire passer un test. Une nouvelle version des
# gabarits porte un nouveau nom de version et de nouvelles empreintes.
EMPREINTES_ATTENDUES = {
    "fr": "dcae40b216568f0fd02e9593d2b37dcc35f62c9871084bc6522515f5c706595e",
    "en": "95fb390c2a270d45fa29e88f5035504547ea3430c0783a7a4863aff5f8289f1c",
}
CHAMPS_INDICE = {"subject", "body", "sender_display", "sender_domain"}
JETON = re.compile(r"<[A-Za-z]+_[A-Za-z]+(?:_[A-Za-z0-9]+)?>")
URL = re.compile(r"(?i)\b(?:https?|ftp)://|\bwww\.")
SAISIE = re.compile(r"(?i)<\s*(?:form|input|textarea|select|button)\b|mailto:")


def module():
    return charger("app.simulation_engine.gabarits")


def _rendu(texte: str, organisme) -> str:
    return Template(texte).substitute(organisme=organisme.nom)


def _niveaux(g):
    for t in TYPES:
        for d in NIVEAUX:
            yield t, d, g.niveau(t, d)


# --- Fichiers, version, empreinte ------------------------------------------------------
def test_one_data_file_per_language() -> None:
    m = module()
    assert m.LANGUES == LANGUES
    dossier = Path(m.__file__).parent / "gabarits"
    assert sorted(p.name for p in dossier.glob("*.json")) == [
        "simulation_en.json", "simulation_fr.json"]


@pytest.mark.parametrize("lang", LANGUES)
def test_version_and_frozen_fingerprint(lang: str) -> None:
    m = module()
    g = m.charger_gabarits(lang)
    assert g.version == m.VERSION_GABARITS == "simulation-v1" and g.lang == lang
    assert m.empreinte_gabarits(lang) == m.EMPREINTES_GABARITS[lang] == (
        EMPREINTES_ATTENDUES[lang]), "gabarits modifiés : ne pas changer l'empreinte de v1"


def test_fingerprint_detects_any_change(tmp_path: Path) -> None:
    m = module()
    source = Path(m.__file__).parent / "gabarits" / "simulation_fr.json"
    copie = tmp_path / "simulation_fr.json"
    shutil.copy(source, copie)
    assert m.empreinte_gabarits("fr", chemin=copie) == m.empreinte_gabarits("fr")
    donnees = json.loads(copie.read_text(encoding="utf-8"))
    donnees["bandeau"] += " "
    copie.write_text(json.dumps(donnees, ensure_ascii=False), encoding="utf-8")
    assert m.empreinte_gabarits("fr", chemin=copie) != m.empreinte_gabarits("fr")


def test_fingerprint_ignores_line_endings(tmp_path: Path) -> None:
    m = module()
    source = Path(m.__file__).parent / "gabarits" / "simulation_en.json"
    copie = tmp_path / "simulation_en.json"
    copie.write_bytes(source.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert m.empreinte_gabarits("en", chemin=copie) == m.empreinte_gabarits("en")


def test_unknown_language_or_level_refused() -> None:
    m = module()
    with pytest.raises(ValueError):
        m.charger_gabarits("ar")
    g = m.charger_gabarits("fr")
    for t, d in (("colis", 0), ("colis", 6), ("harcelement", 1)):
        with pytest.raises((KeyError, ValueError)):
            g.niveau(t, d)


# --- Couverture : 8 types × 5 niveaux × 2 langues ---------------------------------------------
@pytest.mark.parametrize("lang", LANGUES)
def test_every_type_and_level_present(lang: str) -> None:
    g = module().charger_gabarits(lang)
    for _t, _d, n in _niveaux(g):
        assert n.objet.strip() and n.corps.strip() and n.indices


def test_eight_fictitious_organisations_identical_in_both_languages() -> None:
    m = module()
    fr, en = m.charger_gabarits("fr"), m.charger_gabarits("en")
    assert set(fr.organismes) == set(TYPES) and fr.organismes == en.organismes
    noms = [o.nom for o in fr.organismes.values()]
    domaines = [o.domaine for o in fr.organismes.values()]
    assert len(set(noms)) == len(set(domaines)) == 8
    assert all(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*\.test", d) for d in domaines)


@pytest.mark.parametrize("lang", LANGUES)
def test_banner_is_visible_and_fixed(lang: str) -> None:
    g = module().charger_gabarits(lang)
    assert "SIMULATION" in g.bandeau and "PrivacyGuard" in g.bandeau
    assert "\n" not in g.bandeau and not JETON.search(g.bandeau)


# --- Jetons ----------------------------------------------------------------------------
@pytest.mark.parametrize("lang", LANGUES)
def test_tokens_level_one_none_level_five_some(lang: str) -> None:
    g = module().charger_gabarits(lang)
    for t, d, n in _niveaux(g):
        jetons = set(JETON.findall(n.objet + n.corps))
        assert jetons <= set(JETONS_PERSONA), (t, d, jetons)
        assert g.jetons_requis(t, d) == frozenset(jetons)
        if d == 1:
            assert not jetons, (t, "niveau 1 sans jeton")
        if d == 5:
            assert jetons, (t, "niveau 5 personnalisé")


def test_same_tokens_and_clues_in_both_languages() -> None:
    m = module()
    fr, en = m.charger_gabarits("fr"), m.charger_gabarits("en")
    for t in TYPES:
        for d in NIVEAUX:
            assert fr.jetons_requis(t, d) == en.jetons_requis(t, d), (t, d)
            assert Counter(i.code for i in fr.niveau(t, d).indices) == Counter(
                i.code for i in en.niveau(t, d).indices), (t, d)


# --- Indices ----------------------------------------------------------------------------
@pytest.mark.parametrize("lang", LANGUES)
def test_every_clue_is_an_exact_extract_of_its_field(lang: str) -> None:
    g = module().charger_gabarits(lang)
    ClueCode = charger("app.contracts_models.simulation").ClueCode  # noqa: N806
    for t, d, n in _niveaux(g):
        org = g.organismes[t]
        champs = {"subject": _rendu(n.objet, org), "body": _rendu(n.corps, org),
                  "sender_display": org.nom, "sender_domain": org.domaine}
        for i in n.indices:
            assert i.champ in CHAMPS_INDICE and ClueCode(i.code)
            assert i.texte and i.texte in champs[i.champ], (t, d, i.code)


@pytest.mark.parametrize("lang", LANGUES)
def test_fewer_clues_as_difficulty_rises(lang: str) -> None:
    g = module().charger_gabarits(lang)
    for t in TYPES:
        nombres = [len(g.niveau(t, d).indices) for d in NIVEAUX]
        assert nombres == sorted(nombres, reverse=True) and nombres[-1] >= 1, (t, nombres)
        assert nombres[0] > nombres[-1], (t, nombres)


# --- Contenu sûr --------------------------------------------------------------------------
@pytest.mark.parametrize("lang", LANGUES)
def test_texts_have_one_training_link_no_url_no_input(lang: str) -> None:
    g = module().charger_gabarits(lang)
    for t, d, n in _niveaux(g):
        org = g.organismes[t]
        objet, corps = _rendu(n.objet, org), _rendu(n.corps, org)   # seul $organisme
        assert corps.count("{lien_entrainement}") == 1, (t, d)
        assert "{lien_entrainement}" not in objet
        for texte in (objet, corps):
            assert not URL.search(texte) and not SAISIE.search(texte), (t, d)
            assert not re.search(r"\{(?!lien_entrainement\})", texte), (t, d)


@pytest.mark.parametrize("lang", LANGUES)
def test_texts_trigger_no_real_brand_and_no_special_category(lang: str) -> None:
    marques = charger("app.simulation_engine.marques")
    g = module().charger_gabarits(lang)
    assert not marques.controler_texte(g.bandeau)
    for t, d, n in _niveaux(g):
        org = g.organismes[t]
        for texte in (_rendu(n.objet, org), _rendu(n.corps, org)):
            assert marques.controler_texte(texte) == [], (t, d)
            assert detecter_texte(texte) is None, (t, d)
