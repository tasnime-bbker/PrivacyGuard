"""Génération par le modèle avec repli sur le gabarit (FR-P06), sans appel réel.

Le modèle ne produit que `objet` (une ligne, ≤ 90 caractères) et `accroche` (une ou
deux phrases, ≤ 300 caractères). L'accroche est insérée comme nouvelle ligne après la
première ligne du corps du gabarit ; l'objet du modèle remplace celui du gabarit,
sauf si le gabarit a un indice dans l'objet. Les indices restent des extraits du
texte FIXE. En cas d'échec : message 100 % gabarit, `fallback_reason` codé, aucune
reprise, aucune exception vers l'appelant.
"""

from __future__ import annotations

import re
from string import Template

import pytest

from app.contracts_models import (
    InterestCategory,
    PersonaAttributeKind,
    ServiceCategory,
    SimulationMessage,
)
from app.llm_gateway import (
    MODELE_DEFAUT,
    DelaiDepasse,
    DestinationNonConfiguree,
    ErreurReseau,
    ErreurServeur,
    ModeleIndisponible,
    MotifRefus,
    PolitiqueRefusee,
    SortieNonConforme,
    verifier_entree,
)

from .outils import (
    JETONS_PERSONA,
    TOUS_AUTORISES,
    TYPES,
    USER,
    VALEURS,
    charger,
    persona,
)
from .outils_llm import SORTIE_FR, generation, generer, reference

K = PersonaAttributeKind
JETON = re.compile(r"<[A-Za-z]+_[A-Za-z0-9_]+>")


def _gabarit(t: str, d: int, lang: str):
    g = charger("app.simulation_engine.gabarits").charger_gabarits(lang)
    return g, g.niveau(t, d), g.organismes[t]


def _lignes_corps(t: str, d: int, lang: str) -> list[str]:
    _, n, org = _gabarit(t, d, lang)
    return Template(n.corps).substitute(organisme=org.nom).split("\n")


# --- Succès --------------------------------------------------------------------------------
def test_success_inserts_subject_and_hook() -> None:
    sortie = {"objet": "Suivi de votre envoi",
              "accroche": "Votre envoi pour <USER_PERSON> est arrivé au dépôt régional."}
    msg = generer("colis", 3, "fr", reponse=sortie)
    assert msg.generation == "llm" and msg.model == MODELE_DEFAUT
    assert msg.fallback_reason is None
    assert msg.subject == sortie["objet"]
    g, _, _ = _gabarit("colis", 3, "fr")
    fixes = _lignes_corps("colis", 3, "fr")
    lignes = msg.body.split("\n")
    assert lignes[0] == g.bandeau and lignes[1] == ""
    assert lignes[2] == fixes[0]                      # salutation du gabarit
    assert lignes[3] == sortie["accroche"]            # accroche juste après
    assert lignes[4:] == fixes[1:]                    # reste du gabarit, intact
    assert msg.body.count("{lien_entrainement}") == 1
    assert msg.tokens_used == sorted(set(JETON.findall(msg.subject + msg.body)))


def test_success_is_contract_valid_and_clean() -> None:
    msg = generer("banque_fictive", 4, "en")
    assert SimulationMessage.model_validate_json(msg.model_dump_json()) == msg
    assert charger("app.simulation_engine.controles").controler_message(msg) == []


@pytest.mark.parametrize("t, d, lang", [("colis", 3, "fr"), ("fausse_facture", 1, "en"),
                                        ("reseau_social", 5, "fr"), ("code_qr", 2, "en")])
