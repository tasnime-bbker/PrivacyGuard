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


def find_cleartext_email(text: str) -> str | None:
    """Renvoie le premier e-mail en clair trouvé, ou None."""
    match = EMAIL_RE.search(text)
    return match.group(0) if match else None


def find_cleartext_phone(text: str) -> str | None:
    """Renvoie le premier numéro de téléphone en clair trouvé, ou None."""
    match = PHONE_RE.search(text)
    return match.group(0).strip() if match else None


def contains_cleartext_pii(text: str) -> str | None:
    """Renvoie la première donnée en clair trouvée (e-mail ou téléphone), ou None."""
    return find_cleartext_email(text) or find_cleartext_phone(text)
