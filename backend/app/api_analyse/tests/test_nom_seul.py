"""Règle « nom_seul » dans l'espace d'analyse : chaîne, risque, décisions, routes.

Une découverte que le barème rejette mais qui porte un mot du nom vérifié devient
« à revoir » (signal `nom_seul`, probabilité 0,0) : elle est montrée, ne compte pas
dans le risque tant que l'utilisateur ne l'a pas confirmée, puis compte à 0,85.

Données INVENTÉES uniquement (nom fictif, domaines .example / .test). Masqueur et
classeur doublés : la suite tourne sans Presidio ni modèle, comme en CI.
"""

from __future__ import annotations

import json
from dataclasses import fields
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.contracts_models import FindingStatus, IdentifierKind, VerifiedIdentifier
from app.er import DecisionEr, JournalDecisionsMemoire, ReponseUtilisateur
from app.integration import SIGNAL_NOM_SEUL, depuis_results_json

from ..chaine import Bilan, Masquage, analyser, appliquer_journal
from ..cles import charger_cles
from ..decisions import JournalAnalyse
from ..etat import RegistreAnalyses
from ..masquage import masqueur_nom_seul, masqueur_reel
from ..profil import profil_entite
from ..recalcul import changer_statut, fiche_courante, historique, recalculer
from ..routes import ServicesAnalyse, obtenir_services, router
from ..travailleur import entree_travailleur, executer, lire_sortie
from ..vues import vue_etat
from .conftest import QUAND, USER, FauxClasseur, faux_masqueur
from .test_routes import CLES_ENV, FaussesSessions

NOM = "Lina Testeur"
EMAIL = "lina.testeur@exemple.test"
CLES = charger_cles(CLES_ENV)
SESSION = "s-nom-seul"


def _vi(kind: IdentifierKind, value: str) -> VerifiedIdentifier:
    return VerifiedIdentifier(user_id=USER, kind=kind, value=value, verified_at=QUAND,
                              method="test")


@pytest.fixture
def ids() -> list[VerifiedIdentifier]:
    return [_vi(IdentifierKind.name, NOM), _vi(IdentifierKind.email, EMAIL)]


def _resultat(domaine: str, snippet: str) -> dict:
    return {"title": "Page", "url": f"https://{domaine}/x", "domain": domaine,
            "category": "other website", "snippet": snippet}


ANNUAIRE = _resultat("annuaire.example", f"{NOM}, joignable à {EMAIL}")
CLUB = _resultat("club.example", f"{NOM} a rejoint le club.")          # test 1
MERCI = _resultat("merci.example", "Merci à Lina pour son aide.")      # test 2
FRAGMENT = _resultat("fragment.example", "Linae et Linabc sont des pseudos.")  # test 3
SANS_NOM = _resultat("rien.example", "Un billet sans rapport avec le sujet.")  # test 4


def faux_masqueur_mots(texte, identifiants, lang):
    """Double du masqueur « nom_seul » : chaque mot du nom devient un identifiant de plus."""
    etendus = list(identifiants) + [_vi(IdentifierKind.name, m) for m in ("Lina", "Testeur")]
    masque = faux_masqueur(texte, etendus, lang)
    if masque is None:
        return None
    n = len(identifiants)
    return Masquage(texte=masque.texte,
                    retrouves=tuple(sorted({i if i < n else 0 for i in masque.retrouves})))


def _captures(*resultats):
    return depuis_results_json({"results": list(resultats)}, user_id=USER, date_ingestion=QUAND)


def _analyser(ids, *resultats, classeur=None, masquer_nom_seul=faux_masqueur_mots):
    return analyser(_captures(*resultats), ids, profil_entite(ids), user_id=USER,
                    masquer=faux_masqueur, masquer_nom_seul=masquer_nom_seul,
                    classer=classeur or FauxClasseur())


def _par_domaine(resultat, domaine):
    return next(t for t in resultat.trouvailles if t.finding.source.domain == domaine)


