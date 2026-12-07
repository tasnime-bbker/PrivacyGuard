"""Moteur de bout en bout, avec masqueur, modèle et inspecteur SIMULÉS."""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime

import pytest

from app.contracts_models import FraudSignalName, FraudVerdict, RecommendationCode, Severity
from app.fraud import (
    ExpositionFixe,
    InspecteurFixe,
    MessageSuspect,
    SignauxTechniques,
    analyser_message,
    extraire_texte,
)
from app.fraud.linguistique import MARQUEUR_LIEN
from app.llm_gateway import DelaiDepasse

S = FraudSignalName
R = RecommendationCode
INSPECTION_OK = InspecteurFixe(SignauxTechniques(statut="ok"))
INSTANT = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def _analyser(message: MessageSuspect, masqueur, modele, **options) -> FraudVerdict:
    options.setdefault("inspecteur", INSPECTION_OK)
    return analyser_message(message, masqueur=masqueur, interroger=modele,
                            maintenant=lambda: INSTANT, analysis_id="an-test", **options)


def test_phishing_message(masqueur, faux_modele, fabrique_sortie, phishing_fr) -> None:
    faux_modele.sortie = fabrique_sortie(urgence=True, demande_identifiants=True,
                                         usurpation=True)
    inspecteur = InspecteurFixe(SignauxTechniques(statut="ok",
                                                  signaux=frozenset({S.url_non_chiffree})))
    verdict = _analyser(MessageSuspect(phishing_fr), masqueur, faux_modele,
                        inspecteur=inspecteur)
    assert verdict.score == 30 + 20 + 15 + 10
    assert verdict.level is Severity.critical
    assert [s.name for s in verdict.signals] == [
        S.demande_identifiants, S.usurpation, S.urgence, S.url_non_chiffree]
    assert verdict.linguistic_status == "ok"
    assert verdict.technical_status == "ok"
    assert verdict.bareme_version == "v2"  # barème du produit par défaut
    assert verdict.model is not None
    assert R.ne_pas_cliquer in verdict.recommendations
    assert R.changer_mot_de_passe in verdict.already_clicked
    assert verdict.analysed_at == INSTANT
    assert verdict.analysis_id == "an-test"


def test_legitimate_message(masqueur, faux_modele, legitime_fr) -> None:
    verdict = _analyser(MessageSuspect(legitime_fr), masqueur, faux_modele)
    assert verdict.score == 0
    assert verdict.level is Severity.low
    assert verdict.signals == []
    assert verdict.recommendations == [R.verifier_par_canal_officiel]


def test_model_receives_masked_text_without_links(masqueur, faux_modele, phishing_fr) -> None:
    _analyser(MessageSuspect(phishing_fr), masqueur, faux_modele)
    assert len(faux_modele.appels) == 1  # UN SEUL appel au modèle
    prompt = faux_modele.appels[0]["prompt"]
    assert "orvane-securite.test" not in prompt
    assert "support@orvane-aide.test" not in prompt
    assert "<OTHER_EMAIL_1>" in prompt
    assert MARQUEUR_LIEN in prompt


def test_user_identifiers_are_masked_and_correlated(
    masqueur, faux_modele, fabrique_trouvaille
) -> None:
    message = MessageSuspect(
        b"Bonjour Lina Testeur, rappelez-nous au +216 00 000 000.",
        identifiants=[{"kind": "name", "value": "Lina Testeur"},
                      {"kind": "phone", "value": "+216 00 000 000"}],
    )
    source = ExpositionFixe((fabrique_trouvaille("f-1", "tel. <USER_PHONE>"),))
    verdict = _analyser(message, masqueur, faux_modele, exposition=source)
    prompt = faux_modele.appels[0]["prompt"]
    assert "Lina Testeur" not in prompt and "<USER_PERSON>" in prompt
    assert [(m.finding_id, m.identifier_type) for m in verdict.exposure] == [("f-1", "PHONE")]
    assert verdict.score == 0  # l'exposition n'apporte aucun point (tous barèmes)


