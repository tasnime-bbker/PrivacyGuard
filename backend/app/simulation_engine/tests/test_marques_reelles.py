"""Contrôle automatique des marques réelles (FR-P05).

Liste versionnée et gelée par empreinte (100 à 150 noms). Normalisation : NFKC,
caractères invisibles retirés, homoglyphes de base, minuscules, sans accents.
Correspondance exacte, ou distance d'édition ≤ 1 pour les marques d'au moins
5 lettres. Les domaines sont comparés à la liste. Les 8 organismes fictifs passent.

Faux positifs sur les mots ordinaires :
- une marque dont le nom est un mot courant (`mot_courant`, ex. Orange, Visa, Apple,
  Free, Total, Shell) n'est reconnue QUE par une forme complète de la liste
  (« Orange Tunisie », « carte Visa », « Apple ID »…) ou par son domaine, jamais
  seule ni en distance approchée ;
- un mot ordinaire proche d'une marque (« amazone », « apply ») n'est jamais
  signalé en distance approchée.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from .outils import charger

RACINE = Path(__file__).resolve().parents[4]
SAFE_INSPECT = RACINE / "services" / "safe_inspect" / "safe_inspect.py"   # code de A : lecture
# Empreinte GELÉE à la création de la liste (Phase 1b) ; ne jamais la mettre à jour
# pour faire passer un test : une nouvelle liste porte une nouvelle version.
EMPREINTE_ATTENDUE = "87bf355fe15e6c32eac4401647958af25d52ea24cbcb87ad49d325e09481bc06"


def module():
    return charger("app.simulation_engine.marques")


def _domaines_officiels_de_a() -> set[str]:
    """`OFFICIAL_DOMAINS` de safe_inspect, lu par l'arbre syntaxique, sans import."""
    arbre = ast.parse(SAFE_INSPECT.read_text(encoding="utf-8"))
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Assign) and any(
                isinstance(c, ast.Name) and c.id == "OFFICIAL_DOMAINS" for c in noeud.targets):
            return set(ast.literal_eval(noeud.value))
    raise AssertionError("OFFICIAL_DOMAINS introuvable dans safe_inspect.py")


# --- Liste ------------------------------------------------------------------------------
def test_list_size_version_and_frozen_fingerprint() -> None:
    m = module()
    marques = m.charger_marques()
    assert 100 <= len(marques) <= 150
    assert m.VERSION_MARQUES == "marques-reelles-v1"
    assert m.empreinte_marques() == m.EMPREINTE_MARQUES == EMPREINTE_ATTENDUE
    normalises = [m.normaliser(x.nom) for x in marques]
    assert len(set(normalises)) == len(normalises)
    assert all(x.secteur for x in marques)


@pytest.mark.parametrize("nom", [
    "DHL", "FedEx", "UPS", "Aramex", "La Poste", "Poste Tunisienne",
    "PayPal", "Visa", "Mastercard", "Google", "Microsoft", "Apple", "Amazon",
    "Facebook", "Instagram", "LinkedIn", "WhatsApp", "TikTok",
    "BIAT", "Tunisie Telecom", "Ooredoo", "Orange Tunisie",
])
def test_scope_names_present(nom: str) -> None:
    m = module()
    assert m.normaliser(nom) in {m.normaliser(x.nom) for x in m.charger_marques()}


def test_official_domains_of_a_are_included() -> None:
    m = module()
    domaines = {d for x in m.charger_marques() for d in x.domaines}
    manquants = _domaines_officiels_de_a() - domaines
    assert not manquants, f"OFFICIAL_DOMAINS de A absents de la liste : {sorted(manquants)}"


# --- Normalisation ------------------------------------------------------------------------
@pytest.mark.parametrize("brut, attendu", [
    ("ＰａｙＰａｌ", "paypal"),            # pleine chasse (NFKC)
    ("Pay​Pal", "paypal"),          # espace sans chasse
    ("Pay⁠P﻿al", "paypal"),    # gluon de mot, indicateur d'ordre
    ("AMAZÔN", "amazon"),                # casse et accents
    ("раураl", "paypal"),                # cyrillique р, а, у
    ("G00GLE", "google"),                # chiffres pris pour des lettres
    ("PayPa1", "paypal"),
    ("Ébay", "ebay"),
])
def test_normalisation(brut: str, attendu: str) -> None:
    assert module().normaliser(brut) == attendu


@pytest.mark.parametrize("a, b, d", [
    ("google", "google", 0), ("google", "gogle", 1), ("google", "gooogle", 1),
    ("aramex", "aramix", 1), ("paypal", "paypla", 2), ("", "abc", 3),
])
def test_edit_distance(a: str, b: str, d: int) -> None:
    assert module().distance_edition(a, b) == d