def _nom_seul_sans_poids(finding) -> None:
    assert finding.status is FindingStatus.to_review
    assert SIGNAL_NOM_SEUL in finding.er.signals
    assert finding.er.probability == 0.0


# --- Chaîne : tests 1 à 4 ------------------------------------------------------------
def test_nom_complet_sans_autre_identifiant_a_revoir(ids) -> None:
    _nom_seul_sans_poids(_par_domaine(_analyser(ids, CLUB), "club.example").finding)


def test_prenom_seul_a_revoir(ids) -> None:
    _nom_seul_sans_poids(_par_domaine(_analyser(ids, MERCI), "merci.example").finding)


def test_fragment_de_mot_et_absence_de_nom_rejetes(ids) -> None:
    classeur = FauxClasseur()
    resultat = _analyser(ids, FRAGMENT, SANS_NOM, classeur=classeur)
    assert resultat.trouvailles == []
    assert resultat.bilan.ecartees_identite == 2
    assert classeur.recus == []


def test_decouverte_avec_identifiant_sans_signal_nom_seul(ids) -> None:
    finding = _par_domaine(_analyser(ids, ANNUAIRE), "annuaire.example").finding
    assert SIGNAL_NOM_SEUL not in finding.er.signals
    assert finding.er.probability >= 0.5


# --- Masquage : le prénom n'est jamais en clair ---------------------------------------
def test_prenom_jamais_en_clair_ni_au_classeur_ni_dans_l_extrait(ids) -> None:
    classeur = FauxClasseur()
    resultat = _analyser(ids, CLUB, MERCI, classeur=classeur)
    assert len(classeur.recus) == 2
    textes = classeur.recus + [t.finding.masked_excerpt for t in resultat.trouvailles]
    for texte in textes:
        for mot in ("lina", "testeur"):
            assert mot not in texte.casefold()


def test_garde_fou_un_mot_du_nom_reste_en_clair_bloque_avant_le_modele(ids) -> None:
    # Le masqueur ordinaire ne masque que le nom complet : « Lina » resterait en clair.
    classeur = FauxClasseur()
    fuite = _resultat("fuite.example", f"{NOM} et Lina, encore.")
    resultat = _analyser(ids, fuite, classeur=classeur, masquer_nom_seul=faux_masqueur)
    assert resultat.trouvailles == []
    assert resultat.bilan.bloquees == 1
    assert classeur.recus == []


def test_masqueur_nom_seul_par_defaut_le_masqueur_ordinaire(ids) -> None:
    resultat = analyser(_captures(CLUB, MERCI), ids, profil_entite(ids), user_id=USER,
                        masquer=faux_masqueur, classer=FauxClasseur())
    assert [t.finding.source.domain for t in resultat.trouvailles] == ["club.example"]
    assert resultat.bilan.sans_donnee_utilisateur == 1


# --- Bilan : test 8 ------------------------------------------------------------------
def test_bilan_coherent_et_compte_nom_seul(ids) -> None:
    vide = _resultat("vide.example", "")
    vide["title"] = ""
    fuite = _resultat("fuite.example", f"{NOM} et Lina, encore.")
    resultats = (ANNUAIRE, CLUB, MERCI, FRAGMENT, SANS_NOM, vide, fuite)
    resultat = analyser(_captures(*resultats), ids, profil_entite(ids), user_id=USER,
                        masquer=faux_masqueur, masquer_nom_seul=_masqueur_fuyant_sur_fuite,
                        classer=FauxClasseur())
    b = resultat.bilan
    assert b.captures == len(resultats)
    assert (b.vides + b.ecartees_identite + b.sans_donnee_utilisateur + b.bloquees
            + b.classees) == b.captures
    assert b.classees == len(resultat.trouvailles) == 3
    assert b.nom_seul == 2
    assert (b.vides, b.ecartees_identite, b.bloquees) == (1, 2, 1)


def _masqueur_fuyant_sur_fuite(texte, identifiants, lang):
    return (faux_masqueur(texte, identifiants, lang) if "encore" in texte
            else faux_masqueur_mots(texte, identifiants, lang))


