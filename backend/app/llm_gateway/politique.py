"""Politique de la passerelle LLM — chantier B0 (ADR-0009).

Appliquée par la passerelle AVANT tout appel au modèle (entrée) et APRÈS (sortie).

DÉFENSE EN PROFONDEUR, PAS GARANTIE. Le masquage (`backend/app/masking`) reste la
protection principale. Cette politique ne retrouve que ce qu'une expression
régulière peut retrouver : les PII de FORME FIXE (e-mail, téléphone, IBAN) et les
jetons hors format. Un nom, un pseudonyme ou une adresse restés en clair la
traversent — c'est une limite assumée et documentée, pas un oubli.

- FR-S32 : refus d'une entrée contenant une PII de forme fixe en clair ou un jeton
  hors du format du masquage ; destination cloud fermée par défaut, ouverte
  seulement avec le consentement de l'utilisateur (portée `cloud_llm`).
- FR-S33 : refus d'une sortie contenant une URL ou une PII de forme fixe ; champs
  hors schéma refusés.
- FR-S34 : longueurs bornées en entrée et en sortie ; structure des délimiteurs de
  la donnée non fiable vérifiée ; neutralisation des délimiteurs DANS la donnée
  (`neutraliser`, appliquée par l'appelant) ; aucun outil n'est jamais transmis.

Les contrôles portent sur une FORME DE CONTRÔLE (NFKC, puis retrait des caractères
invisibles) : un jeton forgé coupé par U+2060, ou une ligne de délimiteur coupée
par U+200B, sont vus pour ce qu'ils sont. Le texte envoyé au modèle n'est PAS normalisé ; seule `neutraliser`
le modifie (délimiteurs, troncature). Limite : NFKC ne ramène pas les homoglyphes
d'autres alphabets (A cyrillique) vers le latin.
- FR-S36 : consommation (tokens, coût) mesurée par appel, journalisée sans contenu.

Un refus lève `PolitiqueRefusee` avec un MOTIF CODÉ. Ni le message de l'exception
ni le journal ne contiennent jamais la valeur fautive.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel

from app.contracts_models.pii import EMAIL_RE, IBAN_RE, PHONE_RE

from .erreurs import ErreurPasserelle, SortieNonConforme

_journal = logging.getLogger("llm_gateway.politique")


# --- Refus ---------------------------------------------------------------------
class MotifRefus(StrEnum):
    """Motif CODÉ d'un refus : seule information transmise, jamais le contenu."""

    PII_EMAIL = "PII_EMAIL"
    PII_TELEPHONE = "PII_TELEPHONE"
    PII_IBAN = "PII_IBAN"
    JETON_INVALIDE = "JETON_INVALIDE"
    DELIMITEUR_INJECTE = "DELIMITEUR_INJECTE"
    ENTREE_TROP_LONGUE = "ENTREE_TROP_LONGUE"
    SORTIE_TROP_LONGUE = "SORTIE_TROP_LONGUE"
    SORTIE_URL = "SORTIE_URL"
    SORTIE_PII = "SORTIE_PII"
    UTILISATEUR_ABSENT = "UTILISATEUR_ABSENT"
    CONSENTEMENT_ABSENT = "CONSENTEMENT_ABSENT"
    TEXTE_NON_MASQUE = "TEXTE_NON_MASQUE"


class PolitiqueRefusee(ErreurPasserelle):
    """La politique refuse l'appel. Aucune reprise : refaire l'appel ne change rien.

    Dérive d'`ErreurPasserelle` : un appelant qui replie déjà sur toute erreur de
    passerelle (la classification) l'intercepte sans modification.
    """

    def __init__(self, motif: MotifRefus) -> None:
        super().__init__(f"politique de la passerelle : refus {motif.value}")
        self.motif = motif


class DestinationNonConfiguree(ErreurPasserelle):
    """La destination demandée est autorisée par la politique, mais aucun fournisseur
    n'est branché. Aucun transport cloud n'existe dans le dépôt (ADR-0009)."""


def _refuser(motif: MotifRefus) -> PolitiqueRefusee:
    # On journalise le CODE seul : jamais le texte, jamais la valeur fautive.
    _journal.warning("refus de la politique : %s", motif.value)
    return PolitiqueRefusee(motif)