# --- Détection dans un texte ----------------------------------------------------------------
@pytest.mark.parametrize("texte, marque", [
    ("Votre colis DHL est arrivé", "DHL"),
    ("Your UPS parcel", "UPS"),
    ("Compte PayPa1 suspendu", "PayPal"),
    ("Compte раураl suspendu", "PayPal"),
    ("Connexion Pay​Pal", "PayPal"),
    ("Sécurité Gooogle", "Google"),
    ("Message de Faceboook", "Facebook"),
    ("Profil Linkedln", "LinkedIn"),
    ("Envoi Aramexx", "Aramex"),
    ("Avis de la Poste Tunisienne", "Poste Tunisienne"),
    ("avis de POSTE-TUNISIENNE", "Poste Tunisienne"),
    ("Votre colis attend à La Poste", "La Poste"),
    ("Facture Ooredoo", "Ooredoo"),
    ("Votre carte BIAT", "BIAT"),
    ("Compte Amazon suspendu", "Amazon"),
    ("Votre ligne Orange Tunisie", "Orange Tunisie"),
    ("Votre carte Visa expire", "Visa"),
    ("Your Visa card expires", "Visa"),
    ("Confirmez votre Apple ID", "Apple"),
])
def test_real_brand_detected(texte: str, marque: str) -> None:
    alertes = module().controler_texte(texte)
    assert marque in {a.marque for a in alertes}, (texte, alertes)


@pytest.mark.parametrize("texte", [
    "Votre colis est en attente de livraison. Merci de confirmer votre adresse avant vendredi.",
    "Your parcel is waiting for delivery. Please confirm your address before Friday.",
    "Le service upsilon répond",           # « ups » seulement comme mot entier
    "Code DHK-42",                         # marque courte : exacte seulement
    "",
    # mots ordinaires proches d'une marque ou identiques à son nom
    "Please apply before Friday",
    "Apply now for the position",
    "Cliquez sur un bouton orange",
    "Votre visa de voyage est prêt",
    "Le montant total est de 40 dinars",
    "Livraison free sous 48 h",
    "Free delivery on this order",
    "Une coquille de shell vide",
    "Le roman de l'amazone",
    "Une apple pie maison",
])
def test_neutral_text_not_flagged(texte: str) -> None:
    assert module().controler_texte(texte) == []


COURANTS = {"orange", "visa", "apple", "free", "total", "shell"}


def test_common_word_brands_are_flagged_and_have_full_forms() -> None:
    m = module()
    marques = m.charger_marques()
    courantes = [x for x in marques if COURANTS & set(m.normaliser(x.nom).split())]
    assert {"Visa", "Apple", "Orange Tunisie"} <= {x.nom for x in courantes}
    for x in courantes:
        assert x.mot_courant and x.formes, x.nom
        assert all(len(f.split()) >= 2 or "." in f for f in x.formes), x.nom
    assert not any(x.mot_courant and not x.formes for x in marques)


@pytest.mark.parametrize("texte", [
    "Apple", "Visa", "Orange", "Applle", "Visas", "Orrange", "Shell", "Total", "Free",
])
def test_common_word_brands_never_alone_nor_approximate(texte: str) -> None:
    assert module().controler_texte(texte) == []


@pytest.mark.parametrize("domaine", ["apple.com", "visa.com", "orange.tn", "icloud.com"])
def test_common_word_brands_still_caught_by_domain(domaine: str) -> None:
    assert module().controler_domaine(domaine), domaine


def test_short_brands_need_exact_match() -> None:
    m = module()
    assert m.controler_texte("Votre colis DHLL") == []
    assert m.controler_texte("Votre colis UPZ") == []


# --- Détection dans un domaine -------------------------------------------------------------
@pytest.mark.parametrize("domaine", [
    "paypal.com", "www.paypal.com", "secure.paypal.com", "PAYPAL.COM",
    "paypal-verification.test", "suivi-dhl.test", "gooogle-login.test", "google.com",
])
def test_real_domain_detected(domaine: str) -> None:
    assert module().controler_domaine(domaine), domaine


def test_alert_reports_listed_name_and_reason() -> None:
    m = module()
    alerte = m.controler_texte("Compte PayPa1 suspendu")[0]
    assert alerte.marque == "PayPal" and alerte.motif in {"exact", "proche", "domaine"}


# --- Les 8 organismes fictifs passent -------------------------------------------------------
@pytest.mark.parametrize("lang", ["fr", "en"])
def test_fictitious_organisations_raise_no_alert(lang: str) -> None:
    m = module()
    g = charger("app.simulation_engine.gabarits").charger_gabarits(lang)
    assert len(g.organismes) == 8
    for org in g.organismes.values():
        assert m.controler_texte(org.nom) == [], org.nom
        assert m.controler_domaine(org.domaine) == [], org.domaine
