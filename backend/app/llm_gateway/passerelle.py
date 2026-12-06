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

Journalisation : le modèle, la durée, le numéro de tentative et la consommation
(tokens, coût) — JAMAIS le contenu d'un prompt ni d'une réponse.

Noms de variables et d'API en français (convention du chantier B0).
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel, ValidationError

# Les exceptions vivent dans `erreurs` (évite un import circulaire avec la
# politique) et sont réexportées ici : les imports existants restent valides.
from .erreurs import (
    DelaiDepasse,
    ErreurPasserelle,
    ErreurReseau,
    ErreurServeur,
    ModeleIndisponible,
    SortieNonConforme,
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


def _appel_unique(url: str, donnees: bytes, delai_s: float) -> tuple[str, dict]:
    """Un seul appel HTTP à Ollama. Renvoie (contenu brut, enveloppe), ou lève une
    erreur typée. L'enveloppe sert au métrage (compteurs de tokens)."""
    requete = urllib.request.Request(
        url, data=donnees, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(requete, timeout=delai_s) as reponse:
            corps = reponse.read()
    except urllib.error.HTTPError as exc:
        detail = _detail_court(exc)
        # 4xx : la faute vient de l'appel (modèle absent, requête invalide).
        if 400 <= exc.code < 500:
            raise ModeleIndisponible(f"HTTP {exc.code} : {detail}") from exc
        # 5xx : le serveur a flanché ; peut être passager.
        raise ErreurServeur(f"HTTP {exc.code} : {detail}") from exc
    except urllib.error.URLError as exc:
        # urllib enveloppe parfois le délai dépassé dans une URLError.
        if isinstance(exc.reason, TimeoutError):
            raise DelaiDepasse(f"délai dépassé au-delà de {delai_s} s") from exc
        raise ErreurReseau(f"connexion impossible : {exc.reason}") from exc
    except TimeoutError as exc:
        raise DelaiDepasse(f"délai dépassé au-delà de {delai_s} s") from exc

    try:
        enveloppe = json.loads(corps.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ErreurPasserelle("réponse d'Ollama illisible (JSON attendu)") from exc
    if not isinstance(enveloppe, dict):
        raise ErreurPasserelle("réponse d'Ollama illisible (objet JSON attendu)")
    return (enveloppe.get("message") or {}).get("content", ""), enveloppe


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
) -> str:
    """Envoie `prompt` au modèle local via Ollama (/api/chat) et renvoie la réponse BRUTE.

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

    Lève `PolitiqueRefusee`, `DestinationNonConfiguree`, `ModeleIndisponible`,
    `ErreurServeur`, `DelaiDepasse` ou `ErreurReseau` (toutes dérivées de
    `ErreurPasserelle`).
    """
    # Politique d'entrée : AVANT tout appel réseau, quelle que soit la destination.
    verifier_entree(prompt, systeme, limites=limites)
    verifier_destination(destination, utilisateur, consentement)

    url = f"{hote}/api/chat"
    charge = _construire_charge(prompt, systeme, modele, temperature, graine, format_reponse)
    donnees = json.dumps(charge).encode("utf-8")

    derniere_erreur: ErreurPasserelle | None = None
    # Un appel, puis au plus une reprise ; `reprise=False` n'en fait qu'un.
    tentatives = (1, 2) if reprise else (1,)
    for tentative in tentatives:
        depart = time.perf_counter()
        try:
            contenu, enveloppe = _appel_unique(url, donnees, delai_s)
        except ModeleIndisponible:
            # 4xx : aucune reprise. On journalise le modèle, pas le contenu.
            _journal.warning("modèle %s indisponible (tentative %d)", modele, tentative)
            raise
        except _ERREURS_REPRISE as exc:
            derniere_erreur = exc
            _journal.warning(
                "tentative %d vers le modèle %s en échec (%s)",
                tentative, modele, type(exc).__name__,
            )
            continue
        duree = time.perf_counter() - depart
        _journal.info(
            "modèle %s : réponse obtenue en %.2f s (tentative %d)", modele, duree, tentative,
        )
        # FR-S36 : métrage AVANT le contrôle de sortie — un appel refusé a consommé.
        conso = mesurer_consommation(
            enveloppe, modele=modele, destination=destination, duree_s=duree
        )
        _journal.info(
            "consommation modèle %s : %s tokens en entrée, %s en sortie, %.4f €",
            modele, conso.tokens_entree, conso.tokens_sortie, conso.cout_eur,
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
) -> _ModeleSortie:
    """Interroge le modèle ET valide sa sortie contre `schema` (un modèle pydantic).

    Point d'entrée RECOMMANDÉ : il centralise la garantie « sortie validée par
    schéma JSON strict » au lieu de la laisser à chaque appelant. Le schéma est
    imposé au niveau de l'API Ollama (champ `format`), puis la sortie est validée
    par pydantic. Aucune relance sur sortie non conforme : une sortie non conforme
    (JSON invalide, champs manquants OU champs absents du schéma — refusés même si
    le schéma tolère l'excédent) lève `SortieNonConforme` — corriger n'est pas le
    rôle de la passerelle.

    `reprise` et les paramètres de politique sont transmis tels quels à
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
