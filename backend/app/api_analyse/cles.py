"""Clés DÉDIÉES de l'espace d'analyse. Aucune valeur par défaut dans le code.

- `ANALYSE_ENCRYPTION_KEY` : 32 octets en base64url. Chiffre la fiche et l'historique
  du risque en mémoire (AES-GCM, clé dérivée par propriétaire, comme l'archive de A).
- `PERSONA_HMAC_KEY` : au moins 32 octets en base64url. Clé maîtresse des références
  HMAC de la fiche ; une clé distincte est dérivée pour chaque utilisateur.

Générer une valeur :
    python -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"

Une clé absente ou invalide lève `CleManquante` : les routes répondent alors 503,
le message ne nomme que la variable, jamais sa valeur.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from collections.abc import Mapping
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

VAR_CHIFFREMENT = "ANALYSE_ENCRYPTION_KEY"
VAR_PERSONA = "PERSONA_HMAC_KEY"
_OCTETS = 32


class CleManquante(RuntimeError):
    """Clé absente ou invalide ; `variable` nomme la variable d'environnement."""

    def __init__(self, variable: str) -> None:
        super().__init__(f"{variable} est absente ou invalide")
        self.variable = variable


def _decoder(env: Mapping[str, str], variable: str, *, exacte: bool) -> bytes:
    valeur = env.get(variable, "").strip()
    try:
        octets = base64.urlsafe_b64decode(valeur + "=" * (-len(valeur) % 4))
    except (binascii.Error, ValueError):
        raise CleManquante(variable) from None
    if (exacte and len(octets) != _OCTETS) or len(octets) < _OCTETS:
        raise CleManquante(variable)
    return octets


def _deriver(cle: bytes, proprietaire: str, info: bytes) -> bytes:
    sel = hashlib.sha256(proprietaire.encode("utf-8")).digest()
    return HKDF(algorithm=hashes.SHA256(), length=_OCTETS, salt=sel, info=info).derive(cle)


class ChiffreurAnalyse:
    """AES-GCM, clé dérivée par propriétaire ; finalité liée au chiffré."""

    def __init__(self, cle: bytes) -> None:
        self._cle = cle

    def _aead(self, proprietaire: str) -> AESGCM:
        return AESGCM(_deriver(self._cle, proprietaire, b"privacyguard analyse v1"))

    def encrypt(self, owner: str, value: object, purpose: str) -> str:
        nonce = os.urandom(12)
        clair = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
        chiffre = self._aead(owner).encrypt(nonce, clair, purpose.encode("utf-8"))
        return base64.urlsafe_b64encode(nonce + chiffre).decode("ascii")

    def decrypt(self, owner: str, value: str, purpose: str) -> object:
        brut = base64.urlsafe_b64decode(value)
        clair = self._aead(owner).decrypt(brut[:12], brut[12:], purpose.encode("utf-8"))
        return json.loads(clair)


@dataclass(frozen=True)
class Cles:
    chiffreur: ChiffreurAnalyse
    _maitresse_persona: bytes

    def cle_persona(self, user_id: str) -> bytes:
        """Clé HMAC propre à un utilisateur (stable, jamais stockée)."""
        return _deriver(self._maitresse_persona, user_id, b"privacyguard persona hmac v1")


def charger_cles(env: Mapping[str, str] | None = None) -> Cles:
    """Lit les deux clés ; lève `CleManquante` si l'une manque ou est invalide."""
    source = os.environ if env is None else env
    chiffrement = _decoder(source, VAR_CHIFFREMENT, exacte=True)
    persona = _decoder(source, VAR_PERSONA, exacte=False)
    return Cles(chiffreur=ChiffreurAnalyse(chiffrement), _maitresse_persona=persona)
