"""Références d'identifiants : HMAC-SHA256 avec une clé PROPRE à l'utilisateur.

Un simple SHA-256 ne protège rien : un numéro à 8 chiffres se retrouve par force
brute en quelques secondes. La référence est donc un HMAC, avec une clé injectée
(gérée hors du module, jamais stockée dans la fiche). Bibliothèque standard
(`hmac`, `hashlib`) : aucune cryptographie maison.

La valeur est normalisée avant le calcul (casse, forme nationale du téléphone), et
le TYPE d'identifiant entre dans le message : une même chaîne vue comme ville puis
comme employeur donne deux références différentes.
"""

from __future__ import annotations

import hashlib
import hmac

from app.contracts_models import IdentifierKind
from app.er.normalisation import normaliser_casse, normaliser_telephone

CLE_MIN_OCTETS = 32


def verifier_cle(cle: bytes) -> None:
    if not isinstance(cle, bytes) or len(cle) < CLE_MIN_OCTETS:
        raise ValueError(f"clé de référence : {CLE_MIN_OCTETS} octets au moins")


def _forme_canonique(kind: IdentifierKind, valeur: str) -> str:
    if kind is IdentifierKind.phone:
        national = normaliser_telephone(valeur)
        if national is not None:
            return national
        return "".join(ch for ch in valeur if ch.isdigit())
    return normaliser_casse(valeur.strip())


def reference_identifiant(cle: bytes, kind: IdentifierKind, valeur: str) -> str:
    """HMAC-SHA256 hexadécimal de (type, valeur normalisée) sous la clé de l'utilisateur."""
    verifier_cle(cle)
    message = f"{kind.value}\x00{_forme_canonique(kind, valeur)}".encode()
    return hmac.new(cle, message, hashlib.sha256).hexdigest()