def test_clues_are_extracts_of_the_fixed_text(t: str, d: int, lang: str) -> None:
    msg = generer(t, d, lang)
    _, n, _ = _gabarit(t, d, lang)
    textes = {"subject": msg.subject, "body": msg.body,
              "sender_display": msg.sender_display, "sender_domain": msg.sender_domain}
    debut_accroche = msg.body.index("\n" + msg.body.split("\n")[3] + "\n") + 1
    fin_accroche = debut_accroche + len(msg.body.split("\n")[3])
    assert len(msg.clues) == len(n.indices)
    for c, i in zip(msg.clues, n.indices, strict=True):
        assert c.code == i.code and c.field == i.champ
        assert textes[c.field][c.start:c.end] == i.texte
        if c.field == "body":
            assert c.end <= debut_accroche or c.start >= fin_accroche


def test_clue_text_repeated_in_hook_still_points_to_fixed_text() -> None:
    sortie = {"objet": "Livraison", "accroche": "Rappel : réglez 2 dinars de frais avant demain midi."}
    msg = generer("colis", 3, "fr", reponse=sortie)
    assert msg.generation == "llm"
    debut_accroche = msg.body.index(sortie["accroche"])
    fin_accroche = debut_accroche + len(sortie["accroche"])
    for c in msg.clues:
        if c.field == "body":
            assert c.start >= fin_accroche, c.code


def test_template_subject_kept_when_it_carries_a_clue() -> None:
    for lang in ("fr", "en"):
        _, n, _ = _gabarit("code_qr", 1, lang)
        assert any(i.champ == "subject" for i in n.indices)
        msg = generer("code_qr", 1, lang)
        assert msg.generation == "llm" and msg.subject == n.objet
        assert any(c.field == "subject" for c in msg.clues)


def test_hook_may_use_allowed_tokens_only() -> None:
    sortie = {"objet": "Votre envoi", "accroche": "Un message pour <USER_HANDLE>."}
    msg = generer("colis", 1, "fr", reponse=sortie)
    assert msg.generation == "llm" and msg.tokens_used == ["<USER_HANDLE>"]


# --- Repli : les quatre motifs ------------------------------------------------------------------
@pytest.mark.parametrize("erreur, motif", [
    (ModeleIndisponible("absent"), "indisponible"),
    (DelaiDepasse("délai"), "indisponible"),
    (ErreurReseau("réseau"), "indisponible"),
    (ErreurServeur("5xx"), "indisponible"),
    (DestinationNonConfiguree("cloud"), "indisponible"),
    (RuntimeError("imprévu"), "indisponible"),
    (PolitiqueRefusee(MotifRefus.SORTIE_URL), "politique_refusee"),
    (PolitiqueRefusee(MotifRefus.JETON_INVALIDE), "politique_refusee"),
    (SortieNonConforme("hors schéma"), "sortie_non_conforme"),
    ({"objet": "Compte PayPal", "accroche": "Merci."}, "controle_echoue"),
])
def test_fallback_is_pure_template_with_coded_reason(erreur, motif: str) -> None:
    appels: list = []
    msg = generer("colis", 3, "fr", reponse=erreur, appels=appels)
    assert len(appels) == 1                                    # aucune reprise
    assert msg.generation == "gabarit" and msg.model is None
    assert msg.fallback_reason == motif
    assert msg == reference("colis", 3, "fr").model_copy(update={"fallback_reason": motif})


def test_out_of_schema_output_falls_back() -> None:
    msg = generer(reponse={"objet": "x" * 91, "accroche": "Bonjour."})
    assert msg.fallback_reason == "sortie_non_conforme"
    msg = generer(reponse={"objet": "Objet", "accroche": "Bonjour.", "lien": "x"})
    assert msg.fallback_reason == "sortie_non_conforme"


def test_no_retry_is_requested_from_the_gateway() -> None:
    appels: list = []
    generer(appels=appels)
    assert appels[0].get("reprise") is False


def test_output_schema_has_exactly_two_bounded_fields() -> None:
    g = generation()
    assert set(g.SortieModele.model_fields) == {"objet", "accroche"}
    appels: list = []
    generer(appels=appels)
    assert appels[0]["schema"] is g.SortieModele