def test_bilan_sans_contenu() -> None:
    assert {f.name for f in fields(Bilan)} == {
        "captures", "vides", "ecartees_identite", "sans_donnee_utilisateur", "bloquees",
        "classees", "replis", "nom_seul", "regles"}


# --- Risque : tests 5, 6 et 7 --------------------------------------------------------
def _analyse(ids, *resultats):
    analyse = RegistreAnalyses().creer("s1", user_id=USER)
    analyse.identifiants = list(ids)
    resultat = _analyser(ids, *resultats)
    analyse.terminer(resultat.trouvailles, resultat.bilan)
    return analyse


def _horloge():
    return QUAND


def _club(analyse):
    return next(t for t in analyse.trouvailles if t.finding.source.domain == "club.example")


def _contributeurs(evaluation) -> set[str]:
    return {c.finding_id for c in evaluation.contributions}


def test_a_revoir_non_confirmee_ne_change_pas_le_risque(ids) -> None:
    sans = recalculer(_analyse(ids, ANNUAIRE), cles=CLES, horloge=_horloge)
    analyse = _analyse(ids, ANNUAIRE, CLUB)
    avec = recalculer(analyse, cles=CLES, horloge=_horloge)
    assert avec.global_score == sans.global_score
    assert _club(analyse).finding.id not in _contributeurs(avec)


def test_confirmee_compte_a_0_85_et_le_risque_est_recalcule(ids) -> None:
    sans = recalculer(_analyse(ids, ANNUAIRE), cles=CLES, horloge=_horloge)
    analyse = _analyse(ids, ANNUAIRE, CLUB)
    recalculer(analyse, cles=CLES, horloge=_horloge)
    club = _club(analyse).finding.id
    assert changer_statut(analyse, club, FindingStatus.confirmed)
    finding = _club(analyse).finding
    assert finding.status is FindingStatus.confirmed
    assert finding.er.probability == 0.85
    assert SIGNAL_NOM_SEUL in finding.er.signals
    apres = recalculer(analyse, cles=CLES, horloge=_horloge)
    assert club in _contributeurs(apres)
    assert apres.global_score > sans.global_score
    assert len(historique(analyse)) == 2


def test_refusee_ne_compte_nulle_part(ids) -> None:
    sans = recalculer(_analyse(ids, ANNUAIRE), cles=CLES, horloge=_horloge)
    analyse = _analyse(ids, ANNUAIRE, CLUB)
    club = _club(analyse).finding.id
    changer_statut(analyse, club, FindingStatus.confirmed)
    changer_statut(analyse, club, FindingStatus.rejected)
    for t in analyse.trouvailles:
        if t.finding.id != club:
            changer_statut(analyse, t.finding.id, FindingStatus.confirmed)
    apres = recalculer(analyse, cles=CLES, horloge=_horloge)
    assert _club(analyse).finding.status is FindingStatus.rejected
    assert club not in _contributeurs(apres)
    fiche = fiche_courante(analyse)
    assert fiche is not None
    assert all(club not in a.finding_ids for a in fiche.attributes)
    assert apres.global_score >= sans.global_score  # l'annuaire confirmé seul


def test_confirmation_ordinaire_inchangee(ids) -> None:
    analyse = _analyse(ids, ANNUAIRE)
    avant = analyse.trouvailles[0].finding.er.probability
    changer_statut(analyse, analyse.trouvailles[0].finding.id, FindingStatus.confirmed)
    assert analyse.trouvailles[0].finding.er.probability == avant