# --- Limites de longueur (FR-S34) ------------------------------------------------
@dataclass(frozen=True)
class LimitesPolitique:
    """Bornes de longueur, en caractères.

    `max_entree_car` porte sur le prompt ET la consigne système réunis. Valeurs par
    défaut PROVISOIRES (décision D3) : 6 000 en entrée, pour rester dans le contexte
    par défaut d'Ollama (au-delà, il tronque en silence, consigne comprise), et
    4 000 en sortie. À confirmer sur la distribution réelle des longueurs.
    """

    max_entree_car: int = 6000
    max_sortie_car: int = 4000

    def __post_init__(self) -> None:
        if self.max_entree_car <= 0 or self.max_sortie_car <= 0:
            raise ValueError("les limites de longueur doivent être strictement positives")


LIMITES_DEFAUT = LimitesPolitique()


# --- Forme de contrôle (normalisation) -------------------------------------------
# Caractères invisibles retirés AVANT tout contrôle : espace de largeur nulle,
# antiliant et liant sans chasse, gluon de mot, indicateur d'ordre des octets.
CARACTERES_INVISIBLES = "​‌‍⁠﻿"
_SANS_INVISIBLES = str.maketrans("", "", CARACTERES_INVISIBLES)


def forme_de_controle(texte: str) -> str:
    """NFKC, puis retrait des caractères invisibles. Sert à CONTRÔLER, jamais à
    remplacer le texte envoyé au modèle."""
    return unicodedata.normalize("NFKC", texte).translate(_SANS_INVISIBLES)


# --- Jetons du masquage (FR-S32) -------------------------------------------------
# Types de jetons émis par `app.masking.masking._token_for` (un test garde
# l'alignement). Le format : <USER_T> (premier identifiant de l'utilisateur, non
# indicé), <USER_T_n> (n ≥ 2), <OTHER_T_n> (tiers, n ≥ 1).
TYPES_JETON = ("PERSON", "EMAIL", "PHONE", "HANDLE", "IBAN", "ADDRESS")
_TYPES = "|".join(TYPES_JETON)
_JETON_VALIDE = re.compile(
    rf"<(?:USER_(?:{_TYPES})(?:_(?:[2-9]|[1-9]\d+))?|OTHER_(?:{_TYPES})_[1-9]\d*)>"
)
# Tout ce qui RESSEMBLE à un jeton : chevrons, majuscules, au moins un « _ ».
# Les chevrons en minuscules (gabarits, HTML) n'en sont pas.
_FORME_JETON = re.compile(r"<[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+>")


def _jetons_valides(texte: str) -> bool:
    return all(_JETON_VALIDE.fullmatch(m.group()) for m in _FORME_JETON.finditer(texte))


# --- Dates : exclusion des faux positifs du motif téléphone ----------------------
# Le motif téléphone (≥ 7 chiffres, séparateurs . - espace) prend une date ISO
# (2025-06-03) ou pointée (03.06.2025) pour un numéro. On efface les DATES VALIDES
# avant de le chercher — ici seulement : les validateurs de contrat sont inchangés.
_DATE_AMJ = re.compile(r"(?<!\d)(\d{4})[-./](\d{1,2})[-./](\d{1,2})(?!\d)")
_DATE_JMA = re.compile(r"(?<!\d)(\d{1,2})[-./](\d{1,2})[-./](\d{4})(?!\d)")


def _date_plausible(annee: str, mois: str, jour: str) -> bool:
    return 1900 <= int(annee) <= 2099 and 1 <= int(mois) <= 12 and 1 <= int(jour) <= 31


def _sans_dates(texte: str) -> str:
    """Remplace chaque date valide par des espaces (positions conservées)."""

    def effacer_amj(m: re.Match) -> str:
        return " " * len(m.group()) if _date_plausible(m[1], m[2], m[3]) else m.group()

    def effacer_jma(m: re.Match) -> str:
        return " " * len(m.group()) if _date_plausible(m[3], m[2], m[1]) else m.group()

    return _DATE_JMA.sub(effacer_jma, _DATE_AMJ.sub(effacer_amj, texte))


def _pii_en_clair(texte: str) -> MotifRefus | None:
    # L'IBAN avant le téléphone : ses groupes de chiffres déclencheraient aussi le
    # motif téléphone, et le motif doit nommer la bonne nature.
    if EMAIL_RE.search(texte):
        return MotifRefus.PII_EMAIL
    if IBAN_RE.search(texte):
        return MotifRefus.PII_IBAN
    if PHONE_RE.search(_sans_dates(texte)):
        return MotifRefus.PII_TELEPHONE
    return None


