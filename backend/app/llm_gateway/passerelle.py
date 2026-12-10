"""Passerelle vers le modèle de langage local (Ollama) — chantier B0.

Expose une fonction unique, `interroger_modele`, qui envoie un prompt au modèle
local et renvoie sa réponse BRUTE (le texte du modèle, non analysé). Les valeurs
par défaut sont celles de la décision ADR-0002 (qwen2.5:7b, température 0, graine
42, sortie JSON forcée, un seul appel au modèle par message).

Politique de reprise :
- une seule nouvelle tentative sur erreur réseau, délai dépassé ou erreur serveur
  5xx (toutes passagères) ;
- aucune reprise sur une erreur 4xx (modèle absent, requête invalide) : la faute
  vient de l'appel, pas du serveur ;
- aucune reprise sur un contenu mal formé : valider la sortie (JSON, schéma) est
  le rôle de l'appelant ;
- reprise désactivable par `reprise=False` : aucune nouvelle tentative, l'erreur
  passagère remonte au premier échec. Utile pour un appel local déterministe
  (température 0, graine fixe), où une reprise à l'identique ne peut que redoubler
  le délai sans aucune chance de succès (voir ADR-0004).

Politique (ADR-0009, module `politique`) : appliquée à CHAQUE appel, avant tout
envoi (PII de forme fixe, jetons, délimiteurs, longueur, destination/consentement)
et après réception (longueur, URL ; champs hors schéma pour la version validée).
Un refus lève `PolitiqueRefusee` (motif codé), sans reprise.

Journalisation : le modèle, la durée, le numéro de tentative, la destination et la
consommation (tokens, coût) — JAMAIS le contenu d'un prompt ni d'une réponse.

Fournisseur externe (ADR-0014, démo) : avec `LLM_PROVIDER=openai_compatible`, un appel
qui passe `fournisseur_externe_autorise=True` part vers une API compatible OpenAI
(`fournisseur.py`) au lieu d'Ollama ; sans ce paramètre, l'appel reste local. Avant
l'envoi, contrôle `TEXTE_NON_MASQUE` en plus de la politique ; délai, reprise et
erreurs typées identiques ; la clé n'apparaît ni dans les journaux ni dans les erreurs.
Sur ce chemin seulement, un HTTP 429 est attendu puis réessayé (au plus 3 fois, puis
`LimiteDebitAtteinte`) et `LLM_API_MAX_RPM` impose un rythme maximal (`debit.py`).

Noms de variables et d'API en français (convention du chantier B0).
"""

from __future__ import annotations

import base64
import binascii
import functools
import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from .debit import REPRISES_429, Dormir, Rythme, attente_429

# Les exceptions vivent dans `erreurs` (évite un import circulaire avec la
# politique) et sont réexportées ici : les imports existants restent valides.
from .erreurs import (
    DelaiDepasse,
    ErreurPasserelle,
    ErreurReseau,
    ErreurServeur,
    ImageNonPriseEnCharge,
    LimiteDebitAtteinte,
    ModeleIndisponible,
    SortieNonConforme,
)
from .fournisseur import (
    FOURNISSEUR_EXTERNE,
    ConfigExterne,
    config_externe,
    fournisseur_configure,
)
from .politique import (
    LIMITES_DEFAUT,
    Consommation,
    Destination,
    FournisseurConsentement,
    LimitesPolitique,
    consentement_refuse,
    mesurer_consommation,
    verifier_champs,
    verifier_destination,
    verifier_entree,
    verifier_sortie,
    verifier_texte_masque,
)

# Validation par pydantic, déjà utilisé par le dépôt (backend/app/contracts_models,
# source des schémas de contracts/jsonschema). Aucune dépendance nouvelle.
_ModeleSortie = TypeVar("_ModeleSortie", bound=BaseModel)

# Valeurs par défaut — décision ADR-0002, non rediscutée ici.
MODELE_DEFAUT = "qwen2.5:7b"
TEMPERATURE_DEFAUT = 0.0
GRAINE_DEFAUT = 42
HOTE_DEFAUT = "http://localhost:11434"
FORMAT_DEFAUT: str | dict | None = "json"  # sortie JSON forcée au niveau de l'API Ollama
# Garde-fou contre un processus bloqué, PAS un engagement de performance : le
# budget de 30 s par message (cahier des charges) est à la charge de l'appelant.
DELAI_DEFAUT_S = 60.0

_journal = logging.getLogger("llm_gateway")

