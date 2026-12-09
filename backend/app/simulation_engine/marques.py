"""Contrôle automatique des marques réelles (FR-P05).

Aucun message de simulation ne doit citer ni imiter une marque ou un organisme
réel. La liste d'exclusion `donnees/marques_reelles_v1.json` est versionnée et gelée
par empreinte (`EMPREINTE_MARQUES`) : la modifier exige une nouvelle version. Elle
reprend les domaines officiels de `services/safe_inspect` (code de A, lu seulement ;
un test vérifie qu'aucun n'y manque).

Normalisation (`normaliser`), appliquée au texte ET aux noms de la liste :
NFKC (pleine chasse, ligatures) ; retrait des caractères invisibles (U+200B,
U+200C, U+200D, U+2060, U+FEFF, U+00AD) ; minuscules ; homoglyphes de base
(cyrillique et grec pris pour du latin, 0 → o, 1 → l) ; accents retirés. Le texte
est ensuite découpé en mots (lettres et chiffres).

Correspondance d'une marque avec une suite de mots du texte (autant de mots que le
nom de la marque) :
1. exacte : toujours, quelle que soit la longueur du nom ;
2. approchée, seulement pour un nom d'au moins 5 lettres, à distance d'édition 1,
   et seulement pour les trois formes de contrefaçon visuelle :
   - une lettre retirée (« Gogle », « Microsft ») ;
   - une lettre REDOUBLÉE, c'est-à-dire insérée à côté d'elle-même (« Gooogle »,
     « Aramexx ») ;
   - une lettre remplacée par une lettre qui lui ressemble : i/l/j, u/v, n/m, c/e
     (« Linkedln »).
   C'est la règle qui sépare « Amazon » (exact, signalé) de « amazone » : le « e »
   ajouté n'est pas une lettre redoublée, et « amazone » est un mot ordinaire, pas
   une contrefaçon visuelle. De même, « apply » n'est pas « Apple » : y ne ressemble
   pas à e. Une suite de mots plus courte que 5 lettres n'est jamais comparée en
   approché (« shin » n'est pas « Shein »).
3. Une marque dont le nom est aussi un mot courant (`mot_courant`, ex. Visa,
   Apple, Orange Tunisie) n'est reconnue QUE par une de ses formes complètes
   (« carte Visa », « Apple ID », « Orange Tunisie »), en correspondance exacte, ou
   par un de ses domaines ; jamais seule, jamais en approché.

Domaines (`controler_domaine`) : un domaine de la liste ou un de ses sous-domaines
est signalé ; puis les morceaux du domaine (séparés par « . » et « - ») passent
par le contrôle de texte (« suivi-dhl.test », « gooogle-login.test »).

Limites : la liste ne couvre que le périmètre Q5 (100 à 150 noms) ; une marque
absente n'est pas repérée ; les noms des organismes fictifs ne sont comparés qu'à
cette liste, pas à toutes les organisations du monde.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

VERSION_MARQUES = "marques-reelles-v1"
FICHIER_MARQUES = Path(__file__).parent / "donnees" / "marques_reelles_v1.json"
# Empreinte GELÉE de la liste v1 (JSON canonique) : ne jamais la modifier.
EMPREINTE_MARQUES = "87bf355fe15e6c32eac4401647958af25d52ea24cbcb87ad49d325e09481bc06"

LONGUEUR_MIN_APPROCHE = 5
INVISIBLES = str.maketrans("", "", "​‌‍⁠﻿­")
HOMOGLYPHES = str.maketrans({
    # cyrillique
    "а": "a", "в": "b", "е": "e", "к": "k", "м": "m", "н": "h", "о": "o", "р": "p",
    "с": "c", "т": "t", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d",
    "ԛ": "q", "ԝ": "w", "ү": "y", "һ": "h",
    # grec
    "α": "a", "β": "b", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "ο": "o", "ρ": "p",
    "τ": "t", "υ": "u", "χ": "x", "ω": "w",
    # chiffres pris pour des lettres
    "0": "o", "1": "l",
})
SEMBLABLES = frozenset({
    frozenset("il"), frozenset("ij"), frozenset("lj"), frozenset("uv"), frozenset("nm"),
    frozenset("ce"),
})
_MOT = re.compile(r"[a-z0-9]+")

Motif = Literal["exact", "proche", "domaine"]


@dataclass(frozen=True)
class MarqueReelle:
    nom: str
    secteur: str
    domaines: tuple[str, ...]
    mot_courant: bool
    formes: tuple[str, ...]


@dataclass(frozen=True)
class AlerteMarque:
    """Marque de la liste repérée (son nom tel qu'il figure dans la liste)."""

    marque: str
    motif: Motif


# --- Normalisation ------------------------------------------------------------------
def normaliser(texte: str) -> str:
    """NFKC, sans invisibles, minuscules, homoglyphes de base, sans accents."""
    t = unicodedata.normalize("NFKC", texte).translate(INVISIBLES).casefold()
    t = t.translate(HOMOGLYPHES)
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if unicodedata.category(c) != "Mn")
    return " ".join(t.split())


