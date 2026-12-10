"""Textes d'origine des trouvailles, pour l'affichage au propriétaire de la session.

Ils sont relevés une seule fois, à la fin de l'analyse, dans l'instantané qu'elle a
analysé, et gardés en mémoire avec elle : seulement les captures devenues trouvailles,
et seulement si leur empreinte correspond. La route `/origines` ne relit donc jamais la
collecte de A (relire réécrit son fichier de résultats, ce qui échoue sous Windows quand
deux lectures se croisent). Rien n'est journalisé ni envoyé au modèle.

Les relations visibles (`relations_visibles`) sont relevées au même moment : des clés
opaques de tiers, jamais leurs noms.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata
from collections.abc import Sequence
from typing import Any

from app.contracts_models import IdentifierKind, VerifiedIdentifier
from app.contracts_models.models import sha256_hex
from app.integration import depuis_results_json

from .chaine import TrouvailleAnalysee
from .regles import agent_de_capture, nature_de_capture


def textes_d_origine(instantane: dict[str, Any], trouvailles: Sequence[TrouvailleAnalysee], *,
                     user_id: str) -> dict[str, dict[str, str]]:
    """{id de trouvaille: {texte, url, titre}} ; une capture modifiée est omise."""
    voulues = {t.finding.capture_id: t.finding for t in trouvailles}
    sortie: dict[str, dict[str, str]] = {}
    for amont in depuis_results_json(instantane, user_id=user_id):
        capture = amont.capture
        finding = voulues.get(capture.id)
        if finding is None or sha256_hex(capture.raw_text) != finding.capture_hash:
            continue
        sortie[finding.id] = {"texte": capture.raw_text, "url": capture.source.url,
                              "titre": capture.title}
    return sortie


# --- Relations visibles : des tiers COMPTÉS, jamais nommés ----------------------------
_JETON = re.compile(r"<(USER|OTHER)_[A-Z]+(?:_\d+)?>")
_CONTEXTE = {"comment": "commentaires", "mention": "mentions", "link": "mentions",
             "dork": "mentions", "idcrawl": "mentions"}
_LONGUEUR_MAX = 2000


def _normaliser(nom: str) -> str:
    sans_accent = unicodedata.normalize("NFKD", nom)
    sans_accent = "".join(c for c in sans_accent if not unicodedata.combining(c))
    return " ".join(sans_accent.casefold().split())


def _motif_litteral(litteral: str) -> str:
    return r"\s+".join(re.escape(m) for m in re.split(r"\s+", litteral))


def surfaces_tiers(extrait: str, origine: str) -> list[str] | None:
    """Textes cachés sous les jetons `<OTHER_…>` (même règle que le navigateur) ;
    liste vide sans jeton tiers ; None si l'alignement échoue."""
    coupe = extrait.endswith("…")
    masque = extrait[:-1] if coupe else extrait
    jetons = list(_JETON.finditer(masque))
    if not any(j.group(1) == "OTHER" for j in jetons):
        return []
    texte = " ".join(origine.split())[:_LONGUEUR_MAX]
    motif, fin = "^", 0
    for j in jetons:
        motif += _motif_litteral(masque[fin:j.start()]) + "(.+?)"
        fin = j.end()
    reste = masque[fin:]
    motif += _motif_litteral(reste) + ("" if coupe else r"\s*$")
    trouve = re.match(motif, texte)
    if trouve is None:
        return None
    sans_borne = coupe and not reste.strip()
    surfaces: list[str] = []
    for i, j in enumerate(jetons):
        if j.group(1) != "OTHER" or (sans_borne and i == len(jetons) - 1):
            continue
        surface = trouve.group(i + 1).strip()
        if surface and surface not in surfaces:
            surfaces.append(surface)
    return surfaces


def _plateforme(capture_id: str, domaine: str) -> str:
    return agent_de_capture(capture_id) if domaine in {"", "inconnu.local"} else domaine


def relations_visibles(instantane: dict[str, Any], trouvailles: Sequence[TrouvailleAnalysee],
                       identifiants: Sequence[VerifiedIdentifier], *,
                       sel: bytes) -> list[dict[str, str]]:
    """Une entrée par apparition d'un tiers : {plateforme, contexte, personne}.

    `personne` est une clé opaque (HMAC avec `sel`, propre à l'analyse et jamais
    transmis) : elle permet de compter les personnes distinctes et les plus fréquentes
    sans jamais montrer un nom. Les noms de l'utilisateur sont exclus.
    """
    noms_utilisateur = {_normaliser(i.value) for i in identifiants
                        if i.kind is IdentifierKind.name}
    mots_utilisateur = {m for n in noms_utilisateur for m in n.split()}

    def cle(nom: object) -> str | None:
        if not isinstance(nom, str):
            return None
        n = _normaliser(nom)
        if not n or n in noms_utilisateur or n in mots_utilisateur:
            return None
        return hmac.new(sel, n.encode("utf-8"), hashlib.sha256).hexdigest()[:16]

    sortie: list[dict[str, str]] = []
    runs = instantane.get("agent_runs")
    for run in runs if isinstance(runs, list) else []:
        if not isinstance(run, dict):
            continue
        commentaires = run.get("linkedin_post_comments")
        for c in commentaires if isinstance(commentaires, list) else []:
            personne = cle(c.get("commenter_name")) if isinstance(c, dict) else None
            if personne:
                sortie.append({"plateforme": str(run.get("platform") or "LinkedIn"),
                               "contexte": "commentaires", "personne": personne})

    textes = {a.capture.id: a.capture.raw_text
              for a in depuis_results_json(instantane, user_id="relations")}
    for t in trouvailles:
        f = t.finding
        texte = textes.get(f.capture_id)
        if texte is None or "<OTHER_" not in f.masked_excerpt:
            continue
        contexte = _CONTEXTE.get(nature_de_capture(f.capture_id), "textes")
        for surface in surfaces_tiers(f.masked_excerpt, texte) or []:
            personne = cle(surface)
            if personne:
                sortie.append({"plateforme": _plateforme(f.capture_id, f.source.domain),
                               "contexte": contexte, "personne": personne})
    return sortie
