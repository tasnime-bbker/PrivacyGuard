"""Règles de classement déterministes appliquées AVANT le modèle.

Réseau social → compte ; annuaire et courtier → coordonnées ; certificat →
études/travail ; événement → agenda. Une capture classée par règle ne part pas vers
le modèle. Règle homonyme : jamais sur une trouvaille qui porte un identifiant vérifié
autre que le nom, ni sur un profil choisi par l'utilisateur.

Données INVENTÉES uniquement (noms fictifs, domaines .example / .test).
"""

from __future__ import annotations

import pytest

from app.contracts_models import FindingCategory, IdentifierKind, VerifiedIdentifier
from app.integration import depuis_results_json

from ..chaine import analyser
from ..profil import profil_entite
from ..regles import (
    agent_de_capture,
    classer_par_regles,
    homonyme_probable,
    rubrique_par_defaut,
)
from ..travailleur import entree_travailleur, executer, lire_sortie
from .conftest import QUAND, USER, FauxClasseur, faux_masqueur

NOM = "Lina Testeur"
EMAIL = "lina.testeur@exemple.test"
PSEUDO = "lina_testeur"


def _vi(kind: IdentifierKind, value: str) -> VerifiedIdentifier:
    return VerifiedIdentifier(user_id=USER, kind=kind, value=value, verified_at=QUAND,
                              method="test")


IDS = [_vi(IdentifierKind.name, NOM), _vi(IdentifierKind.email, EMAIL),
       _vi(IdentifierKind.handle, PSEUDO)]


def _dork(domaine: str, snippet: str, *, chemin: str = "x", categorie: str = "") -> dict:
    return {"title": "Page", "url": f"https://{domaine}/{chemin}", "domain": domaine,
            "category": categorie, "snippet": snippet}


def _captures(data: dict):
    return {c.capture.id: c for c in depuis_results_json(data, user_id=USER,
                                                          date_ingestion=QUAND)}


# --- Agent d'origine (au lieu de « inconnu.local ») --------------------------------------
@pytest.mark.parametrize(("capture_id", "attendu"), [
    ("amont-dork-0003", "Recherche web"),
    ("amont-candidat-0000", "Profil sélectionné"),
    ("amont-idcrawl-profil-0001", "IDCrawl"),
    ("amont-idcrawl-Public Recor-0002", "IDCrawl · Public Records"),
    ("amont-Facebook-post-0004", "Facebook"),
    ("amont-LinkedIn-apifypost-0000", "LinkedIn"),
    ("amont-None-mention-0001", "Agent de collecte"),
    ("sans-format", "Agent de collecte"),
])
def test_agent_de_capture(capture_id: str, attendu: str) -> None:
    assert agent_de_capture(capture_id) == attendu


# --- Règles ------------------------------------------------------------------------------
def test_courtier_de_donnees_donne_coordonnees() -> None:
    c = _captures({"results": [_dork("annuaire.example", f"{NOM}, {EMAIL}",
                                     categorie="people-search / data broker")]})
    regle = classer_par_regles(c["amont-dork-0000"])
    assert regle is not None
    assert (regle.categorie, regle.rubrique) == (FindingCategory.contact, "coordonnees")


def test_sections_idcrawl() -> None:
    data = {"idcrawl_data": {"sections": {
        "Public Records": {"items": [{"name": NOM, "location": "Ville Fictive"}]},
        "Alumni": {"items": [{"name": NOM, "school": "École Fictive"}]},
        "Images": {"items": [{"name": NOM}]},
        "Usernames": {"items": [{"name": PSEUDO}]},
        "Instagram": {"items": [{"name": NOM, "url": "https://instagram.com/lina_testeur"}]},
        "City & State History": {"items": [{"name": NOM, "city": "Ville Fictive"}]},
    }}}
    c = _captures(data)

    def regle(prefixe: str):
        return classer_par_regles(next(v for k, v in c.items() if k.startswith(prefixe)))

    assert (regle("amont-idcrawl-Public Recor").categorie,
            regle("amont-idcrawl-Public Recor").rubrique) == (FindingCategory.contact,
                                                               "coordonnees")
    assert (regle("amont-idcrawl-Alumni").categorie,
            regle("amont-idcrawl-Alumni").rubrique) == (FindingCategory.identity,
                                                         "etudes_travail")
    assert regle("amont-idcrawl-Images").categorie is FindingCategory.photo
    assert (regle("amont-idcrawl-Usernames").categorie,
            regle("amont-idcrawl-Usernames").rubrique) == (FindingCategory.identity, "comptes")
    assert (regle("amont-idcrawl-Instagram").categorie,
            regle("amont-idcrawl-Instagram").rubrique) == (FindingCategory.identity,
                                                            "comptes")
    assert regle("amont-idcrawl-City & State").rubrique == "lieux"


