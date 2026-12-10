"""Fournisseur externe : limite de débit (429) et rythme maximal (LLM_API_MAX_RPM).

Sur le chemin EXTERNE seulement : un 429 est attendu puis réessayé (Retry-After, sinon
attente croissante, chaque attente plafonnée), au plus 3 nouvelles tentatives, puis
`LimiteDebitAtteinte`. `LLM_API_MAX_RPM` impose un intervalle minimal entre deux appels.
Ollama garde son comportement. Attente et horloge injectées : aucun test ne dort.

Faux serveurs locaux, clé FICTIVE ; aucun appel réseau réel.
"""

from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.llm_gateway import (
    ErreurPasserelle,
    FournisseurMalConfigure,
    LimiteDebitAtteinte,
    ModeleIndisponible,
    interroger_modele,
    interroger_modele_valide,
    passerelle,
)
from app.llm_gateway.debit import ATTENTE_MAX_S, REPRISES_429, Rythme, attente_429

CLE = "cle-fictive-de-test-0123456789"
SECRET_CORPS = "corps-confidentiel-du-fournisseur"
TEXTE_MASQUE = "Bonjour <USER_PERSON>, votre colis attend. Répondez en JSON."
REPONSE = json.dumps({"categorie": "contact", "confiance": 0.9})
OK_EXTERNE = (200, {}, {"choices": [{"message": {"content": REPONSE}}]})
OK_OLLAMA = (200, {}, {"message": {"content": REPONSE}})


def limite(retry_after: str | None = None):
    en_tetes = {"Retry-After": retry_after} if retry_after is not None else {}
    return (429, en_tetes, {"error": {"message": f"rate_limit_exceeded {SECRET_CORPS} {CLE}",
                                      "code": "rate_limit_exceeded"}})


class FauxServeur:
    """Rejoue une suite de réponses (statut, en-têtes, corps) ; la dernière se répète."""

    def __init__(self, *reponses):
        self.reponses, self.requetes = list(reponses), 0
        parent = self

        class Gestionnaire(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802 - nom imposé par http.server
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                rang = min(parent.requetes, len(parent.reponses) - 1)
                parent.requetes += 1
                statut, en_tetes, corps = parent.reponses[rang]
                self.send_response(statut)
                for nom, valeur in en_tetes.items():
                    self.send_header(nom, valeur)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(corps).encode("utf-8"))

            def log_message(self, *args):  # silence
                pass

        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), Gestionnaire)
        self.url = f"http://127.0.0.1:{self.serveur.server_address[1]}"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()

    def fermer(self):
        self.serveur.shutdown()
        self.serveur.server_close()


@pytest.fixture(autouse=True)
def isole(monkeypatch):
    for nom in ("LLM_PROVIDER", "LLM_API_BASE_URL", "LLM_API_KEY", "LLM_API_MODEL",
                "LLM_API_MAX_RPM"):
        monkeypatch.delenv(nom, raising=False)
    # Rythme partagé neuf pour chaque test (l'état du processus ne fuit pas).
    monkeypatch.setattr(passerelle, "RYTHME_EXTERNE", Rythme())


@pytest.fixture
def serveurs():
    ouverts = []

    def ouvrir(*reponses):
        s = FauxServeur(*reponses)
        ouverts.append(s)
        return s

    yield ouvrir
    for s in ouverts:
        s.fermer()


def _activer(monkeypatch, url: str, rpm: str | None = None) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_API_BASE_URL", url)
    monkeypatch.setenv("LLM_API_KEY", CLE)
    monkeypatch.setenv("LLM_API_MODEL", "modele-externe-fictif")
    if rpm is not None:
        monkeypatch.setenv("LLM_API_MAX_RPM", rpm)


class Dormeur:
    def __init__(self):
        self.attentes: list[float] = []

    def __call__(self, secondes: float) -> None:
        self.attentes.append(secondes)


def _externe(**kw):
    return interroger_modele(TEXTE_MASQUE, fournisseur_externe_autorise=True, **kw)


# --- 429 : attendre puis réessayer ---------------------------------------------------
def test_429_avec_retry_after_puis_succes(monkeypatch, serveurs) -> None:
    s = serveurs(limite("7"), OK_EXTERNE)
    _activer(monkeypatch, s.url)
    dormir = Dormeur()
    assert _externe(dormir=dormir) == REPONSE
    assert dormir.attentes == [7.0]
    assert s.requetes == 2