def test_masking_failure_never_calls_model(faux_modele, phishing_fr) -> None:
    def masqueur_en_panne(texte, identifiants, *, lang):
        raise RuntimeError("spaCy absent")

    inspecteur = InspecteurFixe(SignauxTechniques(statut="ok",
                                                  signaux=frozenset({S.hote_invalide})))
    verdict = _analyser(MessageSuspect(phishing_fr), masqueur_en_panne, faux_modele,
                        inspecteur=inspecteur)
    assert faux_modele.appels == []
    assert verdict.linguistic_status == "unavailable"
    assert verdict.model is None
    assert verdict.score == 15  # signaux techniques seuls


def test_model_unavailable_degrades_to_technical(masqueur, fabrique_modele, phishing_fr) -> None:
    inspecteur = InspecteurFixe(SignauxTechniques(
        statut="ok", signaux=frozenset({S.identifiants_dans_url, S.reply_to_different})))
    verdict = _analyser(MessageSuspect(phishing_fr), masqueur,
                        fabrique_modele(erreur=DelaiDepasse("x")), inspecteur=inspecteur)
    assert verdict.linguistic_status == "unavailable"
    assert verdict.score == 40
    assert verdict.level is Severity.medium


def test_inspector_crash_is_unavailable(masqueur, faux_modele, legitime_fr) -> None:
    def inspecteur_en_panne(contenu, kind):
        raise OSError("boom")

    verdict = _analyser(MessageSuspect(legitime_fr), masqueur, faux_modele,
                        inspecteur=inspecteur_en_panne)
    assert verdict.technical_status == "unavailable"


def test_inspection_runs_in_parallel_with_model(masqueur, fabrique_sortie, legitime_fr) -> None:
    pendant_modele = threading.Event()

    def modele(prompt, schema, **options):
        pendant_modele.set()
        return fabrique_sortie()

    def inspecteur(contenu, kind):
        # Attend que le modèle soit appelé : n'aboutit que si les deux se chevauchent
        # ou si l'inspection démarre avant (exécution parallèle, pas séquentielle après).
        ok = pendant_modele.wait(timeout=3)
        return SignauxTechniques(statut="ok" if ok else "partial")

    verdict = _analyser(MessageSuspect(legitime_fr), masqueur, modele, inspecteur=inspecteur)
    assert verdict.technical_status == "ok"


def test_duration_uses_injected_clock(masqueur, faux_modele, legitime_fr) -> None:
    temps = iter([100.0, 102.5])
    verdict = _analyser(MessageSuspect(legitime_fr), masqueur, faux_modele,
                        horloge=lambda: next(temps))
    assert verdict.duration_ms == 2500


def test_logs_contain_no_message_content(
    masqueur, faux_modele, fabrique_sortie, phishing_fr, caplog
) -> None:
    faux_modele.sortie = fabrique_sortie(urgence=True)
    with caplog.at_level(logging.DEBUG):
        _analyser(MessageSuspect(phishing_fr), masqueur, faux_modele)
    assert "score=15" in caplog.text
    for fragment in ("Orvane", "orvane", "mot de passe", "http", "@", "suspendu"):
        assert fragment not in caplog.text


def test_verdict_json_contains_no_message_content(
    masqueur, faux_modele, fabrique_sortie, phishing_fr
) -> None:
    faux_modele.sortie = fabrique_sortie(demande_identifiants=True)
    inspecteur = InspecteurFixe(SignauxTechniques(statut="ok",
                                                  signaux=frozenset({S.url_non_chiffree})))
    dump = _analyser(MessageSuspect(phishing_fr), masqueur, faux_modele,
                     inspecteur=inspecteur).model_dump_json()
    for fragment in ("orvane", "Orvane", "support@", "suspendu"):
        assert fragment not in dump
    FraudVerdict.model_validate_json(dump)


