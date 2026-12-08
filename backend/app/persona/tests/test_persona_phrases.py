"""Phrases figées affichées à l'utilisateur : espacement correct.

Deux gardes :
1. les phrases rendues (scénarios persona, explications et recommandations de
   `app.fraud`) : pas de double espace, une espace après chaque virgule, pas
   d'espace en tête ou en fin ;
2. la CAUSE habituelle du défaut : deux littéraux de chaîne juxtaposés (concaténation
   implicite) dont la jonction colle deux mots (« que" "vous » -> « quevous »).
"""

from __future__ import annotations

import io
import re
import tokenize
from pathlib import Path

import pytest

from app.fraud import EXPLICATIONS
from app.fraud.recommandations import PHRASES
from app.persona import PHRASES_SCENARIOS

APP = Path(__file__).resolve().parents[2]
VIRGULE_COLLEE = re.compile(r",(?=\S)(?<!\d,(?=\d))")

PHRASES_FIGEES = {
    **{f"persona.{k.value}": v for k, v in PHRASES_SCENARIOS.items()},
    **{f"fraud.explication.{k.value}": v for k, v in EXPLICATIONS.items()},
    **{f"fraud.recommandation.{k.value}": v for k, v in PHRASES.items()},
}


@pytest.mark.parametrize("cle", sorted(PHRASES_FIGEES))
def test_fixed_phrase_spacing(cle: str) -> None:
    phrase = PHRASES_FIGEES[cle]
    assert "  " not in phrase
    assert phrase == phrase.strip()
    assert not VIRGULE_COLLEE.search(phrase), "espace manquante après une virgule"


def test_comma_rule_itself() -> None:
    assert VIRGULE_COLLEE.search("ville,établissement")
    assert not VIRGULE_COLLEE.search("ville, établissement")
    assert not VIRGULE_COLLEE.search("score de 0,5")


def _jonctions_collees(source: str) -> list[int]:
    """Lignes où deux littéraux juxtaposés collent une lettre à une lettre."""
    lignes: list[int] = []
    precedent: tokenize.TokenInfo | None = None
    ignores = {tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT, tokenize.INDENT,
               tokenize.DEDENT}
    for jeton in tokenize.generate_tokens(io.StringIO(source).readline):
        if jeton.type in ignores:
            continue
        if (jeton.type == tokenize.STRING and precedent is not None
                and precedent.type == tokenize.STRING):
            fin = _contenu(precedent.string)
            debut = _contenu(jeton.string)
            if fin and debut and fin[-1].isalpha() and debut[0].isalpha():
                lignes.append(jeton.start[0])
        precedent = jeton
    return lignes


def _contenu(litteral: str) -> str:
    corps = litteral.lstrip("rRbBuUfF")
    guillemet = corps[:3] if corps[:3] in ('"""', "'''") else corps[:1]
    return corps[len(guillemet):-len(guillemet)]


def test_glued_join_detector_itself() -> None:
    assert _jonctions_collees('x = ("que"\n     "vous")\n') == [2]
    assert _jonctions_collees('x = ("que "\n     "vous")\n') == []
    assert _jonctions_collees('x = ("a,"\n     "b")\n') == []


@pytest.mark.parametrize("paquet", ["persona", "fraud"])
def test_no_glued_string_join_in_sources(paquet: str) -> None:
    fautes = {}
    for fichier in sorted((APP / paquet).glob("*.py")):
        lignes = _jonctions_collees(fichier.read_text(encoding="utf-8"))
        if lignes:
            fautes[fichier.name] = lignes
    assert fautes == {}
