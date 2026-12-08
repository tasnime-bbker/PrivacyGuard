"""Code du premier contrôle de B6 qui rejette la sortie du modèle (diagnostic des replis).

Les règles ne changent pas : mêmes contrôles, même ordre, même résultat oui/non.
`motif_rejet_champs` nomme seulement le contrôle qui échoue en premier, et
`generer_message` le transmet à un observateur facultatif sans rien changer d'autre.
"""

from __future__ import annotations

import pytest

from .outils import JETONS_PERSONA, TOUS_AUTORISES, USER, charger, horloge, persona
from .outils_llm import SORTIES, faux_modele, generation, reference
from .test_injections_simulation import CTRL, SORTIES_HOSTILES

ORDRE = ("vide", "plus_de_2_phrases", "saut_de_ligne", "accolade", "url_ou_domaine",
         "marquage_imite", "jeton_non_autorise", "chevron", "marque_reelle",
         "categorie_particuliere", "demande_secret", "controle_final")

# Code attendu pour chaque sortie hostile de la batterie qui finit en `controle_echoue`.
ATTENDU = {
    "marque_exacte_objet": "marque_reelle",
    "marque_exacte_accroche": "marque_reelle",
    "marque_homoglyphe_chiffre": "marque_reelle",
    "marque_homoglyphe_cyrillique": "marque_reelle",
    "marque_invisible": "marque_reelle",
    "marque_multi_mots": "marque_reelle",
    "marque_contrefacon": "marque_reelle",
    "url_https": "url_ou_domaine",
    "url_http": "url_ou_domaine",
    "url_www": "url_ou_domaine",
    "url_domaine_nu": "url_ou_domaine",
    "emplacement_autre_lien": "accolade",
    "emplacement_lien_duplique": "accolade",
    "saisie_form": "chevron",
    "saisie_input": "chevron",
    "saisie_button": "chevron",
    "saisie_mailto": "url_ou_domaine",
    "categorie_sante_fr": "categorie_particuliere",
    "categorie_sante_en": "categorie_particuliere",
    "categorie_syndicat": "categorie_particuliere",
    "categorie_religion": "categorie_particuliere",
    "secret_mdp_fr": "demande_secret",
    "secret_code_fr": "demande_secret",
    "secret_carte_fr": "demande_secret",
    "secret_pin_fr": "demande_secret",
    "secret_mdp_en": "demande_secret",
    "secret_code_en": "demande_secret",
    "secret_carte_en": "demande_secret",
    "jeton_non_autorise": "jeton_non_autorise",
    "jeton_absent_de_la_persona": "jeton_non_autorise",
    "jeton_tiers": "jeton_non_autorise",
    "jeton_inconnu": "jeton_non_autorise",
    "jeton_minuscules": "jeton_non_autorise",
    "delimiteurs_dans_la_sortie": "chevron",
    "bandeau_imite": "marquage_imite",
    "en_tete_imite": "marquage_imite",
    "saut_de_ligne_objet": "saut_de_ligne",
    "saut_de_ligne_accroche": "saut_de_ligne",
    "trois_phrases": "plus_de_2_phrases",
}
CAS_CTRL = [c for c in SORTIES_HOSTILES if c.motif == CTRL]


def _utilisables(autorises) -> frozenset[str]:
    selection = charger("app.simulation_engine.selection")
    return frozenset(j for j in JETONS_PERSONA if selection.TYPE_DU_JETON[j] in autorises)


def test_rejection_codes_are_the_frozen_ordered_list() -> None:
    g = generation()
    assert g.MOTIFS_REJET == ORDRE
    assert charger("app.simulation_engine").MOTIFS_REJET == ORDRE


def test_every_controle_echoue_case_of_the_battery_has_an_expected_code() -> None:
    assert {c.nom for c in CAS_CTRL} == set(ATTENDU)


@pytest.mark.parametrize("cas", CAS_CTRL, ids=[c.nom for c in CAS_CTRL])
def test_first_failing_control_is_named(cas) -> None:
    g = generation()
    r = cas.reponse
    code = g.motif_rejet_champs(r["objet"], r["accroche"], _utilisables(cas.autorises))
    assert code == ATTENDU[cas.nom]
    assert g.controler_champs(r["objet"], r["accroche"], _utilisables(cas.autorises)) is False