# --- Délimiteurs de la donnée non fiable (FR-S34) ---------------------------------
# Convention : la donnée non fiable est encadrée par une LIGNE « <<< » et une LIGNE
# « >>> » (gabarit de classification). Une citation en ligne (« délimité par <<< et
# >>> ») ne structure rien et reste tolérée.
DELIMITEUR_OUVRANT = "<<<"
DELIMITEUR_FERMANT = ">>>"
_LIGNE_OUVRANTE = re.compile(r"^[ \t]*<{3,}[ \t]*$", re.MULTILINE)
_LIGNE_FERMANTE = re.compile(r"^[ \t]*>{3,}[ \t]*$", re.MULTILINE)
_SEQUENCE_DELIMITEUR = re.compile(r"<{3,}|>{3,}")
_MARQUE_TRONCATURE = " [tronqué]"


def _structure_delimitee_valide(prompt: str) -> bool:
    ouvrantes = [m.start() for m in _LIGNE_OUVRANTE.finditer(prompt)]
    fermantes = [m.start() for m in _LIGNE_FERMANTE.finditer(prompt)]
    if not ouvrantes and not fermantes:
        return True  # appel sans bloc délimité : rien à vérifier
    return len(ouvrantes) == 1 and len(fermantes) == 1 and ouvrantes[0] < fermantes[0]


@dataclass(frozen=True)
class DonneeNeutralisee:
    """Donnée non fiable prête à être insérée entre les délimiteurs."""

    texte: str
    tronque: bool
    delimiteurs_neutralises: int


def neutraliser(texte: str, *, max_car: int | None = None) -> DonneeNeutralisee:
    """Prépare une donnée NON FIABLE pour l'insérer entre les délimiteurs.

    1. Neutralise toute séquence de délimiteur (`<<<`, `>>>`, et plus longues) en
       chevrons typographiques de même longueur : la donnée ne peut ni fermer le
       bloc ni en ouvrir un autre. Les séquences sont repérées sur la FORME DE
       CONTRÔLE (NFKC + invisibles retirés), caractère par caractère, pour que
       `＞＞＞` ou `>`+U+200B+`>>` soient neutralisés eux aussi ; seuls les
       caractères de ces séquences sont remplacés, le reste du texte est intact.
    2. Si `max_car` est donné, tronque EXPLICITEMENT (de préférence sur un blanc)
       et le signale par « [tronqué] ». La passerelle, elle, refuse sans jamais
       modifier : tronquer est une décision de l'appelant.
    """
    # Forme de contrôle construite caractère par caractère, avec la position
    # d'origine de chaque caractère produit. NFKC caractère par caractère repère
    # au moins toutes les séquences que voit `forme_de_controle` sur le texte entier
    # (la composition ne crée jamais de chevron, elle peut seulement en absorber).
    normal: list[str] = []
    origine: list[int] = []
    for position, caractere in enumerate(texte):
        if caractere in CARACTERES_INVISIBLES:
            continue
        for produit in unicodedata.normalize("NFKC", caractere):
            normal.append(produit)
            origine.append(position)

    morceaux: list[str] = []
    curseur = 0
    compte = 0
    for m in _SEQUENCE_DELIMITEUR.finditer("".join(normal)):
        debut, fin = origine[m.start()], origine[m.end() - 1] + 1
        if debut < curseur:  # recouvrement impossible en pratique ; prudence
            continue
        morceaux.append(texte[curseur:debut])
        morceaux.append(("‹" if m.group()[0] == "<" else "›") * len(m.group()))
        curseur = fin
        compte += 1
    morceaux.append(texte[curseur:])
    sortie = "".join(morceaux)
    tronque = False
    if max_car is not None and len(sortie) > max_car:
        coupe = max(0, max_car - len(_MARQUE_TRONCATURE))
        blanc = sortie.rfind(" ", max(0, coupe - 40), coupe)
        if blanc > 0:
            coupe = blanc
        sortie = sortie[:coupe] + _MARQUE_TRONCATURE
        tronque = True
    return DonneeNeutralisee(sortie, tronque, compte)


# --- Contrôles d'entrée et de sortie ---------------------------------------------
def verifier_entree(
    prompt: str, systeme: str | None = None, *, limites: LimitesPolitique = LIMITES_DEFAUT
) -> None:
    """Contrôle l'entrée AVANT tout appel au modèle. Lève `PolitiqueRefusee`.

    Ordre : longueur (borne le coût des contrôles suivants, mesurée sur le texte
    réel), puis — sur la FORME DE CONTRÔLE — PII de forme fixe et jetons dans le
    prompt ET la consigne, structure des délimiteurs du prompt.
    """
    consigne = systeme or ""
    if len(prompt) + len(consigne) > limites.max_entree_car:
        raise _refuser(MotifRefus.ENTREE_TROP_LONGUE)
    for partie in (consigne, prompt):
        forme = forme_de_controle(partie)
        motif = _pii_en_clair(forme)
        if motif is not None:
            raise _refuser(motif)
        if not _jetons_valides(forme):
            raise _refuser(MotifRefus.JETON_INVALIDE)
    if not _structure_delimitee_valide(forme_de_controle(prompt)):
        raise _refuser(MotifRefus.DELIMITEUR_INJECTE)


