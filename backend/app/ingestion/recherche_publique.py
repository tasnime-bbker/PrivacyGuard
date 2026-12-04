"""Adaptateur : sortie de la collecte par moteur de recherche -> RawCapture.

Propriétaire : Membre B. Ce module prend la sortie réelle des agents de recherche
publique de la collègue (google_dork_agent.search_self, scripts/exposure_check.py)
et en produit des RawCapture valides, prêts pour le pipeline.

Périmètre : findings de type recherche (Serper / moteur) uniquement. Ces findings
sont des extraits d'index renvoyés par une API de recherche : AUCUNE page n'a été
récupérée, donc la capture est en mode `search_api` et http_status reste absent
(voir ADR-0006).

Principe directeur : plutôt que de fabriquer un RawCapture bancal à partir d'une
entrée douteuse, l'adaptateur refuse par une exception typée `EntreeInvalide`.
Il ne devine jamais une donnée manquante (ni l'URL, ni le texte, ni la langue
quand elle n'est pas déductible).

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from pydantic import ValidationError

from app.contracts_models import CaptureMode, CaptureSource, RawCapture, sha256_hex

# Langue : code ISO 639-1, deux lettres minuscules (même forme que le contrat).
_LANG_RE = re.compile(r"[a-z]{2}\Z")
# Plage de l'écriture arabe (bloc de base) : suffit à distinguer "ar" du latin.
_ARABIC_RE = re.compile(r"[؀-ۿ]")
# Durée de conservation par défaut (RGPD : on ne garde pas indéfiniment).
_DEFAULT_RETENTION = timedelta(days=90)


class EntreeInvalide(ValueError):
    """Entrée de collecte mal formée : refusée avant toute construction de RawCapture.

    Hérite de ValueError pour qu'un appelant puisse l'attraper largement, tout en
    restant un type distinct propre à l'ingestion.
    """


def _detecter_langue(text: str) -> str | None:
    """Déduit la langue quand c'est sûr, sinon None.

    On ne reconnaît que l'arabe (écriture non latine, sans ambiguïté). Le français
    et l'anglais partagent l'alphabet latin : les distinguer d'un simple extrait
    n'est pas fiable, donc on renvoie None et l'appelant devra fournir `lang`.
    """
    if _ARABIC_RE.search(text):
        return "ar"
    return None


def _texte_propre(valeur: object) -> str:
    """Normalise un champ texte optionnel du finding (chaîne nettoyée, jamais None)."""
    if valeur is None:
        return ""
    if not isinstance(valeur, str):
        raise EntreeInvalide(f"champ texte attendu, reçu {type(valeur).__name__}")
    return valeur.strip()


def _url_valide(finding: Mapping[str, object]) -> str:
    """Extrait l'URL (clé `url` de l'agent, `link` du script) et la valide."""
    brut = finding.get("url") if finding.get("url") else finding.get("link")
    url = _texte_propre(brut)
    if not url:
        raise EntreeInvalide("finding sans URL (`url`/`link`)")
    scheme = urlparse(url).scheme.lower()
    if scheme not in ("http", "https"):
        raise EntreeInvalide(f"URL non http(s) : {url!r}")
    return url


def _domaine(finding: Mapping[str, object], url: str) -> str:
    """Domaine fourni par le finding, ou déduit de l'URL à défaut."""
    domain = _texte_propre(finding.get("domain"))
    if domain:
        return domain
    netloc = urlparse(url).netloc
    if netloc.startswith("www."):
        netloc = netloc[len("www.") :]
    if not netloc:
        raise EntreeInvalide(f"domaine indéductible de l'URL : {url!r}")
    return netloc


def _resoudre_langue(lang: str | None, raw_text: str) -> str:
    """Valide la langue fournie, ou la déduit ; refuse si indéterminable."""
    if lang is not None:
        if not _LANG_RE.fullmatch(lang):
            raise EntreeInvalide(f"lang mal formé : {lang!r} (attendu deux lettres minuscules)")
        return lang
    detectee = _detecter_langue(raw_text)
    if detectee is None:
        raise EntreeInvalide(
            "langue indéterminable depuis l'extrait : fournir `lang` explicitement"
        )
    return detectee


def capture_depuis_finding(
    finding: Mapping[str, object],
    *,
    user_id: str,
    lang: str | None = None,
    moment: datetime | None = None,
    retention: timedelta = _DEFAULT_RETENTION,
) -> RawCapture:
    """Construit un RawCapture valide depuis un finding de recherche, ou refuse.

    Args:
        finding: un résultat de recherche (dict aux clés searched/url|link/title/
            snippet/domain...). Les clés surnuméraires sont ignorées.
        user_id: propriétaire de la capture (obligatoire, non vide).
        lang: langue ISO 639-1. Si absente, déduite quand c'est sûr (arabe) ;
            sinon l'entrée est refusée.
        moment: instant de collecte (UTC). Par défaut : maintenant.
        retention: durée de conservation (par défaut 90 jours).

    Raises:
        EntreeInvalide: entrée mal formée (type, URL, texte, langue, user_id)
            ou qui ne produirait pas un RawCapture valide.
    """
    if not isinstance(finding, Mapping):
        raise EntreeInvalide(f"finding doit être un mapping, reçu {type(finding).__name__}")
    if not isinstance(user_id, str) or not user_id.strip():
        raise EntreeInvalide("user_id obligatoire et non vide")

    url = _url_valide(finding)
    raw_text = _texte_propre(finding.get("snippet"))
    if not raw_text:
        raise EntreeInvalide("finding sans contenu (`snippet` vide)")
    resolved_lang = _resoudre_langue(lang, raw_text)
    domain = _domaine(finding, url)
    title = _texte_propre(finding.get("title"))

    fetched_at = moment if moment is not None else datetime.now(UTC)
    # Identifiant déterministe : une même page pour un même utilisateur donne
    # toujours la même capture, indépendamment de l'instant de collecte.
    capture_id = "cap_" + sha256_hex(f"{user_id.strip()}|{url}")[:24]

    try:
        return RawCapture(
            id=capture_id,
            user_id=user_id.strip(),
            source=CaptureSource(url=url, domain=domain, mode=CaptureMode.search_api),
            fetched_at=fetched_at,
            # Aucune page récupérée en mode search_api : http_status reste absent.
            title=title,
            lang=resolved_lang,
            raw_text=raw_text,
            content_hash=sha256_hex(raw_text),
            retention_until=fetched_at + retention,
        )
    except ValidationError as exc:
        # Garde-fou : toute invalidité résiduelle devient une EntreeInvalide,
        # jamais un RawCapture partiel ni une ValidationError brute qui fuite.
        raise EntreeInvalide(f"finding invalide : {exc}") from exc


def captures_depuis_resultats(
    findings: Sequence[Mapping[str, object]],
    *,
    user_id: str,
    lang: str | None = None,
    moment: datetime | None = None,
    retention: timedelta = _DEFAULT_RETENTION,
) -> list[RawCapture]:
    """Adapte une liste de findings. Refuse tout le lot si un élément est mal formé."""
    if isinstance(findings, str | bytes | Mapping) or not isinstance(findings, Sequence):
        raise EntreeInvalide("findings doit être une liste de findings")
    return [
        capture_depuis_finding(
            finding, user_id=user_id, lang=lang, moment=moment, retention=retention
        )
        for finding in findings
    ]
