"""`/etat` dit seulement SI un fournisseur externe est actif : un booléen, jamais l'URL,
le modèle ni la clé. Données et clé inventées."""

from __future__ import annotations

import pytest

from ..vues import vue_etat
from .test_routes import SESSION, contexte  # noqa: F401 - fixture réutilisée

CLE = "cle-fictive-de-test-0123456789"
URL = "https://intermediaire.example/v1"
MODELE = "modele-externe-fictif"


@pytest.fixture(autouse=True)
def sans_variables(monkeypatch):
    for nom in ("LLM_PROVIDER", "LLM_API_BASE_URL", "LLM_API_KEY", "LLM_API_MODEL"):
        monkeypatch.delenv(nom, raising=False)


def test_par_defaut_faux(contexte) -> None:  # noqa: F811
    client, _, _ = contexte
    assert client.get(f"/api/analyse/{SESSION}/etat").json()["fournisseur_externe"] is False
    assert vue_etat(None)["fournisseur_externe"] is False


def test_actif_vrai_sans_rien_reveler(contexte, monkeypatch) -> None:  # noqa: F811
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_API_BASE_URL", URL)
    monkeypatch.setenv("LLM_API_KEY", CLE)
    monkeypatch.setenv("LLM_API_MODEL", MODELE)
    client, _, _ = contexte
    assert client.post(f"/api/analyse/{SESSION}").status_code == 202
    reponse = client.get(f"/api/analyse/{SESSION}/etat")
    assert reponse.json()["fournisseur_externe"] is True
    for secret in (CLE, URL, "intermediaire.example", MODELE):
        assert secret not in reponse.text