# Erreurs passagères : une nouvelle tentative peut réussir.
_ERREURS_REPRISE = (ErreurServeur, DelaiDepasse, ErreurReseau)


def _construire_charge(
    prompt: str,
    systeme: str | None,
    modele: str,
    temperature: float,
    graine: int,
    format_reponse: str | dict | None,
) -> dict:
    """Construit la charge utile de /api/chat (messages + options déterministes)."""
    messages = []
    if systeme:
        messages.append({"role": "system", "content": systeme})
    messages.append({"role": "user", "content": prompt})
    charge: dict = {
        "model": modele,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature, "seed": graine},
    }
    if format_reponse is not None:
        charge["format"] = format_reponse
    return charge


def _detail_court(exc: urllib.error.HTTPError) -> str:
    """Court extrait de l'erreur HTTP, pour le message d'exception (jamais journalisé)."""
    try:
        corps = exc.read().decode("utf-8", "replace").strip()
    except (OSError, ValueError):
        corps = ""
    return corps[:200] if corps else f"{exc.code} {exc.msg}"


def _sans_secret(texte: str, secret: str | None) -> str:
    """Retire la clé d'un texte destiné à un message d'erreur (un serveur peut la renvoyer)."""
    return texte.replace(secret, "***") if secret else texte


def _lire_ollama(enveloppe: dict) -> tuple[str, dict]:
    """Contenu et compteurs d'une réponse Ollama (/api/chat)."""
    return (enveloppe.get("message") or {}).get("content", ""), enveloppe


def _lire_openai(enveloppe: dict) -> tuple[str, dict]:
    """Contenu d'une réponse compatible OpenAI, compteurs ramenés au format Ollama."""
    choix = enveloppe.get("choices")
    message = choix[0].get("message") if isinstance(choix, list) and choix and isinstance(choix[0], dict) else {}
    contenu = (message or {}).get("content") or ""
    usage = enveloppe.get("usage") if isinstance(enveloppe.get("usage"), dict) else {}
    return contenu, {"prompt_eval_count": usage.get("prompt_tokens"),
                     "eval_count": usage.get("completion_tokens")}


class _TropDeRequetes(ErreurPasserelle):
    """HTTP 429 de l'API externe (interne) : porte seulement l'en-tête Retry-After."""

    def __init__(self, retry_after: str | None) -> None:
        super().__init__("HTTP 429 : limite de débit du fournisseur externe")
        self.retry_after = retry_after


# Rythme des appels externes, partagé par tout le processus (`LLM_API_MAX_RPM`).
RYTHME_EXTERNE = Rythme()


def _corps_json(exc: urllib.error.HTTPError) -> bool:
    """Le corps d'une erreur HTTP est-il un objet JSON ? Lu borné, jamais conservé."""
    try:
        return isinstance(json.loads(exc.read(65536).decode("utf-8")), dict)
    except (OSError, ValueError, UnicodeDecodeError):
        return False


