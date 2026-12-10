"""Fournisseur externe compatible OpenAI (démo, ADR-0014) — option, Ollama par défaut.

Faux serveurs HTTP locaux (127.0.0.1) : aucun appel réseau réel, clé FICTIVE,
textes inventés et déjà masqués.
"""

from __future__ import annotations

import base64
import json
import logging
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import BaseModel, ConfigDict

from app.llm_gateway import (
    DelaiDepasse,
    ErreurReseau,
    FournisseurMalConfigure,
    ImageNonPriseEnCharge,
    ModeleIndisponible,
    MotifRefus,
    PolitiqueRefusee,
    avec_fournisseur_externe,
    fournisseur_externe_actif,
    interroger_modele,
    interroger_modele_image,
    interroger_modele_valide,
)
from app.llm_gateway.politique import Destination

CLE = "cle-fictive-de-test-0123456789"
MODELE_EXTERNE = "modele-externe-fictif"
TEXTE_MASQUE = "Bonjour <USER_PERSON>, votre colis <OTHER_PERSON_1> attend. Répondez en JSON."


class Sortie(BaseModel):
    model_config = ConfigDict(extra="forbid")
    categorie: str
    confiance: float


REPONSE = json.dumps({"categorie": "contact", "confiance": 0.9})


class FauxServeur:
    """Serveur HTTP local : enregistre chaque requête et rejoue une réponse fixée."""

    def __init__(self, statut: int = 200, corps: dict | str | None = None, attente_s: float = 0.0):
        self.requetes: list[dict] = []
        self.statut, self.corps, self.attente_s = statut, corps, attente_s
        parent = self

        class Gestionnaire(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802 - nom imposé par http.server
                longueur = int(self.headers.get("Content-Length", 0))
                parent.requetes.append({"chemin": self.path, "en_tetes": dict(self.headers),
                                        "corps": json.loads(self.rfile.read(longueur) or b"{}")})
                if parent.attente_s:
                    threading.Event().wait(parent.attente_s)
                donnees = parent.corps if isinstance(parent.corps, str) else json.dumps(parent.corps)
                self.send_response(parent.statut)
                self.send_header("Content-Type", "application/json")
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


@pytest.fixture
def ollama():
    s = FauxServeur(corps={"message": {"content": REPONSE}, "prompt_eval_count": 12, "eval_count": 5})
    yield s
    s.fermer()


@pytest.fixture
def externe():
    s = FauxServeur(corps={"choices": [{"message": {"content": REPONSE}}],
                           "usage": {"prompt_tokens": 20, "completion_tokens": 7}})
    yield s
    s.fermer()


@pytest.fixture
def env_externe(monkeypatch, externe):
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_API_BASE_URL", f"{externe.url}/v1")
    monkeypatch.setenv("LLM_API_KEY", CLE)
    monkeypatch.setenv("LLM_API_MODEL", MODELE_EXTERNE)
    return externe


@pytest.fixture(autouse=True)
def sans_variables(monkeypatch):
    for nom in ("LLM_PROVIDER", "LLM_API_BASE_URL", "LLM_API_KEY", "LLM_API_MODEL"):
        monkeypatch.delenv(nom, raising=False)


def _port_ferme() -> str:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return f"http://127.0.0.1:{port}"


# --- Par défaut : Ollama ------------------------------------------------------------
def test_par_defaut_ollama_meme_si_autorise(ollama) -> None:
    sortie = interroger_modele_valide(TEXTE_MASQUE, Sortie, hote=ollama.url, fournisseur_externe_autorise=True)
    assert sortie.categorie == "contact"
    assert [r["chemin"] for r in ollama.requetes] == ["/api/chat"]
    assert fournisseur_externe_actif() is False


def test_option_active_mais_appel_non_autorise_reste_sur_ollama(env_externe, ollama) -> None:
    # Ce qui ne passe pas le paramètre (les modules de C, par exemple) ne sort jamais.
    interroger_modele_valide(TEXTE_MASQUE, Sortie, hote=ollama.url)
    assert len(ollama.requetes) == 1
    assert env_externe.requetes == []


# --- Option active et appel autorisé : API externe -----------------------------------
def test_appel_externe_bon_modele_bonne_route(env_externe, ollama) -> None:
    sortie = interroger_modele_valide(TEXTE_MASQUE, Sortie, hote=ollama.url, fournisseur_externe_autorise=True,
                                      systeme="Consigne fixe.")
    assert sortie.confiance == 0.9
    assert ollama.requetes == []
    (requete,) = env_externe.requetes
    assert requete["chemin"] == "/v1/chat/completions"
    assert requete["corps"]["model"] == MODELE_EXTERNE
    assert requete["corps"]["temperature"] == 0.0
    assert requete["corps"]["response_format"] == {"type": "json_object"}
    assert [m["role"] for m in requete["corps"]["messages"]] == ["system", "user"]
    assert requete["en_tetes"]["Authorization"] == f"Bearer {CLE}"
    assert fournisseur_externe_actif() is True


def test_appel_externe_journalise_cloud_et_consommation(env_externe, caplog) -> None:
    consommations = []
    with caplog.at_level(logging.DEBUG):
        interroger_modele_valide(TEXTE_MASQUE, Sortie, fournisseur_externe_autorise=True,
                                 sur_consommation=consommations.append)
    (conso,) = consommations
    assert conso.destination is Destination.cloud
    assert (conso.tokens_entree, conso.tokens_sortie) == (20, 7)
    assert "destination cloud" in caplog.text
    assert "<USER_PERSON>" not in caplog.text  # jamais de contenu


# --- La clé ne sort jamais ------------------------------------------------------------
def test_cle_jamais_dans_journaux_erreurs_ni_reponses(monkeypatch, caplog) -> None:
    bavard = FauxServeur(statut=500, corps=f"clé refusée : {CLE}")
    try:
        monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
        monkeypatch.setenv("LLM_API_BASE_URL", bavard.url)
        monkeypatch.setenv("LLM_API_KEY", CLE)
        monkeypatch.setenv("LLM_API_MODEL", MODELE_EXTERNE)
        with caplog.at_level(logging.DEBUG), pytest.raises(Exception) as erreur:
            interroger_modele(TEXTE_MASQUE, fournisseur_externe_autorise=True)
        assert CLE not in str(erreur.value)
        assert CLE not in repr(erreur.value)
        cause = erreur.value.__cause__
        assert cause is None or CLE not in str(cause)
        assert CLE not in caplog.text
        assert len(bavard.requetes) == 2  # erreur 5xx : la reprise habituelle
    finally:
        bavard.fermer()


def test_acces_refuse_sans_reprise_ni_cle(monkeypatch) -> None:
    refus = FauxServeur(statut=401, corps={"error": f"bad key {CLE}"})
    try:
        monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
        monkeypatch.setenv("LLM_API_BASE_URL", refus.url)
        monkeypatch.setenv("LLM_API_KEY", CLE)
        monkeypatch.setenv("LLM_API_MODEL", MODELE_EXTERNE)
        with pytest.raises(ModeleIndisponible) as erreur:
            interroger_modele(TEXTE_MASQUE, fournisseur_externe_autorise=True)
        assert CLE not in str(erreur.value)
        assert len(refus.requetes) == 1
    finally:
        refus.fermer()


def test_configuration_jamais_dans_repr(env_externe) -> None:
    from app.llm_gateway.fournisseur import config_externe

    assert CLE not in repr(config_externe())


# --- Texte non masqué refusé avant tout envoi ----------------------------------------
@pytest.mark.parametrize("texte", [
    "Écrivez à lina.testeur@exemple.test pour le colis.",
    "Appelez le 0612345678 avant demain.",
])
def test_texte_non_masque_refuse(env_externe, texte) -> None:
    with pytest.raises(PolitiqueRefusee) as erreur:
        interroger_modele(texte, fournisseur_externe_autorise=True)
    assert erreur.value.motif is MotifRefus.TEXTE_NON_MASQUE
    assert env_externe.requetes == []


def test_consigne_non_masquee_refusee(env_externe) -> None:
    with pytest.raises(PolitiqueRefusee) as erreur:
        interroger_modele(TEXTE_MASQUE, systeme="Contact : lina.testeur@exemple.test",
                          fournisseur_externe_autorise=True)
    assert erreur.value.motif is MotifRefus.TEXTE_NON_MASQUE
    assert env_externe.requetes == []


# --- Erreurs réseau : mêmes erreurs typées, même délai -------------------------------
def test_erreur_reseau_externe(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_API_BASE_URL", _port_ferme())
    monkeypatch.setenv("LLM_API_KEY", CLE)
    monkeypatch.setenv("LLM_API_MODEL", MODELE_EXTERNE)
    with pytest.raises(ErreurReseau) as erreur:
        interroger_modele(TEXTE_MASQUE, fournisseur_externe_autorise=True, reprise=False)
    assert CLE not in str(erreur.value)


def test_delai_identique(monkeypatch) -> None:
    lent = FauxServeur(corps={"choices": [{"message": {"content": REPONSE}}]}, attente_s=1.5)
    try:
        monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
        monkeypatch.setenv("LLM_API_BASE_URL", lent.url)
        monkeypatch.setenv("LLM_API_KEY", CLE)
        monkeypatch.setenv("LLM_API_MODEL", MODELE_EXTERNE)
        with pytest.raises(DelaiDepasse):
            interroger_modele(TEXTE_MASQUE, fournisseur_externe_autorise=True, delai_s=0.3, reprise=False)
    finally:
        lent.fermer()


# --- Configuration incomplète : erreur claire -----------------------------------------
@pytest.mark.parametrize("manquante", ["LLM_API_BASE_URL", "LLM_API_KEY", "LLM_API_MODEL"])
def test_configuration_incomplete(env_externe, monkeypatch, caplog, manquante) -> None:
    monkeypatch.delenv(manquante)
    with caplog.at_level(logging.ERROR), pytest.raises(FournisseurMalConfigure) as erreur:
        interroger_modele(TEXTE_MASQUE, fournisseur_externe_autorise=True)
    assert manquante in str(erreur.value)
    assert manquante in caplog.text
    assert CLE not in str(erreur.value) and CLE not in caplog.text
    assert env_externe.requetes == []


def test_fournisseur_inconnu(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "autre_chose")
    with pytest.raises(FournisseurMalConfigure) as erreur:
        interroger_modele(TEXTE_MASQUE, fournisseur_externe_autorise=True)
    assert "LLM_PROVIDER" in str(erreur.value)


# --- Autorisation explicite --------------------------------------------------------
def test_avec_fournisseur_externe_pose_le_parametre() -> None:
    autorise = avec_fournisseur_externe(interroger_modele_valide)
    assert autorise.keywords == {"fournisseur_externe_autorise": True}
    assert autorise.func is interroger_modele_valide


def test_appelants_de_b_autorises_et_c_non() -> None:
    import inspect

    from app.classification.classification import classifier_signalement
    from app.fraud.linguistique import analyser_texte
    from app.fraud.moteur import analyser_message
    from app.simulation_engine.generation import generer_message

    for fonction in (classifier_signalement, analyser_texte, analyser_message, generer_message):
        defaut = inspect.signature(fonction).parameters["interroger"].default
        assert getattr(defaut, "keywords", {}) == {"fournisseur_externe_autorise": True}, fonction.__name__

    from app.api_analyse import simulation

    simulation._services = None
    services = simulation.obtenir_services_simulation()
    assert services.interroger.keywords == {"fournisseur_externe_autorise": True}
    simulation._services = None


# --- Image : prévue, non utilisée ------------------------------------------------------
PIXEL = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16).decode()


def test_image_envoyee_au_format_openai(env_externe) -> None:
    contenu = interroger_modele_image("Décrivez l'image en JSON.", PIXEL, "image/png",
                                      fournisseur_externe_autorise=True)
    assert json.loads(contenu)["categorie"] == "contact"
    (requete,) = env_externe.requetes
    (message,) = requete["corps"]["messages"]
    texte, image = message["content"]
    assert texte == {"type": "text", "text": "Décrivez l'image en JSON."}
    assert image == {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{PIXEL}"}}


def test_image_refusee_hors_fournisseur_externe(ollama) -> None:
    with pytest.raises(ImageNonPriseEnCharge):
        interroger_modele_image("Décrivez.", PIXEL, "image/png", fournisseur_externe_autorise=True)
    assert ollama.requetes == []


def test_image_non_autorisee_refusee(env_externe) -> None:
    with pytest.raises(ImageNonPriseEnCharge):
        interroger_modele_image("Décrivez.", PIXEL, "image/png")
    assert env_externe.requetes == []


@pytest.mark.parametrize(("donnee", "mime"), [("pas du base64 !", "image/png"), (PIXEL, "image/svg+xml")])
def test_image_mal_formee_refusee(env_externe, donnee, mime) -> None:
    with pytest.raises(ImageNonPriseEnCharge):
        interroger_modele_image("Décrivez.", donnee, mime, fournisseur_externe_autorise=True)
    assert env_externe.requetes == []


def test_image_texte_non_masque_refuse(env_externe) -> None:
    with pytest.raises(PolitiqueRefusee) as erreur:
        interroger_modele_image("Photo de lina.testeur@exemple.test", PIXEL, "image/png",
                                fournisseur_externe_autorise=True)
    assert erreur.value.motif is MotifRefus.TEXTE_NON_MASQUE