# --- Journal ------------------------------------------------------------------------
def test_reponse_reprise_du_journal_donne_0_85(ids) -> None:
    resultat = _analyser(ids, ANNUAIRE, CLUB, MERCI)
    club = _par_domaine(resultat, "club.example").finding
    merci = _par_domaine(resultat, "merci.example").finding
    annuaire = _par_domaine(resultat, "annuaire.example").finding
    journal = JournalDecisionsMemoire()
    for finding, decision in ((club, DecisionEr.confirme), (merci, DecisionEr.rejete),
                              (annuaire, DecisionEr.confirme)):
        journal.enregistrer(ReponseUtilisateur(user_id=USER, content_hash=finding.capture_hash,
                                               decision=decision, horodatage=QUAND))
    apres = {t.finding.source.domain: t.finding
             for t in appliquer_journal(resultat.trouvailles, journal, user_id=USER)}
    assert apres["club.example"].status is FindingStatus.confirmed
    assert apres["club.example"].er.probability == 0.85
    assert apres["merci.example"].status is FindingStatus.rejected
    assert apres["merci.example"].er.probability == 0.0
    assert apres["annuaire.example"].er.probability == annuaire.er.probability


# --- Masqueur réel : branchement (portillon et masquage doublés) ----------------------
class _Enregistreur:
    def __init__(self) -> None:
        self.portillon: list[str] = []
        self.masque: list[str] = []
        self.gliner: list[bool] = []

    def gate(self, texte, identifiants):
        self.portillon = [i.value for i in identifiants]
        trouves = [SimpleNamespace(kind=i.kind.value, value=i.value) for i in identifiants
                   if i.value in texte]
        return trouves or None

    def mask(self, texte, identifiants, *, lang, use_gliner):
        self.masque = [i.value for i in identifiants]
        self.gliner.append(use_gliner)
        for i in sorted(identifiants, key=lambda i: -len(i.value)):
            texte = texte.replace(i.value, "<USER_PERSON>")
        return texte, {}


def test_masqueur_nom_seul_ajoute_chaque_mot_du_nom(ids) -> None:
    e = _Enregistreur()
    sortie = masqueur_nom_seul("Merci à Lina.", ids, "fr", portillon=e.gate, masque=e.mask)
    assert e.portillon == e.masque == [NOM, EMAIL, "Lina", "Testeur"]
    assert e.gliner == [False]
    assert sortie is not None
    assert sortie.texte == "Merci à <USER_PERSON>."
    assert sortie.retrouves == (0,)  # rattaché au nom vérifié, jamais à un indice inventé


def test_masqueur_reel_n_ajoute_rien(ids) -> None:
    e = _Enregistreur()
    assert masqueur_reel("Merci à Lina.", ids, "fr", portillon=e.gate, masque=e.mask) is None
    assert e.portillon == [NOM, EMAIL]


def test_mots_du_nom_seulement_depuis_les_noms(ids) -> None:
    e = _Enregistreur()
    autres = ids + [_vi(IdentifierKind.handle, "lina_pseudo"),
                    _vi(IdentifierKind.name, "Lina de Testeur-Martin")]
    masqueur_nom_seul("rien", autres, "fr", portillon=e.gate, masque=e.mask)
    assert e.portillon == [NOM, EMAIL, "lina_pseudo", "Lina de Testeur-Martin",
                           "Lina", "Testeur", "Martin"]


# --- Travailleur ---------------------------------------------------------------------
def _entree(ids, *resultats) -> dict:
    return entree_travailleur(user_id=USER, instantane={"results": list(resultats)},
                              identifiants=ids, date_ingestion=QUAND)


def test_travailleur_transmet_le_masqueur_nom_seul(ids) -> None:
    sortie = executer(_entree(ids, MERCI), masquer=faux_masqueur,
                      masquer_nom_seul=faux_masqueur_mots, classer=FauxClasseur())
    resultat = lire_sortie(json.loads(json.dumps(sortie)))
    assert len(resultat.trouvailles) == 1
    assert resultat.bilan.nom_seul == 1
    assert "lina" not in json.dumps(sortie, ensure_ascii=False).casefold()


def test_sortie_ancienne_sans_compte_nom_seul_lue() -> None:
    bilan = {"captures": 1, "vides": 0, "ecartees_identite": 1, "sans_donnee_utilisateur": 0,
             "bloquees": 0, "classees": 0, "replis": 0}
    assert lire_sortie({"trouvailles": [], "bilan": bilan}).bilan.nom_seul == 0


