"""Détection de données personnelles en clair (e-mail, téléphone).

Sert au validateur des extraits masqués : un extrait « masqué » ne doit contenir
aucun e-mail ni numéro de téléphone lisible. Les motifs sont volontairement
larges — pour cette garde, le rappel prime sur la précision : mieux vaut refuser
un extrait douteux que laisser fuiter une donnée.

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

import re

# E-mail : partie locale @ domaine.tld. Identique à l'esprit du garde-fou CI.
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

# Téléphone : une suite d'au moins 7 chiffres (séparateurs espace/point/tiret
# tolérés), éventuellement précédée de « + » ou « 00 ». Couvre les formats
# internationaux (+216…, 0033…), français (0X…) et nationaux tunisiens
# (8 chiffres : 20 123 456). Les jetons de masquage ([PHONE_1]) n'ont qu'un
# chiffre et ne déclenchent donc rien.
PHONE_RE = re.compile(r"(?<![\w+])(?:\+|00)?\d(?:[\s.\-]?\d){6,}(?!\d)")

# IBAN tolérant : deux lettres de pays, deux chiffres de contrôle, puis des groupes
# alphanumériques. MÊME expression que le recogniseur de masquage
# (`app.masking.detectors.IBAN_PATTERN`, un test garde l'alignement). Utilisé par la
# politique de la passerelle LLM (ADR-0009) — et VOLONTAIREMENT absent de
# `contains_cleartext_pii` : les validateurs de contrat restent inchangés.
IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Za-z0-9]{2,4}){2,8}\b")


def find_cleartext_email(text: str) -> str | None:
    """Renvoie le premier e-mail en clair trouvé, ou None."""
    match = EMAIL_RE.search(text)
    return match.group(0) if match else None


def find_cleartext_phone(text: str) -> str | None:
    """Renvoie le premier numéro de téléphone en clair trouvé, ou None."""
    match = PHONE_RE.search(text)
    return match.group(0).strip() if match else None


def find_cleartext_iban(text: str) -> str | None:
    """Renvoie le premier IBAN en clair trouvé, ou None (hors garde de contrat)."""
    match = IBAN_RE.search(text)
    return match.group(0) if match else None


# UUID canonique (identifiant de compte, utilisateur local nul compris). PHONE_RE
# franchit les tirets et prendrait certains UUID pour un numéro : les contrats qui
# contrôlent un `user_id` acceptent d'abord cette forme exacte.
UUID_RE = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


def is_canonical_uuid(text: str) -> bool:
    """Vrai si `text` est exactement un UUID canonique (8-4-4-4-12)."""
    return UUID_RE.fullmatch(text) is not None


def contains_cleartext_pii(text: str) -> str | None:
    """Renvoie la première donnée en clair trouvée (e-mail ou téléphone), ou None."""
    return find_cleartext_email(text) or find_cleartext_phone(text)