def test_429_sans_retry_after_attente_croissante(monkeypatch, serveurs) -> None:
    s = serveurs(limite(), limite(), limite(), OK_EXTERNE)
    _activer(monkeypatch, s.url)
    dormir = Dormeur()
    assert _externe(dormir=dormir) == REPONSE
    assert dormir.attentes == [2.0, 4.0, 8.0]
    assert s.requetes == 4


@pytest.mark.parametrize("valeur", ["abc", "-3", "nan", "inf", "", "Wed, 21 Oct 2026 07:28:00 GMT"])
def test_retry_after_invalide_attente_croissante(monkeypatch, serveurs, valeur) -> None:
    s = serveurs(limite(valeur), OK_EXTERNE)
    _activer(monkeypatch, s.url)
    dormir = Dormeur()
    _externe(dormir=dormir)
    assert dormir.attentes == [2.0]


def test_429_a_chaque_fois_erreur_typee_apres_trois_reprises(monkeypatch, serveurs) -> None:
    s = serveurs(limite("1"))
    _activer(monkeypatch, s.url)
    dormir = Dormeur()
    with pytest.raises(LimiteDebitAtteinte) as erreur:
        _externe(dormir=dormir)
    assert isinstance(erreur.value, ErreurPasserelle)
    assert not isinstance(erreur.value, ModeleIndisponible)
    assert REPRISES_429 == 3
    assert s.requetes == 1 + REPRISES_429
    assert dormir.attentes == [1.0, 1.0, 1.0]


def test_reprises_429_independantes_de_reprise(monkeypatch, serveurs) -> None:
    s = serveurs(limite(), OK_EXTERNE)
    _activer(monkeypatch, s.url)
    assert _externe(dormir=Dormeur(), reprise=False) == REPONSE
    assert s.requetes == 2


def test_retry_after_enorme_plafonne(monkeypatch, serveurs) -> None:
    s = serveurs(limite("86400"), OK_EXTERNE)
    _activer(monkeypatch, s.url)
    dormir = Dormeur()
    _externe(dormir=dormir)
    assert ATTENTE_MAX_S == 30.0
    assert dormir.attentes == [ATTENTE_MAX_S]


def test_attente_429_calcul() -> None:
    assert [attente_429(None, n) for n in (1, 2, 3)] == [2.0, 4.0, 8.0]
    assert attente_429("0", 1) == 0.0
    assert attente_429("2.5", 3) == 2.5
    assert attente_429("999", 1) == ATTENTE_MAX_S
    assert attente_429(None, 10) == ATTENTE_MAX_S


def test_429_ni_cle_ni_corps_dans_message_ni_journaux(monkeypatch, serveurs, caplog) -> None:
    s = serveurs(limite("3"))
    _activer(monkeypatch, s.url)
    with caplog.at_level(logging.DEBUG), pytest.raises(LimiteDebitAtteinte) as erreur:
        _externe(dormir=Dormeur())
    message = str(erreur.value)
    for interdit in (CLE, SECRET_CORPS, "rate_limit_exceeded"):
        assert interdit not in message
        assert interdit not in caplog.text
    assert erreur.value.__cause__ is None
    assert CLE not in str(erreur.value.__context__)
    lignes = [r.getMessage() for r in caplog.records if "429" in r.getMessage()]
    assert lignes[:3] == ["429, attente 3.0 s, tentative 1", "429, attente 3.0 s, tentative 2",
                          "429, attente 3.0 s, tentative 3"]


def test_delai_par_appel_ne_compte_pas_l_attente(monkeypatch, serveurs) -> None:
    # Délai par appel court, attente longue : l'attente se fait entre deux appels.
    s = serveurs(limite("25"), OK_EXTERNE)
    _activer(monkeypatch, s.url)
    assert _externe(dormir=Dormeur(), delai_s=2.0) == REPONSE


def test_version_validee_transmet_l_attente(monkeypatch, serveurs) -> None:
    from pydantic import BaseModel, ConfigDict

    class Sortie(BaseModel):
        model_config = ConfigDict(extra="forbid")
        categorie: str
        confiance: float

    s = serveurs(limite("4"), OK_EXTERNE)
    _activer(monkeypatch, s.url)
    dormir = Dormeur()
    sortie = interroger_modele_valide(TEXTE_MASQUE, Sortie, fournisseur_externe_autorise=True,
                                      dormir=dormir)
    assert sortie.categorie == "contact" and dormir.attentes == [4.0]


