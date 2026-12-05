"""Tests du barème d'ER — profils et captures synthétiques, AUCUN modèle appelé.

Couvre : identifiant unique seul -> « à revoir » ; corroboration -> « confirmé » ;
nom seul -> rejeté (test pivot) ; homonyme rejeté ; téléphone multi-formats ; pseudo
non confondu avec une partie locale d'e-mail ; liste des contributions ; déterminisme.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import pytest

from app.er import DecisionEr, resoudre_entite

_CRITERES = {
    "email_exact", "phone_exact", "address_exact", "handle_exact",
    "employer_exact", "school_exact", "city_exact", "name_present",
}


def test_email_seul_place_en_a_revoir(profil_cible, faire_capture) -> None:
    # Un identifiant unique seul est fort, mais ne confirme pas une action irréversible.
    cap = faire_capture("Contact : sahar.bougares@example.com")
    resultat = resoudre_entite(cap, profil_cible)
    assert resultat.er.signals.get("email_exact") == 0.80
    assert resultat.er.probability == 0.80
    assert resultat.decision is DecisionEr.a_revoir


def test_email_plus_etablissement_confirme(profil_cible, faire_capture) -> None:
    # L'exemple du cahier des charges : e-mail exact + établissement déclaré.
    cap = faire_capture("sahar.bougares@example.com — Faculté des Sciences de Tunis")
    resultat = resoudre_entite(cap, profil_cible)
    assert resultat.er.signals.get("email_exact") == 0.80
    assert resultat.er.signals.get("school_exact") == 0.25
    assert resultat.er.probability >= 0.85
    assert resultat.decision is DecisionEr.confirme


def test_nom_seul_est_rejete(profil_cible, faire_capture) -> None:
    # TEST PIVOT : un nom partagé par tous les homonymes ne prouve rien -> rejeté.
    cap = faire_capture("Article de presse mentionnant Sahar Bougares, sans autre détail.")
    resultat = resoudre_entite(cap, profil_cible)
    assert resultat.er.signals.get("name_present") == 0.0
    assert resultat.er.probability == 0.0
    assert resultat.decision is DecisionEr.rejete


def test_homonyme_est_rejete(profil_cible, faire_capture) -> None:
    # Nom partagé OK, mais e-mail/téléphone/ville appartiennent à une AUTRE identité.
    cap = faire_capture(
        "Sahar Bougares, Sfax. Tel 21.655.443. Courriel sahar.b.sfax@example.org"
    )
    resultat = resoudre_entite(cap, profil_cible)
    assert "email_exact" not in resultat.er.signals
    assert "phone_exact" not in resultat.er.signals
    assert resultat.decision is DecisionEr.rejete


@pytest.mark.parametrize(
    "forme",
    ["20 123 456", "20.123.456", "20123456", "00216 20 123 456", "0021620123456"],
)
def test_telephone_tous_formats(profil_cible, faire_capture, forme) -> None:
    cap = faire_capture(f"Téléphone : {forme}")
    resultat = resoudre_entite(cap, profil_cible)
    assert resultat.er.signals.get("phone_exact") == 0.80, forme


def test_handle_non_confondu_avec_email(profil_cible, faire_capture) -> None:
    # 'sahar.bougares' est un pseudo vérifié ET la partie locale de l'e-mail cible :
    # un e-mail d'un AUTRE domaine ne doit pas allumer le critère pseudo.
    cap = faire_capture("Écrivez à sahar.bougares@autre.example")
    resultat = resoudre_entite(cap, profil_cible)
    assert "handle_exact" not in resultat.er.signals
    assert "email_exact" not in resultat.er.signals


def test_mention_de_pseudo_detectee(profil_cible, faire_capture) -> None:
    cap = faire_capture("Profil : @sahar_fst actif sur le forum")
    resultat = resoudre_entite(cap, profil_cible)
    assert resultat.er.signals.get("handle_exact") == 0.50


def test_contributions_listent_tous_les_criteres(profil_cible, faire_capture) -> None:
    cap = faire_capture("Contact : sahar.bougares@example.com")
    resultat = resoudre_entite(cap, profil_cible)
    assert {c.critere for c in resultat.contributions} == _CRITERES
    email = next(c for c in resultat.contributions if c.critere == "email_exact")
    assert email.present is True
    assert "exactement" in email.explication
    absent = next(c for c in resultat.contributions if c.critere == "phone_exact")
    assert absent.present is False


def test_resultat_est_deterministe(profil_cible, faire_capture) -> None:
    cap = faire_capture("sahar.bougares@example.com, Tunis")
    premier = resoudre_entite(cap, profil_cible)
    second = resoudre_entite(cap, profil_cible)
    assert premier.er.probability == second.er.probability
    assert premier.er.signals == second.er.signals
    assert premier.decision is second.decision
