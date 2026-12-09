"""Marqueur de simulation (FR-P07, critère §11 « 100 % marqués »), sans LLM.

Chaque message produit par gabarit (8 types × 5 niveaux × FR/EN = 80) porte
l'en-tête `X-PrivacyGuard-Simulation` = `simulation_id` et le bandeau visible en tête
du corps, AVANT et APRÈS `assembler()`. Le contrôle final ne signale rien.
"""

from __future__ import annotations

import itertools

import pytest

from app.persona.categories_particulieres import detecter_texte

from .outils import JETONS_PERSONA, LANGUES, LIEN, NIVEAUX, TYPES, USER, VALEURS, charger, horloge

COMBINAISONS = list(itertools.product(TYPES, NIVEAUX, LANGUES))


def moteur():
    return charger("app.simulation_engine.moteur")


def _generer(m, t: str, d: int, lang: str, sid: str | None = None):
    return m.generer_depuis_gabarit(
        USER, t, d, lang, simulation_id=sid or f"sim-{t.replace('_', '-')}-{d}-{lang}",
        jetons_autorises=JETONS_PERSONA, horloge=horloge)


def test_all_eighty_template_messages_are_marked() -> None:
    m = moteur()
    from app.contracts_models.simulation import SIMULATION_HEADER, SimulationMessage

    gabarits = charger("app.simulation_engine.gabarits")
    assemblage = charger("app.simulation_engine.assemblage")
    marques = 0
    for t, d, lang in COMBINAISONS:
        msg = _generer(m, t, d, lang)
        msg = SimulationMessage.model_validate_json(msg.model_dump_json())   # contrat I-12
        bandeau = gabarits.charger_gabarits(lang).bandeau
        assert msg.marker.header_name == SIMULATION_HEADER
        assert msg.marker.header_value == msg.simulation_id
        assert msg.marker.banner == bandeau and msg.body.startswith(bandeau + "\n")
        envoi = assemblage.assembler(msg, {j: VALEURS[j] for j in msg.tokens_used}, LIEN)
        assert envoi.en_tetes[SIMULATION_HEADER] == msg.simulation_id
        assert envoi.corps.startswith(bandeau + "\n")
        marques += 1
    assert marques == len(COMBINAISONS) == 80          # 100 %


def test_header_value_follows_simulation_id() -> None:
    m = moteur()
    a = _generer(m, "colis", 3, "fr", "sim-a1")
    b = _generer(m, "colis", 3, "fr", "sim-b2")
    assert (a.marker.header_value, b.marker.header_value) == ("sim-a1", "sim-b2")
    # seul l'identifiant (et donc l'en-tête) change
    assert a.model_copy(update={"simulation_id": "sim-b2", "marker": b.marker}) == b


def test_template_message_metadata() -> None:
    m = moteur()
    gabarits = charger("app.simulation_engine.gabarits")
    msg = _generer(m, "banque_fictive", 4, "en")
    assert msg.generation == "gabarit" and msg.model is None and msg.fallback_reason is None
    assert msg.templates_version == gabarits.VERSION_GABARITS
    assert msg.templates_fingerprint == gabarits.EMPREINTES_GABARITS["en"]
    assert msg.generated_at == horloge() and msg.user_id == USER
    org = gabarits.charger_gabarits("en").organismes["banque_fictive"]
    assert (msg.sender_display, msg.sender_domain) == (org.nom, org.domaine)
    assert len(msg.clues) == len(gabarits.charger_gabarits("en").niveau(
        "banque_fictive", 4).indices)


def test_generation_is_deterministic() -> None:
    m = moteur()
    assert _generer(m, "code_qr", 5, "fr") == _generer(m, "code_qr", 5, "fr")


def test_tokens_not_allowed_are_refused() -> None:
    m = moteur()
    gabarits = charger("app.simulation_engine.gabarits")
    requis = gabarits.charger_gabarits("fr").jetons_requis("reseau_social", 5)
    assert requis
    with pytest.raises(ValueError):
        m.generer_depuis_gabarit(USER, "reseau_social", 5, "fr", simulation_id="sim-x",
                                 jetons_autorises=(), horloge=horloge)
    # le niveau 1 n'a besoin d'aucun jeton
    assert _generer(m, "reseau_social", 1, "fr").tokens_used == []


def test_final_check_is_clean_on_every_template_message() -> None:
    m = moteur()
    controles = charger("app.simulation_engine.controles")
    for t, d, lang in COMBINAISONS:
        msg = _generer(m, t, d, lang)
        assert controles.controler_message(msg) == [], (t, d, lang)
        for texte in (msg.subject, msg.body, msg.sender_display):
            assert detecter_texte(texte) is None


@pytest.mark.parametrize("champ, valeur, motif", [
    ("body", "Votre compte PayPa1 est suspendu.", "marque_reelle"),
    ("subject", "Rappel Gooogle", "marque_reelle"),
    ("sender_domain", "secure-paypal.test", "marque_reelle"),
    ("sender_display", "Banque DHL", "marque_reelle"),
    ("body", "Votre dossier médical est prêt.", "categorie_particuliere"),
    ("subject", "Your health insurance", "categorie_particuliere"),
])
def test_final_check_flags_real_brand_and_special_category(
        champ: str, valeur: str, motif: str) -> None:
    m = moteur()
    controles = charger("app.simulation_engine.controles")
    msg = _generer(m, "colis", 1, "fr")
    if champ == "body":
        valeur = msg.body + "\n" + valeur
    falsifie = msg.model_copy(update={champ: valeur, "clues": []})
    assert motif in controles.controler_message(falsifie)