def test_v2_template_and_bareme_score_new_signals(masqueur, fabrique_modele, legitime_fr) -> None:
    from app.fraud import BAREME_FRAUDE_V2, CONFIG_V2, SortieLinguistiqueV2

    modele = fabrique_modele(sortie=SortieLinguistiqueV2(
        urgence=False, autorite=False, demande_identifiants=False, demande_paiement=True,
        usurpation=False, promesse_irrealiste=True, secret_ou_isolement=False))
    verdict = _analyser(MessageSuspect(legitime_fr), masqueur, modele,
                        gabarit=CONFIG_V2, bareme=BAREME_FRAUDE_V2)
    assert verdict.bareme_version == "v2"
    assert [s.name for s in verdict.signals] == [S.demande_paiement, S.promesse_irrealiste]
    assert verdict.score == 55 and verdict.level is Severity.high


def test_engine_defaults_are_v2_template_and_bareme(masqueur, faux_modele, legitime_fr) -> None:
    # « Le produit doit être ce qu'on mesure » : gabarit v2 + barème v2 par défaut.
    from app.fraud import CONFIG_V2, SortieLinguistiqueV2

    verdict = _analyser(MessageSuspect(legitime_fr), masqueur, faux_modele)
    appel = faux_modele.appels[0]
    assert appel["schema"] is SortieLinguistiqueV2
    assert appel["systeme"] == CONFIG_V2.systeme
    assert appel["delai_s"] == 27.0
    assert verdict.bareme_version == "v2"


@pytest.mark.parametrize("version", ["v1", "v1.1"])
def test_v1_template_and_older_baremes_stay_available(
    masqueur, fabrique_modele, fabrique_sortie, phishing_fr, version
) -> None:
    from app.fraud import BAREMES, CONFIG_V1, SortieLinguistique

    modele = fabrique_modele(sortie=fabrique_sortie(SortieLinguistique, demande_paiement=True,
                                                    urgence=True))
    verdict = _analyser(MessageSuspect(phishing_fr), masqueur, modele,
                        gabarit=CONFIG_V1, bareme=BAREMES[version])
    assert modele.appels[0]["schema"] is SortieLinguistique
    assert modele.appels[0]["systeme"] == CONFIG_V1.systeme
    assert verdict.bareme_version == version
    assert verdict.score == {"v1": 25 + 15, "v1.1": 35 + 15}[version]


def test_unsupported_kind_rejected() -> None:
    with pytest.raises(ValueError):
        MessageSuspect(b"x", kind="image")  # type: ignore[arg-type]


def test_text_content_must_be_bytes() -> None:
    with pytest.raises(TypeError):
        MessageSuspect("texte")  # type: ignore[arg-type]


# --- Extraction du texte d'un .eml --------------------------------------------------
EML_TEXTE = (
    b"From: Service Orvane <alerte@orvane.test>\r\n"
    b"Subject: Action requise\r\n"
    b"Content-Type: multipart/mixed; boundary=XX\r\n\r\n"
    b"--XX\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nCorps en clair.\r\n"
    b"--XX\r\nContent-Type: text/plain\r\nContent-Disposition: attachment; filename=a.txt"
    b"\r\n\r\nPIECE JOINTE\r\n--XX--\r\n"
)
EML_HTML = (
    b"From: alerte@orvane.test\r\nSubject: Info\r\n"
    b"Content-Type: text/html; charset=utf-8\r\n\r\n"
    b"<p>Bonjour&nbsp;<b>client</b></p>\r\n"
)


def test_eml_subject_and_plain_body() -> None:
    texte = extraire_texte(MessageSuspect(EML_TEXTE, kind="eml"))
    assert texte.startswith("Action requise")
    assert "Corps en clair." in texte
    assert "PIECE JOINTE" not in texte


def test_eml_html_only_is_stripped() -> None:
    texte = extraire_texte(MessageSuspect(EML_HTML, kind="eml"))
    assert "<p>" not in texte and "client" in texte and "Info" in texte


def test_eml_end_to_end_sends_body_not_headers(masqueur, faux_modele) -> None:
    _analyser(MessageSuspect(EML_TEXTE, kind="eml"), masqueur, faux_modele)
    prompt = faux_modele.appels[0]["prompt"]
    assert "Corps en clair." in prompt
    assert "alerte@orvane.test" not in prompt