def _mots(texte: str) -> tuple[str, ...]:
    return tuple(_MOT.findall(normaliser(texte)))


def distance_edition(a: str, b: str) -> int:
    """Distance de Levenshtein (insertion, suppression, substitution)."""
    precedente = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        courante = [i]
        for j, cb in enumerate(b, 1):
            courante.append(min(precedente[j] + 1, courante[j - 1] + 1,
                                precedente[j - 1] + (ca != cb)))
        precedente = courante
    return precedente[-1]


def contrefacon_visuelle(mot: str, marque: str) -> bool:
    """Vrai si `mot` est `marque` avec une lettre retirée, redoublée ou remplacée
    par une lettre semblable (règle 2 du module)."""
    if min(len(mot), len(marque)) < LONGUEUR_MIN_APPROCHE or mot == marque:
        return False
    if len(mot) == len(marque) - 1:                       # lettre retirée
        return any(marque[:i] + marque[i + 1:] == mot for i in range(len(marque)))
    if len(mot) == len(marque) + 1:                       # lettre redoublée
        for i in range(len(mot)):
            if mot[:i] + mot[i + 1:] == marque:
                voisins = {mot[i - 1] if i > 0 else "", mot[i + 1] if i + 1 < len(mot) else ""}
                if mot[i] in voisins:
                    return True
        return False
    if len(mot) == len(marque):                           # lettre semblable
        ecarts = [(x, y) for x, y in zip(mot, marque, strict=True) if x != y]
        return len(ecarts) == 1 and frozenset(ecarts[0]) in SEMBLABLES
    return False


# --- Liste ------------------------------------------------------------------------------
def _canonique(chemin: Path) -> bytes:
    donnees = json.loads(chemin.read_text(encoding="utf-8"))
    return json.dumps(donnees, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def empreinte_marques(chemin: Path | None = None) -> str:
    """SHA-256 du JSON canonique (indépendant des fins de ligne et de l'indentation)."""
    return hashlib.sha256(_canonique(chemin or FICHIER_MARQUES)).hexdigest()


@lru_cache(maxsize=1)
def charger_marques() -> tuple[MarqueReelle, ...]:
    if empreinte_marques() != EMPREINTE_MARQUES:
        raise ValueError(f"liste des marques modifiée : empreinte différente de {VERSION_MARQUES}")
    donnees = json.loads(FICHIER_MARQUES.read_text(encoding="utf-8"))
    if donnees.get("version") != VERSION_MARQUES:
        raise ValueError("liste des marques : version inattendue")
    return tuple(
        MarqueReelle(nom=m["nom"], secteur=m["secteur"], domaines=tuple(m["domaines"]),
                     mot_courant=bool(m["mot_courant"]), formes=tuple(m["formes"]))
        for m in donnees["marques"])


@dataclass(frozen=True)
class _Motif:
    marque: str
    mots: tuple[str, ...]
    approche: bool


@lru_cache(maxsize=1)
def _motifs() -> tuple[_Motif, ...]:
    motifs: list[_Motif] = []
    for m in charger_marques():
        if m.mot_courant:
            motifs += [_Motif(m.nom, _mots(f), False) for f in m.formes]
        else:
            mots = _mots(m.nom)
            motifs.append(_Motif(m.nom, mots, len("".join(mots)) >= LONGUEUR_MIN_APPROCHE))
    return tuple(p for p in motifs if p.mots)


# --- Contrôles -----------------------------------------------------------------------------
def _ajouter(alertes: list[AlerteMarque], alerte: AlerteMarque) -> None:
    if all(a.marque != alerte.marque for a in alertes):
        alertes.append(alerte)


def controler_texte(texte: str) -> list[AlerteMarque]:
    """Marques de la liste repérées dans `texte` (liste vide si aucune)."""
    mots = _mots(texte)
    alertes: list[AlerteMarque] = []
    for p in _motifs():
        n = len(p.mots)
        cible = "".join(p.mots)
        for i in range(len(mots) - n + 1):
            fenetre = mots[i:i + n]
            if fenetre == p.mots:
                _ajouter(alertes, AlerteMarque(p.marque, "exact"))
                break
            if p.approche and contrefacon_visuelle("".join(fenetre), cible):
                _ajouter(alertes, AlerteMarque(p.marque, "proche"))
                break
    return alertes


def controler_domaine(domaine: str) -> list[AlerteMarque]:
    """Domaine réel (ou sous-domaine) de la liste, ou nom de marque dans le domaine."""
    hote = normaliser(domaine).strip(".")
    alertes: list[AlerteMarque] = []
    for m in charger_marques():
        domaines = (normaliser(d) for d in m.domaines)
        if any(hote == d or hote.endswith("." + d) for d in domaines):
            _ajouter(alertes, AlerteMarque(m.nom, "domaine"))
    for a in controler_texte(" ".join(re.split(r"[.\-]", hote))):
        _ajouter(alertes, a)
    return alertes