# --- Routes --------------------------------------------------------------------------
class LanceurNomSeul:
    def lancer(self, entree, *, progression, fin) -> None:
        fin(lire_sortie(executer(entree, masquer=faux_masqueur,
                                 masquer_nom_seul=faux_masqueur_mots, classer=FauxClasseur(),
                                 progression=progression)), None)


@pytest.fixture
def client(tmp_path) -> TestClient:
    sessions = FaussesSessions({SESSION: {
        "identity": {"name": NOM, "email": EMAIL, "phone": None}, "selected_candidates": []}})
    sessions.instantanes[SESSION] = {"results": [ANNUAIRE, CLUB, MERCI, FRAGMENT, SANS_NOM]}
    services = ServicesAnalyse(
        registre=RegistreAnalyses(), sessions=sessions, lanceur=LanceurNomSeul(),
        journal=JournalAnalyse(tmp_path / "decisions.jsonl"),
        cles=lambda: CLES, horloge=lambda: QUAND, masquage_disponible=lambda: True)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[obtenir_services] = lambda: services
    client = TestClient(app)
    assert client.post(f"/api/analyse/{SESSION}").status_code == 202
    return client


def test_etat_expose_le_bilan_en_comptes(client) -> None:
    etat = client.get(f"/api/analyse/{SESSION}/etat").json()
    bilan = etat["bilan"]
    assert set(bilan) == {f.name for f in fields(Bilan)}
    assert all(isinstance(v, int) for v in bilan.values())
    assert bilan["captures"] == 5
    assert bilan["nom_seul"] == 2
    assert bilan["ecartees_identite"] == 2
    assert vue_etat(None)["bilan"] is None


def test_trouvailles_marquent_nom_seul_seulement_si_concernees(client) -> None:
    reponse = client.get(f"/api/analyse/{SESSION}/trouvailles")
    assert "lina" not in reponse.text.casefold()
    par_domaine = {t["domaine"]: t for t in reponse.json()["trouvailles"]}
    assert par_domaine["club.example"]["nom_seul"] is True
    assert par_domaine["merci.example"]["nom_seul"] is True
    assert "nom_seul" not in par_domaine["annuaire.example"]
    assert par_domaine["club.example"]["probabilite"] == 0.0


def test_decision_moi_puis_pas_moi_sur_nom_seul(client) -> None:
    trouvailles = client.get(f"/api/analyse/{SESSION}/trouvailles").json()["trouvailles"]
    club = next(t for t in trouvailles if t["domaine"] == "club.example")
    risque = client.get(f"/api/analyse/{SESSION}/risque").json()["evaluation"]
    assert club["id"] not in {c["finding_id"] for c in risque["contributions"]}

    chemin = f"/api/analyse/{SESSION}/trouvailles/{club['id']}/decision"
    moi = client.put(chemin, json={"decision": "moi"}).json()
    assert (moi["statut"], moi["probabilite"], moi["nom_seul"]) == ("confirmed", 0.85, True)
    risque = client.get(f"/api/analyse/{SESSION}/risque").json()["evaluation"]
    assert club["id"] in {c["finding_id"] for c in risque["contributions"]}

    assert client.put(chemin, json={"decision": "pas_moi"}).json()["statut"] == "rejected"
    risque = client.get(f"/api/analyse/{SESSION}/risque").json()["evaluation"]
    assert club["id"] not in {c["finding_id"] for c in risque["contributions"]}


def test_relance_reprend_la_confirmation_a_0_85(client) -> None:
    trouvailles = client.get(f"/api/analyse/{SESSION}/trouvailles").json()["trouvailles"]
    club = next(t for t in trouvailles if t["domaine"] == "club.example")
    client.put(f"/api/analyse/{SESSION}/trouvailles/{club['id']}/decision",
               json={"decision": "moi"})
    assert client.post(f"/api/analyse/{SESSION}").status_code == 202
    apres = client.get(f"/api/analyse/{SESSION}/trouvailles").json()["trouvailles"]
    repris = next(t for t in apres if t["id"] == club["id"])
    assert (repris["statut"], repris["probabilite"]) == ("confirmed", 0.85)
