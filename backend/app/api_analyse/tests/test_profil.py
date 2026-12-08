"""Identifiants de l'utilisateur tirés de sa session de collecte (données inventées)."""

from __future__ import annotations

from app.contracts_models import IdentifierKind

from ..profil import identifiants_session, profil_entite
from .conftest import EMAIL, NOM, PSEUDO, QUAND, USER


def _paires(ids):
    return {(i.kind, i.value) for i in ids}


def test_identite_saisie_et_pseudo_des_comptes_confirmes(identite, candidats) -> None:
    ids = identifiants_session(identite, candidats, user_id=USER, verifie_le=QUAND)
    assert _paires(ids) == {
        (IdentifierKind.name, NOM),
        (IdentifierKind.email, EMAIL),
        (IdentifierKind.handle, PSEUDO),
    }
    assert all(i.user_id == USER and i.verified_at == QUAND for i in ids)


def test_doublons_ecartes_sans_tenir_compte_de_la_casse(identite) -> None:
    candidats = [
        {"platform": "LinkedIn", "profile": f"https://reseau-pro.example/in/{PSEUDO}",
         "display_name": NOM.upper()},
        {"platform": "Instagram", "profile": f"https://photos.example/{PSEUDO}/",
         "display_name": NOM},
    ]
    ids = identifiants_session(identite, candidats, user_id=USER, verifie_le=QUAND)
    assert [i.kind for i in ids].count(IdentifierKind.name) == 1
    assert [i.kind for i in ids].count(IdentifierKind.handle) == 1


def test_telephone_saisi_et_champs_vides_ignores() -> None:
    identite = {"name": NOM, "email": EMAIL, "phone": "+216 20 000 999"}
    candidats = [{"platform": "Other", "profile": "https://exemple.test/", "display_name": " "},
                 {"platform": "Other"}, "pas un dictionnaire"]
    ids = identifiants_session(identite, candidats, user_id=USER, verifie_le=QUAND)
    assert (IdentifierKind.phone, "+216 20 000 999") in _paires(ids)
    assert len(ids) == 3


def test_segments_generiques_d_url_ne_sont_pas_des_pseudos(identite) -> None:
    candidats = [{"platform": "Facebook", "profile": "https://social.example/profile.php"},
                 {"platform": "LinkedIn", "profile": "https://reseau-pro.example/in/"}]
    ids = identifiants_session(identite, candidats, user_id=USER, verifie_le=QUAND)
    assert IdentifierKind.handle not in {i.kind for i in ids}


def test_methode_indique_l_origine(identite, candidats) -> None:
    ids = identifiants_session(identite, candidats, user_id=USER, verifie_le=QUAND)
    methodes = {i.kind: i.method for i in ids}
    assert methodes[IdentifierKind.email] == "saisie_utilisateur"
    assert methodes[IdentifierKind.handle] == "compte_confirme"


def test_profil_entite_reprend_les_valeurs(identifiants) -> None:
    profil = profil_entite(identifiants)
    assert profil.user_id == USER
    assert EMAIL in profil.emails
    assert PSEUDO in profil.handles
    assert NOM in profil.names