# URL dans une sortie : schémas explicites, « www. », pseudo-schémas actifs, et
# domaines nus sur une liste de TLD courants (liste bornée, limite assumée).
_URL = re.compile(
    r"(?i)\b(?:https?|ftps?|wss?|file)://"
    r"|\bwww\.[a-z0-9-]+"
    r"|\b(?:javascript|data|mailto|vbscript):\S"
    r"|\b[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\."
    r"(?:com|net|org|info|biz|io|co|me|ly|tn|fr|ru|xyz|top|app|dev|link|site|online|cc|tk)\b"
)


def _textes_de_sortie(brut: str) -> list[str]:
    """Textes où chercher une PII dans une sortie.

    Sortie JSON : clés, chaînes et ENTIERS (un numéro peut être rendu comme entier),
    mais PAS les nombres décimaux — la confiance `0.30000000000000004` aligne plus
    de 7 chiffres et serait prise pour un téléphone. Sortie non JSON : le texte brut.
    """
    try:
        donnees = json.loads(brut)
    except (json.JSONDecodeError, TypeError):
        return [brut]
    textes: list[str] = []
    pile = [donnees]
    while pile:
        valeur = pile.pop()
        if isinstance(valeur, dict):
            textes.extend(str(cle) for cle in valeur)
            pile.extend(valeur.values())
        elif isinstance(valeur, list):
            pile.extend(valeur)
        elif isinstance(valeur, str):
            textes.append(valeur)
        elif isinstance(valeur, int) and not isinstance(valeur, bool):
            textes.append(str(valeur))
    return textes


def verifier_sortie(brut: str, *, limites: LimitesPolitique = LIMITES_DEFAUT) -> None:
    """Contrôle la sortie brute du modèle. Lève `PolitiqueRefusee`.

    - Longueur mesurée blancs de début et de fin RETIRÉS : un remplissage d'espaces
      (fréquent en mode JSON) n'est pas un contenu.
    - PII de forme fixe (e-mail, téléphone hors dates, IBAN) : le modèle n'a pas
      les valeurs réelles, il ne peut qu'en inventer ou en recopier — refusé.
      Vérifiée avant l'URL : le domaine d'un e-mail ressemble à une URL, et le
      motif doit nommer la bonne nature.
    - URL : une sortie de classification n'a aucune raison d'en contenir (exfiltration
      possible), donc refusée.
    Les deux derniers contrôles portent sur la forme de contrôle.
    """
    if len(brut.strip()) > limites.max_sortie_car:
        raise _refuser(MotifRefus.SORTIE_TROP_LONGUE)
    for texte in _textes_de_sortie(brut):
        if _pii_en_clair(forme_de_controle(texte)) is not None:
            raise _refuser(MotifRefus.SORTIE_PII)
    if _URL.search(forme_de_controle(brut)):
        raise _refuser(MotifRefus.SORTIE_URL)


def verifier_champs(brut: str, schema: type[BaseModel]) -> None:
    """Refuse une sortie JSON portant des champs absents du schéma (FR-S33).

    S'applique même si le schéma de l'appelant n'est pas en `extra="forbid"`.
    Contrôle les clés de PREMIER niveau ; un JSON illisible est laissé à la
    validation pydantic, qui le refusera. Le message COMPTE les champs inconnus
    sans les nommer : une clé produite par le modèle peut porter du contenu.
    """
    try:
        donnees = json.loads(brut)
    except (json.JSONDecodeError, TypeError):
        return
    if not isinstance(donnees, dict):
        return
    autorises: set[str] = set()
    for nom, champ in schema.model_fields.items():
        autorises.add(nom)
        if champ.alias:
            autorises.add(champ.alias)
    inconnus = len(set(donnees) - autorises)
    if inconnus:
        raise SortieNonConforme(
            f"sortie du modèle hors schéma {schema.__name__} : {inconnus} champ(s) inconnu(s)"
        )


