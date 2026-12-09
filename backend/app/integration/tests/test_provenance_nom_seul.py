"""Règle « nom_seul » : une découverte rejetée par le barème mais qui porte un mot du
nom vérifié devient « à revoir », sans poids (probabilité 0,0).

Données INVENTÉES uniquement (nom fictif, domaines .example / .test).
"""

from __future__ import annotations

import pytest

from app.er import DecisionEr, ProfilUtilisateur
from app.integration import (
    SIGNAL_NOM_SEUL,
    KindCapture,
    contient_mot_du_nom,
    mots_du_nom,
    resoudre_entite_amont,
)

_PROFIL = ProfilUtilisateur(user_id="amont", names=frozenset({"Lina Testeur"}),
                            emails=frozenset({"lina.testeur@exemple.test"}))


def _decouverte(faire_amont, texte: str, profil: ProfilUtilisateur = _PROFIL):
    return resoudre_entite_amont(faire_amont(KindCapture.discovery, raw_text=texte), profil)


def _nom_seul(resultat) -> None:
    assert resultat.decision is DecisionEr.a_revoir
    assert SIGNAL_NOM_SEUL in resultat.er.signals
    assert resultat.er.probability == 0.0


# --- Tests 1 à 4 ---------------------------------------------------------------------
def test_nom_complet_sans_autre_identifiant_a_revoir(faire_amont) -> None:
    _nom_seul(_decouverte(faire_amont, "Lina Testeur, profil public sur un annuaire."))


def test_prenom_seul_a_revoir(faire_amont) -> None:
    _nom_seul(_decouverte(faire_amont, "Merci à Lina pour son aide."))


@pytest.mark.parametrize("texte", ["Linae est venue hier.", "Code Linabc123 expiré.",
                                   "Les testeurs sont prêts."])
def test_fragment_de_mot_rejete(faire_amont, texte) -> None:
    resultat = _decouverte(faire_amont, texte)
    assert resultat.decision is DecisionEr.rejete
    assert SIGNAL_NOM_SEUL not in resultat.er.signals


def test_sans_aucun_mot_du_nom_rejete(faire_amont) -> None:
    resultat = _decouverte(faire_amont, "Un billet sans rapport avec le sujet.")
    assert resultat.decision is DecisionEr.rejete


# --- Normalisation -------------------------------------------------------------------
@pytest.mark.parametrize(("nom", "texte"), [
    ("Lina Testeur", "TESTEUR a publié."),          # casse
    ("Léna Testeur", "lena, à la une."),            # accent dans le nom seulement
    ("Lena Testeur", "Léna, à la une."),            # accent dans le texte seulement
])
def test_casse_et_accents_ignores(faire_amont, nom, texte) -> None:
    profil = ProfilUtilisateur(user_id="amont", names=frozenset({nom}))
    _nom_seul(_decouverte(faire_amont, texte, profil))


def test_particules_et_mots_d_une_lettre_ignores(faire_amont) -> None:
    profil = ProfilUtilisateur(user_id="amont", names=frozenset({"Lina K. de Testeur Ben Al"}))
    for texte in ("La vitamine K est utile.", "Un mot de plus.", "Ben oui, al dente."):
        assert _decouverte(faire_amont, texte, profil).decision is DecisionEr.rejete
    assert mots_du_nom(["Lina K. de Testeur Ben Al"]) == ("Lina", "Testeur")
    toutes = "Zed De Du Des La Le El Ben Bin Bou Van Von Di Da Al Testeur"
    assert mots_du_nom([toutes]) == ("Zed", "Testeur")


def test_mots_du_nom_sans_doublon_et_stables() -> None:
    assert mots_du_nom(["Lina Testeur", "lina testeur", "Testeur-Martin"]) == (
        "Lina", "Testeur", "Martin")
    assert mots_du_nom([]) == ()


def test_contient_mot_du_nom_borne() -> None:
    assert contient_mot_du_nom("bonjour lina !", ["Lina Testeur"])
    assert contient_mot_du_nom("contact : lina_testeur", ["Lina Testeur"])
    assert not contient_mot_du_nom("linabc", ["Lina Testeur"])
    assert not contient_mot_du_nom("lina2", ["Lina Testeur"])


# --- Ce qui ne change pas ------------------------------------------------------------
def test_decision_du_bareme_inchangee_si_au_moins_a_revoir(faire_amont) -> None:
    resultat = _decouverte(faire_amont, "Lina Testeur : lina.testeur@exemple.test")
    assert resultat.decision in {DecisionEr.confirme, DecisionEr.a_revoir}
    assert SIGNAL_NOM_SEUL not in resultat.er.signals
    assert resultat.er.probability >= 0.5


def test_contenu_suit_toujours_la_provenance(faire_amont) -> None:
    amont = faire_amont(KindCapture.content, provenance_statut="confirmed",
                        raw_text="Lina en vacances.")
    resultat = resoudre_entite_amont(amont, _PROFIL)
    assert resultat.decision is DecisionEr.confirme
    assert SIGNAL_NOM_SEUL not in resultat.er.signals


def test_resolveur_injecte_rejete_puis_regle(faire_amont) -> None:
    from app.contracts_models import ErScore
    from app.er import ResultatEr

    def resolveur(capture, profil):
        return ResultatEr(er=ErScore(probability=0.25, signals={"employer": 0.25}),
                          decision=DecisionEr.rejete, contributions=())

    amont = faire_amont(KindCapture.discovery, raw_text="Testeur, au travail.")
    _nom_seul(resoudre_entite_amont(amont, _PROFIL, resolveur=resolveur))
