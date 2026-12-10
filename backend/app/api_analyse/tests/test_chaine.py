"""Chaîne d'analyse : collecte → masquage → classement → identité → trouvailles.

Données inventées ; masqueur et classeur doublés (aucun modèle, aucun Presidio).
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.contracts_models import FindingCategory, FindingStatus
from app.er import DecisionEr, JournalDecisionsMemoire, ReponseUtilisateur
from app.integration import SIGNAL_NOM_SEUL, depuis_results_json
from app.risk import EntreeRisque, simuler_actions

from ..chaine import LONGUEUR_EXTRAIT, Masquage, analyser, appliquer_journal, extrait
from ..profil import profil_entite
from .conftest import EMAIL, NOM, PSEUDO, QUAND, USER, FauxClasseur, faux_masqueur


def _captures(instantane):
    return depuis_results_json(instantane, user_id=USER, date_ingestion=QUAND)


def _analyser(instantane, identifiants, classeur=None, **kwargs):
    return analyser(_captures(instantane), identifiants, profil_entite(identifiants),
                    user_id=USER, masquer=faux_masqueur, classer=classeur or FauxClasseur(),
                    **kwargs)


def _valeurs(identifiants):
    return [i.value.casefold() for i in identifiants]


def test_aucune_valeur_en_clair_dans_les_trouvailles(instantane, identifiants) -> None:
    resultat = _analyser(instantane, identifiants)
    assert resultat.trouvailles
    for t in resultat.trouvailles:
        texte = t.finding.model_dump_json().casefold()
        for valeur in _valeurs(identifiants):
            assert valeur not in texte


def test_le_classeur_ne_recoit_que_du_texte_masque(instantane, identifiants) -> None:
    classeur = FauxClasseur()
    _analyser(instantane, identifiants, classeur)
    assert classeur.recus
    for texte in classeur.recus:
        for valeur in _valeurs(identifiants):
            assert valeur not in texte.casefold()


def test_trouvaille_de_decouverte_classee_et_retenue(instantane, identifiants) -> None:
    resultat = _analyser(instantane, identifiants)
    annuaire = [t for t in resultat.trouvailles if t.finding.source.domain == "annuaire.example"]
    assert len(annuaire) == 1
    finding = annuaire[0].finding
    assert finding.category is FindingCategory.contact
    assert finding.status in {FindingStatus.confirmed, FindingStatus.to_review}
    assert finding.user_id == USER
    assert "<USER_EMAIL>" in finding.masked_excerpt


def test_le_chemin_d_url_n_est_jamais_garde(instantane, identifiants) -> None:
    resultat = _analyser(instantane, identifiants)
    for t in resultat.trouvailles:
        assert t.finding.source.url == f"https://{t.finding.source.domain}/"


def test_contenu_d_un_profil_non_confirme_reste_a_revoir(instantane, identifiants) -> None:
    resultat = _analyser(instantane, identifiants)
    post = [t for t in resultat.trouvailles if t.finding.source.domain == "social.example"]
    assert len(post) == 1
    assert post[0].finding.status is FindingStatus.to_review
    assert post[0].publiee_le == datetime(2026, 11, 2, 10, 0, tzinfo=UTC)


def test_decouverte_sans_rapport_ecartee_par_l_identite(instantane, identifiants) -> None:
    classeur = FauxClasseur()
    resultat = _analyser(instantane, identifiants, classeur)
    assert all(t.finding.source.domain != "blog.example" for t in resultat.trouvailles)
    assert resultat.bilan.ecartees_identite >= 1
    # Les captures classées par une règle ne partent pas vers le modèle.
    assert len(classeur.recus) == resultat.bilan.classees - resultat.bilan.regles


def test_contenu_sans_donnee_de_l_utilisateur_ne_part_nulle_part(identifiants) -> None:
    # Un contenu de ses comptes passe l'identité par provenance ; le portillon l'arrête.
    instantane = {"agent_runs": [{"platform": "Facebook", "posts": [
        {"text": "Une belle journée au bord de la mer.", "date": "2026-11-03 08:00:00",
         "url": "https://social.example/p/3"}]}]}
    classeur = FauxClasseur()
    resultat = _analyser(instantane, identifiants, classeur)
    assert resultat.trouvailles == []
    assert resultat.bilan.sans_donnee_utilisateur == 1
    assert classeur.recus == []


def test_nom_seul_a_revoir_sans_poids(identifiants) -> None:
    # Le nom seul ne suffit pas au barème ; la règle nom_seul garde la capture « à revoir »,
    # avec une probabilité 0,0 : elle est montrée mais ne compte pas dans le risque.
    instantane = {"results": [{"title": NOM, "url": "https://ailleurs.example/x",
                               "domain": "ailleurs.example", "snippet": "habite très loin"}]}
    classeur = FauxClasseur()
    resultat = _analyser(instantane, identifiants, classeur)
    assert len(resultat.trouvailles) == 1
    finding = resultat.trouvailles[0].finding
    assert finding.status is FindingStatus.to_review
    assert SIGNAL_NOM_SEUL in finding.er.signals
    assert finding.er.probability == 0.0
    assert resultat.bilan.ecartees_identite == 0
    assert resultat.bilan.nom_seul == 1
    entrees = [EntreeRisque(finding=finding, publiee_le=None)]
    evaluation = simuler_actions(USER, entrees, [], types_persona=None, horloge=lambda: QUAND)
    assert evaluation.contributions == []


def test_texte_vide_ignore(instantane, identifiants) -> None:
    resultat = _analyser(instantane, identifiants)
    assert resultat.bilan.vides >= 1


def test_document_mal_masque_bloque_avant_le_modele(instantane, identifiants) -> None:
    def masqueur_fuyant(texte, ids, lang):
        return Masquage(texte=f"contact : autre.adresse@exemple.test {texte}", retrouves=(0,))

    classeur = FauxClasseur()
    resultat = analyser(_captures(instantane), identifiants, profil_entite(identifiants),
                        user_id=USER, masquer=masqueur_fuyant, classer=classeur)
    assert classeur.recus == []
    assert resultat.trouvailles == []
    assert resultat.bilan.bloquees >= 1


def test_repli_du_classement_compte(instantane, identifiants) -> None:
    resultat = _analyser(instantane, identifiants, FauxClasseur(repli=True))
    assert resultat.trouvailles
    assert resultat.bilan.replis == resultat.bilan.classees - resultat.bilan.regles
    assert all(t.finding.category is FindingCategory.other
               for t in resultat.trouvailles if t.regle is None)


def test_identifiants_retrouves_transmis(instantane, identifiants) -> None:
    resultat = _analyser(instantane, identifiants)
    annuaire = next(t for t in resultat.trouvailles
                    if t.finding.source.domain == "annuaire.example")
    assert set(annuaire.identifiants) == {0, 1, 2}
    assert annuaire.fetched_at == QUAND


def test_identifiants_stables_et_uniques(instantane, identifiants) -> None:
    a = [t.finding.id for t in _analyser(instantane, identifiants).trouvailles]
    b = [t.finding.id for t in _analyser(instantane, identifiants).trouvailles]
    assert a == b
    assert len(set(a)) == len(a)


def test_progression_jusqu_au_total(instantane, identifiants) -> None:
    vus: list[tuple[int, int]] = []
    _analyser(instantane, identifiants, progression=lambda f, t: vus.append((f, t)))
    assert vus
    total = vus[-1][1]
    assert vus[-1] == (total, total)
    assert [f for f, _ in vus] == sorted(f for f, _ in vus)


def test_journal_des_decisions_applique(instantane, identifiants) -> None:
    resultat = _analyser(instantane, identifiants)
    post = next(t for t in resultat.trouvailles if t.finding.source.domain == "social.example")
    journal = JournalDecisionsMemoire()
    journal.enregistrer(ReponseUtilisateur(user_id=USER, content_hash=post.finding.capture_hash,
                                           decision=DecisionEr.rejete, horodatage=QUAND))
    apres = appliquer_journal(resultat.trouvailles, journal, user_id=USER)
    statuts = {t.finding.id: t.finding.status for t in apres}
    assert statuts[post.finding.id] is FindingStatus.rejected
    assert len(apres) == len(resultat.trouvailles)


def test_extrait_borne_sans_jeton_coupe() -> None:
    texte = "a" * (LONGUEUR_EXTRAIT - 3) + " <USER_EMAIL> fin"
    sortie = extrait(texte)
    assert len(sortie) <= LONGUEUR_EXTRAIT + 1
    assert sortie.endswith("…")
    assert "<USER" not in sortie
    assert extrait("  court\n\ttexte  ") == "court texte"


def test_aucun_identifiant_personnel_dans_les_ids(instantane, identifiants) -> None:
    for t in _analyser(instantane, identifiants).trouvailles:
        assert PSEUDO not in t.finding.id and EMAIL not in t.finding.id