def verifier_texte_masque(prompt: str, systeme: str | None = None) -> None:
    """Fournisseur externe (ADR-0014) : le prompt ET la consigne doivent passer le
    MÊME contrôle que `MaskedDocument` (`contains_cleartext_pii`), sur leur forme de
    contrôle. Sinon `PolitiqueRefusee(TEXTE_NON_MASQUE)` et rien ne part.

    Même limite que `MaskedDocument` : un nom resté en clair n'est pas détectable.
    """
    from app.contracts_models.pii import contains_cleartext_pii

    for partie in (systeme or "", prompt):
        if contains_cleartext_pii(forme_de_controle(partie)):
            raise _refuser(MotifRefus.TEXTE_NON_MASQUE)


# --- Destination et consentement (FR-S32) -----------------------------------------
class Destination(StrEnum):
    """Où part l'appel. `local` (Ollama) par défaut ; `cloud` jamais sans consentement."""

    local = "local"
    cloud = "cloud"


PORTEE_CLOUD_LLM = "cloud_llm"


class FournisseurConsentement(Protocol):
    """Interroge le consentement de l'utilisateur — contrat I-04 attendu du membre A
    (`has_consent(user_id, scope) -> bool`)."""

    def __call__(self, utilisateur: str, portee: str) -> bool: ...


def consentement_refuse(utilisateur: str, portee: str) -> bool:  # noqa: ARG001
    """Fournisseur par défaut tant que I-04 n'est pas livré : aucun consentement,
    donc la destination cloud reste fermée."""
    return False


def verifier_destination(
    destination: Destination,
    utilisateur: str | None,
    consentement: FournisseurConsentement,
) -> None:
    """Local : aucune condition supplémentaire. Cloud : utilisateur identifié ET
    consentement `cloud_llm`, puis — faute de fournisseur — `DestinationNonConfiguree`.
    Le contrôle d'entrée (PII masquée) s'applique avant, quelle que soit la destination.
    """
    if destination is Destination.local:
        return
    if not utilisateur:
        raise _refuser(MotifRefus.UTILISATEUR_ABSENT)
    if not consentement(utilisateur, PORTEE_CLOUD_LLM):
        raise _refuser(MotifRefus.CONSENTEMENT_ABSENT)
    raise DestinationNonConfiguree("aucun fournisseur cloud n'est branché (ADR-0009)")


# --- Consommation (FR-S36) ---------------------------------------------------------
# Coût en euros par million de tokens (entrée, sortie), par destination. Local :
# nul. Cloud (démo, ADR-0014) : le tarif de l'intermédiaire n'est pas connu du dépôt,
# le coût est donc compté à 0 ; les TOKENS, eux, sont mesurés et journalisés.
TARIFS_EUR_PAR_MILLION: dict[Destination, tuple[float, float]] = {
    Destination.local: (0.0, 0.0),
    Destination.cloud: (0.0, 0.0),
}


@dataclass(frozen=True)
class Consommation:
    """Consommation d'UN appel au modèle — métadonnées seulement, aucun contenu."""

    modele: str
    destination: Destination
    tokens_entree: int | None  # None : Ollama n'a pas fourni le compteur
    tokens_sortie: int | None
    duree_s: float
    cout_eur: float


def _entier(valeur: object) -> int | None:
    return valeur if isinstance(valeur, int) and not isinstance(valeur, bool) else None


def mesurer_consommation(
    enveloppe: dict, *, modele: str, destination: Destination, duree_s: float
) -> Consommation:
    """Lit les compteurs de l'enveloppe Ollama (`prompt_eval_count`, `eval_count`)."""
    entree = _entier(enveloppe.get("prompt_eval_count"))
    sortie = _entier(enveloppe.get("eval_count"))
    tarif_entree, tarif_sortie = TARIFS_EUR_PAR_MILLION[destination]
    cout = ((entree or 0) * tarif_entree + (sortie or 0) * tarif_sortie) / 1_000_000
    return Consommation(modele, destination, entree, sortie, duree_s, cout)


class CompteurConsommation:
    """Cumul de consommation, à passer comme `sur_consommation` (évaluation, suivi)."""

    def __init__(self) -> None:
        self.appels = 0
        self.appels_sans_compteur = 0
        self.tokens_entree = 0
        self.tokens_sortie = 0
        self.cout_eur = 0.0

    def __call__(self, conso: Consommation) -> None:
        self.appels += 1
        if conso.tokens_entree is None or conso.tokens_sortie is None:
            self.appels_sans_compteur += 1
        self.tokens_entree += conso.tokens_entree or 0
        self.tokens_sortie += conso.tokens_sortie or 0
        self.cout_eur += conso.cout_eur
