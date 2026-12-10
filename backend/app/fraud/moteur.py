"""Moteur d'analyse de fraude d'un message suspect (B7) → `FraudVerdict` (I-14).

Pipeline :
  1. extraction du texte (message collé, ou corps d'un .eml) ;
  2. liens remplacés par `[lien]`, puis masquage des PII (`mask()` SANS portillon :
     un message suspect s'analyse même s'il ne cite pas l'utilisateur) ;
  3. signaux techniques par safe_inspect, EN PARALLÈLE de l'étape 4 ;
  4. UN SEUL appel au modèle, via la passerelle, sur le texte masqué ;
  5. corrélation avec l'exposition connue (source probable, sans points) ;
  6. score du barème, niveau, explications figées, recommandations.

Mode dégradé : si le masquage, le modèle ou safe_inspect échoue, le verdict repose
sur ce qui reste, et le statut le dit. Aucun signal n'est jamais inventé.

Journaux : identifiant d'analyse, statuts, score, durée. JAMAIS le texte, une URL,
un domaine ou une sortie du modèle.
"""

from __future__ import annotations

import html
import logging
import re
import time
import uuid
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as DelaiFutur
from dataclasses import dataclass
from datetime import UTC, datetime
from email import policy
from email.parser import BytesParser
from typing import Literal, Protocol

from app.contracts_models import FraudVerdict
from app.llm_gateway import MODELE_DEFAUT, avec_fournisseur_externe, interroger_modele_valide

from . import bareme as _bareme
from .exposition import AUCUNE_EXPOSITION, SourceExposition, correler
from .linguistique import (
    CONFIG_DEFAUT,
    DELAI_LINGUISTIQUE_S,
    ConfigLinguistique,
    Interrogateur,
    ResultatLinguistique,
    analyser_texte,
    remplacer_liens,
)
from .recommandations import deja_clique, immediates
from .technique import (
    DELAI_INSPECTION_S,
    INDISPONIBLE,
    InspecteurSafeInspect,
    InspecteurTechnique,
    SignauxTechniques,
)

_journal = logging.getLogger("app.fraud")

Kind = Literal["text", "eml"]
KINDS = ("text", "eml")


@dataclass(frozen=True)
class MessageSuspect:
    """Message soumis par l'utilisateur. Interne : jamais sérialisé ni journalisé."""

    contenu: bytes
    kind: Kind = "text"
    lang: str = "fr"
    identifiants: Sequence[object] = ()  # VerifiedIdentifier de l'utilisateur

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError("type de message non pris en charge (text ou eml)")
        if not isinstance(self.contenu, bytes):
            raise TypeError("contenu attendu en octets")


class Masqueur(Protocol):
    """Renvoie le texte masqué ; la table de correspondance n'est pas conservée."""

    def __call__(self, texte: str, identifiants: Sequence[object], *, lang: str) -> str: ...


def masqueur_par_defaut(texte: str, identifiants: Sequence[object], *, lang: str) -> str:
    """`app.masking.mask` sans GLiNER, importé à la demande (pile spaCy lourde)."""
    from app.masking import mask

    masque, _table = mask(texte, identifiants, lang=lang, use_gliner=False)
    return masque  # la table reste en mémoire ici et disparaît avec la fonction


_BALISE = re.compile(r"<[^>]{0,2000}>")


def extraire_texte(message: MessageSuspect) -> str:
    """Texte à analyser : le message collé, ou sujet + corps texte d'un .eml."""
    if message.kind == "text":
        return message.contenu.decode("utf-8", errors="replace")
    courriel = BytesParser(policy=policy.default).parsebytes(message.contenu)
    sujet = str(courriel.get("Subject", "") or "")
    textes: list[str] = []
    htmls: list[str] = []
    for partie in courriel.walk():
        if partie.get_content_disposition() == "attachment":
            continue
        type_contenu = partie.get_content_type()
        if type_contenu not in ("text/plain", "text/html"):
            continue
        try:
            contenu = partie.get_content()
        except (LookupError, ValueError):
            continue
        (textes if type_contenu == "text/plain" else htmls).append(str(contenu))
    corps = "\n".join(textes) or html.unescape(_BALISE.sub(" ", "\n".join(htmls)))
    return f"{sujet}\n{corps}".strip()


