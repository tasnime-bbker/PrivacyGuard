"""Fournisseur externe : `seed` envoyé par défaut, retiré avec `LLM_API_SANS_SEED=1`.

Certaines API compatibles OpenAI refusent le champ `seed` (400, champ inconnu) ; d'autres
l'acceptent et rendent alors les réponses reproductibles. Par défaut rien ne change.

Faux serveur local, clé FICTIVE ; aucun appel réseau réel.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.llm_gateway import FournisseurMalConfigure, interroger_modele

CLE = "cle-fictive-de-test-0123456789"
TEXTE_MASQUE = "Bonjour <USER_PERSON>, votre colis attend. Répondez en JSON."
REPONSE = json.dumps({"categorie": "contact", "confiance": 0.9})


class FauxServeur:
    """Serveur HTTP local : garde le corps JSON reçu et répond comme une API OpenAI."""

    def __init__(self) -> None:
        self.corps: list[dict] = []
        parent = self

        class Gestionnaire(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802 - nom imposé par http.server
                longueur = int(self.headers.get("Content-Length", 0))
                parent.corps.append(json.loads(self.rfile.read(longueur) or b"{}"))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"choices": [{"message": {"content": REPONSE}}]})
                                 .encode("utf-8"))

            def log_message(self, *args):  # silence
                pass

        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), Gestionnaire)
        self.url = f"http://127.0.0.1:{self.serveur.server_address[1]}"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()

    def fermer(self) -> None:
        self.serveur.shutdown()
        self.serveur.server_close()


@pytest.fixture
def externe(monkeypatch):
    s = FauxServeur()
    for nom in ("LLM_API_MAX_RPM", "LLM_API_SANS_SEED"):
        monkeypatch.delenv(nom, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_API_BASE_URL", f"{s.url}/v1")
    monkeypatch.setenv("LLM_API_KEY", CLE)
    monkeypatch.setenv("LLM_API_MODEL", "modele-externe-fictif")
    yield s
    s.fermer()


def _appeler() -> None:
    interroger_modele(TEXTE_MASQUE, format_reponse="json", fournisseur_externe_autorise=True)


@pytest.mark.parametrize("valeur", [None, "", "0"])
def test_seed_present_par_defaut(externe, monkeypatch, valeur) -> None:
    if valeur is not None:
        monkeypatch.setenv("LLM_API_SANS_SEED", valeur)
    _appeler()
    (corps,) = externe.corps
    assert "seed" in corps


def test_seed_absent_avec_sans_seed(externe, monkeypatch) -> None:
    monkeypatch.setenv("LLM_API_SANS_SEED", "1")
    _appeler()
    (corps,) = externe.corps
    assert "seed" not in corps
    assert corps["temperature"] == 0.0 and corps["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize("valeur", ["oui", "2", "true"])
def test_valeur_invalide_erreur_claire(externe, monkeypatch, valeur) -> None:
    monkeypatch.setenv("LLM_API_SANS_SEED", valeur)
    with pytest.raises(FournisseurMalConfigure) as erreur:
        _appeler()
    assert "LLM_API_SANS_SEED" in str(erreur.value)
    assert CLE not in str(erreur.value)
    assert externe.corps == []