def test_profil_de_reseau_social_donne_compte() -> None:
    data = {"selected_candidates": [{"platform": "Instagram", "display_name": NOM,
                                     "profile": "https://instagram.com/lina_testeur"}],
            "idcrawl_data": {"profiles": [{"platform": "TikTok", "name": NOM,
                                           "url": "https://tiktok.com/@lina_testeur"}]}}
    c = _captures(data)
    for cid in ("amont-candidat-0000", "amont-idcrawl-profil-0000"):
        regle = classer_par_regles(c[cid])
        assert regle is not None
        assert (regle.categorie, regle.rubrique) == (FindingCategory.identity, "comptes")


def test_publication_sur_reseau_social_reste_au_modele() -> None:
    data = {"agent_runs": [{"platform": "Facebook", "posts": [
        {"text": f"Bravo {NOM}", "url": "https://facebook.com/p/1"}]}]}
    assert classer_par_regles(_captures(data)["amont-Facebook-post-0000"]) is None


def test_fiche_linkedin_donne_etudes_travail() -> None:
    data = {"agent_runs": [{"platform": "LinkedIn", "records": [
        {"headline": f"{NOM} - étudiante", "linkedinUrl": "https://linkedin.com/in/x"}]}]}
    regle = classer_par_regles(_captures(data)["amont-LinkedIn-profil-0000"])
    assert regle is not None
    assert (regle.categorie, regle.rubrique) == (FindingCategory.identity, "etudes_travail")


@pytest.mark.parametrize(("domaine", "chemin"), [
    ("credly.com", "badges/abc"), ("coursera.org", "account/accomplishments/x"),
    ("ecole.example", "certificate/123"), ("ecole.example", "certificat/123"),
])
def test_certificat_donne_etudes_travail(domaine: str, chemin: str) -> None:
    c = _captures({"results": [_dork(domaine, f"{NOM} a obtenu", chemin=chemin)]})
    regle = classer_par_regles(c["amont-dork-0000"])
    assert regle is not None
    assert (regle.categorie, regle.rubrique) == (FindingCategory.identity, "etudes_travail")


@pytest.mark.parametrize(("domaine", "chemin"), [
    ("meetup.com", "groupe/events/1"), ("eventbrite.fr", "e/x"), ("lu.ma", "x"),
    ("asso.example", "events/journee"),
])
def test_evenement_donne_agenda(domaine: str, chemin: str) -> None:
    c = _captures({"results": [_dork(domaine, f"{NOM} participe", chemin=chemin)]})
    regle = classer_par_regles(c["amont-dork-0000"])
    assert regle is not None
    assert (regle.categorie, regle.rubrique) == (FindingCategory.other, "agenda")


def test_page_ordinaire_reste_au_modele() -> None:
    c = _captures({"results": [_dork("blog.example", f"{NOM} écrit un billet")]})
    assert classer_par_regles(c["amont-dork-0000"]) is None


@pytest.mark.parametrize(("categorie", "texte", "attendu"), [
    (FindingCategory.contact, "<USER_EMAIL>", "coordonnees"),
    (FindingCategory.photo, "photo", "photos"),
    (FindingCategory.old_account, "profil", "ancien_compte"),
    (FindingCategory.leaked_password, "fuite", "fuites"),
    (FindingCategory.identity, "<USER_PERSON> obtient son master", "etudes_travail"),
    (FindingCategory.identity, "<USER_PERSON> en stage chez", "etudes_travail"),
    (FindingCategory.other, "<USER_PERSON> au hackathon de printemps", "agenda"),
    (FindingCategory.other, "<USER_PERSON> habite à", "lieux"),
    (FindingCategory.identity, "<USER_PERSON>", "identite"),
    (FindingCategory.other, "<USER_PERSON> aime le jardinage", "autre"),
])
def test_rubrique_par_defaut(categorie, texte: str, attendu: str) -> None:
    assert rubrique_par_defaut(categorie, texte) == attendu


# --- Homonyme probable -------------------------------------------------------------------
def test_homonyme_probable_sur_annuaire_nom_seul() -> None:
    c = _captures({"idcrawl_data": {"sections": {
        "Public Records": {"items": [{"name": NOM, "location": "Ville Fictive"}]}}}})
    amont = next(iter(c.values()))
    assert homonyme_probable(amont, nom_seul=True, types_retrouves={IdentifierKind.name})


def test_jamais_homonyme_avec_un_autre_identifiant_verifie() -> None:
    c = _captures({"idcrawl_data": {"sections": {
        "Public Records": {"items": [{"name": NOM, "email": EMAIL}]}}}})
    amont = next(iter(c.values()))
    for autre in (IdentifierKind.email, IdentifierKind.handle, IdentifierKind.phone):
        assert not homonyme_probable(amont, nom_seul=True,
                                     types_retrouves={IdentifierKind.name, autre})


