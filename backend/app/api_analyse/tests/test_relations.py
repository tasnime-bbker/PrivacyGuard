"""Relations visibles : les tiers sont COMPTÉS, jamais nommés.

À la fin de l'analyse, chaque personne tierce (auteur d'un commentaire LinkedIn sous
une publication de l'utilisateur, ou nom caché sous un jeton `<OTHER_…>`) reçoit une clé
opaque, propre à l'analyse ; aucun nom ne sort. Les noms de l'utilisateur sont exclus.
Données INVENTÉES uniquement (domaines .example / .test).
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.contracts_models import IdentifierKind, VerifiedIdentifier

from ..origines import relations_visibles, surfaces_tiers
from .conftest import EMAIL, NOM, USER
from .test_routes import SESSION, _lancer, contexte  # noqa: F401 - fixture

QUAND = datetime(2026, 12, 1, tzinfo=UTC)
IDS = [VerifiedIdentifier(user_id=USER, kind=IdentifierKind.name, value=NOM, verified_at=QUAND,
                          method="test")]
TIERS = ("Karim Exemple", "Ada Fictive", "Bob Inventé")


def _commentaire(auteur: str | None, post: str = "p1") -> dict:
    return {"commenter_name": auteur, "comment_text": "Bravo !", "comment_date": "2026-11-02",
            "post_url": f"https://reseau-pro.example/posts/{post}",
            "comment_url": "https://reseau-pro.example/c"}


INSTANTANE = {"agent_runs": [{"platform": "LinkedIn", "linkedin_post_comments": [
    _commentaire("Karim Exemple"), _commentaire("karim  exemple", "p2"), _commentaire("Karim Exemple", "p3"),
    _commentaire("Ada Fictive"), _commentaire(NOM), _commentaire(None), _commentaire("  "),
]}]}


def test_surfaces_tiers_comme_le_navigateur() -> None:
    assert surfaces_tiers("Merci <OTHER_PERSON_1> et <USER_PERSON> !",
                          f"Merci  Karim Exemple\net {NOM} !") == ["Karim Exemple"]
    assert surfaces_tiers("Texte <OTHER_PERSON_1> différent", "Rien à voir") is None
    assert surfaces_tiers("Photo avec <OTHER_PERSON_1>, <OTHER_PERSON_2> et <USER_PERSON> au club…",
                          f"Photo avec Ada Fictive, Bob Inventé et {NOM} au club du quartier"
                          ) == ["Ada Fictive", "Bob Inventé"]


def test_commentaires_linkedin_comptes_sans_nom() -> None:
    relations = relations_visibles(INSTANTANE, [], IDS, sel=b"s" * 16)
    assert {r["contexte"] for r in relations} == {"commentaires"}
    assert {r["plateforme"] for r in relations} == {"LinkedIn"}
    cles = [r["personne"] for r in relations]
    assert len(cles) == 4                      # l'utilisateur et les auteurs vides exclus
    assert len(set(cles)) == 2                 # casse et espaces ignorés
    texte = repr(relations).casefold()
    assert all(n.casefold() not in texte for n in (*TIERS, NOM))


def test_cles_propres_a_chaque_analyse() -> None:
    a = relations_visibles(INSTANTANE, [], IDS, sel=b"a" * 16)
    b = relations_visibles(INSTANTANE, [], IDS, sel=b"b" * 16)
    assert {r["personne"] for r in a}.isdisjoint({r["personne"] for r in b})


def test_route_origines_rend_les_relations_sans_nom(contexte) -> None:  # noqa: F811
    client, _, sessions = contexte
    sessions.instantanes[SESSION]["agent_runs"][0]["linkedin_post_comments"] = [
        _commentaire("Karim Exemple"), _commentaire("Karim Exemple", "p2")]
    _lancer(client)
    corps = client.get(f"/api/analyse/{SESSION}/origines").json()
    relations = corps["relations"]
    assert [r["contexte"] for r in relations] == ["commentaires", "commentaires"]
    assert len({r["personne"] for r in relations}) == 1
    assert "karim" not in repr(relations).casefold()
    assert EMAIL not in repr(relations)
