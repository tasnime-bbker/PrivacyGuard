"""Fournisseur externe : User-Agent explicite, et 403 d'un pare-feu intermédiaire.

Un pare-feu devant l'API peut refuser l'agent par défaut de `urllib` (403, page non
JSON) : la requête n'atteint jamais le fournisseur. L'appel externe s'annonce donc
avec un User-Agent fixe, et ce 403 reçoit un message distinct, sans jamais la clé.

Faux serveurs locaux, clé FICTIVE ; aucun appel réseau réel.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.llm_gateway import ModeleIndisponible, interroger_modele

CLE = "cle-fictive-de-test-0123456789"
MODELE_EXTERNE = "modele-externe-fictif"
TEXTE_MASQUE = "Bonjour <USER_PERSON>, votre colis <OTHER_PERSON_1> attend. Répondez en JSON."
REPONSE = json.dumps({"categorie": "contact", "confiance": 0.9})


class FauxServeur:
    """Serveur HTTP local : garde les en-têtes reçus et rejoue une réponse fixée."""

    def __init__(self, statut: int = 200, corps: dict | str | None = None):
        self.requetes: list[dict] = []
        parent = self

        class Gestionnaire(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802 - nom imposé par http.server
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                parent.requetes.append({"en_tetes": dict(self.headers)})
                donnees = corps if isinstance(corps, str) else json.dumps(corps)
                self.send_response(statut)
                self.end_headers()
                self.wfile.write(donnees.encode("utf-8"))

            def log_message(self, *args):  # silence
                pass

        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), Gestionnaire)
        self.url = f"http://127.0.0.1:{self.serveur.server_address[1]}"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()

    def fermer(self):
        self.serveur.shutdown()
        self.serveur.server_close()


@pytest.fixture(autouse=True)
def sans_variables(monkeypatch):
    for nom in ("LLM_PROVIDER", "LLM_API_BASE_URL", "LLM_API_KEY", "LLM_API_MODEL"):
        monkeypatch.delenv(nom, raising=False)


@pytest.fixture
def ollama():
    s = FauxServeur(corps={"message": {"content": REPONSE}})
    yield s
    s.fermer()


@pytest.fixture
def env_externe(monkeypatch):
    s = FauxServeur(corps={"choices": [{"message": {"content": REPONSE}}]})
    _activer(monkeypatch, f"{s.url}/v1")
    yield s
    s.fermer()


def _activer(monkeypatch, url: str) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_API_BASE_URL", url)
    monkeypatch.setenv("LLM_API_KEY", CLE)
    monkeypatch.setenv("LLM_API_MODEL", MODELE_EXTERNE)


def _en_tete(requete: dict, nom: str) -> str:
    return next((v for k, v in requete["en_tetes"].items() if k.lower() == nom.lower()), "")


def test_appel_externe_annonce_un_user_agent_explicite(env_externe) -> None:
    interroger_modele(TEXTE_MASQUE, fournisseur_externe_autorise=True)
    agent = _en_tete(env_externe.requetes[0], "User-Agent")
    assert agent == "PrivacyGuard-demo/1.0"
    assert not agent.startswith("Python-urllib")


def test_appel_ollama_inchange(ollama) -> None:
    interroger_modele(TEXTE_MASQUE, hote=ollama.url)
    assert "PrivacyGuard" not in _en_tete(ollama.requetes[0], "User-Agent")


def test_403_non_json_bloque_avant_le_fournisseur(monkeypatch, caplog) -> None:
    pare_feu = FauxServeur(statut=403, corps=f"<html>error code: 1010 {CLE}</html>")
    try:
        _activer(monkeypatch, pare_feu.url)
        with pytest.raises(ModeleIndisponible) as erreur:
            interroger_modele(TEXTE_MASQUE, fournisseur_externe_autorise=True)
        message = str(erreur.value)
        assert "bloqué avant le fournisseur" in message
        assert CLE not in message and "1010" not in message
        assert erreur.value.__cause__ is None
        assert CLE not in caplog.text
        assert len(pare_feu.requetes) == 1  # aucune reprise
    finally:
        pare_feu.fermer()


def test_403_json_du_fournisseur_reste_acces_refuse(monkeypatch) -> None:
    refus = FauxServeur(statut=403, corps={"error": {"message": f"interdit {CLE}"}})
    try:
        _activer(monkeypatch, refus.url)
        with pytest.raises(ModeleIndisponible) as erreur:
            interroger_modele(TEXTE_MASQUE, fournisseur_externe_autorise=True)
        assert "accès refusé par le fournisseur externe" in str(erreur.value)
        assert CLE not in str(erreur.value)
    finally:
        refus.fermer()