def test_motif_de_repli_lisible() -> None:
    from app.api_analyse.travailleur import motif_repli

    assert motif_repli("passerelle : LimiteDebitAtteinte") == "LimiteDebitAtteinte"


# --- Ollama : comportement inchangé --------------------------------------------------
def test_ollama_429_reste_modele_indisponible_sans_attente(serveurs) -> None:
    s = serveurs(limite("5"), OK_OLLAMA)
    dormir = Dormeur()
    with pytest.raises(ModeleIndisponible):
        interroger_modele(TEXTE_MASQUE, hote=s.url, dormir=dormir)
    assert s.requetes == 1 and dormir.attentes == []


def test_ollama_ignore_le_rythme(monkeypatch, serveurs) -> None:
    monkeypatch.setenv("LLM_API_MAX_RPM", "1")
    s = serveurs(OK_OLLAMA)
    dormir = Dormeur()
    interroger_modele(TEXTE_MASQUE, hote=s.url, dormir=dormir)
    interroger_modele(TEXTE_MASQUE, hote=s.url, dormir=dormir)
    assert dormir.attentes == []


# --- LLM_API_MAX_RPM : rythme partagé ------------------------------------------------
class Horloge:
    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t


def test_rythme_espace_deux_appels_de_l_intervalle() -> None:
    horloge, dormir = Horloge(), Dormeur()
    rythme = Rythme(horloge=horloge)
    rythme.attendre(30, dormir)
    rythme.attendre(30, dormir)
    rythme.attendre(30, dormir)
    assert dormir.attentes == [2.0, 4.0]  # 60 / 30 = 2 s entre deux appels


def test_rythme_intervalle_deja_ecoule_aucune_attente() -> None:
    horloge, dormir = Horloge(), Dormeur()
    rythme = Rythme(horloge=horloge)
    rythme.attendre(25, dormir)
    horloge.t += 10.0
    rythme.attendre(25, dormir)
    assert dormir.attentes == []


def test_rythme_vide_aucune_attente() -> None:
    dormir = Dormeur()
    rythme = Rythme(horloge=Horloge())
    for _ in range(5):
        rythme.attendre(None, dormir)
    assert dormir.attentes == []


def test_rythme_partage_entre_fils() -> None:
    horloge = Horloge()
    rythme = Rythme(horloge=horloge)
    attentes: list[float] = []
    verrou = threading.Lock()

    def dormir(s: float) -> None:
        with verrou:
            attentes.append(s)

    fils = [threading.Thread(target=rythme.attendre, args=(60, dormir)) for _ in range(6)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    assert sorted(attentes) == [1.0, 2.0, 3.0, 4.0, 5.0]  # un créneau distinct par appel


def test_max_rpm_espace_les_appels_externes(monkeypatch, serveurs) -> None:
    horloge, dormir = Horloge(), Dormeur()
    monkeypatch.setattr(passerelle, "RYTHME_EXTERNE", Rythme(horloge=horloge))
    s = serveurs(OK_EXTERNE)
    _activer(monkeypatch, s.url, rpm="25")
    _externe(dormir=dormir)
    _externe(dormir=dormir)
    assert dormir.attentes == [pytest.approx(2.4)]
    assert s.requetes == 2


def test_max_rpm_vide_aucune_attente(monkeypatch, serveurs) -> None:
    s = serveurs(OK_EXTERNE)
    _activer(monkeypatch, s.url, rpm="")
    dormir = Dormeur()
    _externe(dormir=dormir)
    _externe(dormir=dormir)
    assert dormir.attentes == []


def test_max_rpm_compte_aussi_les_reprises_429(monkeypatch, serveurs) -> None:
    horloge, dormir = Horloge(), Dormeur()
    monkeypatch.setattr(passerelle, "RYTHME_EXTERNE", Rythme(horloge=horloge))
    s = serveurs(limite("0"), OK_EXTERNE)
    _activer(monkeypatch, s.url, rpm="60")
    _externe(dormir=dormir)
    assert dormir.attentes == [0.0, 1.0]  # attente du 429, puis créneau du rythme


@pytest.mark.parametrize("valeur", ["zero", "0", "-5", "nan"])
def test_max_rpm_invalide_erreur_claire(monkeypatch, serveurs, valeur) -> None:
    s = serveurs(OK_EXTERNE)
    _activer(monkeypatch, s.url, rpm=valeur)
    with pytest.raises(FournisseurMalConfigure) as erreur:
        _externe(dormir=Dormeur())
    assert "LLM_API_MAX_RPM" in str(erreur.value)
    assert s.requetes == 0