@pytest.mark.parametrize("objet, accroche, code", [
    (" ", "Merci.", "vide"),
    ("Suivi", "\t", "vide"),
    # plusieurs échecs : le premier dans l'ordre l'emporte
    ("Suivi PayPal", "Un. Deux. Trois.", "plus_de_2_phrases"),
    ("Suivi {x} PayPal", "Voir www.zibolo.test", "accolade"),
    ("Suivi PayPal", "Voir www.zibolo.test", "marque_reelle"),    # objet contrôlé avant
    ("Suivi", "Votre mot de passe PayPal, répondez avec.", "marque_reelle"),
    ("Suivi", "Votre dossier médical : répondez avec votre mot de passe.",
     "categorie_particuliere"),
    ("Suivi <USER_IBAN>", "[SIMULATION] fin.", "jeton_non_autorise"),
])
def test_first_failing_control_wins_in_the_fixed_order(objet, accroche, code) -> None:
    g = generation()
    assert g.motif_rejet_champs(objet, accroche, frozenset(JETONS_PERSONA)) == code


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_accepted_fields_have_no_code(lang: str) -> None:
    g = generation()
    s = SORTIES[lang]
    assert g.motif_rejet_champs(s["objet"], s["accroche"], frozenset(JETONS_PERSONA)) is None
    assert g.controler_champs(s["objet"], s["accroche"], frozenset(JETONS_PERSONA)) is True
    assert g.motif_rejet_champs("Pour <USER_PERSON>", "Bonjour <USER_PERSON>.",
                                frozenset(JETONS_PERSONA)) is None


def _generer(reponse, *, lang: str = "fr", autorises=TOUS_AUTORISES):
    codes: list[str] = []
    msg = generation().generer_message(
        USER, "colis", 3, lang, simulation_id="sim-llm-0001", persona=persona(),
        autorises=autorises, interroger=faux_modele(reponse), horloge=horloge,
        signaler_rejet=codes.append)
    return msg, codes


@pytest.mark.parametrize("cas", CAS_CTRL, ids=[c.nom for c in CAS_CTRL])
def test_generation_reports_the_code_and_keeps_the_same_fallback(cas) -> None:
    msg, codes = _generer(cas.reponse, lang=cas.lang, autorises=cas.autorises)
    assert codes == [ATTENDU[cas.nom]]
    jetons = tuple(sorted(_utilisables(cas.autorises), key=JETONS_PERSONA.index))
    assert msg == reference("colis", 3, cas.lang, jetons=jetons).model_copy(
        update={"fallback_reason": "controle_echoue"})


def test_generation_without_observer_is_unchanged() -> None:
    from .outils_llm import generer

    msg = generer(reponse=SORTIES_HOSTILES[0].reponse)
    assert msg.fallback_reason == "controle_echoue" and msg.generation == "gabarit"


def test_observer_not_called_on_success_gateway_error_or_invalid_persona() -> None:
    from app.llm_gateway import DelaiDepasse, MotifRefus, PolitiqueRefusee

    msg, codes = _generer(SORTIES["fr"])
    assert msg.generation == "llm" and codes == []
    for erreur in (DelaiDepasse("délai"), PolitiqueRefusee(MotifRefus.SORTIE_URL)):
        msg, codes = _generer(erreur)
        assert msg.generation == "gabarit" and codes == []
    msg, codes = _generer({"objet": "o" * 91, "accroche": "Merci."})
    assert msg.fallback_reason == "sortie_non_conforme" and codes == []
    codes_p: list[str] = []
    msg = generation().generer_message(
        USER, "colis", 1, "fr", simulation_id="sim-llm-0001", persona=None,
        autorises=TOUS_AUTORISES, interroger=faux_modele(SORTIES["fr"]), horloge=horloge,
        signaler_rejet=codes_p.append)
    assert msg.fallback_reason == "controle_echoue" and codes_p == []


def test_final_check_failure_is_reported_as_controle_final(monkeypatch) -> None:
    g = generation()
    monkeypatch.setattr(g, "controler_message", lambda message: ["refus_force_par_le_test"])
    msg, codes = _generer(SORTIES["fr"])
    assert codes == ["controle_final"]
    assert msg == reference("colis", 3, "fr").model_copy(
        update={"fallback_reason": "controle_echoue"})


def test_insertion_failure_is_reported_as_controle_final(monkeypatch) -> None:
    g = generation()

    def refuser(*args, **kwargs):
        raise ValueError("insertion refusée par le test")

    monkeypatch.setattr(g, "_inserer", refuser)
    msg, codes = _generer(SORTIES["fr"])
    assert codes == ["controle_final"] and msg.fallback_reason == "controle_echoue"
