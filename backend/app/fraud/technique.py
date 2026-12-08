"""Signaux techniques d'un message, par `safe_inspect` (A8, contrat I-13).

`safe_inspect` appartient à A et n'est PAS modifié ici. Il est lancé comme le fait
`/api/safe-inspect` dans `app/main.py` : sous-processus Python isolé (`-I`),
environnement réduit, entrée JSON sur stdin, délai borné.

Son rapport contient les URL complètes et les domaines. L'adaptateur n'en garde
que des DRAPEAUX (noms de signaux du barème) : aucune URL, aucun hôte, aucun
domaine ne sort de ce module ni n'est journalisé.

Limites connues (ADR-0010) :
- `resembles_known_brand` ne compare qu'à une courte liste de marques RÉELLES
  (OFFICIAL_DOMAINS de A) : une marque fictive ou locale ne le déclenche jamais ;
- l'authentification n'est jamais vérifiée (`authentication_verified` vaut
  toujours False) : seul l'échec DÉCLARÉ par les en-têtes est utilisé ;
- les formats msg et image dépendent de décodeurs optionnels (`partial`).
"""

from __future__ import annotations

import base64
import json
import logging
import os
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from app.contracts_models import FraudSignalName

S = FraudSignalName
_journal = logging.getLogger("app.fraud")

# Délai du sous-processus : safe_inspect répond en moins d'une seconde sur un
# message ; 5 s laissent de la marge dans le budget de 30 s (NFR-06).
DELAI_INSPECTION_S = 5.0

# Chemin du script de A : backend/app/fraud/technique.py → racine du dépôt
# (identique à `app/main.py` ; l'image Docker copie services/safe_inspect).
SCRIPT_SAFE_INSPECT = (
    Path(__file__).resolve().parents[3] / "services" / "safe_inspect" / "safe_inspect.py"
)

# Drapeaux de lien de safe_inspect → signaux du barème.
_DRAPEAUX_LIEN = {
    "credentials_in_url": S.identifiants_dans_url,
    "unencrypted_url": S.url_non_chiffree,
    "invalid_host": S.hote_invalide,
    "internationalized_or_mixed_script_host": S.hote_mixte_ou_idn,
    "resembles_known_brand": S.ressemble_marque_connue,
}
_DRAPEAUX_EXPEDITEUR = {
    "reply-to_domain_differs": S.reply_to_different,
}
# Valeurs d'authentification DÉCLARÉES considérées comme un échec.
_ECHECS_AUTH = frozenset({"fail", "softfail"})

StatutTechnique = Literal["ok", "partial", "unavailable"]


@dataclass(frozen=True)
class SignauxTechniques:
    """Ce que l'analyse retient de safe_inspect : des noms de signaux, rien d'autre."""

    statut: StatutTechnique
    signaux: frozenset[FraudSignalName] = field(default_factory=frozenset)
    # Informatif, non noté par le barème v1 : Return-Path d'un autre domaine.
    return_path_different: bool = False


INDISPONIBLE = SignauxTechniques(statut="unavailable")


class InspecteurTechnique(Protocol):
    """Point d'injection : l'adaptateur réel ou un faux dans les tests."""

    def __call__(self, contenu: bytes, kind: str) -> SignauxTechniques: ...


def signaux_depuis_rapport(rapport: Mapping[str, object]) -> SignauxTechniques:
    """Traduit un rapport safe_inspect en signaux. Ne conserve aucune URL ni domaine."""
    signaux: set[FraudSignalName] = set()
    liens = rapport.get("links")
    for lien in liens if isinstance(liens, list) else []:
        drapeaux = lien.get("flags") if isinstance(lien, Mapping) else None
        for drapeau in drapeaux if isinstance(drapeaux, list) else []:
            if drapeau in _DRAPEAUX_LIEN:
                signaux.add(_DRAPEAUX_LIEN[drapeau])
    expediteur = rapport.get("sender_flags")
    expediteur = expediteur if isinstance(expediteur, list) else []
    for drapeau in expediteur:
        if drapeau in _DRAPEAUX_EXPEDITEUR:
            signaux.add(_DRAPEAUX_EXPEDITEUR[drapeau])
    auth = rapport.get("reported_authentication")
    if isinstance(auth, Mapping) and any(
        isinstance(v, str) and v in _ECHECS_AUTH for v in auth.values()
    ):
        signaux.add(S.authentification_declaree_en_echec)
    statut: StatutTechnique = "ok" if rapport.get("status") == "complete" else "partial"
    return SignauxTechniques(
        statut=statut,
        signaux=frozenset(signaux),
        return_path_different="return-path_domain_differs" in expediteur,
    )


def _environnement_reduit() -> dict[str, str]:
    garder = {"path", "systemroot", "windir", "temp", "tmp"}
    return {cle: valeur for cle, valeur in os.environ.items() if cle.lower() in garder}


@dataclass(frozen=True)
class InspecteurSafeInspect:
    """Adaptateur réel : lance safe_inspect en sous-processus isolé."""

    script: Path = SCRIPT_SAFE_INSPECT
    delai_s: float = DELAI_INSPECTION_S
    ocr: str = ""

    def __call__(self, contenu: bytes, kind: str) -> SignauxTechniques:
        if not self.script.is_file():
            _journal.warning("fraude: safe_inspect introuvable, signaux techniques indisponibles")
            return INDISPONIBLE
        requete = json.dumps({"kind": kind, "content": base64.b64encode(contenu).decode(),
                              "ocr": self.ocr})
        try:
            # Exécutable et script fixés ici ; le contenu passe par stdin, jamais en argument.
            processus = subprocess.run(
                [sys.executable, "-I", str(self.script)],
                input=requete.encode(), capture_output=True, timeout=self.delai_s,
                env=_environnement_reduit(), check=False,
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            _journal.warning("fraude: safe_inspect en échec (%s)", type(exc).__name__)
            return INDISPONIBLE
        if processus.returncode != 0:
            _journal.warning("fraude: safe_inspect a refusé le message (code %s)",
                             processus.returncode)
            return INDISPONIBLE
        try:
            rapport = json.loads(processus.stdout)
        except (json.JSONDecodeError, UnicodeDecodeError):
            _journal.warning("fraude: rapport safe_inspect illisible")
            return INDISPONIBLE
        if not isinstance(rapport, dict):
            return INDISPONIBLE
        return signaux_depuis_rapport(rapport)


@dataclass(frozen=True)
class InspecteurFixe:
    """STUB DE TEST — renvoie des signaux fixés sans lancer safe_inspect."""

    resultat: SignauxTechniques = INDISPONIBLE

    def __call__(self, contenu: bytes, kind: str) -> SignauxTechniques:
        del contenu, kind  # ignorés : stub
        return self.resultat
