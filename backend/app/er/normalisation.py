"""Normalisation et correspondance de chaînes pour le barème d'ER.

Toutes les comparaisons du barème passent par ici : casse pliée, numéros de
téléphone ramenés à une forme unique, et correspondances **bornées** (un jeton
entier, pas un fragment) pour ne pas confondre, par exemple, le pseudo
`sahar.bougares` avec le même fragment dans l'e-mail `sahar.bougares@example.com`.

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

import re
import unicodedata

# Suite de chiffres éventuellement séparés par espace/point/tiret, précédée d'un
# « + » ou « 00 » facultatif : couvre les cinq formats de téléphone des fixtures.
_TEL_BRUT = re.compile(r"(?:\+|00)?\d(?:[\s.\-]?\d){6,}")


def normaliser_casse(valeur: str) -> str:
    """Forme NFC, espaces compactés, casse pliée — pour comparer deux chaînes."""
    nfc = unicodedata.normalize("NFC", valeur)
    return " ".join(nfc.split()).casefold()


def normaliser_telephone(valeur: str) -> str | None:
    """Réduit un numéro à sa forme nationale tunisienne à 8 chiffres, sinon `None`.

    Ne garde que les chiffres, retire un préfixe international (`00`) puis
    l'indicatif pays `216`, et n'accepte que s'il reste exactement 8 chiffres.
    Rend comparables `20 123 456`, `20.123.456`, `20123456`, `00216 20 123 456`
    et `0021620123456`.
    """
    chiffres = "".join(ch for ch in valeur if ch.isdigit())
    if chiffres.startswith("00"):
        chiffres = chiffres[2:]
    if len(chiffres) > 8 and chiffres.startswith("216"):
        chiffres = chiffres[3:]
    return chiffres if len(chiffres) == 8 else None


def telephones_presents(text: str) -> set[str]:
    """Numéros (forme nationale 8 chiffres) extractibles d'un texte libre."""
    presents: set[str] = set()
    for brut in _TEL_BRUT.findall(text):
        national = normaliser_telephone(brut)
        if national is not None:
            presents.add(national)
    return presents


def _voisin_est_lie(caractere: str, lies: frozenset[str]) -> bool:
    """Vrai si le caractère voisin « colle » au jeton (donc pas une frontière)."""
    return caractere.isalnum() or caractere in lies


def _contient_borne(text: str, needle: str, lies: frozenset[str]) -> bool:
    """Cherche `needle` comme jeton entier : voisins ni alphanumériques ni « liés »."""
    if not needle:
        return False
    hay = normaliser_casse(text)
    ndl = normaliser_casse(needle)
    if not ndl:
        return False
    depart = 0
    while True:
        i = hay.find(ndl, depart)
        if i < 0:
            return False
        avant = hay[i - 1] if i > 0 else ""
        apres = hay[i + len(ndl)] if i + len(ndl) < len(hay) else ""
        if not _voisin_est_lie(avant, lies) and not _voisin_est_lie(apres, lies):
            return True
        depart = i + 1


# Caractères « liés » à un mot de langue naturelle (ville, nom, employeur, école,
# adresse) : aucun — seule l'alphanumérique colle.
_LIES_MOT: frozenset[str] = frozenset()
# Caractères « liés » à un identifiant technique (e-mail, pseudo) : ponctuation
# interne usuelle des adresses et pseudos.
_LIES_ID: frozenset[str] = frozenset({"_", ".", "-", "+", "%"})


def contient_mot(text: str, needle: str) -> bool:
    """Correspondance bornée pour un mot de langue naturelle (ville, nom, employeur…).

    Évite que « Tunis » corresponde dans « Tunisie ».
    """
    return _contient_borne(text, needle, _LIES_MOT)


def contient_email(text: str, email: str) -> bool:
    """Correspondance bornée d'une adresse e-mail complète (locale @ domaine)."""
    return _contient_borne(text, email, _LIES_ID)


def contient_handle(text: str, handle: str) -> bool:
    """Correspondance bornée d'un pseudo, **sans** le confondre avec une partie locale.

    Un « @ » placé **avant** est une mention (`@sahar_fst`) → toléré ; un « @ »
    placé **après** signale une partie locale d'e-mail (`sahar.bougares@…`) → rejeté.
    """
    hay = normaliser_casse(text)
    ndl = normaliser_casse(handle)
    if not ndl:
        return False
    depart = 0
    while True:
        i = hay.find(ndl, depart)
        if i < 0:
            return False
        avant = hay[i - 1] if i > 0 else ""
        apres = hay[i + len(ndl)] if i + len(ndl) < len(hay) else ""
        avant_libre = not _voisin_est_lie(avant, _LIES_ID)
        apres_libre = not (_voisin_est_lie(apres, _LIES_ID) or apres == "@")
        if avant_libre and apres_libre:
            return True
        depart = i + 1