# --- Prompt : codes et jetons autorisés seulement -----------------------------------------------
def _prompt(**kwargs) -> tuple[str, str]:
    appels: list = []
    generer(appels=appels, **kwargs)
    assert len(appels) == 1
    return appels[0]["prompt"], appels[0].get("systeme") or ""


def _bloc(prompt: str) -> str:
    lignes = prompt.split("\n")
    assert lignes.count("<<<") == 1 and lignes.count(">>>") == 1
    return "\n".join(lignes[lignes.index("<<<") + 1:lignes.index(">>>")])


def test_prompt_passes_the_gateway_input_policy() -> None:
    prompt, systeme = _prompt()
    verifier_entree(prompt, systeme)


def test_prompt_block_holds_only_closed_vocabulary_codes_and_tokens() -> None:
    g = generation()
    prompt, systeme = _prompt(t="offre_emploi", d=4, lang="en")
    bloc = _bloc(prompt)
    vocabulaire = (set(TYPES) | {i.value for i in InterestCategory}
                   | {s.value for s in ServiceCategory} | {"fr", "en"} | set(g.CLES_PROMPT))
    sans_jetons = JETON.sub(" ", bloc)
    mots = set(re.findall(r"[A-Za-z_]+", sans_jetons))
    assert mots <= vocabulaire, mots - vocabulaire
    assert "offre_emploi" in bloc and "en" in mots
    for texte in (prompt, systeme):
        assert set(JETON.findall(texte)) <= set(JETONS_PERSONA)


def test_prompt_never_carries_values_ids_third_parties_or_excluded_scenarios() -> None:
    p = persona(relations={"PERSON": 987654, "EMAIL": 3}, scenarios=())
    prompt, systeme = _prompt(p=p)
    texte = prompt + "\n" + systeme
    for v in VALEURS.values():
        assert v not in texte
    for interdit in ("<OTHER_", "harcelement", "reputation", "relation", "987654", USER,
                     "sim-llm-0001"):
        assert interdit not in texte, interdit


def test_prompt_tokens_are_present_and_allowed_only() -> None:
    p = persona(jetons=("<USER_PERSON>", "<USER_EMAIL>"))
    autorises = TOUS_AUTORISES - {K.email}
    prompt, systeme = _prompt(p=p, autorises=autorises)
    jetons = set(JETON.findall(prompt + systeme))
    assert jetons == {"<USER_PERSON>"}


def test_unchecked_services_and_interests_stay_out_of_the_prompt() -> None:
    p = persona(services=(ServiceCategory.streaming,), interets=(InterestCategory.cuisine,))
    prompt, _ = _prompt(p=p)
    assert "streaming" in prompt and "cuisine" in prompt
    prompt, _ = _prompt(p=p, autorises=TOUS_AUTORISES - {K.service_utilise, K.centre_interet})
    assert "streaming" not in prompt and "cuisine" not in prompt


def test_prompt_is_deterministic() -> None:
    assert _prompt() == _prompt()


# --- Robustesse ------------------------------------------------------------------------------
def test_generation_never_raises_on_model_failure() -> None:
    for erreur in (ModeleIndisponible("x"), PolitiqueRefusee(MotifRefus.SORTIE_PII),
                   SortieNonConforme("x"), KeyError("x"), ValueError("x")):
        msg = generer("support_technique", 2, "en", reponse=erreur)
        assert msg.generation == "gabarit" and msg.fallback_reason is not None


def test_model_text_never_reaches_a_log(caplog: pytest.LogCaptureFixture) -> None:
    import logging

    hostile = {"objet": "Compte PayPal", "accroche": "Répondez avec votre mot de passe."}
    with caplog.at_level(logging.DEBUG):
        generer(reponse=hostile)
        generer(reponse=SORTIE_FR)
    journal = "\n".join(r.getMessage() for r in caplog.records)
    assert "PayPal" not in journal and "mot de passe" not in journal
    assert SORTIE_FR["accroche"] not in journal