# Partie B : fournisseur externe permis si l'opérateur l'active (ADR-0014) ;
# sans `LLM_PROVIDER=openai_compatible`, c'est Ollama local comme avant.
_INTERROGER_PAR_DEFAUT = avec_fournisseur_externe(interroger_modele_valide)


def analyser_message(
    message: MessageSuspect,
    *,
    masqueur: Masqueur = masqueur_par_defaut,
    inspecteur: InspecteurTechnique | None = None,
    interroger: Interrogateur = _INTERROGER_PAR_DEFAUT,
    exposition: SourceExposition = AUCUNE_EXPOSITION,
    modele: str = MODELE_DEFAUT,
    delai_modele_s: float = DELAI_LINGUISTIQUE_S,
    bareme: _bareme.BaremeFraude = _bareme.BAREME_DEFAUT,
    gabarit: ConfigLinguistique = CONFIG_DEFAUT,
    horloge: Callable[[], float] = time.monotonic,
    maintenant: Callable[[], datetime] = lambda: datetime.now(UTC),
    analysis_id: str | None = None,
) -> FraudVerdict:
    """Analyse un message suspect et rend un `FraudVerdict` (contrat I-14)."""
    debut = horloge()
    identifiant = analysis_id or uuid.uuid4().hex
    inspecter = inspecteur if inspecteur is not None else InspecteurSafeInspect()

    texte = remplacer_liens(extraire_texte(message))
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="fraude-inspection")
    try:
        futur = pool.submit(inspecter, message.contenu, message.kind)
        texte_masque: str | None
        try:
            texte_masque = masqueur(texte, message.identifiants, lang=message.lang)
        except Exception as exc:  # aucun envoi au modèle sans masquage réussi
            _journal.warning("fraude: masquage en échec (%s), pas d'appel au modèle",
                             type(exc).__name__)
            texte_masque = None
        if texte_masque is None:
            linguistique = ResultatLinguistique("unavailable", frozenset())
        else:
            linguistique = analyser_texte(texte_masque, modele=modele, delai_s=delai_modele_s,
                                          interroger=interroger, config=gabarit)
        try:
            technique: SignauxTechniques = futur.result(timeout=DELAI_INSPECTION_S + 1.0)
        except DelaiFutur:
            _journal.warning("fraude: inspection technique hors délai")
            technique = INDISPONIBLE
        except Exception as exc:
            _journal.warning("fraude: inspection technique en échec (%s)", type(exc).__name__)
            technique = INDISPONIBLE
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    signaux = _bareme.signaux_notes(linguistique.signaux | technique.signaux, bareme)
    valeur = _bareme.score(signaux)
    niveau = _bareme.niveau(valeur, bareme)
    duree_ms = max(0, round((horloge() - debut) * 1000))

    verdict = FraudVerdict(
        analysis_id=identifiant,
        analysed_at=maintenant(),
        bareme_version=bareme.version,
        score=valeur,
        level=niveau,
        signals=signaux,
        linguistic_status=linguistique.statut,
        technical_status=technique.statut,
        exposure=correler(texte_masque or "", exposition),
        recommendations=immediates(niveau),
        already_clicked=deja_clique(niveau, (s.name for s in signaux)),
        model=modele if linguistique.statut == "ok" else None,
        duration_ms=duree_ms,
    )
    _journal.info(
        "fraude: analyse %s bareme=%s gabarit=%s score=%d niveau=%s signaux=%d "
        "linguistique=%s technique=%s exposition=%d tronque=%s duree_ms=%d",
        identifiant, bareme.version, gabarit.version, valeur, niveau.value, len(signaux),
        linguistique.statut,
        technique.statut, len(verdict.exposure), linguistique.tronque, duree_ms,
    )
    return verdict
