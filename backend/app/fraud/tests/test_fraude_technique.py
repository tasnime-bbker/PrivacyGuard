"""Signaux techniques : traduction du rapport safe_inspect, adaptateur sous-processus.

Les tests d'adaptateur lancent le VRAI script de A (bibliothèque standard seule),
sur des messages fictifs (TLD réservé `.test`).
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pytest

from app.contracts_models import FraudSignalName
from app.fraud.technique import (
    INDISPONIBLE,
    SCRIPT_SAFE_INSPECT,
    InspecteurFixe,
    InspecteurSafeInspect,
    SignauxTechniques,
    signaux_depuis_rapport,
)

S = FraudSignalName

RAPPORT = {
    "sender_domain": "orvane.test",
    "reply_domain": "autre.test",
    "sender_flags": ["reply-to_domain_differs", "return-path_domain_differs"],
    "reported_authentication": {"spf": "fail", "dkim": "pass"},
    "authentication_verified": False,
    "links": [
        {"url": "http://user:pw@orvane-login.test/x", "host": "orvane-login.test",
         "flags": ["credentials_in_url", "unencrypted_url"], "reputation": "unknown"},
        {"url": "https://xn--rvane-abc.test/", "host": "xn--rvane-abc.test",
         "flags": ["internationalized_or_mixed_script_host", "resembles_known_brand"],
         "reputation": "unknown"},
        {"url": "https://[", "host": "", "flags": ["invalid_host"], "reputation": "unknown"},
    ],
    "status": "complete",
}


def test_full_report_mapping() -> None:
    resultat = signaux_depuis_rapport(RAPPORT)
    assert resultat.statut == "ok"
    assert resultat.signaux == {
        S.identifiants_dans_url, S.url_non_chiffree, S.hote_mixte_ou_idn,
        S.ressemble_marque_connue, S.hote_invalide, S.reply_to_different,
        S.authentification_declaree_en_echec,
    }
    assert resultat.return_path_different is True


def test_no_url_or_domain_is_kept() -> None:
    texte = repr(signaux_depuis_rapport(RAPPORT))
    for fragment in ("orvane", "xn--", "user:pw", "autre.test", "http"):
        assert fragment not in texte


@pytest.mark.parametrize(("valeur", "echec"), [
    ("fail", True), ("softfail", True), ("pass", False), ("none", False), ("neutral", False),
])
def test_declared_authentication_failure(valeur: str, echec: bool) -> None:
    resultat = signaux_depuis_rapport({"reported_authentication": {"dmarc": valeur},
                                       "status": "complete"})
    assert (S.authentification_declaree_en_echec in resultat.signaux) is echec


def test_decoder_unavailable_is_partial() -> None:
    assert signaux_depuis_rapport({"status": "decoder_unavailable"}).statut == "partial"


def test_clean_report_has_no_signal() -> None:
    resultat = signaux_depuis_rapport({"sender_flags": [], "reported_authentication": {},
                                       "links": [], "status": "complete"})
    assert resultat == SignauxTechniques(statut="ok")


def test_malformed_report_is_tolerated() -> None:
    resultat = signaux_depuis_rapport({"links": "x", "sender_flags": None,
                                       "reported_authentication": [1], "status": 3})
    assert resultat.signaux == frozenset()
    assert resultat.statut == "partial"


def test_stub_returns_fixed_result() -> None:
    fixe = SignauxTechniques(statut="ok", signaux=frozenset({S.hote_invalide}))
    assert InspecteurFixe(fixe)(b"x", "text") is fixe
    assert InspecteurFixe()(b"x", "text") is INDISPONIBLE


# --- Adaptateur réel (sous-processus isolé) -----------------------------------------
pytestmark_script = pytest.mark.skipif(not SCRIPT_SAFE_INSPECT.is_file(),
                                       reason="script safe_inspect absent")


@pytestmark_script
def test_adapter_runs_real_safe_inspect_on_text() -> None:
    texte = b"Mettez a jour vos acces : http://orvane-maj.test/connexion"
    resultat = InspecteurSafeInspect()(texte, "text")
    assert resultat.statut == "ok"
    assert S.url_non_chiffree in resultat.signaux


@pytestmark_script
def test_adapter_runs_real_safe_inspect_on_eml() -> None:
    eml = (
        b"From: Service Orvane <alerte@orvane.test>\r\n"
        b"Reply-To: retour@collecte-orvane.test\r\n"
        b"Return-Path: <rebond@envoi-orvane.test>\r\n"
        b"Authentication-Results: mx.exemple.test; spf=fail; dkim=none; dmarc=fail\r\n"
        b"Subject: Action requise\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Verifiez votre compte : https://orvane.test/verif\r\n"
    )
    resultat = InspecteurSafeInspect()(eml, "eml")
    assert resultat.statut == "ok"
    assert {S.reply_to_different, S.authentification_declaree_en_echec} <= resultat.signaux
    assert resultat.return_path_different is True


@pytestmark_script
def test_fictitious_brand_never_resembles_known_brand() -> None:
    # Limite documentée (ADR-0010) : seules les marques de la liste de A déclenchent
    # ce signal ; une marque fictive (jeu d'évaluation) ne le déclenche jamais.
    fictif = InspecteurSafeInspect()(b"https://orvane-verification.test/a", "text")
    assert fictif.statut == "ok"
    assert S.ressemble_marque_connue not in fictif.signaux


def test_missing_script_is_unavailable(tmp_path: Path) -> None:
    assert InspecteurSafeInspect(script=tmp_path / "absent.py")(b"x", "text") is INDISPONIBLE


def _script(tmp_path: Path, corps: str) -> Path:
    chemin = tmp_path / "faux_inspect.py"
    chemin.write_text(corps, encoding="utf-8")
    return chemin


def test_timeout_is_unavailable_and_logged_without_content(tmp_path: Path, caplog) -> None:
    lent = _script(tmp_path, "import time\ntime.sleep(5)\n")
    with caplog.at_level(logging.WARNING, logger="app.fraud"):
        resultat = InspecteurSafeInspect(script=lent, delai_s=0.5)(
            b"http://orvane-secret.test/x", "text")
    assert resultat is INDISPONIBLE
    assert "TimeoutExpired" in caplog.text
    assert "orvane" not in caplog.text


def test_nonzero_exit_is_unavailable(tmp_path: Path) -> None:
    echec = _script(tmp_path, "import sys\nsys.exit(1)\n")
    assert InspecteurSafeInspect(script=echec)(b"x", "text") is INDISPONIBLE


def test_unreadable_output_is_unavailable(tmp_path: Path) -> None:
    bavard = _script(tmp_path, "print('pas du json')\n")
    assert InspecteurSafeInspect(script=bavard)(b"x", "text") is INDISPONIBLE


def test_non_object_output_is_unavailable(tmp_path: Path) -> None:
    liste = _script(tmp_path, "print('[1, 2]')\n")
    assert InspecteurSafeInspect(script=liste)(b"x", "text") is INDISPONIBLE


def test_subprocess_is_isolated(tmp_path: Path) -> None:
    # `-I` : le script ne voit ni PYTHONPATH ni le dossier courant de l'appelant.
    sonde = _script(tmp_path, (
        "import json, os, sys\n"
        "print(json.dumps({'status': 'complete' if sys.flags.isolated "
        "and 'PYTHONPATH' not in os.environ else 'x'}))\n"
    ))
    assert InspecteurSafeInspect(script=sonde)(b"x", "text").statut == "ok"
    assert sys.executable  # l'interpréteur courant est réutilisé
