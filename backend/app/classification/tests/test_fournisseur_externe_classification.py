"""Partie B avec le fournisseur externe (ADR-0014) : les VRAIS prompts passent le contrôle
`TEXTE_NON_MASQUE`, et une erreur réseau donne le repli habituel.

Faux serveur local, clé et textes FICTIFS ; aucun appel réseau réel.
"""

from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.classification.classification import classifier_signalement
from app.contracts_models import FindingCategory, MaskedDocument
from app.fraud.linguistique import CONFIG_DEFAUT
from app.llm_gateway.politique import verifier_texte_masque
from app.simulation_engine import generation

CLE = "cle-fictive-de-test-0123456789"
DOCUMENT = MaskedDocument(text="Profil de <USER_PERSON>, joignable à <USER_EMAIL>, pseudo <USER_HANDLE>.",
                          source_capture_id="c-1", lang="fr")


@pytest.fixture
def serveur():
    recues: list[dict] = []

    class Gestionnaire(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            recues.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            corps = json.dumps({"choices": [{"message": {"content": json.dumps(
                {"categorie": "contact", "confiance": 0.8})}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(corps)

        def log_message(self, *args):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), Gestionnaire)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}", recues
    s.shutdown()
    s.server_close()


def _activer(monkeypatch, url: str) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_API_BASE_URL", url)
    monkeypatch.setenv("LLM_API_KEY", CLE)
    monkeypatch.setenv("LLM_API_MODEL", "modele-externe-fictif")


def test_classification_passe_par_l_api_externe(monkeypatch, serveur) -> None:
    url, recues = serveur
    _activer(monkeypatch, url)
    resultat = classifier_signalement(DOCUMENT)
    assert resultat.repli is False
    assert resultat.categorie is FindingCategory.contact
    assert len(recues) == 1 and recues[0]["model"] == "modele-externe-fictif"


def test_erreur_reseau_repli_habituel(monkeypatch) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    _activer(monkeypatch, f"http://127.0.0.1:{port}")
    resultat = classifier_signalement(DOCUMENT)
    assert resultat.repli is True
    assert resultat.categorie is FindingCategory.other
    assert resultat.raison == "passerelle : ErreurReseau"


def test_configuration_incomplete_repli_explicite(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    for nom in ("LLM_API_BASE_URL", "LLM_API_KEY", "LLM_API_MODEL"):
        monkeypatch.delenv(nom, raising=False)
    resultat = classifier_signalement(DOCUMENT)
    assert resultat.repli is True
    assert resultat.raison == "passerelle : FournisseurMalConfigure"


def test_vrais_prompts_de_b_passent_le_controle() -> None:
    prompt_lingu, _ = CONFIG_DEFAUT.construire_prompt("Bonjour <USER_PERSON>, payez vite via [lien].")
    verifier_texte_masque(prompt_lingu, CONFIG_DEFAUT.systeme)
    verifier_texte_masque("type: colis\nniveau: 1\njetons: <USER_PERSON>", generation._SYSTEME)