def _appel_unique(
    url: str, donnees: bytes, delai_s: float, *,
    en_tetes: dict[str, str] | None = None, secret: str | None = None,
    lire: Callable[[dict], tuple[str, dict]] = _lire_ollama, nom: str = "Ollama",
    avant: Callable[[], None] | None = None,
) -> tuple[str, dict]:
    """Un seul appel HTTP. Renvoie (contenu brut, enveloppe), ou lève une erreur typée.
    L'enveloppe sert au métrage (compteurs de tokens). `secret` (la clé d'une API
    externe) est retiré de tout message d'erreur."""
    requete = urllib.request.Request(
        url, data=donnees, headers={"Content-Type": "application/json", **(en_tetes or {})}
    )
    if avant is not None:
        avant()  # rythme maximal du fournisseur externe : attend son créneau
    try:
        with urllib.request.urlopen(requete, timeout=delai_s) as reponse:
            corps = reponse.read()
    except urllib.error.HTTPError as exc:
        # 429 d'une API externe : limite de débit, gérée par l'appelant (attente puis
        # nouvelle tentative). Seul l'en-tête Retry-After est gardé, jamais le corps.
        if secret and exc.code == 429:
            raise _TropDeRequetes(exc.headers.get("Retry-After") if exc.headers else None) from None
        # 403 sans corps JSON : un pare-feu intermédiaire a refusé la requête, qui n'a
        # jamais atteint le fournisseur. Le corps n'est jamais cité.
        if secret and exc.code == 403 and not _corps_json(exc):
            raise ModeleIndisponible(
                "HTTP 403 : appel bloqué avant le fournisseur externe (pare-feu intermédiaire)"
            ) from None
        # 401/403 d'une API externe : accès refusé, sans le corps (il peut citer la clé).
        if secret and exc.code in (401, 403):
            raise ModeleIndisponible(f"HTTP {exc.code} : accès refusé par le fournisseur externe") from None
        detail = _sans_secret(_detail_court(exc), secret)
        # 4xx : la faute vient de l'appel (modèle absent, requête invalide).
        if 400 <= exc.code < 500:
            raise ModeleIndisponible(f"HTTP {exc.code} : {detail}") from (None if secret else exc)
        # 5xx : le serveur a flanché ; peut être passager.
        raise ErreurServeur(f"HTTP {exc.code} : {detail}") from (None if secret else exc)
    except urllib.error.URLError as exc:
        # urllib enveloppe parfois le délai dépassé dans une URLError.
        if isinstance(exc.reason, TimeoutError):
            raise DelaiDepasse(f"délai dépassé au-delà de {delai_s} s") from exc
        raise ErreurReseau(f"connexion impossible : {_sans_secret(str(exc.reason), secret)}") from exc
    except TimeoutError as exc:
        raise DelaiDepasse(f"délai dépassé au-delà de {delai_s} s") from exc

    try:
        enveloppe = json.loads(corps.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ErreurPasserelle(f"réponse de {nom} illisible (JSON attendu)") from exc
    if not isinstance(enveloppe, dict):
        raise ErreurPasserelle(f"réponse de {nom} illisible (objet JSON attendu)")
    return lire(enveloppe)


def _executer(
    url: str, donnees: bytes, *, delai_s: float, reprise: bool, modele: str,
    destination: Destination, limites: LimitesPolitique,
    sur_consommation: Callable[[Consommation], None] | None,
    en_tetes: dict[str, str] | None = None, secret: str | None = None,
    lire: Callable[[dict], tuple[str, dict]] = _lire_ollama, nom: str = "Ollama",
    avant: Callable[[], None] | None = None,
) -> str:
    """Boucle d'appel commune : une tentative, au plus une reprise sur erreur passagère,
    métrage, puis politique de sortie. Identique quel que soit le fournisseur."""
    derniere_erreur: ErreurPasserelle | None = None
    # Un appel, puis au plus une reprise ; `reprise=False` n'en fait qu'un.
    tentatives = (1, 2) if reprise else (1,)
    for tentative in tentatives:
        depart = time.perf_counter()
        try:
            contenu, enveloppe = _appel_unique(url, donnees, delai_s, en_tetes=en_tetes,
                                               secret=secret, lire=lire, nom=nom, avant=avant)
        except ModeleIndisponible:
            # 4xx : aucune reprise. On journalise le modèle, pas le contenu.
            _journal.warning("modèle %s indisponible (tentative %d, destination %s)",
                             modele, tentative, destination.value)
            raise
        except _ERREURS_REPRISE as exc:
            derniere_erreur = exc
            _journal.warning(
                "tentative %d vers le modèle %s en échec (%s, destination %s)",
                tentative, modele, type(exc).__name__, destination.value,
            )
            continue
        duree = time.perf_counter() - depart
        _journal.info(
            "modèle %s : réponse obtenue en %.2f s (tentative %d, destination %s)",
            modele, duree, tentative, destination.value,
        )
        # FR-S36 : métrage AVANT le contrôle de sortie — un appel refusé a consommé.
        conso = mesurer_consommation(
            enveloppe, modele=modele, destination=destination, duree_s=duree
        )
        _journal.info(
            "consommation modèle %s : %s tokens en entrée, %s en sortie, %.4f € (destination %s)",
            modele, conso.tokens_entree, conso.tokens_sortie, conso.cout_eur, destination.value,
        )
        if sur_consommation is not None:
            sur_consommation(conso)
        # Politique de sortie : longueur bornée, aucune URL générée.
        verifier_sortie(contenu, limites=limites)
        return contenu

    # Les deux tentatives ont échoué sur une erreur passagère.
    if derniere_erreur is not None:
        raise derniere_erreur
    raise ErreurPasserelle("échec inattendu de la passerelle")  # ne devrait pas arriver


def _externe_choisi(autorise: bool) -> ConfigExterne | None:
    """Configuration externe si l'appel est autorisé ET l'option activée ; sinon None
    (Ollama). Un appel non autorisé ne lit même pas `LLM_PROVIDER`."""
    if not autorise or fournisseur_configure() != FOURNISSEUR_EXTERNE:
        return None
    return config_externe()


def _charge_openai(messages: list[dict], cfg: ConfigExterne, temperature: float, graine: int,
                   format_reponse: str | dict | None) -> bytes:
    charge: dict[str, Any] = {"model": cfg.modele, "messages": messages, "stream": False,
                              "temperature": temperature}
    if cfg.avec_seed:
        # Retiré avec LLM_API_SANS_SEED=1 (API qui refuse ce champ) : la reproductibilité
        # d'un appel à l'autre n'est alors plus garantie, même à température 0.
        charge["seed"] = graine
    if format_reponse is not None:
        # Sortie JSON demandée ; le schéma reste validé ensuite par pydantic.
        charge["response_format"] = {"type": "json_object"}
    return json.dumps(charge).encode("utf-8")


# Agent annoncé à l'API externe : l'agent par défaut d'urllib (« Python-urllib/x.y »)
# est refusé par certains pare-feu placés devant les fournisseurs (403).
USER_AGENT_EXTERNE = "PrivacyGuard-demo/1.0"


def _appel_externe(messages: list[dict], cfg: ConfigExterne, *, temperature: float, graine: int,
                   format_reponse: str | dict | None, delai_s: float, reprise: bool,
                   limites: LimitesPolitique,
                   sur_consommation: Callable[[Consommation], None] | None,
                   dormir: Dormir) -> str:
    """Appel externe. Sur HTTP 429 : attente (Retry-After, sinon croissante, plafonnée)
    puis nouvelle tentative, au plus `REPRISES_429` fois quel que soit `reprise`, puis
    `LimiteDebitAtteinte`. Chaque envoi (reprises comprises) respecte `LLM_API_MAX_RPM`.
    Le délai `delai_s` vaut pour chaque requête : les attentes ne l'entament pas."""
    donnees = _charge_openai(messages, cfg, temperature, graine, format_reponse)

    def creneau() -> None:
        # Global lu à l'appel : un seul rythme pour tout le processus.
        RYTHME_EXTERNE.attendre(cfg.max_rpm, dormir)

    for tentative in range(REPRISES_429 + 1):
        try:
            return _executer(
                f"{cfg.url_base}/chat/completions", donnees,
                delai_s=delai_s, reprise=reprise, modele=cfg.modele,
                destination=Destination.cloud, limites=limites,
                sur_consommation=sur_consommation,
                en_tetes={"Authorization": f"Bearer {cfg.cle}",
                          "User-Agent": USER_AGENT_EXTERNE},
                secret=cfg.cle, lire=_lire_openai, nom="l'API externe", avant=creneau,
            )
        except _TropDeRequetes as exc:
            if tentative == REPRISES_429:
                break
            attente = attente_429(exc.retry_after, tentative + 1)
            _journal.warning("429, attente %.1f s, tentative %d", attente, tentative + 1)
            dormir(attente)
    raise LimiteDebitAtteinte(
        f"HTTP 429 : limite de débit du fournisseur externe toujours atteinte après "
        f"{REPRISES_429} nouvelles tentatives"
    ) from None


def avec_fournisseur_externe(fonction: Callable[..., Any]) -> functools.partial:
    """`fonction` (passerelle) avec `fournisseur_externe_autorise=True` : à utiliser
    UNIQUEMENT par les appelants de la partie B (classification, fraude, simulation)."""
    return functools.partial(fonction, fournisseur_externe_autorise=True)


def interroger_modele(
    prompt: str,
    *,
    systeme: str | None = None,
    modele: str = MODELE_DEFAUT,
    temperature: float = TEMPERATURE_DEFAUT,
    graine: int = GRAINE_DEFAUT,
    format_reponse: str | dict | None = FORMAT_DEFAUT,
    hote: str = HOTE_DEFAUT,
    delai_s: float = DELAI_DEFAUT_S,
    reprise: bool = True,
    destination: Destination = Destination.local,
    utilisateur: str | None = None,
    consentement: FournisseurConsentement = consentement_refuse,
    limites: LimitesPolitique = LIMITES_DEFAUT,
    sur_consommation: Callable[[Consommation], None] | None = None,
    fournisseur_externe_autorise: bool = False,
    dormir: Dormir = time.sleep,
) -> str:
    """Envoie `prompt` au modèle local via Ollama (/api/chat) et renvoie la réponse BRUTE.

    - `fournisseur_externe_autorise=True` ET `LLM_PROVIDER=openai_compatible` : l'appel
      part vers l'API externe configurée (ADR-0014), après le contrôle
      `TEXTE_NON_MASQUE` ; destination `cloud`, mêmes délai, reprise et erreurs. Sans
      ce paramètre, l'appel reste sur Ollama quelle que soit `LLM_PROVIDER`.

    - Politique (ADR-0009) AVANT tout envoi : PII de forme fixe et jetons hors
      format refusés, structure des délimiteurs et longueur bornée, destination
      cloud seulement avec `utilisateur` + consentement. APRÈS réception : longueur
      bornée, aucune URL. Un refus lève `PolitiqueRefusee`, sans reprise.
    - Une seule nouvelle tentative sur erreur réseau, délai dépassé ou erreur 5xx.
    - `reprise=False` supprime cette unique reprise : l'erreur passagère remonte au
      premier échec. Le pire cas est alors un seul `delai_s` au lieu de deux. Adapté
      à un appel local déterministe, où reprendre à l'identique ne peut pas réussir.
    - Aucune reprise sur une erreur 4xx (-> `ModeleIndisponible`) ni sur un contenu
      mal formé : la validation (JSON, schéma) est à la charge de l'appelant.
    - `format_reponse="json"` force une sortie JSON ; passer un dict (schéma Ollama)
      pour une sortie structurée, ou None pour laisser le modèle libre.
    - `sur_consommation` reçoit la `Consommation` (tokens, coût) de chaque appel
      abouti, y compris quand sa sortie est ensuite refusée par la politique.
    - Fournisseur externe seulement : un HTTP 429 est attendu puis réessayé (au plus 3
      fois, indépendamment de `reprise`) ; `LLM_API_MAX_RPM` espace les appels.
      `dormir` réalise ces attentes (injectable). Ollama : 429 = 4xx, comme avant.

    Lève `PolitiqueRefusee`, `DestinationNonConfiguree`, `FournisseurMalConfigure`,
    `ModeleIndisponible`, `LimiteDebitAtteinte`, `ErreurServeur`, `DelaiDepasse` ou
    `ErreurReseau` (toutes dérivées de `ErreurPasserelle`).
    """
    cfg = _externe_choisi(fournisseur_externe_autorise)
    if cfg is not None:
        # Démo (ADR-0014) : l'activation par l'opérateur tient lieu de consentement
        # (exception à l'ADR-0009) ; texte masqué exigé, AVANT tout envoi.
        verifier_texte_masque(prompt, systeme)
        verifier_entree(prompt, systeme, limites=limites)
        messages = ([{"role": "system", "content": systeme}] if systeme else []) + [
            {"role": "user", "content": prompt}]
        return _appel_externe(messages, cfg, temperature=temperature, graine=graine,
                              format_reponse=format_reponse, delai_s=delai_s, reprise=reprise,
                              limites=limites, sur_consommation=sur_consommation,
                              dormir=dormir)

    # Politique d'entrée : AVANT tout appel réseau, quelle que soit la destination.
    verifier_entree(prompt, systeme, limites=limites)
    verifier_destination(destination, utilisateur, consentement)

    url = f"{hote}/api/chat"
    charge = _construire_charge(prompt, systeme, modele, temperature, graine, format_reponse)
    donnees = json.dumps(charge).encode("utf-8")
    return _executer(url, donnees, delai_s=delai_s, reprise=reprise, modele=modele,
                     destination=destination, limites=limites, sur_consommation=sur_consommation)


def interroger_modele_valide(
    prompt: str,
    schema: type[_ModeleSortie],
    *,
    systeme: str | None = None,
    modele: str = MODELE_DEFAUT,
    temperature: float = TEMPERATURE_DEFAUT,
    graine: int = GRAINE_DEFAUT,
    hote: str = HOTE_DEFAUT,
    delai_s: float = DELAI_DEFAUT_S,
    reprise: bool = True,
    destination: Destination = Destination.local,
    utilisateur: str | None = None,
    consentement: FournisseurConsentement = consentement_refuse,
    limites: LimitesPolitique = LIMITES_DEFAUT,
    sur_consommation: Callable[[Consommation], None] | None = None,
    fournisseur_externe_autorise: bool = False,
    dormir: Dormir = time.sleep,
) -> _ModeleSortie:
    """Interroge le modèle ET valide sa sortie contre `schema` (un modèle pydantic).

    Point d'entrée RECOMMANDÉ : il centralise la garantie « sortie validée par
    schéma JSON strict » au lieu de la laisser à chaque appelant. Le schéma est
    imposé au niveau de l'API Ollama (champ `format`), puis la sortie est validée
    par pydantic. Aucune relance sur sortie non conforme : une sortie non conforme
    (JSON invalide, champs manquants OU champs absents du schéma — refusés même si
    le schéma tolère l'excédent) lève `SortieNonConforme` — corriger n'est pas le
    rôle de la passerelle.

    `reprise`, `dormir` et les paramètres de politique sont transmis tels quels à
    `interroger_modele` (voir ce dernier).

    Renvoie l'instance validée du modèle `schema`.
    """
    brut = interroger_modele(
        prompt,
        systeme=systeme,
        modele=modele,
        temperature=temperature,
        graine=graine,
        format_reponse=schema.model_json_schema(),
        hote=hote,
        delai_s=delai_s,
        reprise=reprise,
        destination=destination,
        utilisateur=utilisateur,
        consentement=consentement,
        limites=limites,
        sur_consommation=sur_consommation,
        fournisseur_externe_autorise=fournisseur_externe_autorise,
        dormir=dormir,
    )
    try:
        verifier_champs(brut, schema)
    except SortieNonConforme:
        _journal.warning("sortie hors schéma %s (modèle %s)", schema.__name__, modele)
        raise
    try:
        return schema.model_validate_json(brut)
    except ValidationError as exc:
        # On ne journalise QUE le nom du schéma et du modèle, jamais la sortie.
        _journal.warning("sortie non conforme au schéma %s (modèle %s)", schema.__name__, modele)
        raise SortieNonConforme(
            f"sortie du modèle non conforme au schéma {schema.__name__}"
        ) from exc


# --- Image (prévu, non utilisé) ---------------------------------------------------------
TYPES_IMAGE = ("image/jpeg", "image/png", "image/webp")
TAILLE_IMAGE_MAX_OCTETS = 4 * 1024 * 1024


def interroger_modele_image(
    prompt: str,
    image_base64: str,
    type_mime: str,
    *,
    systeme: str | None = None,
    temperature: float = TEMPERATURE_DEFAUT,
    graine: int = GRAINE_DEFAUT,
    format_reponse: str | dict | None = FORMAT_DEFAUT,
    delai_s: float = DELAI_DEFAUT_S,
    reprise: bool = True,
    limites: LimitesPolitique = LIMITES_DEFAUT,
    sur_consommation: Callable[[Consommation], None] | None = None,
    fournisseur_externe_autorise: bool = False,
    dormir: Dormir = time.sleep,
) -> str:
    """Envoie un texte ET une image (format OpenAI, `image_url` en `data:…;base64`) au
    fournisseur externe ; renvoie la réponse BRUTE. PRÉVU, NON UTILISÉ (ADR-0014).

    Uniquement avec le fournisseur externe ACTIVÉ et un appel AUTORISÉ ; sinon
    `ImageNonPriseEnCharge` et rien ne part. Type limité à JPEG/PNG/WebP, base64
    valide, 4 Mo au plus. Le texte passe les mêmes contrôles que `interroger_modele`.
    Limite : le contenu de l'image (visages, texte) n'est PAS contrôlé ici ; un futur
    appelant devra l'avoir traité (floutage) avant.
    """
    cfg = _externe_choisi(fournisseur_externe_autorise)
    if cfg is None:
        raise ImageNonPriseEnCharge("l'envoi d'image exige le fournisseur externe activé et autorisé")
    if type_mime not in TYPES_IMAGE:
        raise ImageNonPriseEnCharge("type d'image non pris en charge (JPEG, PNG ou WebP)")
    try:
        brut = base64.b64decode(image_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ImageNonPriseEnCharge("image : base64 invalide") from exc
    if not brut or len(brut) > TAILLE_IMAGE_MAX_OCTETS:
        raise ImageNonPriseEnCharge("image vide ou trop lourde (4 Mo au plus)")
    verifier_texte_masque(prompt, systeme)
    verifier_entree(prompt, systeme, limites=limites)
    messages = ([{"role": "system", "content": systeme}] if systeme else []) + [{
        "role": "user",
        "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:{type_mime};base64,{image_base64}"}},
        ],
    }]
    return _appel_externe(messages, cfg, temperature=temperature, graine=graine,
                          format_reponse=format_reponse, delai_s=delai_s, reprise=reprise,
                          limites=limites, sur_consommation=sur_consommation, dormir=dormir)