def test_jamais_homonyme_sur_profil_selectionne_ou_hors_nom_seul() -> None:
    c = _captures({"selected_candidates": [{"platform": "Instagram", "display_name": NOM,
                                           "profile": "https://instagram.com/x"}],
                   "results": [_dork("annuaire.example", NOM,
                                     categorie="people-search / data broker")]})
    assert not homonyme_probable(c["amont-candidat-0000"], nom_seul=True,
                                 types_retrouves={IdentifierKind.name})
    assert not homonyme_probable(c["amont-dork-0000"], nom_seul=False,
                                 types_retrouves={IdentifierKind.name})
    assert homonyme_probable(c["amont-dork-0000"], nom_seul=True,
                             types_retrouves={IdentifierKind.name})


def test_page_ordinaire_nom_seul_pas_homonyme() -> None:
    c = _captures({"results": [_dork("club.example", f"{NOM} a rejoint le club.")]})
    assert not homonyme_probable(c["amont-dork-0000"], nom_seul=True,
                                 types_retrouves={IdentifierKind.name})


# --- Chaîne et travailleur ---------------------------------------------------------------
DONNEES = {
    "results": [
        _dork("annuaire.example", f"{NOM}, joignable à {EMAIL}",
              categorie="people-search / data broker"),
        _dork("blog.example", f"{NOM} écrit, contact {EMAIL}"),
        _dork("meetup.com", f"{NOM} participe, {EMAIL}", chemin="g/events/1"),
    ],
}


def test_capture_classee_par_regle_ne_part_pas_vers_le_modele() -> None:
    captures = depuis_results_json(DONNEES, user_id=USER, date_ingestion=QUAND)
    classeur = FauxClasseur()
    resultat = analyser(captures, IDS, profil_entite(IDS), user_id=USER,
                        masquer=faux_masqueur, classer=classeur)
    par_id = {t.finding.capture_id: t for t in resultat.trouvailles}
    assert len(classeur.recus) == 1  # seul le billet de blog part vers le modèle
    assert par_id["amont-dork-0000"].regle == "courtier"
    assert par_id["amont-dork-0000"].rubrique == "coordonnees"
    assert par_id["amont-dork-0002"].finding.category is FindingCategory.other
    assert par_id["amont-dork-0002"].rubrique == "agenda"
    assert par_id["amont-dork-0001"].regle is None
    assert resultat.bilan.regles == 2
    assert resultat.bilan.replis == 0


def test_travailleur_transmet_rubrique_regle_et_homonyme() -> None:
    entree = entree_travailleur(user_id=USER, instantane=DONNEES, identifiants=IDS,
                                date_ingestion=QUAND)
    relu = lire_sortie(executer(entree, masquer=faux_masqueur, classer=FauxClasseur()))
    par_id = {t.finding.capture_id: t for t in relu.trouvailles}
    assert par_id["amont-dork-0000"].rubrique == "coordonnees"
    assert par_id["amont-dork-0000"].regle == "courtier"
    assert par_id["amont-dork-0000"].homonyme_probable is False
    assert relu.bilan.regles == 2


def test_ancienne_sortie_sans_nouveaux_champs_reste_lisible() -> None:
    entree = entree_travailleur(user_id=USER, instantane=DONNEES, identifiants=IDS,
                                date_ingestion=QUAND)
    sortie = executer(entree, masquer=faux_masqueur, classer=FauxClasseur())
    for t in sortie["trouvailles"]:
        for cle in ("rubrique", "regle", "homonyme_probable"):
            t.pop(cle)
    sortie["bilan"].pop("regles")
    relu = lire_sortie(sortie)
    assert all(t.rubrique == "autre" and t.regle is None and not t.homonyme_probable
               for t in relu.trouvailles)


def test_chaine_marque_l_homonyme_probable_et_pas_le_profil_avec_e_mail() -> None:
    data = {"idcrawl_data": {"sections": {"Public Records": {"items": [
        {"name": NOM, "location": "Ville Fictive"},
        {"name": NOM, "email": EMAIL},
    ]}}}}
    captures = depuis_results_json(data, user_id=USER, date_ingestion=QUAND)
    resultat = analyser(captures, IDS, profil_entite(IDS), user_id=USER,
                        masquer=faux_masqueur, classer=FauxClasseur())
    par_id = {t.finding.capture_id: t for t in resultat.trouvailles}
    assert par_id["amont-idcrawl-Public Recor-0000"].homonyme_probable is True
    assert par_id["amont-idcrawl-Public Recor-0001"].homonyme_probable is False


def test_aucune_regle_ne_force_ancien_compte() -> None:
    """« Ancien compte » est un jugement sur l'âge du compte : aucune règle ne le décide."""
    from ..regles import _COMPTE, _SECTIONS
    regles = [_COMPTE, *_SECTIONS.values()]
    assert all(r.categorie is not FindingCategory.old_account for r in regles)
